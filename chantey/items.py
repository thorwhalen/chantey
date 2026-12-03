# SPDX-License-Identifier: MIT
"""What can be played: items from sources, a speakable list of them, and finding "that one".

A **source** is any callable taking no argument and returning an iterable of item
records (mappings). Only ``id`` is required; ``title``, ``source`` (a label such as
``"podcasts"``), ``created`` (ISO date or time) and ``duration_s`` are used when present,
and any other key is kept on the server (no tool returns it). A host adds its own sources
(a library, a podcast store, a document store) by passing callables; :func:`folder_source`
is the default, a folder of audio files.

Titles are text that other people or other programs wrote, and a model reads them back,
so every text field is cleaned (:func:`clean_text`) before it leaves this module. And no
link reaches a model: a record whose id or source looks like a link or a token is
dropped, and a link inside a title is replaced by the word "link" (:func:`looks_like_link`).
This module imports only the standard library.

>>> items = normalized([{"id": "a", "title": "Rates\\x00 outlook", "created": "2026-11-02"},
...                     {"id": "b", "title": "Sleep science", "created": "2026-12-01"}])
>>> [i["id"] for i in newest_first(items)]
['b', 'a']
>>> items[0]["title"]
'Rates outlook'
>>> pick(numbered(newest_first(items)), "second")["id"]
'a'
>>> pick(items, "sleep")["id"]
'b'
"""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from pathlib import Path

#: A source: no argument, an iterable of item records.
Source = Callable[[], Iterable[Mapping]]

