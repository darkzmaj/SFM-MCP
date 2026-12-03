"""Tool-level tests (direct calls) plus a real stdio protocol round-trip."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

from sfm_mcp import server
from sfm_mcp.model import SceneError

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def isolated_home(tmp_path):
    server.set_home(tmp_path / "home")
    server._reset_scene()
    yield tmp_path


def test_scene_build_and_export(tmp_path):
    server.scene_new("unit", 30)
    server.add_model("actor", "models/x.mdl")
    server.add_bone("actor", "root")
    server.add_camera("cam1", 70)
    server.set_keyframe("cam1", "pos_x", 0.0, 0.0)
    server.set_keyframe("cam1", "pos_x", 1.0, 10.0, "smooth")
    val = server.sample_track("cam1", "pos_x", 0.5)["value"]
    assert 0.0 < val < 10.0
    out = server.export_legacy_script(str(tmp_path / "out" / "unit.py"))
    assert out["verified_in_sfm"] is False
    text = (tmp_path / "out" / "unit.py").read_text()
    assert "sfm.set_key('cam1', 'pos_x', frame=30, value=10.0, interp='smooth')" in text


def test_errors_surface_as_scene_errors():
    server.scene_new("e")
    with pytest.raises(SceneError):
        server.add_bone("nobody", "root")
    with pytest.raises(SceneError):
        server.set_keyframe("ghost", "pos_x", 0.0, 1.0)


def test_render_reports_not_implemented(tmp_path):
    assert server.render(str(tmp_path))["status"] == "not_implemented"


def test_skill_tools(tmp_path):
    server.skill_create("Orbit Cam", "circle subject", tags=["camera"], steps=["set pivot"])
    assert server.skill_list()[0]["id"] == "orbit-cam"
    assert server.skill_search("camera")[0]["id"] == "orbit-cam"
    assert server.skill_get("orbit-cam")["steps"] == ["set pivot"]
    server.skill_delete("orbit-cam")
    assert server.skill_list() == []


def test_server_info_is_honest():
    caps = server.server_info()["capabilities"]
    assert caps["sfm_execution"] == "not_verified"
    assert caps["render"] == "not_implemented"
    assert caps["video_skill_learning"] == "not_implemented"


def test_stdio_roundtrip(tmp_path, monkeypatch):
    """Spawn the real server over stdio and call tools through the MCP client."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = {"SFM_MCP_HOME": str(tmp_path / "home"), "PYTHONPATH": str(REPO)}
    params = StdioServerParameters(command=sys.executable, args=["-m", "sfm_mcp"], env=env)

    async def run():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name for t in (await session.list_tools()).tools}
                assert {"scene_new", "set_keyframe", "export_legacy_script",
                        "skill_create", "render", "server_info"} <= tools
                await session.call_tool("scene_new", {"name": "wire", "fps": 24})
                res = await session.call_tool("add_camera", {"name": "c", "fov": 50})
                assert not res.isError
                bad = await session.call_tool("add_camera", {"name": "c"})
                assert bad.isError  # duplicate name is reported as a tool error
                info = await session.call_tool("server_info", {})
                return json.loads(info.content[0].text)

    info = asyncio.run(run())
    assert info["capabilities"]["sfm_execution"] == "not_verified"
