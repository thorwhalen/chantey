# SPDX-License-Identifier: MIT
"""chantey: control your listening from Claude (or any agent): list, play, pause, seek, next, speed.

An agent gives orders; a web player you are signed in to plays. The orders are edits to a
desired player state on the server (:mod:`chantey.channel`); the player follows it over an
event stream (:mod:`chantey.router`, mounted by the app that serves the player) and
reports back what it does. Items come from sources you plug in (:mod:`chantey.items`).
The verbs (:mod:`chantey.tools`) are plain functions, served as a CLI (``chantey``) and an
MCP server (:mod:`chantey.mcp`), and never hand out a link to the audio.

>>> from chantey import audio_list, audio_play, audio_status  # doctest: +SKIP
"""

from chantey.channel import Channel
from chantey.items import clean_text, folder_source, gather, pick
from chantey.tools import (
    TOOLS,
    audio_list,
    audio_next,
    audio_pause,
    audio_play,
    audio_previous,
    audio_resume,
    audio_seek,
    audio_set_speed,
    audio_status,
    configure,
)
