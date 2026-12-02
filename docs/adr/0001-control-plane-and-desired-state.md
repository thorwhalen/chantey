# ADR 0001: a control plane over a signed-in player, driven by desired state

*Status: accepted, 2026-12-02.*

## Context

People talk to Claude (on claude.ai, often in the mobile app's voice mode, often while driving) and want to say "list the recent stuff", "play the second one", "pause", "back thirty seconds", "next", "faster" about their own audio: spoken overviews, podcast compilations, recordings. The audio is private. Four facts decide the shape:

1. **Claude does not play audio from a tool result.** A connector's tools return text and images; interactive views (MCP Apps) render in the chat, are sandboxed, and the autoplay permission for them is a proposal, not a feature [1][2][3]. Something else must play.
2. **On a phone, nothing can start exclusive audio from the background** (iOS refuses with `cannotInterruptOthers`), and a voice call holds the audio session while it runs [4][5]. Browsers also refuse to start sound without a recent tap [6]. A command sent while the call runs cannot be obeyed at once.
3. **Voice mode calls connector tools as in chat, one call at a time, and waits only so long** for an answer; each tool must be allowed in advance or voice stops for a tap [7].
4. **The published remote-control APIs keep the player's state on the server and resolve relative orders there** (Spotify Connect: playback state, transfer, play with an offset) [8][9]. No published MCP server controls a private audio library.

## Decision

- **The MCP server is a control plane.** Its tools return titles and a speakable status line, never a link to the audio or a byte of it. A web player the user is signed in to owns the audio and fetches it with its own login. Privacy rule, checkable in review: *no tool result, error or log line of chantey contains a URL, token or byte of the audio*; the only URL a result may hold is the bare player page, which is behind the same login. Every text that reaches a model (titles, a player's reports) is cleaned of invisible characters and links, a player's errors are fixed codes, and an unexpected failure answers with a fixed sentence.
- **Orders are edits to a desired player state on the server**, not commands. Each edit bumps a version, and records which aspect it set (item, playing, rate, a one-time seek). The player applies every aspect set since the version it applied last, whenever it gets the state: over Server-Sent Events [10], on reconnect, when the page comes back to the front. It then reports its real state, with the version it reached. Relative orders ("back 30 s", "next") are resolved on the server against the last report, so every edit is absolute and idempotent. A "playing" older than ten minutes is not honoured by a player that connects later.
- **Transport: SSE down, HTTPS POST up**, through a FastAPI router that the app serving the player mounts behind its own login. Each player names itself with a random `device_id` it keeps; the channel keeps each player's last report. The channel is a folder of small JSON files per user, written atomically under a lock, so web workers and a CLI share it. `desired.protocol` versions the wire contract.
- **Nine verbs**: `audio_list` (numbered, remembered server-side so "the second one" stays valid), `audio_play` (a number, "second", or title words), `audio_pause`, `audio_resume` (separate, never a toggle), `audio_next`, `audio_previous`, `audio_seek`, `audio_set_speed`, `audio_status`. "Skip" is not a verb name: people say "skip ahead" to mean seek and "skip" to mean next. Each verb answers within a few seconds: done, or "will happen when the player has the sound back", or "no player is open".
- **Surfaces**: the verbs are plain functions (`chantey.tools`); the CLI (`cw`) and MCP (`py2mcp`, string refs, one `mk_server` that carries the instructions and the annotations) project the same list. A gate that runs commands (an SSH forced-command allowlist) can call the CLI.
- **Composed, not written**: `cw` for the CLI and `py2mcp` for MCP. Considered and not used: `dol` for the channel's files (the channel needs a locked read-modify-write, which a mapping interface hides); an existing media-transport command set in the first host's frontend (the player side maps onto it; the server side has no player to command).

## Seams

| # | Seam | v1 default | Replacement already pointed at |
|---|---|---|---|
| 1 | where items come from (`sources`) | `folder_source`: audio files in a folder | a host's library function (the first host passes its own) |
| 2 | whose channel a verb uses (`channel`, a callable called on every verb) | `data_dir`, one folder | the host's per-account folder; a hosted connector sets the account from the OAuth token's subject and the same callable returns that user's folder |
| 3 | the player | any page running the protocol (the first host's PWA) | a desktop agent (mpv over JSON IPC); a room speaker (Cast, Sonos, Home Assistant) behind the same desired state |

`NOT seams:` the clock and the wait are plain parameters for tests; the list format, the spoken wording and the file layout of the channel are written directly.

**The next known change** is choosing which player plays ("play it on the Mac", transfer playback). It lands as a keyword on `Channel.edit` (a target `device_id`) and a field in `desired`; reports are already per player, so no player changes. Until then every open player follows the desired state.

## Consequences

- iOS v1 needs one tap to start playing; after that, voice controls a player that is already playing. Android can be hands-free. Whether a locked iPhone's web player keeps its stream and obeys after a voice call is the one open question, settled only by a test on a real phone; if it fails, a thin native shell is the fallback and the protocol is unchanged [5][11].
- Auth is the host's: a hosted connector validates OAuth bearer tokens as a resource server [12]; the player routes use the site's own login.
- Not in v1: queue editing, volume, a sleep timer, an in-chat player (an MCP App, good at a desk), other targets, choosing the player.

## REFERENCES

[1] [Build an MCP server for Claude — Claude docs (Anthropic), read 2026-12-02](https://claude.com/docs/connectors/building/index)
[2] [MCP Apps extension specification, version 2026-01-26 — modelcontextprotocol/ext-apps, 2026](https://github.com/modelcontextprotocol/ext-apps/blob/main/specification/2026-01-26/apps.mdx)
[3] [Extend UI resource permissions (autoplay …), PR #799 — modelcontextprotocol/ext-apps, opened 2026-10-06, open on 2026-12-02](https://github.com/modelcontextprotocol/ext-apps/pull/799)
[4] [AVAudioSession.ErrorCode.cannotInterruptOthers — Apple Developer Documentation](https://developer.apple.com/documentation/coreaudiotypes/avaudiosession/errorcode/cannotinterruptothers)
[5] [Bug 261858: autoplay and media session controls not working in a standalone web app — WebKit Bugzilla, 2023](https://bugs.webkit.org/show_bug.cgi?id=261858)
[6] [Autoplay policy in Chrome — Chrome for Developers, 2018](https://developer.chrome.com/blog/autoplay)
[7] [Use voice mode — Claude Help Center (Anthropic), read 2026-12-02](https://support.claude.com/en/articles/11101966-use-voice-mode)
[8] [Get Playback State — Spotify for Developers, 2026](https://developer.spotify.com/documentation/web-api/reference/get-information-about-the-users-current-playback)
[9] [Transfer Playback — Spotify for Developers, 2026](https://developer.spotify.com/documentation/web-api/reference/transfer-a-users-playback)
[10] [Server-sent events — HTML Living Standard, WHATWG](https://html.spec.whatwg.org/multipage/server-sent-events.html)
[11] [EventSource: event 'error' not fired in iOS 18 — Apple Developer Forums](https://developer.apple.com/forums/thread/765183)
[12] [Authentication for connectors — Claude docs (Anthropic), read 2026-12-02](https://claude.com/docs/connectors/building/authentication)
