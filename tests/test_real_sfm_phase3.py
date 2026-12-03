"""REAL Source Filmmaker tests for phase 3 (cinematic). Skipped unless SFM is running with the bridge.

They open examples/cinematic/scout_engineer.dmx (built by examples/build_cinematic.py) and read back what is
really in the SFM session: shots, sound clips, flex-slider values, per-shot cameras.  Run:
    python -m pytest -m real_sfm tests/test_real_sfm_phase3.py -o addopts=""
"""
import re
from pathlib import Path

import pytest

from sfm_mcp import live

ROOT = Path(__file__).resolve().parents[1]
SESSION = ROOT / "examples" / "cinematic" / "scout_engineer.dmx"


def _bridge_up() -> bool:
    try:
        live.bridge_call("ping", timeout=3)
        return True
    except live.BridgeError:
        return False


pytestmark = [pytest.mark.real_sfm,
              pytest.mark.skipif(not _bridge_up(), reason="SFM not running with the sfm-mcp bridge"),
              pytest.mark.skipif(not SESSION.is_file(), reason="cinematic session not built")]


@pytest.fixture(scope="module", autouse=True)
def opened():
    live.reload_helpers()
    live.open_session(SESSION.as_posix())
    return live.shots()


def _slider(animset: str, control: str, seconds: float, shot: dict) -> float:
    """Evaluated slider value at movie time `seconds` (converted to a frame relative to the shot)."""
    frame = int(round((seconds - shot["start"]) * 24))
    return live.call("slider_value", undo=False, animset=animset, control=control, frame=frame, shot=shot["name"])


def test_four_real_shots_16_seconds(opened):
    assert len(opened) == 4
    assert 15.0 <= sum(s["duration"] for s in opened) <= 20.0
    assert all(s["map"] == "ctf_2fort" for s in opened)
    assert all({"Scout", "Engineer", "cam"} <= set(s["animsets"]) for s in opened)


def test_each_shot_has_its_own_camera(opened):
    pos = [live.call("get_transform", undo=False, animset="cam", control="transform", frame=0, shot=s["name"])["position"]
           for s in opened]
    assert len({tuple(round(x) for x in p) for p in pos}) == 4


def test_dialogue_clips_on_sound_track():
    clips = live.result(live.run_py("H.call('sound_clips', '{}')", 10, undo=False))
    assert len(clips) == 5 and all(c["sound"].startswith("sfm_mcp/") for c in clips)
    starts = [c["start"] for c in clips]
    assert starts == sorted(starts) and starts[0] < 1.0


def test_lip_sync_sliders_move_while_speaking(opened):
    shot = opened[0]
    vals = [sum(_slider("Engineer", c, t, shot) for c in ("AH", "OH", "EE", "UH", "N", "T"))
            for t in (1.0, 1.4, 1.8, 2.2, 2.6)]
    assert max(vals) > 0.2                      # mouth is shaped by visemes during the first line
    quiet = sum(_slider("Engineer", c, 5.5, shot) for c in ("AH", "OH", "EE", "UH"))
    assert quiet < 0.2                           # and closed while the Scout is talking (5.5 s)


def test_scout_expression_keys_exist(opened):
    shot = next(s for s in opened if s["start"] <= 12.0 < s["start"] + s["duration"])
    assert _slider("Scout", "happyBig", 12.0, shot) > 0.2         # "Ha!"


def test_wait_ready_and_recover_are_healthy():
    assert live.wait_ready(timeout=30)["ready"] is True
    assert live.recover()["action"] == "none"


@pytest.mark.rendering
def test_render_one_still_per_shot(opened, tmp_path):
    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 10, undo=False)
    for k, s in enumerate(opened):
        f = int((s["start"] + s["duration"] / 2) * 24)
        live.render((tmp_path / f"s{k}_").as_posix(), kind="images", fmt="PNG", width=480, height=270, start=f, end=f,
                    dof=False, motion_blur=False, antialias=False, ambient_occlusion=False, timeout=180)
    pngs = sorted(tmp_path.glob("*.png"))
    assert len(pngs) == 4 and all(p.read_bytes()[:4] == b"\x89PNG" for p in pngs)
