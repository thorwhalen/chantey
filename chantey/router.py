# SPDX-License-Identifier: MIT
"""The player's side of the channel, as a FastAPI router a host app mounts behind its own login.

``mk_router(channel_for)`` gives three routes; ``channel_for(request)`` returns the
signed-in user's :class:`~chantey.channel.Channel` (the host decides whose folder that is).
A player names itself with a ``device_id`` it keeps (random, stored on the device) and a
``device`` label ("iPhone"):

- ``GET  /events?device_id=…&device=…``: Server-Sent Events. One ``desired`` event at
  once, then one each time the desired state changes; a comment every ``heartbeat_s``
  keeps proxies and the connection alive, and marks the player as connected.
- ``GET  /desired``: the desired state now, for a page that comes back to the front or
  regains its connection (it re-reads rather than trusts the stream).
- ``POST /state``: what the player is doing (JSON: ``device_id`` and the fields of
  :data:`chantey.channel.STATE_FIELDS`), with the ``applied_version`` it reached.

The wire contract's version is ``desired["protocol"]`` (:data:`chantey.channel.PROTOCOL`).

The audio itself is not served here: the host's own routes serve it, to the same login.
Needs ``fastapi`` (``pip install 'chantey[http]'``).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from chantey.channel import Channel, device_id_of

#: How often the stream looks for a new desired state, in seconds.
DFLT_POLL_S = 0.5
#: How often the stream sends a keep-alive comment, in seconds.
DFLT_HEARTBEAT_S = 15.0
SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


def _event(name: str, data: dict, *, event_id=None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def mk_router(
    channel_for: Callable[[Request], Channel],
    *,
    poll_s: float = DFLT_POLL_S,
    heartbeat_s: float = DFLT_HEARTBEAT_S,
) -> APIRouter:
    """The player routes (see the module docstring) over the channel ``channel_for(request)`` returns."""
    router = APIRouter()

    @router.get("/events")
    async def events(request: Request, device_id: str = "", device: str = ""):
        ch = channel_for(request)
        try:
            device_id = device_id_of(device_id)
        except ValueError as e:
            raise HTTPException(422, str(e))

        async def stream():
            sent = None
            since_beat = 0.0
            ch.seen(device_id, device)
            yield "retry: 3000\n\n"
            while not await request.is_disconnected():
                d = ch.for_player()
                if d["version"] != sent:
                    sent = d["version"]
                    yield _event("desired", d, event_id=sent)
                await asyncio.sleep(poll_s)
                since_beat += poll_s
                if since_beat >= heartbeat_s:
                    since_beat = 0.0
                    ch.seen(device_id, device)
                    yield ": beat\n\n"

        return StreamingResponse(
            stream(), media_type="text/event-stream", headers=SSE_HEADERS
        )

    @router.get("/desired")
    def desired(request: Request):
        return channel_for(request).for_player()

    @router.post("/state")
    async def state(request: Request):
        try:
            report = await request.json()
        except ValueError:
            raise HTTPException(400, "a JSON object")
        if not isinstance(report, dict):
            raise HTTPException(400, "a JSON object")
        try:
            return channel_for(request).report(report)
        except ValueError as e:
            raise HTTPException(422, str(e))

    return router
