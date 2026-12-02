# chantey

chantey: control your listening from Claude (or any agent): list, play, pause, seek, next, speed.

An agent gives orders; a web player you are signed in to plays. The orders are edits to a
desired player state on the server ([`chantey.channel`](chantey.channel.html.md#module-chantey.channel)); the player follows it over an
event stream (`chantey.router`, mounted by the app that serves the player) and
reports back what it does. Items come from sources you plug in ([`chantey.items`](chantey.items.html.md#module-chantey.items)).
The verbs ([`chantey.tools`](chantey.tools.html.md#module-chantey.tools)) are plain functions, served as a CLI (`chantey`) and an
MCP server ([`chantey.mcp`](chantey.mcp.html.md#module-chantey.mcp)), and never hand out a link to the audio.

```pycon
>>> from chantey import audio_list, audio_play, audio_status
```

### Modules

| [`channel`](chantey.channel.html.md#module-chantey.channel)   | The channel between whoever gives orders (a voice model, a CLI) and the players that play.                                                                |
|-----------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`items`](chantey.items.html.md#module-chantey.items)       | What can be played: items from sources, a speakable list of them, and finding "that one".                                                                 |
| [`mcp`](chantey.mcp.html.md#module-chantey.mcp)           | MCP surface: the verbs of [`chantey.tools`](chantey.tools.html.md#module-chantey.tools), by string ref, so the core imports no MCP. |
| [`tools`](chantey.tools.html.md#module-chantey.tools)       | The listening verbs: plain functions, JSON-ready dicts out; the CLI, MCP and any gate call these.                                                         |
