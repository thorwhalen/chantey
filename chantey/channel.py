# SPDX-License-Identifier: MIT
"""The channel between whoever gives orders (a voice model, a CLI) and the players that play.

Orders are **edits to a desired state** kept on the server, not commands sent to a
player. While a voice call holds the phone's audio, a player cannot obey "resume" at
once; it can converge, when it gets the audio back, to what the server says it should be
doing. So each edit bumps a version, a player applies the newest desired state whenever
it gets it (an event stream, a reconnect, the page becoming visible again) and reports
what it actually does, with the version it applied. Edits are absolute (a relative seek
or a "next" is resolved here, against what the player last reported), so applying one
twice changes nothing.

One :class:`Channel` per user, in one folder of small JSON files, so any number of
processes share it (several web workers, a CLI run through an SSH gate):

- ``desired.json``: ``version``, ``item_id`` (with ``from_start``), ``playing``, ``rate``,
  a one-time seek ``seek_to_s``, ``queue`` (the items next and previous move through),
  ``updated_at``; and for each of item, playing, rate and seek the version that last set
  it (``item_version`` …), so a player applies only what changed since the version it
  applied last (a first connection must not reset the speed the user chose there).
- ``players.json``: what each player last reported, keyed by its ``device_id`` (a random
  id the player keeps), stamped on receipt (``reported_at``), so "where am I" is computed
  rather than polled; ``applied_version`` says how far each got.
- ``last_list.json``: the numbered list the user heard last, so "play the second one"
  means the item it meant when it was read out.

Writes are atomic (a temporary file, then a rename) and serialised by a lock file.
Everything a player writes is checked and cleaned here: it is text from a browser, and a
model reads it back. This module imports only the standard library and :mod:`chantey.items`.

>>> import tempfile
>>> ch = Channel(tempfile.mkdtemp(), now=lambda: 1000.0)
>>> d = ch.edit(item_id="a", playing=True, queue=["a", "b"])
>>> d["version"], d["item_version"], d["playing"]
(1, 1, True)
>>> ch.report({"device_id": "p1", "applied_version": 1, "item_id": "a", "position_s": 10,
...            "playing": True, "rate": 2.0})["position_s"]
10.0
>>> ch.now = lambda: 1005.0
>>> ch.state()["position_s"]   # 5 s later, at twice the speed
20.0
>>> ch.edit(seek_by_s=-30)["seek_to_s"]   # back 30 s from 20 s: the start
0.0
>>> ch.edit(skip="next")["item_id"]
'b'
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from chantey.items import clean_text, scrubbed

try:  # POSIX; elsewhere writes stay atomic but are not serialised
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

#: The version of the wire contract (``desired`` and a player's report); a player checks it.
PROTOCOL = 1
#: A player seen within this many seconds counts as connected.
CONNECTED_WITHIN_S = 25.0
#: A reconnecting player starts playing only if "playing" was asked for within this long;
#: an older wish loads the item paused (nobody wants yesterday's "resume" in the car).
FRESH_PLAY_S = 600.0
#: "Previous" restarts the item past this point, else goes to the item before.
RESTART_AFTER_S = 5.0
#: Items a queue holds; players one channel remembers.
MAX_QUEUE, MAX_PLAYERS = 50, 8
#: What a player may say went wrong. Anything else is recorded as ``other``: a free-text
#: browser error could carry a media URL, and a model reads errors back.
ERRORS = ("autoplay_blocked", "not_in_library", "load_failed", "other")
#: State fields a player may report: (type, longest text kept).
STATE_FIELDS = {
    "device": (str, 40),
    "item_id": (str, 200),
    "title": (str, 120),
    "position_s": (float, 0),
    "duration_s": (float, 0),
    "playing": (bool, 0),
    "rate": (float, 0),
    "error": (str, 0),
    "applied_version": (int, 0),
}
DEVICE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
DFLT_DEVICE_ID = "default"
DESIRED, PLAYERS, LAST_LIST, LOCK = (
    "desired.json",
    "players.json",
    "last_list.json",
    ".lock",
)
EMPTY_DESIRED = {
    "protocol": PROTOCOL,
    "version": 0,
    "item_id": None,
    "item_version": 0,
    "from_start": False,
    "playing": False,
    "playing_version": 0,
    "rate": 1.0,
    "rate_version": 0,
    "seek_to_s": None,
    "seek_version": 0,
    "queue": [],
    "updated_at": None,
    "playing_set_at": None,
}


def _read(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return default


def _write(path: Path, value) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w") as f:
        json.dump(value, f, ensure_ascii=False)
    os.replace(tmp, path)


def _number(v, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        raise ValueError(f"{what} is a number, not {v!r}")
    return float(v)


def device_id_of(value) -> str:
    """A player's id, checked (letters, digits, ``_`` and ``-``); the default id when none is given."""
    if value in (None, ""):
        return DFLT_DEVICE_ID
    if not isinstance(value, str) or not DEVICE_ID.fullmatch(value):
        raise ValueError("device_id is 1 to 64 letters, digits, _ or -")
    return value


