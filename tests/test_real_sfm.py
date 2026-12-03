"""REAL Source Filmmaker tests. Skipped automatically unless SFM is running with the bridge hook.

Run:  python -m pytest -m real_sfm -v
They need the session from examples/build_scout_wave.py (examples/scout_wave/scout_wave.dmx).
`test_open_example_session` replaces whatever session is open in SFM.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from sfm_mcp import live

ROOT = Path(__file__).resolve().parents[1]
SESSION = ROOT / "examples" / "scout_wave" / "scout_wave.dmx"


def _bridge_up() -> bool:
    try:
        live.bridge_call("ping", timeout=3)
        return True
    except live.BridgeError:
        return False


pytestmark = [pytest.mark.real_sfm,
              pytest.mark.skipif(not _bridge_up(), reason="SFM not running with the sfm-mcp bridge")]


def test_bridge_runs_inside_sfm_python27():
    ping = live.result(live.bridge_call("ping"))
    assert ping["in_sfm"] is True and ping["python"].startswith("2.7")


def test_sfm_api_is_reachable():
    r = live.result(live.run_py("import sfmApp\nsfmApp.Version()", undo=False))
    assert r


@pytest.mark.skipif(not SESSION.is_file(), reason="example session not built")
def test_open_example_session():
    live.open_session(SESSION.as_posix())
    info = live.result(live.run_py("H.session_info()", undo=False))
    shot = info["shots"][0]
    assert info["fps"] == 24.0 and shot["map"] == "ctf_2fort" and abs(shot["duration"] - 8.0) < 1e-6
    assert {"Scout", "cam_medium", "key_light"} <= set(shot["animation_sets"])


@pytest.mark.skipif(not SESSION.is_file(), reason="example session not built")
def test_scout_has_wave_keys_and_raised_hand():
    live.open_session(SESSION.as_posix())
    rest = live.call("joints", undo=False, animset="Scout", bones=["bip_hand_R"], frame=10)["joints"]["bip_hand_R"]
    wave = live.call("joints", undo=False, animset="Scout", bones=["bip_hand_R"], frame=90)["joints"]["bip_hand_R"]
    assert wave[2] > rest[2] + 20  # hand is far higher mid-wave than at rest (Z up, inches)


@pytest.mark.rendering
@pytest.mark.skipif(not SESSION.is_file(), reason="example session not built")
def test_render_single_frame(tmp_path):
    live.open_session(SESSION.as_posix())
    live.render((tmp_path / "f").as_posix(), kind="images", fmt="PNG", width=320, height=180, start=60,
                end=60, dof=False, motion_blur=False, antialias=False, ambient_occlusion=False, timeout=120)
    png = next(tmp_path.glob("f*.png"))
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
