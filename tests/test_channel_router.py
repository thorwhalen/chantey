"""The channel's edge cases, several players, the player routes, and settings."""

import pytest

from chantey.channel import FRESH_PLAY_S, PROTOCOL, Channel


def test_next_and_previous(tmp_path):
    t = [0.0]
    ch = Channel(tmp_path, now=lambda: t[0])
    ch.edit(item_id="a", queue=["a", "b", "c"])
    ch.report({"applied_version": 1, "item_id": "a", "position_s": 2, "playing": False})
    with pytest.raises(LookupError):
        ch.edit(skip="previous")  # at 2 s into the first item: nothing before it
    ch.edit(skip="next")
    ch.report({"item_id": "b", "position_s": 40, "playing": False})
    d = ch.edit(skip="previous")  # well under way: restart
    assert d["item_id"] == "b" and d["seek_to_s"] == 0.0


def test_a_stale_play_is_not_honoured(tmp_path):
    t = [0.0]
    ch = Channel(tmp_path, now=lambda: t[0])
    ch.edit(item_id="a")
    assert ch.for_player()["stale_play"] is False
    t[0] = FRESH_PLAY_S + 1
    assert ch.for_player()["stale_play"] is True
    assert ch.for_player()["protocol"] == PROTOCOL


def test_reports_are_checked(tmp_path):
    ch = Channel(tmp_path)
    with pytest.raises(ValueError):
        ch.report({"position_s": "ten"})
    with pytest.raises(ValueError):
        ch.report({"playing": True}, device_id="../x")
    assert "nonsense" not in ch.report({"nonsense": 1, "playing": True})
    assert ch.state()["connected"]


def test_players_are_kept_apart_and_the_latest_report_speaks(tmp_path):
    t = [0.0]
    ch = Channel(tmp_path, now=lambda: t[0])
    ch.report({"item_id": "a", "applied_version": 3, "device": "Mac"}, device_id="mac")
    t[0] = 1.0
    ch.report({"item_id": "b", "applied_version": 1, "device": "iPhone"}, device_id="phone")
    s = ch.state()
    assert s["device_id"] == "phone" and s["item_id"] == "b" and s["players"] == 2
    assert ch.applied(3)["device"] == "Mac" and ch.applied(4) is None
    assert set(ch.players()) == {"mac", "phone"}


def test_router(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from chantey.router import mk_router

    ch = Channel(tmp_path)
    app = FastAPI()
    app.include_router(mk_router(lambda request: ch), prefix="/remote")
    client = TestClient(app)
    ch.edit(item_id="x")
    assert client.get("/remote/desired").json()["item_id"] == "x"
    r = client.post("/remote/state", json={"device_id": "d-1", "applied_version": 1, "item_id": "x",
                                           "playing": True})
    assert r.status_code == 200 and ch.applied(1) is not None
    assert client.post("/remote/state", json={"rate": "fast"}).status_code == 422
    assert client.post("/remote/state", json={"device_id": "a b"}).status_code == 422
    assert client.post("/remote/state", json=[1]).status_code == 400
    assert client.get("/remote/events", params={"device_id": "../x"}).status_code == 422


def test_settings_come_from_a_config_file(tmp_path, monkeypatch):
    import json
    import sys

    from chantey import tools

    tools._config.clear()
    (tmp_path / "pkg_src").mkdir()
    (tmp_path / "pkg_src" / "mysource.py").write_text(
        "def items():\n    return [{'id': 'x', 'title': 'From the file', 'created': '2026-01-01'}]\n"
        f"def channel():\n    return {str(tmp_path / 'chan')!r}\n")
    monkeypatch.syspath_prepend(str(tmp_path / "pkg_src"))
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"sources": ["mysource:items"], "channel": "mysource:channel", "wait_s": 0}))
    monkeypatch.setenv("CHANTEY_CONFIG", str(cfg))
    for k in ("CHANTEY_DATA_DIR", "CHANTEY_SOURCES", "CHANTEY_WAIT_S", "CHANTEY_CHANNEL"):
        monkeypatch.delenv(k, raising=False)
    assert tools.audio_list()["say"] == "1. “From the file” (January 2026)."
    assert (tmp_path / "chan" / "last_list.json").exists()
    sys.modules.pop("mysource", None)


def test_mcp_server_has_the_verbs_and_annotations():
    pytest.importorskip("py2mcp")
    import asyncio

    from chantey.mcp import mk_server

    server = mk_server()
    tools_ = {t.name: t for t in asyncio.run(server.list_tools())}
    assert set(tools_) == {f.__name__ for f in __import__("chantey.tools").tools.TOOLS}
    assert tools_["audio_status"].annotations.readOnlyHint is True
    assert tools_["audio_next"].annotations.destructiveHint is False
