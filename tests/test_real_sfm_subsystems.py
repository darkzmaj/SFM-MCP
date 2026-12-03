"""REAL SFM tests for the five subsystem test beds (examples/subsystems.py). Each builds a lab session and checks what is
actually in SFM. Skipped unless SFM is running with the bridge. They replace the open session.

    python -m pytest -m real_sfm tests/test_real_sfm_subsystems.py -o addopts=""
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sfm_mcp import live, qa  # noqa: E402


def _bridge_up() -> bool:
    try:
        live.bridge_call("ping", timeout=3)
        return True
    except live.BridgeError:
        return False


pytestmark = [pytest.mark.real_sfm, pytest.mark.skipif(not _bridge_up(), reason="SFM not running with the sfm-mcp bridge")]


def _build(fn_name, *args):
    from examples import subsystems  # noqa: WPS433 (imported lazily: it needs a live SFM)
    return getattr(subsystems, fn_name)(*args)


@pytest.fixture(scope="module", autouse=True)
def _pkg():
    (ROOT / "examples" / "__init__.py").touch()
    yield


def test_body_clip_planted_feet_no_snaps_and_hwm_actors():
    _build("clip_body", False)
    for who in ("Scout", "Engineer"):
        t = live.call("joint_track", undo=False, timeout=300, animset=who,
                      bones=["bip_hand_R", "bip_hand_L", "bip_head", "bip_foot_R", "bip_foot_L"], f0=0, f1=150)
        assert qa.foot_slide(t["bip_foot_R"])["max_drift_in"] < 0.05 and qa.foot_slide(t["bip_foot_L"])["max_drift_in"] < 0.05
        for b in ("bip_hand_R", "bip_hand_L", "bip_head"):
            assert qa.motion_report(t[b])["snap_frames"] == [], (who, b)


def test_eyes_clip_uses_calibrated_neutral_and_blinks_with_closelid():
    _build("clip_eyes", False)
    ud = [live.call("slider_value", undo=False, animset="Scout", control="eyes_updown", frame=f) for f in (0, 5, 70)]
    assert all(abs(v - 0.43) < 0.04 for v in ud), ud                      # calibrated neutral, not the 0.5 control default
    lids = [live.call("slider_value", undo=False, animset="Scout", control="CloseLid", frame=f) for f in range(0, 120)]
    assert max(lids) > 0.85 and min(lids) < 0.6


@pytest.mark.parametrize("who,emotion,ctl,minimum", [("scout", "angry", "Frown", 0.4), ("scout", "happy", "Smile", 0.3),
                                                      ("engineer", "happy", "Smile", 0.3), ("engineer", "confused", "LipCnrTwst", 0.4),
                                                      ("engineer", "confused", "PuckerLipUp", 0.2)])
def test_face_clip_expression_sliders_really_move(who, emotion, ctl, minimum):
    _build("clip_face", who, False)
    seg = 32
    names = ["neutral", "happy", "angry", "confused", "surprised"]
    f = 4 + names.index(emotion) * seg + 16
    base = live.call("slider_value", undo=False, animset=who.title(), control=ctl, frame=2)
    peak = live.call("slider_value", undo=False, animset=who.title(), control=ctl, frame=f)
    assert peak - base > minimum * 0.5, (base, peak)


def test_lipsync_clip_has_audio_clip_and_closes_lips_on_bilabials():
    _build("clip_lipsync", "scout", False)
    clips = live.result(live.run_py("H.call('sound_clips', '{}')", 10, undo=False))
    assert any(c["sound"].startswith("sfm_mcp/") for c in clips)
    import json
    ev = json.loads((ROOT / "renders" / "clips" / "clip4_lip_scout_events.json").read_text())
    m = next(e for e in ev if e["phoneme"] in ("m", "b", "p"))
    f = int(m["start_frame"])
    zip_ = max(live.call("slider_value", undo=False, animset="Scout", control="ZipLips", frame=k) for k in range(f - 4, f + 3))
    jaw_open = max(live.call("slider_value", undo=False, animset="Scout", control="JawV", frame=k) for k in range(f - 14, f - 3))
    jaw_shut = min(live.call("slider_value", undo=False, animset="Scout", control="JawV", frame=k) for k in range(f - 3, f + 3))
    assert zip_ > 0.3                                                      # lips are pressed around the closure (the keyed lead is 2.5 frames)
    assert jaw_open - jaw_shut > 0.1                                        # the jaw was open for the vowel and closes for the m/b/p


def test_sound_clip_places_footsteps_cloth_and_ambience_on_sfm_tracks():
    _build("clip_sound", False)
    clips = live.result(live.run_py("H.call('sound_clips', '{}')", 10, undo=False))
    names = {c["sound"] for c in clips}
    assert any("footsteps/wood" in n for n in names) and any("cloth" in n for n in names) and any("wind" in n for n in names)
    tracks = {c["track"] for c in clips}
    assert {"Effects", "Music", "Dialog"} <= tracks
    steps = sorted(c["start"] for c in clips if "footsteps" in c["sound"])
    assert len(steps) == 3 and all(0.5 < s < 3.0 for s in steps)


def test_body_clip_engineer_hand_rises_to_the_chin_and_scout_puts_a_hand_on_the_hip():
    _build("clip_body", False)
    eng = live.call("joint_track", undo=False, timeout=300, animset="Engineer", bones=["bip_hand_L", "bip_head"], f0=140, f1=170)
    top = max(p[2] for p in eng["bip_hand_L"])
    head_z = eng["bip_head"][0][2]
    assert top > head_z - 12, (top, head_z)                              # hand reached the chin/jaw (head z ~69)
    sc = live.call("joint_track", undo=False, timeout=300, animset="Scout", bones=["bip_hand_L", "bip_pelvis"], f0=26, f1=26)
    assert sc["bip_hand_L"][0][2] > sc["bip_pelvis"][0][2] - 6          # left hand up at hip height, not hanging at the knee