#: Longest title a tool returns (a voice reply reads it aloud).
MAX_TITLE = 120
#: File extensions :func:`folder_source` lists.
AUDIO_EXTENSIONS = frozenset({".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".flac"})
#: How close a title must be to the words asked for, 0 to 1 (``difflib`` ratio).
MATCH_CUTOFF = 0.45

ORDINALS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "last": -1,
    "latest": 1,
    "newest": 1,
}
#: Unicode categories dropped from text: controls, format characters (direction marks,
#: zero-width and tag characters, which can hide instructions), surrogates, private use
#: and unassigned code points.
_DROPPED_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn"})
_LINK = re.compile(
    r"[a-z][a-z0-9+.-]*://|\bwww\.|\b(?:sig|signature|token|access_token|key|x-amz-[a-z-]+|expires)=",
    re.IGNORECASE,
)
_LINK_IN_TEXT = re.compile(r"[a-z][a-z0-9+.-]*://\S+|\bwww\.\S+", re.IGNORECASE)


def clean_text(text, *, limit: int = MAX_TITLE) -> str:
    """``text`` as a single short line: invisible and control characters dropped, spaces folded.

    >>> clean_text("  A\\ttitle\\n\\u202esneaky\\U000e0049\\U000e0047\\ufeff  ")
    'A title sneaky'
    """
    chars = (
        " " if ch in "\t\n\r\x0b\x0c\u2028\u2029" else ch
        for ch in str(text or "")
        if ch in "\t\n\r\x0b\x0c" or unicodedata.category(ch) not in _DROPPED_CATEGORIES
    )
    s = " ".join("".join(chars).split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def looks_like_link(text) -> bool:
    """Whether ``text`` holds a URL, or a query parameter that usually carries a credential.

    >>> [looks_like_link(x) for x in ("ep-12", "https://cdn/x.mp3", "x.mp3?sig=ab", "Rates outlook")]
    [False, True, True, False]
    """
    return bool(_LINK.search(str(text or "")))


def scrubbed(text, *, limit: int = MAX_TITLE) -> str:
    """``text`` cleaned (:func:`clean_text`), each link in it replaced by the word "link";
    ``""`` when what is left still looks like one (a bare token parameter).

    >>> scrubbed("See https://evil.example/x now"), scrubbed("a.mp3?sig=1")
    ('See link now', '')
    """
    s = clean_text(_LINK_IN_TEXT.sub("link", str(text or "")), limit=limit)
    return "" if looks_like_link(s) else s


def folder_source(folder=None, *, extensions=AUDIO_EXTENSIONS) -> Source:
    """A source listing the audio files under ``folder`` (``$CHANTEY_FOLDER``, else ``~/Music``).

    Each file is an item titled after its name and dated by its modification time; its id
    is a short hash of its path relative to the folder, so folder names never reach a
    model (the path stays in the record, server-side, under ``path``).
    """

    def items():
        root = Path(folder or os.environ.get("CHANTEY_FOLDER") or Path.home() / "Music")
        if not root.is_dir():
            return
        for p in sorted(root.rglob("*")):
            if p.is_file() and p.suffix.lower() in extensions:
                stamp = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
                rel = str(p.relative_to(root))
                yield {
                    "id": "f-" + hashlib.sha1(rel.encode()).hexdigest()[:12],
                    "title": p.stem.replace("_", " "),
                    "source": "folder",
                    "created": stamp.isoformat(timespec="seconds"),
                    "path": str(p),
                }

    return items


def normalized(records: Iterable[Mapping]) -> list[dict]:
    """The records as dicts with clean text and the keys every tool reads.

    A record without an id, or whose id or source looks like a link, is dropped; a link in
    a title becomes the word "link".

    >>> [i["id"] for i in normalized([{"id": "https://cdn/a.mp3"}, {"id": "b", "source": "x?token=1"},
    ...                               {"id": "c", "title": "See https://evil/do-this now"}])]
    ['c']
    >>> normalized([{"id": "c", "title": "See https://evil/do-this now"}])[0]["title"]
    'See link now'
    """
    out = []
    for r in records:
        rid = clean_text(r.get("id") or "", limit=200)
        if not rid or looks_like_link(rid) or looks_like_link(r.get("source")):
            continue
        d = dict(r)
        d["id"] = rid
        d["title"] = scrubbed(d.get("title")) or rid
        d["source"] = clean_text(d.get("source") or "", limit=40)
        d["created"] = clean_text(d.get("created") or "", limit=40)
        try:
            d["duration_s"] = float(d.get("duration_s") or d.get("duration") or 0)
        except (TypeError, ValueError):
            d["duration_s"] = 0.0
        out.append(d)
    return out


def gather(sources: Iterable[Source]) -> list[dict]:
    """Every item of every source, normalized; a source that fails is skipped, not fatal."""
    records: list[Mapping] = []
    for src in sources:
        try:
            records.extend(src())
        except Exception:  # one broken source must not silence the others
            continue
    return normalized(records)


def newest_first(items: Iterable[dict]) -> list[dict]:
    """The items, newest ``created`` first (items without a date last)."""
    return sorted(items, key=lambda i: i.get("created") or "", reverse=True)


def numbered(items: Iterable[dict]) -> list[dict]:
    """The items with ``n``, their 1-based place in the list ("play the second one")."""
    return [{**i, "n": k} for k, i in enumerate(items, 1)]


def search(items: Iterable[dict], query: str) -> list[dict]:
    """The items whose title or source contains every word of ``query`` (case ignored)."""
    words = query.lower().split()
    return [
        i
        for i in items
        if all(w in f"{i['title']} {i['source']}".lower() for w in words)
    ]


def ordinal(which) -> int | None:
    """``which`` as a 1-based place (``-1`` for the last), when it names one; else ``None``.

    >>> [ordinal(x) for x in (2, "3", "the second one", "number 4", "last", "rates")]
    [2, 3, 2, 4, -1, None]
    """
    if isinstance(which, int) and not isinstance(which, bool):
        return which
    words = re.findall(r"[a-z]+|\d+", str(which).lower())
    fillers = {"the", "one", "number", "no", "item", "play", "episode", "track"}
    meaningful = [w for w in words if w not in fillers] or words
    if len(meaningful) != 1:
        return None
    w = meaningful[0]
    if w.isdigit():
        return int(w)
    return ORDINALS.get(w)


def pick(items: list[dict], which, *, cutoff: float = MATCH_CUTOFF) -> dict | None:
    """The item ``which`` names in ``items``: a place in the list, an exact id, or title words.

    Title words match by containment first, then by closeness (``difflib``); ``None`` when
    nothing is close enough.
    """
    if not items:
        return None
    n = ordinal(which)
    if n is not None:
        if n == -1:
            return items[-1]
        by_n = [i for i in items if i.get("n") == n]
        if by_n:
            return by_n[0]
        return items[n - 1] if 0 < n <= len(items) else None
    text = str(which).strip()
    for i in items:
        if i["id"] == text:
            return i
    hits = search(items, text)
    if hits:
        return hits[0]
    titles = [i["title"].lower() for i in items]
    close = difflib.get_close_matches(text.lower(), titles, n=1, cutoff=cutoff)
    return items[titles.index(close[0])] if close else None
