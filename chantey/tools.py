# SPDX-License-Identifier: MIT
"""The listening verbs: plain functions, JSON-ready dicts out; the CLI, MCP and any gate call these.

Every function returns ``{"ok": bool, "say": str, ...}``: ``say`` is one short sentence a
voice model can read out as it is, and the other keys carry the detail for a screen.
**No result ever carries a link to, or a byte of, the audio**: the player fetches the
audio itself, with its own login. A result may name the bare player page (``open``),
which is behind that login. Titles in ``say`` are in quotes, so they read as names. An
unexpected failure (a broken source, an unreadable folder) answers with a fixed sentence,
never with the exception's text, which can hold paths or links.

Where the items come from and where the channel lives are configuration, not arguments
(a model must not choose them). Each setting is read, first found wins, from
:func:`configure` (in-process), the environment, then a JSON config file
(``$CHANTEY_CONFIG``, default ``~/.config/chantey/config.json``, whose keys are the
lower-case names below without the prefix; ``sources`` is a list there):

=====================  ==========================================================
``CHANTEY_SOURCES``    comma separated ``module:callable`` refs, each a source
                       (default: :func:`chantey.items.folder_source`)
``CHANTEY_CHANNEL``    a ``module:callable`` ref returning the channel's folder,
                       called on every verb (a host returns the signed-in user's)
``CHANTEY_DATA_DIR``   the channel's folder when no ``channel`` is set
                       (default ``~/.local/share/chantey``)
``CHANTEY_WAIT_S``     how long a verb waits for the player to apply it (default 4)
``CHANTEY_PLAYER``     what to call the player in a reply (default "the player")
``CHANTEY_PLAYER_URL`` the player page, offered when no player is open (a bare page:
                       one with a query or a fragment is not offered)
=====================  ==========================================================

This module imports neither ``fastapi`` nor ``py2mcp``: the surfaces import it.
"""

from __future__ import annotations

import functools
import importlib
import json
import logging
import os
import time
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from chantey.channel import Channel
from chantey.items import (
    Source,
    folder_source,
    gather,
    newest_first,
    numbered,
    ordinal,
    pick,
    search,
)

#: Speeds the player accepts.
MIN_RATE, MAX_RATE = 0.5, 3.0
#: Items a list holds unless asked for more, and at most.
DFLT_LIMIT, MAX_LIMIT = 5, 20
_POLL_S = 0.2
#: What a verb says when something unexpected failed (the detail goes to the log, by type).
NOT_SET_UP = "The listening service is not set up right; its log says what failed."
#: What a player's error code means, said after "<the player> could not play: ".
ERROR_WORDS = {
    "autoplay_blocked": "the phone wants one tap on play first",
    "not_in_library": "that item is not in its library",
    "load_failed": "the audio did not load",
    "other": "something went wrong in the player",
}
_log = logging.getLogger("chantey")

_config: dict = {}
SETTINGS = ("sources", "channel", "data_dir", "wait_s", "player", "player_url")


def configure(
    *,
    sources: Iterable[Source] | None = None,
    channel: Callable[[], object] | None = None,
    data_dir=None,
    wait_s: float | None = None,
    player: str | None = None,
    player_url: str | None = None,
) -> None:
    """Set, in this process, what the environment or the config file would (``None`` leaves a value)."""
    for k, v in dict(
        sources=sources,
        channel=channel,
        data_dir=data_dir,
        wait_s=wait_s,
        player=player,
        player_url=player_url,
    ).items():
        if v is not None:
            _config[k] = list(v) if k == "sources" else v


def _config_file() -> dict:
    path = Path(
        os.environ.get("CHANTEY_CONFIG")
        or Path.home() / ".config" / "chantey" / "config.json"
    )
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def _setting(name: str, default=None):
    if name in _config:
        return _config[name]
    env = os.environ.get(f"CHANTEY_{name.upper()}")
    if env not in (None, ""):
        return [x for x in env.split(",") if x.strip()] if name == "sources" else env
    return _config_file().get(name, default)


def _import_ref(ref: str):
    module, _, name = ref.strip().partition(":")
    obj = importlib.import_module(module)
    for part in name.split("."):
        obj = getattr(obj, part)
    return obj


def _sources() -> list[Source]:
    refs = _setting("sources", []) or []
    return [r if callable(r) else _import_ref(r) for r in refs] or [folder_source()]


def _channel() -> Channel:
    """The channel of whoever the verb serves: ``channel()`` when set (called each time), else ``data_dir``."""
    where = _setting("channel")
    if where:
        folder = (where if callable(where) else _import_ref(where))()
    else:
        folder = _setting("data_dir") or Path.home() / ".local" / "share" / "chantey"
    return Channel(folder)


def _wait_s() -> float:
    return float(_setting("wait_s", 4))


def _player() -> str:
    return _setting("player") or "the player"


