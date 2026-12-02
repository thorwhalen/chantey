# chantey.tools

The listening verbs: plain functions, JSON-ready dicts out; the CLI, MCP and any gate call these.

Every function returns `{"ok": bool, "say": str, ...}`: `say` is one short sentence a
voice model can read out as it is, and the other keys carry the detail for a screen.
**No result ever carries a link to, or a byte of, the audio**: the player fetches the
audio itself, with its own login. A result may name the bare player page (`open`),
which is behind that login. Titles in `say` are in quotes, so they read as names. An
unexpected failure (a broken source, an unreadable folder) answers with a fixed sentence,
never with the exception’s text, which can hold paths or links.

Where the items come from and where the channel lives are configuration, not arguments
(a model must not choose them). Each setting is read, first found wins, from
[`configure()`](#chantey.tools.configure) (in-process), the environment, then a JSON config file
(`$CHANTEY_CONFIG`, default `~/.config/chantey/config.json`, whose keys are the
lower-case names below without the prefix; `sources` is a list there):

This module imports neither `fastapi` nor `py2mcp`: the surfaces import it.

### Module Attributes

| [`MIN_RATE`](#chantey.tools.MIN_RATE)    | Speeds the player accepts.                                                               |
|--------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`MAX_RATE`](#chantey.tools.MAX_RATE)    | Speeds the player accepts.                                                               |
| [`DFLT_LIMIT`](#chantey.tools.DFLT_LIMIT)  | Items a list holds unless asked for more, and at most.                                   |
| [`MAX_LIMIT`](#chantey.tools.MAX_LIMIT)   | Items a list holds unless asked for more, and at most.                                   |
| [`NOT_SET_UP`](#chantey.tools.NOT_SET_UP)  | What a verb says when something unexpected failed (the detail goes to the log, by type). |
| [`ERROR_WORDS`](#chantey.tools.ERROR_WORDS) | ".                                                                                       |
| [`TOOLS`](#chantey.tools.TOOLS)       | The verbs, in the order a surface lists them (the CLI and MCP read this one list).       |

### Functions

| [`audio_list`](#chantey.tools.audio_list)(\*[, limit, query, source])           | List the most recent audio, newest first, numbered so the user can say "play the second one".    |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------|
| [`audio_next`](#chantey.tools.audio_next)()                                     | Play the next item of the list the current one was played from.                                  |
| [`audio_pause`](#chantey.tools.audio_pause)()                                    | Pause the audio playing (does nothing if already paused).                                        |
| [`audio_play`](#chantey.tools.audio_play)([which, from_start])                  | Play an item: its number in the last list ("2", "second"), or words from its title.              |
| [`audio_previous`](#chantey.tools.audio_previous)()                                 | Go back to the previous item; when the current one is well under way, restart it instead.        |
| [`audio_resume`](#chantey.tools.audio_resume)()                                   | Resume the paused audio where it stopped.                                                        |
| [`audio_seek`](#chantey.tools.audio_seek)(\*[, by_s, to_s])                     | Move in the audio: `by_s` seconds forward (negative: back), or to `to_s` seconds from the start. |
| [`audio_set_speed`](#chantey.tools.audio_set_speed)(rate)                            | Set the playback speed, from 0.5 (half) to 3 (three times); 1 is normal.                         |
| [`audio_status`](#chantey.tools.audio_status)()                                   | What is playing, where in it, and whether a player is connected.                                 |
| [`configure`](#chantey.tools.configure)(\*[, sources, channel, data_dir, ...]) | Set, in this process, what the environment or the config file would (`None` leaves a value).     |
| [`spoken_age`](#chantey.tools.spoken_age)(created, \*[, now])                   | How long ago an ISO date was, in words (`""` when unknown).                                      |
| [`spoken_duration`](#chantey.tools.spoken_duration)(seconds)                         | A length of time as a voice says it.                                                             |

### chantey.tools.DFLT_LIMIT *= 5*

Items a list holds unless asked for more, and at most.

### chantey.tools.ERROR_WORDS *= {'autoplay_blocked': 'the phone wants one tap on play first', 'load_failed': 'the audio did not load', 'not_in_library': 'that item is not in its library', 'other': 'something went wrong in the player'}*

“.

* **Type:**
  What a player’s error code means, said after “<the player> could not play

### chantey.tools.MAX_LIMIT *= 20*

Items a list holds unless asked for more, and at most.

### chantey.tools.MAX_RATE *= 3.0*

Speeds the player accepts.

### chantey.tools.MIN_RATE *= 0.5*

Speeds the player accepts.

### chantey.tools.NOT_SET_UP *= 'The listening service is not set up right; its log says what failed.'*

What a verb says when something unexpected failed (the detail goes to the log, by type).

### chantey.tools.TOOLS *= (<function audio_list>, <function audio_play>, <function audio_pause>, <function audio_resume>, <function audio_next>, <function audio_previous>, <function audio_seek>, <function audio_set_speed>, <function audio_status>)*

The verbs, in the order a surface lists them (the CLI and MCP read this one list).

### chantey.tools.audio_list(, limit=5, query='', source='')

List the most recent audio, newest first, numbered so the user can say “play the second one”.

`query`: words that must all appear in the title (or source); `source`: only items
from that source (a label each item carries, such as `podcasts`). The list is
remembered: the numbers stay valid until the next list.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.audio_next()

Play the next item of the list the current one was played from.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.audio_pause()

Pause the audio playing (does nothing if already paused).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.audio_play(which='1', , from_start=False)

Play an item: its number in the last list (“2”, “second”), or words from its title.

It resumes where the user stopped unless `from_start`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.audio_previous()

Go back to the previous item; when the current one is well under way, restart it instead.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.audio_resume()

Resume the paused audio where it stopped.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.audio_seek(, by_s=None, to_s=None)

Move in the audio: `by_s` seconds forward (negative: back), or to `to_s` seconds from the start.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.audio_set_speed(rate)

Set the playback speed, from 0.5 (half) to 3 (three times); 1 is normal.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.audio_status()

What is playing, where in it, and whether a player is connected.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### chantey.tools.configure(, sources=None, channel=None, data_dir=None, wait_s=None, player=None, player_url=None)

Set, in this process, what the environment or the config file would (`None` leaves a value).

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### chantey.tools.spoken_age(created, , now=None)

How long ago an ISO date was, in words (`""` when unknown).

```pycon
>>> spoken_age("2026-12-01T10:00:00+00:00", now=datetime(2026, 12, 2, 9, tzinfo=timezone.utc))
'yesterday'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### chantey.tools.spoken_duration(seconds)

A length of time as a voice says it.

```pycon
>>> [spoken_duration(s) for s in (0, 45, 61, 754, 3900)]
['0 seconds', '45 seconds', '1 minute 1 second', '12 minutes 34 seconds', '1 hour 5 minutes']
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
