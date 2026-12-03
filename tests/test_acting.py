"""Pure-Python tests of the acting skills (no SFM needed)."""
import math

import pytest

from sfm_mcp import acting as A
from sfm_mcp.skills import SkillLibrary


def test_merge_combines_same_frame_and_sorts():
    m = A.merge([{"frame": 10, "rotate": {"bip_head": [0, 0, 5]}}],
                [{"frame": 2, "aim": {"x": [1, 0, 0]}}, {"frame": 10, "rotate": {"bip_neck": [0, 0, 2]}}])
    assert [k["frame"] for k in m] == [2, 10]
    assert set(m[1]["rotate"]) == {"bip_head", "bip_neck"}


def test_wave_shape_and_mirroring():
    r, l = A.wave(0, "R", swings=3), A.wave(0, "L", swings=3)
    assert r[0]["frame"] == 0 and r[-1]["aim"] == A.rest_arm("R")
    frames = [k["frame"] for k in r]
    assert frames == sorted(frames) and len(r) == 2 + 6 + 2
    up_r = r[1]["aim"]["bip_upperArm_R"]
    up_l = l[1]["aim"]["bip_upperArm_L"]
    assert up_r[1] == -up_l[1] and up_r[1] < 0          # right arm goes toward -Y, left toward +Y


@pytest.mark.parametrize("fn,kw", [(A.nod, {"start": 5, "count": 3}), (A.shake, {"start": 5, "count": 2})])
def test_head_skills_return_to_neutral(fn, kw):
    keys = fn(**kw)
    assert keys[0]["rotate"]["bip_head"] == [0, 0, 0] and keys[-1]["rotate"]["bip_head"] == [0, 0, 0]


def test_gaze_angles_geometry():
    # looker faces +Y (yaw 90); target straight ahead and slightly above -> yaw 0, pitch negative (up)
    yaw, pitch = A.gaze_angles([0, -48, 62], 90, [0, 48, 69])
    assert abs(yaw) < 1e-6 and pitch < 0
    # target on the looker's left (+Y local = world -X when facing +Y): positive yaw
    assert A.gaze_angles([0, 0, 60], 90, [-50, 0, 60])[0] == pytest.approx(90)


def test_eye_sign_matches_verified_slider_direction():
    left = A.eye_curves([(0, 30.0, 0.0)])["eyes_rightleft"][0][1]    # target on character's left
    assert left < 0.5                                                  # slider 1.0 = right, so left < 0.5
    down = A.eye_curves([(0, 0.0, 30.0)])["eyes_updown"][0][1]
    assert down > 0.5                                                  # 1.0 = down


def test_expression_ramp_and_sum_is_clamped():
    e = A.expression("happy", 10, rise=4, hold=10, fall=4)
    assert e["happyBig"][0] == (10, 0.0) and e["happyBig"][-1][1] == 0.0
    s = A.sum_curves(e, e, e)
    assert max(v for _, v in s["happyBig"]) <= 1.0
    with pytest.raises(ValueError):
        A.expression("ecstatic", 0)


def test_blinks_deterministic():
    assert A.blinks(0, 300, seed=5) == A.blinks(0, 300, seed=5)
    assert all(0 <= v <= 1 for _, v in A.blinks(0, 300)["blink"])


def test_sapi_phoneme_decoding_and_visemes():
    assert A.phone_name(26) == "h" and A.phone_name("\x1a") == "h" and A.phone_name(11) == "ae" and A.phone_name("aa") == "aa"
    ev = [{"phoneme": "\x0b", "start": 0.0, "duration": 0.1}, {"phoneme": 7, "start": 0.1, "duration": 0.2},
          {"phoneme": 32, "start": 0.3, "duration": 0.1}]
    v = A.visemes(ev, 24, offset_frames=24)
    assert set(v) == {"AE", "MB"}                      # silence (7) has no viseme
    assert v["AE"][0][0] < 24 + 1 and v["MB"][1][1] == pytest.approx(0.85)
    for pts in v.values():
        assert [f for f, _ in pts] == sorted(f for f, _ in pts)


def test_skill_registry_and_library_seeding(tmp_path):
    assert {"wave", "point", "nod", "shake", "head_turn", "look", "breathing", "talk_gesture"} <= set(A.SKILLS)
    lib = SkillLibrary(tmp_path)
    ids = A.seed_library(lib)
    assert len(ids) == len(A.SKILLS) and lib.get("acting-wave").provenance["source"] == "hand-authored"
    assert "none" in lib.get("acting-wave").provenance["video_reference"]
    assert lib.search("nod")[0][1].id == "acting-nod"
    with pytest.raises(ValueError):
        A.run_skill("moonwalk")
    assert math.isfinite(len(A.run_skill("point", start=0, direction=[1, 0, 0])))