def _player_url() -> str:
    url = _setting("player_url") or ""
    parts = urlsplit(url)
    return (
        url
        if parts.scheme in ("http", "https") and not parts.query and not parts.fragment
        else ""
    )


def _answers(verb):
    """``verb``, answering an unexpected failure with :data:`NOT_SET_UP` (logged by type, not text)."""

    @functools.wraps(verb)
    def answered(*args, **kwargs):
        try:
            return verb(*args, **kwargs)
        except (
            Exception
        ) as e:  # the exception's text may hold a path or a link: never returned
            _log.error("chantey %s failed: %s", verb.__name__, type(e).__name__)
            return {"ok": False, "say": NOT_SET_UP}

    return answered


def _quoted(title) -> str:
    return f"\u201c{title}\u201d"


# --- words ---------------------------------------------------------------------


def spoken_duration(seconds) -> str:
    """A length of time as a voice says it.

    >>> [spoken_duration(s) for s in (0, 45, 61, 754, 3900)]
    ['0 seconds', '45 seconds', '1 minute 1 second', '12 minutes 34 seconds', '1 hour 5 minutes']
    """
    s = int(round(float(seconds or 0)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)

    def unit(n, word):
        return f"{n} {word}" + ("" if n == 1 else "s")

    if h:
        return unit(h, "hour") + (f" {unit(m, 'minute')}" if m else "")
    if m:
        return unit(m, "minute") + (f" {unit(sec, 'second')}" if sec else "")
    return unit(sec, "second")


def spoken_age(created: str, *, now: datetime | None = None) -> str:
    """How long ago an ISO date was, in words (``""`` when unknown).

    >>> spoken_age("2026-12-01T10:00:00+00:00", now=datetime(2026, 12, 2, 9, tzinfo=timezone.utc))
    'yesterday'
    """
    try:
        t = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    days = (now.date() - t.astimezone(timezone.utc).date()).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    if days < 14:
        return f"{days} days ago"
    return t.strftime("%-d %B") if days < 330 else t.strftime("%B %Y")


def _line(item: dict) -> str:
    bits = [
        b
        for b in (
            item.get("source"),
            spoken_duration(item["duration_s"]) if item.get("duration_s") else "",
            spoken_age(item.get("created", "")),
        )
        if b
    ]
    return f"{item['n']}. {_quoted(item['title'])}" + (
        f" ({', '.join(bits)})" if bits else ""
    )


def _brief(item: dict) -> dict:
    keys = ("n", "id", "title", "source", "created", "duration_s")
    return {k: item[k] for k in keys if k in item}


# --- edits and waiting --------------------------------------------------------------


def _desire(done: str, **changes) -> dict:
    """Edit the desired state, wait briefly for a player to apply it, and say what happened."""
    ch = _channel()
    try:
        d = ch.edit(**changes)
    except LookupError as e:
        return {"ok": False, "say": f"{str(e).capitalize()}."}
    deadline = time.monotonic() + _wait_s()
    while True:
        applied = ch.applied(d["version"])
        if applied or time.monotonic() >= deadline:
            break
        time.sleep(_POLL_S)
    state = applied or ch.state()
    out = {"version": d["version"], "desired": _wanted(d), "player": _summary(state)}
    if applied and applied.get("error"):
        why = ERROR_WORDS.get(applied["error"], ERROR_WORDS["other"])
        return {
            "ok": False,
            "say": f"{_player().capitalize()} could not play: {why}.",
            **out,
        }
    if applied:
        return {"ok": True, "say": done, **out}
    if not state.get("connected"):
        url = _player_url()
        return {
            "ok": True,
            "pending": True,
            "say": f"No player is open now; {_player()} will do it when it opens.",
            **out,
            **({"open": url} if url else {}),
        }
    return {
        "ok": True,
        "pending": True,
        "say": f"Done; {_player()} will catch up when it has the sound back.",
        **out,
    }


def _wanted(d: dict) -> dict:
    keys = ("item_id", "playing", "rate", "seek_to_s", "queue")
    return {k: d[k] for k in keys if k in d}


def _summary(state: dict) -> dict:
    keys = (
        "connected",
        "playing",
        "item_id",
        "title",
        "position_s",
        "duration_s",
        "rate",
        "device",
        "error",
        "players",
    )
    return {k: state[k] for k in keys if k in state}


# --- the verbs -------------------------------------------------------------------


@_answers
def audio_list(*, limit: int = DFLT_LIMIT, query: str = "", source: str = "") -> dict:
    """List the most recent audio, newest first, numbered so the user can say "play the second one".

    ``query``: words that must all appear in the title (or source); ``source``: only items
    from that source (a label each item carries, such as ``podcasts``). The list is
    remembered: the numbers stay valid until the next list.
    """
    limit = max(1, min(int(limit or DFLT_LIMIT), MAX_LIMIT))
    items = gather(_sources())
    if source:
        items = [i for i in items if i["source"].lower() == source.strip().lower()]
    if query:
        items = search(items, query)
    shown = numbered(newest_first(items)[:limit])
    _channel().remember_list([_brief(i) for i in shown])
    if not shown:
        return {
            "ok": True,
            "say": "Nothing matches."
            if (query or source)
            else "There is nothing to play.",
            "items": [],
        }
    say = " ".join(_line(i) + "." for i in shown)
    return {"ok": True, "say": say, "items": [_brief(i) for i in shown]}


@_answers
def audio_play(which: str = "1", *, from_start: bool = False) -> dict:
    """Play an item: its number in the last list ("2", "second"), or words from its title.

    It resumes where the user stopped unless ``from_start``.
    """
    item = None
    if ordinal(which) is not None:
        listed = _channel().last_list()["items"] or [
            _brief(i) for i in numbered(newest_first(gather(_sources())))[:MAX_LIMIT]
        ]
        item = pick(listed, which)
    else:
        item = pick(newest_first(gather(_sources())), which)
    if item is None:
        return {
            "ok": False,
            "say": "I did not find that. Ask for the list first, or say words from the title.",
        }
    queue = [i["id"] for i in _channel().last_list()["items"]]
    if item["id"] not in queue:
        queue = [item["id"]]
    res = _desire(
        f"Playing {_quoted(item['title'])}"
        + (" from the start." if from_start else "."),
        item_id=item["id"],
        from_start=bool(from_start),
        queue=queue,
    )
    return {**res, "item": _brief(item)}


@_answers
def audio_pause() -> dict:
    """Pause the audio playing (does nothing if already paused)."""
    return _desire("Paused.", playing=False)


@_answers
def audio_resume() -> dict:
    """Resume the paused audio where it stopped."""
    return _desire("Playing.", playing=True)


@_answers
def audio_next() -> dict:
    """Play the next item of the list the current one was played from."""
    return _desire("Next.", skip="next")


@_answers
def audio_previous() -> dict:
    """Go back to the previous item; when the current one is well under way, restart it instead."""
    return _desire("Previous.", skip="previous")


@_answers
def audio_seek(*, by_s: float | None = None, to_s: float | None = None) -> dict:
    """Move in the audio: ``by_s`` seconds forward (negative: back), or to ``to_s`` seconds from the start."""
    if (by_s is None) == (to_s is None):
        return {"ok": False, "say": "Say how far to move, or where to go."}
    if to_s is not None:
        if to_s < 0:
            return {"ok": False, "say": "That is before the start."}
        return _desire(f"At {spoken_duration(to_s)}.", seek_to_s=float(to_s))
    word = "Forward" if by_s >= 0 else "Back"
    return _desire(f"{word} {spoken_duration(abs(by_s))}.", seek_by_s=float(by_s))


@_answers
def audio_set_speed(rate: float) -> dict:
    """Set the playback speed, from 0.5 (half) to 3 (three times); 1 is normal."""
    try:
        rate = float(rate)
    except (TypeError, ValueError):
        return {"ok": False, "say": "Say a speed between half and three times."}
    if not MIN_RATE <= rate <= MAX_RATE:
        return {"ok": False, "say": f"The speed goes from {MIN_RATE} to {MAX_RATE:g}."}
    return _desire(f"Speed {rate:g}.", rate=rate)


def _title_of(ch: Channel, item_id: str, reported: str) -> str:
    """The item's title as the sources give it (the player's own word is the last resort)."""
    for i in ch.last_list()["items"]:
        if i.get("id") == item_id:
            return i["title"]
    for i in gather(_sources()):
        if i["id"] == item_id:
            return i["title"]
    return reported


@_answers
def audio_status() -> dict:
    """What is playing, where in it, and whether a player is connected."""
    ch = _channel()
    s = ch.state()
    summary = _summary(s)
    if not s.get("item_id"):
        say = (
            "Nothing is playing."
            if s.get("connected")
            else f"No player is open. Open {_player()} to listen."
        )
        return {"ok": True, "say": say, "player": summary}
    title = _title_of(ch, s["item_id"], s.get("title") or "")
    summary["title"] = title
    title = _quoted(title) if title else "the item"
    where = spoken_duration(s.get("position_s", 0))
    of = f" of {spoken_duration(s['duration_s'])}" if s.get("duration_s") else ""
    rate = f", at {s['rate']:g} times speed" if s.get("rate") and s["rate"] != 1 else ""
    verb = "Playing" if s.get("playing") else "Paused on"
    tail = "" if s.get("connected") else f" ({_player()} is not connected now)"
    return {
        "ok": True,
        "say": f"{verb} {title}, {where} in{of}{rate}.{tail}",
        "player": summary,
    }


#: The verbs, in the order a surface lists them (the CLI and MCP read this one list).
TOOLS = (
    audio_list,
    audio_play,
    audio_pause,
    audio_resume,
    audio_next,
    audio_previous,
    audio_seek,
    audio_set_speed,
    audio_status,
)
