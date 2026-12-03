"""REAL SFM tests for phase 4: reference-pose acting, hwm faces, licensed-voice clips.

Skipped unless SFM is running with the bridge and examples/cinematic/scout_engineer_v2.dmx exists.
    python -m pytest -m real_sfm tests/test_real_sfm_phase4.py -o addopts=""
"""
import json
import re
from pathlib import Path

import pytest

from sfm_mcp import live
from sfm_mcp import qa as Q

ROOT = Path(__file__).resolve().parents[1]
SESSION = ROOT / "examples" / "cinematic" / "scout_engineer_v2.dmx"


def _bridge_up() -> bool:
    try:
        live.bridge_call("ping", timeout=3)
        return True
    except live.BridgeError:
        return False


pytestmark = [pytest.mark.real_sfm,
              pytest.mark.skipif(not _bridge_up(), reason="SFM not running with the sfm-mcp bridge"),
              pytest.mark.skipif(not SESSION.is_file(), reason="v2 cinematic session not built")]


@pytest.fixture(scope="module", autouse=True)
def opened():
    live.reload_helpers()
    live.open_session(SESSION.as_posix())
    return live.shots()


def _val(animset, control, frame, shot):
    return live.call("slider_value", undo=False, animset=animset, control=control, frame=frame, shot=shot)


def test_v2_structure_four_shots_15_to_20_seconds(opened):
    assert len(opened) == 4 and 15.0 <= sum(s["duration"] for s in opened) <= 20.0
    assert all({"Scout", "Engineer", "cam"} <= set(s["animsets"]) for s in opened)


def test_actors_are_hwm_reference_pose_models_not_gameplay_sequences():
    code = ("import sfm_mcp_scene as S\nsh = S._shot('shot1')\n"
            "out = {}\nfor n in ('Scout', 'Engineer'):\n    gm = S._animset(n, sh).GetValue('gameModel')\n"
            "    out[n] = str(gm.GetValue('modelName'))\nout")
    names = live.result(live.run_py(code, 15, undo=False))
    assert all("/hwm/" in v.replace("\\", "/") for v in names.values()), names


def test_feet_are_planted_for_the_whole_film():
    t = live.call("joint_track", undo=False, timeout=300, animset="Scout", bones=["bip_foot_R", "bip_foot_L"], f0=0, f1=390)
    for b in t:
        assert Q.foot_slide(t[b])["max_drift_in"] < 0.15


def test_no_hand_snaps_in_the_whole_performance():
    for who in ("Scout", "Engineer"):
        t = live.call("joint_track", undo=False, timeout=300, animset=who, bones=["bip_hand_R", "bip_hand_L", "bip_head"], f0=0, f1=390)
        for b, tr in t.items():
            assert Q.motion_report(tr)["snap_frames"] == [], (who, b)


def test_dialogue_clips_and_lipsync_signal(opened):
    clips = live.result(live.run_py("H.call('sound_clips', '{}')", 10, undo=False))
    assert len(clips) == 5 and all("v2_line" in c["sound"] for c in clips)
    scout_line = next(c for c in clips if c["name"].startswith("Scout"))
    shot = next(s for s in opened if s["start"] <= scout_line["start"] + 1.0 < s["start"] + s["duration"])
    f0 = int(round((scout_line["start"] + 0.8 - shot["start"]) * 24))
    jaw = [_val("Scout", "JawV", f0 + k, shot["name"]) for k in range(0, 40, 2)]
    assert max(jaw) - min(jaw) > 0.15                          # the jaw really moves while he talks


def test_scout_blinks_with_closelid_and_engineer_has_no_eye_controls(opened):
    shot = opened[1]
    lids = [_val("Scout", "CloseLid", f, shot["name"]) for f in range(0, int(shot["duration"] * 24), 2)]
    assert max(lids) > 0.8                                      # a real eyelid blink somewhere in the shot
    with pytest.raises(live.BridgeError):
        _val("Engineer", "CloseLid", 0, shot["name"])           # documented limitation, not an invented control


@pytest.mark.rendering
def test_render_one_still_per_shot(opened, tmp_path):
    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 10, undo=False)
    for k, s in enumerate(opened):
        f = int((s["start"] + s["duration"] / 2) * 24)
        live.render((tmp_path / f"s{k}_").as_posix(), kind="images", fmt="PNG", width=480, height=270, start=f, end=f,
                    dof=False, motion_blur=False, antialias=False, ambient_occlusion=False, timeout=180)
    assert len(sorted(tmp_path.glob("*.png"))) == 4
