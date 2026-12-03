"""Windows-integration-free tests of the live bridge client (NO real SFM involved).

A fake line-JSON server stands in for sfm_mcp_bridge.py, so these verify the client
protocol, token handling and hook file editing only - not SFM behaviour.
"""
import json
import socket
import threading

import pytest

from sfm_mcp import live, live_tools


@pytest.fixture
def fake_bridge(tmp_path, monkeypatch):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    token = "t" * 40
    (tmp_path / "token").write_text(token)
    monkeypatch.setattr(live, "TOKEN_FILE", tmp_path / "token")
    monkeypatch.setattr(live, "PORT", srv.getsockname()[1])
    seen = []

    def serve():
        for _ in range(4):
            try:
                c, _ = srv.accept()
            except OSError:
                return
            req = json.loads(c.makefile().readline())
            seen.append(req)
            if req["token"] != token:
                resp = {"id": req["id"], "ok": False, "error": "unauthorized"}
            else:
                resp = {"id": req["id"], "ok": True, "result": {"echo": req["cmd"], "args": req["args"]}}
            c.sendall((json.dumps(resp) + "\n").encode())
            c.close()

    threading.Thread(target=serve, daemon=True).start()
    yield seen
    srv.close()


def test_bridge_roundtrip_and_token(fake_bridge):
    r = live.bridge_call("ping", {"x": 1})
    assert r["result"] == {"echo": "ping", "args": {"x": 1}}
    assert fake_bridge[0]["token"] == "t" * 40


def test_call_builds_scene_expression(fake_bridge):
    live.call("set_frame", frame=5, empty="")
    code = fake_bridge[0]["args"]["code"]
    assert code.startswith("H.call('set_frame'") and 'frame' in code and 'empty' not in code


def test_wrong_token_is_rejected(fake_bridge, tmp_path):
    (tmp_path / "token").write_text("x" * 40)
    with pytest.raises(live.BridgeError, match="token"):
        live.bridge_call("ping")


def test_no_sfm_gives_clear_error(tmp_path, monkeypatch):
    (tmp_path / "token").write_text("t" * 40)
    monkeypatch.setattr(live, "TOKEN_FILE", tmp_path / "token")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    monkeypatch.setattr(live, "PORT", port)
    with pytest.raises(live.BridgeError, match="Cannot reach"):
        live.bridge_call("ping")


def test_hook_install_and_uninstall_are_idempotent(tmp_path):
    game = tmp_path / "game"
    init = game / "usermod" / "scripts" / "sfm" / "sfm_init.py"
    init.parent.mkdir(parents=True)
    init.write_text("# original\nprint 'hi'\n")
    live.install_hook(game)
    live.install_hook(game)  # twice: still exactly one block
    text = init.read_text()
    assert text.count(live.HOOK_MARK) == 1 and "# original" in text
    assert init.with_name("sfm_init.py.sfm-mcp-backup").read_text().startswith("# original")
    assert (init.parent / "mainmenu" / "sfm-mcp" / "sfm_mcp_context.py").is_file()
    live.install_hook(game, uninstall=True)
    assert init.read_text().strip() == "# original\nprint 'hi'"


def test_exec_tool_disabled_by_default(monkeypatch):
    monkeypatch.delenv("SFM_MCP_ALLOW_EXEC", raising=False)
    from sfm_mcp import server
    names = {t.name for t in __import__("asyncio").run(server.mcp.list_tools())}
    assert {"sfm_live_status", "sfm_live_create_model", "sfm_live_render", "sfm_live_exec"} <= names
    out = server.mcp._tool_manager.get_tool("sfm_live_exec").fn("print 1")
    assert out["ok"] is False and "disabled" in out["error"]
    assert live_tools  # module import sanity


def test_phase3_tools_registered():
    import asyncio

    from sfm_mcp import server
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"sfm_live_skill", "sfm_live_skill_batch", "sfm_live_expression", "sfm_live_look_at", "sfm_live_speak",
            "sfm_live_blade", "sfm_live_camera_move", "sfm_live_recover", "sfm_live_wait_ready"} <= names


def test_character_tools_registered():
    import asyncio

    from sfm_mcp import server
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"sfm_character_validate", "sfm_live_import_character"} <= names


def test_phase4_tools_registered_and_actions_are_whitelisted():
    import asyncio

    from sfm_mcp import server
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"sfm_live_perform_body", "sfm_live_face_acting", "sfm_live_dialogue", "sfm_live_spawn_actor",
            "sfm_live_probe_rig"} <= names
    from sfm_mcp import live_phase4_tools as P
    assert "__import__" not in P._BODY_ACTIONS and "exec" not in P._FACE_ACTIONS


def test_install_copies_bridge_into_sfm_and_doctor_sees_it(tmp_path, monkeypatch):
    from sfm_mcp import live
    g = tmp_path / "game"
    g.mkdir()
    (g / "sfm.exe").write_text("")
    monkeypatch.setenv("SFM_GAME_DIR", str(g))
    r = live.install_hook(g)
    side = live.side_dir(g)
    assert (side / "sfm_mcp_bridge.py").is_file() and r["side"] == str(side)
    assert live.hook_installed()                      # the installed copy, not the package path, is what SFM loads
    live.install_hook(g, uninstall=True)
    assert not side.exists() and not live.hook_installed()
