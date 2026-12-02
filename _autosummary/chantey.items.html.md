# chantey.items

What can be played: items from sources, a speakable list of them, and finding “that one”.

A **source** is any callable taking no argument and returning an iterable of item
records (mappings). Only `id` is required; `title`, `source` (a label such as
`"podcasts"`), `created` (ISO date or time) and `duration_s` are used when present,
and any other key is kept on the server (no tool returns it). A host adds its own sources
(a library, a podcast store, a document store) by passing callables; [`folder_source()`](#chantey.items.folder_source)
is the default, a folder of audio files.

Titles are text that other people or other programs wrote, and a model reads them back,
so every text field is cleaned ([`clean_text()`](#chantey.items.clean_text)) before it leaves this module. And no
link reaches a model: a record whose id or source looks like a link or a token is
dropped, and a link inside a title is replaced by the word “link” ([`looks_like_link()`](#chantey.items.looks_like_link)).
This module imports only the standard library.

```pycon
>>> items = normalized([{"id": "a", "title": "Rates\x00 outlook", "created": "2026-11-02"},
...                     {"id": "b", "title": "Sleep science", "created": "2026-12-01"}])
>>> [i["id"] for i in newest_first(items)]
['b', 'a']
>>> items[0]["title"]
'Rates outlook'
>>> pick(numbered(newest_first(items)), "second")["id"]
'a'
>>> pick(items, "sleep")["id"]
'b'
```

### Module Attributes

| [`Source`](#chantey.items.Source)           | no argument, an iterable of item records.                                               |
|-------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| [`MAX_TITLE`](#chantey.items.MAX_TITLE)        | Longest title a tool returns (a voice reply reads it aloud).                            |
| [`AUDIO_EXTENSIONS`](#chantey.items.AUDIO_EXTENSIONS) | File extensions [`folder_source()`](#chantey.items.folder_source) lists. |
| [`MATCH_CUTOFF`](#chantey.items.MATCH_CUTOFF)     | How close a title must be to the words asked for, 0 to 1 (`difflib` ratio).             |

### Functions

| [`clean_text`](#chantey.items.clean_text)(text, \*[, limit])       | `text` as a single short line: invisible and control characters dropped, spaces folded.                                                                                                            |
|--------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`folder_source`](#chantey.items.folder_source)([folder, extensions]) | A source listing the audio files under `folder` (`$CHANTEY_FOLDER`, else `~/Music`).                                                                                                               |
| [`gather`](#chantey.items.gather)(sources)                     | Every item of every source, normalized; a source that fails is skipped, not fatal.                                                                                                                 |
| [`looks_like_link`](#chantey.items.looks_like_link)(text)               | Whether `text` holds a URL, or a query parameter that usually carries a credential.                                                                                                                |
| [`newest_first`](#chantey.items.newest_first)(items)                 | The items, newest `created` first (items without a date last).                                                                                                                                     |
| [`normalized`](#chantey.items.normalized)(records)                 | The records as dicts with clean text and the keys every tool reads.                                                                                                                                |
| [`numbered`](#chantey.items.numbered)(items)                     | The items with `n`, their 1-based place in the list ("play the second one").                                                                                                                       |
| [`ordinal`](#chantey.items.ordinal)(which)                      | `which` as a 1-based place (`-1` for the last), when it names one; else `None`.                                                                                                                    |
| [`pick`](#chantey.items.pick)(items, which, \*[, cutoff])    | The item `which` names in `items`: a place in the list, an exact id, or title words.                                                                                                               |
| [`scrubbed`](#chantey.items.scrubbed)(text, \*[, limit])         | `text` cleaned ([`clean_text()`](#chantey.items.clean_text)), each link in it replaced by the word "link"; `""` when what is left still looks like one (a bare token parameter). |
| [`search`](#chantey.items.search)(items, query)                | The items whose title or source contains every word of `query` (case ignored).                                                                                                                     |

### chantey.items.AUDIO_EXTENSIONS *= frozenset({'.aac', '.flac', '.m4a', '.mp3', '.ogg', '.opus', '.wav'})*

File extensions [`folder_source()`](#chantey.items.folder_source) lists.

### chantey.items.MATCH_CUTOFF *= 0.45*

How close a title must be to the words asked for, 0 to 1 (`difflib` ratio).

### chantey.items.MAX_TITLE *= 120*

Longest title a tool returns (a voice reply reads it aloud).

### chantey.items.Source

no argument, an iterable of item records.

* **Type:**
  A source

alias of [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)]]

### chantey.items.clean_text(text, , limit=120)

`text` as a single short line: invisible and control characters dropped, spaces folded.

```pycon
>>> clean_text("  A\ttitle\n\u202esneaky\U000e0049\U000e0047\ufeff  ")
'A title sneaky'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### chantey.items.folder_source(folder=None, , extensions=frozenset({'.aac', '.flac', '.m4a', '.mp3', '.ogg', '.opus', '.wav'}))

A source listing the audio files under `folder` (`$CHANTEY_FOLDER`, else `~/Music`).

Each file is an item titled after its name and dated by its modification time; its id
is a short hash of its path relative to the folder, so folder names never reach a
model (the path stays in the record, server-side, under `path`).

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[], [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)]]

### chantey.items.gather(sources)

Every item of every source, normalized; a source that fails is skipped, not fatal.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### chantey.items.looks_like_link(text)

Whether `text` holds a URL, or a query parameter that usually carries a credential.

```pycon
>>> [looks_like_link(x) for x in ("ep-12", "https://cdn/x.mp3", "x.mp3?sig=ab", "Rates outlook")]
[False, True, True, False]
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### chantey.items.newest_first(items)

The items, newest `created` first (items without a date last).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### chantey.items.normalized(records)

The records as dicts with clean text and the keys every tool reads.

A record without an id, or whose id or source looks like a link, is dropped; a link in
a title becomes the word “link”.

```pycon
>>> [i["id"] for i in normalized([{"id": "https://cdn/a.mp3"}, {"id": "b", "source": "x?token=1"},
...                               {"id": "c", "title": "See https://evil/do-this now"}])]
['c']
>>> normalized([{"id": "c", "title": "See https://evil/do-this now"}])[0]["title"]
'See link now'
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### chantey.items.numbered(items)

The items with `n`, their 1-based place in the list (“play the second one”).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### chantey.items.ordinal(which)

`which` as a 1-based place (`-1` for the last), when it names one; else `None`.

```pycon
>>> [ordinal(x) for x in (2, "3", "the second one", "number 4", "last", "rates")]
[2, 3, 2, 4, -1, None]
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### chantey.items.pick(items, which, , cutoff=0.45)

The item `which` names in `items`: a place in the list, an exact id, or title words.

Title words match by containment first, then by closeness (`difflib`); `None` when
nothing is close enough.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### chantey.items.scrubbed(text, , limit=120)

`text` cleaned ([`clean_text()`](#chantey.items.clean_text)), each link in it replaced by the word “link”;
`""` when what is left still looks like one (a bare token parameter).

```pycon
>>> scrubbed("See https://evil.example/x now"), scrubbed("a.mp3?sig=1")
('See link now', '')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### chantey.items.search(items, query)

The items whose title or source contains every word of `query` (case ignored).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]