def check_report(report: Mapping) -> dict:
    """A player's report with only known fields, of the right types, text cleaned, errors coded.

    >>> check_report({"title": "Rates\\u202e\\U000e0041 outlook https://x/y", "error": "GET https://x/a.mp3?sig=1",
    ...               "playing": True, "unknown": 1})
    {'title': 'Rates outlook link', 'error': 'other', 'playing': True}
    """
    out = {}
    for k, v in report.items():
        spec = STATE_FIELDS.get(k)
        if spec is None or v is None:
            continue
        tp, limit = spec
        if tp is float:
            v = _number(v, k)
        elif tp is int:
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError(f"{k} is a whole number, not {v!r}")
        elif not isinstance(v, tp):
            raise ValueError(f"{k} is a {tp.__name__}, not {v!r}")
        if k == "error":
            v = v if v in ERRORS else "other"
        elif tp is str:
            v = scrubbed(v, limit=limit)
        out[k] = v
    return out


def _neighbour(queue: Sequence[str], current: str | None, step: int) -> str | None:
    if not queue:
        return None
    if current not in queue:
        return queue[0] if step > 0 else None
    i = queue.index(current) + step
    return queue[i] if 0 <= i < len(queue) else None


class Channel:
    """One user's desired player state, what each player reported, and the last list, in ``root``.

    ``now`` is the clock (seconds since the epoch); tests pass a fake one.
    """

    def __init__(self, root, *, now: Callable[[], float] = time.time):
        self.root = Path(root)
        self.now = now

    @contextmanager
    def _locked(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.root / LOCK, "a") as f:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                if fcntl:
                    fcntl.flock(f, fcntl.LOCK_UN)

    # --- desired state ---------------------------------------------------------------
    def desired(self) -> dict:
        """What the players should be doing (the empty state when nothing was ever asked)."""
        return {**EMPTY_DESIRED, **_read(self.root / DESIRED, {}), "protocol": PROTOCOL}

    def edit(
        self,
        *,
        item_id: str | None = None,
        from_start: bool = False,
        playing: bool | None = None,
        rate: float | None = None,
        seek_to_s: float | None = None,
        seek_by_s: float | None = None,
        skip: str | None = None,
        queue: Sequence[str] | None = None,
    ) -> dict:
        """Edit the desired state; returns it, with its new ``version``.

        ``item_id`` loads an item (from where the user stopped, or ``from_start``) and plays
        it unless ``playing=False``. ``seek_by_s`` and ``skip`` (``"next"`` or ``"previous"``)
        are resolved here against the last report, into a ``seek_to_s`` or an item.
        ``queue`` sets the items ``skip`` moves through. Raises ``LookupError`` when there
        is no next (or previous) item, ``ValueError`` on a bad value.
        """
        if seek_to_s is not None and seek_by_s is not None:
            raise ValueError("seek to a place or by an amount, not both")
        if skip not in (None, "next", "previous"):
            raise ValueError(f"skip is next or previous, not {skip!r}")
        if rate is not None and _number(rate, "rate") <= 0:
            raise ValueError("rate is positive")
        with self._locked():
            d = self.desired()
            here = self.state()
            v = d["version"] + 1
            if queue is not None:
                d["queue"] = [str(q) for q in queue][:MAX_QUEUE]
            if skip is not None:
                current = here.get("item_id") or d["item_id"]
                if skip == "previous" and here.get("position_s", 0) > RESTART_AFTER_S:
                    seek_to_s = 0.0
                else:
                    target = _neighbour(
                        d["queue"], current, 1 if skip == "next" else -1
                    )
                    if target is None:
                        raise LookupError(f"there is no {skip} item")
                    item_id, from_start = target, False
            if item_id is not None:
                d.update(
                    item_id=str(item_id),
                    item_version=v,
                    from_start=bool(from_start),
                    seek_to_s=None,
                )
                if playing is None:
                    playing = True
            if seek_by_s is not None:
                seek_to_s = max(
                    0.0, here.get("position_s", 0.0) + _number(seek_by_s, "seek_by_s")
                )
            if seek_to_s is not None:
                d.update(
                    seek_to_s=max(0.0, _number(seek_to_s, "seek_to_s")), seek_version=v
                )
            if playing is not None:
                d.update(
                    playing=bool(playing), playing_version=v, playing_set_at=self.now()
                )
            if rate is not None:
                d.update(rate=float(rate), rate_version=v)
            d.update(version=v, updated_at=self.now())
            _write(self.root / DESIRED, d)
        return d

    def for_player(self) -> dict:
        """The desired state as a (re)connecting player should apply it: a stale "playing" is flagged."""
        d = self.desired()
        set_at = d.get("playing_set_at")
        d["stale_play"] = bool(
            d["playing"] and set_at is not None and self.now() - set_at > FRESH_PLAY_S
        )
        return d

    # --- what the players report -----------------------------------------------------
    def _update_player(self, device_id: str, change: Callable[[dict], dict]) -> dict:
        with self._locked():
            players = _read(self.root / PLAYERS, {})
            players[device_id] = change(dict(players.get(device_id, {})))
            if len(players) > MAX_PLAYERS:  # forget the players not seen for longest
                keep = sorted(
                    players, key=lambda k: players[k].get("seen_at", 0), reverse=True
                )
                players = {k: players[k] for k in keep[:MAX_PLAYERS]}
            _write(self.root / PLAYERS, players)
        return players[device_id]

    def report(self, report: Mapping, *, device_id: str | None = None) -> dict:
        """Store what a player says it is doing, stamped with the time of receipt.

        The player is ``device_id`` (or the report's ``device_id``); its earlier report is
        merged with this one, and an ``error`` not repeated is cleared.
        """
        did = device_id_of(device_id or report.get("device_id"))
        state = check_report(report)
        t = self.now()

        def change(prev: dict) -> dict:
            merged = {**prev, **state}
            if "error" not in state:
                merged.pop("error", None)
            merged.update(reported_at=t, seen_at=t)
            return merged

        return self._update_player(did, change)

    def seen(self, device_id: str | None = None, device: str = "") -> None:
        """Note that a player is connected (it holds the event stream), without a report."""
        did, t = device_id_of(device_id), self.now()
        label = clean_text(device, limit=STATE_FIELDS["device"][1])

        def change(prev: dict) -> dict:
            prev["seen_at"] = t
            if label:
                prev["device"] = label
            return prev

        self._update_player(did, change)

    def players(self) -> dict[str, dict]:
        """Each player's last report, by ``device_id``, with ``connected``."""
        t = self.now()
        return {
            k: {
                **s,
                "connected": t - s.get("seen_at", float("-inf")) <= CONNECTED_WITHIN_S,
            }
            for k, s in _read(self.root / PLAYERS, {}).items()
        }

    def state(self) -> dict:
        """The player that reported last: its report, its position carried forward to now when
        playing, ``connected``, ``device_id``, and how many players are connected (``players``)."""
        ps = self.players()
        if not ps:
            return {"connected": False, "players": 0}
        did = max(
            ps, key=lambda k: (ps[k].get("reported_at") or 0, ps[k].get("seen_at") or 0)
        )
        s = {
            **ps[did],
            "device_id": did,
            "players": sum(p["connected"] for p in ps.values()),
        }
        if s.get("playing") and s.get("reported_at") is not None:
            pos = s.get("position_s", 0.0) + (self.now() - s["reported_at"]) * s.get(
                "rate", 1.0
            )
            if s.get("duration_s"):
                pos = min(pos, s["duration_s"])
            s["position_s"] = round(pos, 1)
        return s

    def applied(self, version: int) -> dict | None:
        """The report of a player that applied ``version`` (the latest such), else ``None``."""
        done = [
            s for s in self.players().values() if s.get("applied_version", 0) >= version
        ]
        return max(done, key=lambda s: s.get("reported_at") or 0) if done else None

    # --- the last list ---------------------------------------------------------------
    def remember_list(self, items: list[dict]) -> dict:
        """Keep ``items`` (numbered) as the list the user heard last; returns it with its generation."""
        with self._locked():
            prev = _read(self.root / LAST_LIST, {})
            kept = {
                "generation": int(prev.get("generation", 0)) + 1,
                "at": self.now(),
                "items": items,
            }
            _write(self.root / LAST_LIST, kept)
        return kept

    def last_list(self) -> dict:
        """The list the user heard last (``items`` empty when none)."""
        return _read(self.root / LAST_LIST, {"generation": 0, "items": []})
