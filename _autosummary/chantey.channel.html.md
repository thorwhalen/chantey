# chantey.channel

The channel between whoever gives orders (a voice model, a CLI) and the players that play.

Orders are **edits to a desired state** kept on the server, not commands sent to a
player. While a voice call holds the phone’s audio, a player cannot obey “resume” at
once; it can converge, when it gets the audio back, to what the server says it should be
doing. So each edit bumps a version, a player applies the newest desired state whenever
it gets it (an event stream, a reconnect, the page becoming visible again) and reports
what it actually does, with the version it applied. Edits are absolute (a relative seek
or a “next” is resolved here, against what the player last reported), so applying one
twice changes nothing.

One [`Channel`](#chantey.channel.Channel) per user, in one folder of small JSON files, so any number of
processes share it (several web workers, a CLI run through an SSH gate):

- `desired.json`: `version`, `item_id` (with `from_start`), `playing`, `rate`,
  a one-time seek `seek_to_s`, `queue` (the items next and previous move through),
  `updated_at`; and for each of item, playing, rate and seek the version that last set
  it (`item_version` …), so a player applies only what changed since the version it
  applied last (a first connection must not reset the speed the user chose there).
- `players.json`: what each player last reported, keyed by its `device_id` (a random
  id the player keeps), stamped on receipt (`reported_at`), so “where am I” is computed
  rather than polled; `applied_version` says how far each got.
- `last_list.json`: the numbered list the user heard last, so “play the second one”
  means the item it meant when it was read out.

Writes are atomic (a temporary file, then a rename) and serialised by a lock file.
Everything a player writes is checked and cleaned here: it is text from a browser, and a
model reads it back. This module imports only the standard library and [`chantey.items`](chantey.items.html.md#module-chantey.items).

```pycon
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
```

### Module Attributes

| [`PROTOCOL`](#chantey.channel.PROTOCOL)           | The version of the wire contract (`desired` and a player's report); a player checks it.                                                                                    |
|---------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`CONNECTED_WITHIN_S`](#chantey.channel.CONNECTED_WITHIN_S) | A player seen within this many seconds counts as connected.                                                                                                                |
| [`FRESH_PLAY_S`](#chantey.channel.FRESH_PLAY_S)       | A reconnecting player starts playing only if "playing" was asked for within this long; an older wish loads the item paused (nobody wants yesterday's "resume" in the car). |
| [`RESTART_AFTER_S`](#chantey.channel.RESTART_AFTER_S)    | "Previous" restarts the item past this point, else goes to the item before.                                                                                                |
| [`MAX_QUEUE`](#chantey.channel.MAX_QUEUE)          | Items a queue holds; players one channel remembers.                                                                                                                        |
| [`MAX_PLAYERS`](#chantey.channel.MAX_PLAYERS)        | Items a queue holds; players one channel remembers.                                                                                                                        |
| [`ERRORS`](#chantey.channel.ERRORS)             | a free-text browser error could carry a media URL, and a model reads errors back.                                                                                          |
| [`STATE_FIELDS`](#chantey.channel.STATE_FIELDS)       | (type, longest text kept).                                                                                                                                                 |

### Functions

| [`check_report`](#chantey.channel.check_report)(report)   | A player's report with only known fields, of the right types, text cleaned, errors coded.   |
|-------------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| [`device_id_of`](#chantey.channel.device_id_of)(value)    | A player's id, checked (letters, digits, `_` and `-`); the default id when none is given.   |

### Classes

| [`Channel`](#chantey.channel.Channel)(root, \*[, now])   | One user's desired player state, what each player reported, and the last list, in `root`.   |
|-----------------------------------------------------------------------------|---------------------------------------------------------------------------------------------|

### chantey.channel.CONNECTED_WITHIN_S *= 25.0*

A player seen within this many seconds counts as connected.

### *class* chantey.channel.Channel(root, \*, now=<built-in function time>)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One user’s desired player state, what each player reported, and the last list, in `root`.

`now` is the clock (seconds since the epoch); tests pass a fake one.

#### applied(version)

The report of a player that applied `version` (the latest such), else `None`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### desired()

What the players should be doing (the empty state when nothing was ever asked).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### edit(, item_id=None, from_start=False, playing=None, rate=None, seek_to_s=None, seek_by_s=None, skip=None, queue=None)

Edit the desired state; returns it, with its new `version`.

`item_id` loads an item (from where the user stopped, or `from_start`) and plays
it unless `playing=False`. `seek_by_s` and `skip` (`"next"` or `"previous"`)
are resolved here against the last report, into a `seek_to_s` or an item.
`queue` sets the items `skip` moves through. Raises `LookupError` when there
is no next (or previous) item, `ValueError` on a bad value.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### for_player()

The desired state as a (re)connecting player should apply it: a stale “playing” is flagged.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### last_list()

The list the user heard last (`items` empty when none).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### players()

Each player’s last report, by `device_id`, with `connected`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### remember_list(items)

Keep `items` (numbered) as the list the user heard last; returns it with its generation.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### report(report, , device_id=None)

Store what a player says it is doing, stamped with the time of receipt.

The player is `device_id` (or the report’s `device_id`); its earlier report is
merged with this one, and an `error` not repeated is cleared.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### seen(device_id=None, device='')

Note that a player is connected (it holds the event stream), without a report.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

#### state()

The player that reported last: its report, its position carried forward to now when
playing, `connected`, `device_id`, and how many players are connected (`players`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.channel.ERRORS *= ('autoplay_blocked', 'not_in_library', 'load_failed', 'other')*

a free-text
browser error could carry a media URL, and a model reads errors back.

* **Type:**
  What a player may say went wrong. Anything else is recorded as `other`

### chantey.channel.FRESH_PLAY_S *= 600.0*

A reconnecting player starts playing only if “playing” was asked for within this long;
an older wish loads the item paused (nobody wants yesterday’s “resume” in the car).

### chantey.channel.MAX_PLAYERS *= 8*

Items a queue holds; players one channel remembers.

### chantey.channel.MAX_QUEUE *= 50*

Items a queue holds; players one channel remembers.

### chantey.channel.PROTOCOL *= 1*

The version of the wire contract (`desired` and a player’s report); a player checks it.

### chantey.channel.RESTART_AFTER_S *= 5.0*

“Previous” restarts the item past this point, else goes to the item before.

### chantey.channel.STATE_FIELDS *= {'applied_version': (<class 'int'>, 0), 'device': (<class 'str'>, 40), 'duration_s': (<class 'float'>, 0), 'error': (<class 'str'>, 0), 'item_id': (<class 'str'>, 200), 'playing': (<class 'bool'>, 0), 'position_s': (<class 'float'>, 0), 'rate': (<class 'float'>, 0), 'title': (<class 'str'>, 120)}*

(type, longest text kept).

* **Type:**
  State fields a player may report

### chantey.channel.check_report(report)

A player’s report with only known fields, of the right types, text cleaned, errors coded.

```pycon
>>> check_report({"title": "Rates\u202e\U000e0041 outlook https://x/y", "error": "GET https://x/a.mp3?sig=1",
...               "playing": True, "unknown": 1})
{'title': 'Rates outlook link', 'error': 'other', 'playing': True}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.channel.device_id_of(value)

A player’s id, checked (letters, digits, `_` and `-`); the default id when none is given.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
