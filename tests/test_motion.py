"""Motion engine, face blending, QA metrics and dialogue helpers (pure Python)."""
import math
import struct
import wave

import pytest

from sfm_mcp import dialogue as D
from sfm_mcp import face as F
from sfm_mcp import motion as M
from sfm_mcp import qa as Q


def test_track_is_continuous_and_eases_only_at_holds():
    t = M.Track(0.0)
    t.set(0, 0.0, hold=True).set(10, 5.0).set(20, 10.0, hold=True)
    vals = [t(f) for f in range(0, 21)]
    assert vals[0] == 0 and vals[-1] == 10
    speed = [b - a for a, b in zip(vals, vals[1:])]
    assert speed[0] < speed[5] and speed[-1] < speed[10]          # slow at the holds, fast in the middle
    assert all(s >= -1e-9 for s in speed)


def test_stroke_anticipates_overshoots_and_settles():
    p = M.Performer("scout_hwm", M.STYLES["scout"], 100)
    p.stroke(p.head_rot, 20, 30, (0.0, 0.0, 20.0), anticipation=0.2, overshoot=0.1)
    yaw = [p.head_rot(f)[2] for f in range(10, 50)]
    assert min(yaw) < -1.0                                        # pulled back before the move
    assert max(yaw) > 20.5                                        # overshoots the target
    assert abs(yaw[-1] - 20.0) < 1e-6                             # and settles on it


def test_two_bone_ik_lengths_and_reach():
    mid, end = M.two_bone((0, 0, 0), (10, 0, 0), 6.0, 6.0, (0, 0, -1))
    assert M.length(M.sub(mid, (0, 0, 0))) == pytest.approx(6.0, abs=1e-6)
    assert M.length(M.sub(end, mid)) == pytest.approx(6.0, abs=1e-6)
    mid, end = M.two_bone((0, 0, 0), (100, 0, 0), 6.0, 6.0, (0, 0, -1))   # out of reach: pulled in
    assert M.length(M.sub(end, (0, 0, 0))) <= 12.0 and M.length(M.sub(mid, (0, 0, 0))) == pytest.approx(6.0, abs=1e-6)


def test_feet_stay_planted_under_weight_shift():
    p = M.Performer("scout_hwm", M.STYLES["scout"], 120)
    p.shift_weight(10, "R", dur=20)
    rest = M.add(p.rig["bip_foot_R"], p.style.foot_R)                # planted target = reference pose + the stance foot offset
    worst = 0.0
    for f in (0, 15, 30, 60):
        s = p.spec(f)
        off, prot = p.pelvis_pose(f)
        hip = M.add(M.add(p.pelvis0, off), M.apply(M.euler_matrix(prot), M.sub(p.rig["bip_hip_R"], p.pelvis0)))
        knee = M.add(hip, M.mul(s["aim"]["bip_hip_R"], p.l_thigh))
        ankle = M.add(knee, M.mul(s["aim"]["bip_knee_R"], p.l_shin))
        worst = max(worst, M.length(M.sub(ankle, rest)))
    assert worst < 0.05                                           # IK keeps the ankle on its planted target


def test_spec_has_no_gameplay_sequence_dependency_and_covers_body():
    p = M.Performer("engineer_hwm", M.STYLES["engineer"], 60)
    p.explain("R", 5, 50, beats=2)
    k = p.keys()
    assert len(k) == 60 and k[0]["frame"] == 0
    bones = set(k[10]["aim"]) | set(k[10]["rotate"])
    assert {"bip_upperArm_R", "bip_lowerArm_L", "bip_hip_R", "bip_head", "bip_spine_2", "bip_pelvis", "bip_index_0_R"} <= bones


def test_personality_changes_motion_amount():
    sc = M.Performer("scout_hwm", M.STYLES["scout"], 200)
    en = M.Performer("engineer_hwm", M.STYLES["engineer"], 200)
    for p in (sc, en):
        p.ambient(0, 199)

    def travel(p):
        return sum(abs(p.pelvis_off(f + 1)[1] - p.pelvis_off(f)[1]) for f in range(199))
    assert travel(sc) > travel(en)                                # the restless character shifts weight more


def test_noise_is_smooth_and_bounded():
    v = [M.noise(f, 3) for f in range(400)]
    assert max(map(abs, v)) < 1.3 and max(abs(b - a) for a, b in zip(v, v[1:])) < 0.2


# ---- face -----------------------------------------------------------------------------------------
def rig():
    return F.FaceRig("scout", {"JawV": 0.5, "Smile": 0.0, "CloseLid": 0.5, "BrowInV": 0.5, "eyes_rightleft": 0.5, "eyes_updown": 0.5},
                     emotion={"happySmall": {"Smile": (0.6, 0.5)}, "happySmallUpper": {"BrowInV": (0.7, 0.5)}},
                     phoneme={"p_aa": {"JawV": (0.9, 0.5)}, "p_m": {"JawV": (0.5, 0.5)}})


def test_bipolar_controls_blend_as_deltas_from_default():
    fc = F.Face(rig(), 30)
    fc.emotion("smile", 0, 4, 20, 4, 1.0)
    cv = fc.curves()
    assert cv["BrowInV#L"][10][1] == pytest.approx(0.5 + (0.7 - 0.5) * 0.6, abs=1e-3)     # delta, not absolute
    assert cv["Smile#L"][10][1] == pytest.approx(0.6 * 0.55, abs=1e-3)


def test_lower_face_emotion_ducks_while_speaking_but_upper_does_not():
    fc = F.Face(rig(), 60)
    fc.emotion("happy", 0, 2, 50, 2, 1.0)
    fc.speak([{"phoneme": "aa", "start": 0.4, "duration": 0.5, "stress": 1}], offset_frames=0)
    cv = fc.curves()
    smile_quiet = F.Face(rig(), 60)
    smile_quiet.emotion("happy", 0, 2, 50, 2, 1.0)
    smile_quiet = smile_quiet.curves()["Smile#L"][12][1]
    smile_talk = cv["Smile#L"][12][1]
    assert smile_talk < smile_quiet * 0.5                                                   # mouth emotion steps back
    assert cv["BrowInV#L"][12][1] > 0.6                                                     # brows keep acting


def test_blink_only_where_model_has_lids_and_eyes_follow_gaze_sign():
    fc = F.Face(rig(), 40)
    fc.blink(10)
    fc.look(0, 0, 0)
    fc.look(30, 20, 0)                                                                      # look to the character's left
    cv = fc.curves()
    assert max(v for _, v in cv["CloseLid#L"]) == pytest.approx(1.0)
    assert cv["eyes_rightleft"][-1][1] < 0.5                                                # 1.0 = right, so left < 0.5
    r = rig()
    r.controls.pop("CloseLid")
    fc2 = F.Face(r, 40)
    fc2.blink(10)
    assert "CloseLid#L" not in fc2.curves()


def test_bilabial_closes_on_the_onset_and_lead_shifts_earlier():
    fc = F.Face(rig(), 60)
    fc.speak([{"phoneme": "m", "start": 1.0, "duration": 0.1, "stress": 0}], offset_frames=0, lead=3.0)
    (_, curve), = fc.speech
    assert curve[1][0] == pytest.approx(1.0 * 24 - 3.0)                                     # full closure AT the (led) onset
    assert curve[1][1] > 0.8


def test_unknown_emotion_rejected():
    with pytest.raises(ValueError):
        F.Face(rig(), 10).emotion("ecstatic", 0)


# ---- qa / dialogue ----------------------------------------------------------------------------------
def write_wav(path, env, fps=24, sr=22050):
    data = []
    for e in env:
        for i in range(sr // fps):
            data.append(int(30000 * e * math.sin(2 * math.pi * 200 * i / sr)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(struct.pack("<%dh" % len(data), *data))


def test_lipsync_report_detects_lag(tmp_path):
    env = [0.0] * 5 + [1.0, 0.2, 1.0, 0.1, 0.9, 0.0] * 4 + [0.0] * 5
    wav = tmp_path / "a.wav"
    write_wav(wav, env)
    n = len(env)

    def curves(shift):
        return {"JawV": [(f, 0.5 + 0.4 * (env[f - shift] if 0 <= f - shift < n else 0.0)) for f in range(0, n + 10)]}
    ok = Q.lipsync_report(curves(0), {"JawV": 0.5}, wav, 0.0)
    late = Q.lipsync_report(curves(3), {"JawV": 0.5}, wav, 0.0)
    assert ok["best_lag_frames"] == 0 and ok["correlation"] > 0.9
    assert late["best_lag_frames"] == 3                                                     # mouth 3 frames late is detected


def test_motion_report_flags_a_snap():
    smooth = [(math.sin(f / 10.0) * 10, 0.0, 0.0) for f in range(80)]
    snap = list(smooth)
    snap[40:] = [(x + 15.0, y, z) for x, y, z in snap[40:]]                                 # sudden jump
    assert not Q.motion_report(smooth)["jerk_spike_frames"]
    assert Q.motion_report(snap)["jerk_spike_frames"]
    assert Q.foot_slide([(0, 0, 0), (0.1, 0, 0), (0.0, 0.2, 0)])["max_drift_in"] == pytest.approx(0.2)


def test_dialogue_schedule_trims_lead_silence():
    a = D.Line("scout", "x", gap_before=0.5)
    a.duration, a.events = 2.0, [{"phoneme": "_", "start": 0, "duration": 0.3}, {"phoneme": "aa", "start": 0.3, "duration": 0.2}]
    b = D.Line("engineer", "y", gap_before=0.25)
    b.duration, b.events = 1.0, [{"phoneme": "m", "start": 0.0, "duration": 0.1}]
    end = D.schedule([a, b], start=1.0)
    assert a.start == pytest.approx(1.5 - 0.3) and b.start == pytest.approx(a.start + 2.0 + 0.25)
    assert end == pytest.approx(b.start + 1.0)


def test_overlapping_gestures_never_snap():
    """Regression: overlapping explain/relax strokes used to leave near-coincident keys and 24 in/frame hand snaps."""
    p = M.Performer("engineer_hwm", M.STYLES["engineer"], 400)
    p.explain("R", 190, 250, beats=2, size=0.7)
    p.explain("R", 236, 300, beats=1, size=0.8)                    # starts before the first one has finished
    p.point("R", 290, (0.5, -0.2, -0.8))
    p.relax_arm("R", 250, 262)
    arm = p.reach
    steps = [M.length(M.sub(p.reach_r(f + 1), p.reach_r(f))) * arm for f in range(150, 380)]
    # TF2's own fastest gesture peaks at ~5.9 arm-lengths/s (about 6 in/frame for these arms); the old bug was 24 in/frame
    assert max(steps) < 8.0


def test_eye_neutral_uses_calibrated_value_not_the_control_default():
    """Found by rendering: eyes_updown 0.5 (the default) leaves the irises low; the calibrated neutral is about 0.43."""
    fc = F.Face(rig(), 30)
    fc.look(0, 0, 0)
    cv = fc.curves()
    ud = [v for _, v in cv["eyes_updown"]]
    assert abs(sum(ud) / len(ud) - 0.43) < 0.02
    lr = [v for _, v in cv["eyes_rightleft"]]
    assert abs(sum(lr) / len(lr) - 0.5) < 0.02
    assert max(ud) - min(ud) < 0.02                              # micro-movement only, no wandering


def test_eye_gaze_ranges_are_clamped_to_the_calibrated_limits():
    fc = F.Face(rig(), 30)
    fc.look(0, 0, 0)
    fc.look(20, 90, 80)                                          # absurd request
    cv = fc.curves()
    lr, ud = cv["eyes_rightleft"][-1][1], cv["eyes_updown"][-1][1]
    assert 0.5 - 32 * 0.0051 - 0.02 < lr < 0.5 and ud < 0.43 + 24 * 0.0068 + 0.02       # inside the calibrated limits


def test_speech_is_coarticulated_without_single_frame_pops():
    r = rig()
    fc = F.Face(r, 60)
    fc.speak([{"phoneme": "aa", "start": 0.2, "duration": 0.15, "stress": 0}, {"phoneme": "m", "start": 0.35, "duration": 0.1, "stress": 0},
              {"phoneme": "aa", "start": 0.45, "duration": 0.15, "stress": 0}], offset_frames=0, lead=0)
    jaw = [v for _, v in fc.curves()["JawV"]]
    steps = [abs(b - a) for a, b in zip(jaw, jaw[1:])]
    assert max(steps) < 0.25                                     # no teleporting jaw between frames
    assert max(jaw) > 0.8 and min(jaw[8:20]) < 0.7               # but it still opens and closes on the bilabial


# ---- body acting: per-character key poses (phase 4b) --------------------------------------------------
def test_scout_and_engineer_have_different_resting_poses():
    sc = M.Performer("scout_hwm", M.STYLES["scout"], 60)
    en = M.Performer("engineer_hwm", M.STYLES["engineer"], 60)
    a, b = sc.spec(5), en.spec(5)
    assert a["move"]["bip_pelvis"] != b["move"]["bip_pelvis"]                       # hips: Scout weight on one leg, Engineer centred
    assert a["rotate"]["bip_head"] != b["rotate"]["bip_head"]                       # head: cocked and up vs chin down
    assert M.STYLES["scout"].rest_reach_R != M.STYLES["engineer"].rest_reach_R       # arms hang differently
    assert abs(en.pelvis_off(0)[1]) < 0.5 < abs(sc.pelvis_off(0)[1])


def test_scout_gestures_are_palm_down_and_engineers_palm_up():
    sc = M.Performer("scout_hwm", M.STYLES["scout"], 120)
    en = M.Performer("engineer_hwm", M.STYLES["engineer"], 120)
    for p in (sc, en):
        p.explain("R", 10, 70, beats=2)
    r_sc = max(abs(sc.roll_r(f)) * (1 if sc.roll_r(f) > 0 else -1) for f in range(10, 70))
    sc_roll = [sc.roll_r(f) for f in range(10, 70)]
    en_roll = [en.roll_r(f) for f in range(10, 70)]
    assert max(sc_roll, key=abs) * max(en_roll, key=abs) < 0                         # opposite sign = opposite palm direction
    assert r_sc is not None


def test_raised_arm_lifts_the_collar_and_pulls_the_torso():
    p = M.Performer("scout_hwm", M.STYLES["scout"], 80)
    p.gesture_to("R", 10, 30, (0.2, -0.40, 0.45))                                    # arm raised
    quiet, raised = p.spec(2), p.spec(45)
    assert abs(raised["rotate"]["bip_collar_R"][0]) > abs(quiet["rotate"]["bip_collar_R"][0]) + 1.5
    assert raised["rotate"]["bip_spine_3"] != quiet["rotate"]["bip_spine_3"]         # torso follows the arm


def test_weight_shift_is_relative_to_the_stance_not_the_reference_pose():
    p = M.Performer("scout_hwm", M.STYLES["scout"], 100)
    base = p.pelvis_off(0)
    p.shift_weight(10, "R", dur=12)
    after = p.pelvis_off(40)
    assert after[1] < base[1] - 0.8                                                   # moved toward the right leg from the stance baseline
    assert abs(base[1] - M.STYLES["scout"].pelvis_off[1]) < 1e-9


def test_hand_to_chin_raises_then_returns_smoothly():
    p = M.Performer("engineer_hwm", M.STYLES["engineer"], 160)
    raised_at = p.hand_to_chin("R", 20, hold=30)
    top = p.reach_r(raised_at + 6)
    assert top[2] > 0.0 and abs(top[1]) > 0.25                                       # hand is up near the face, toward the centre line
    steps = [M.length(M.sub(p.reach_r(f + 1), p.reach_r(f))) * p.reach for f in range(10, 120)]
    assert max(steps) < 5.0
    assert p.reach_r(150)[2] < -0.8                                                   # and the arm has come back down


# ---- camera-safe staging (interaction clip) ---------------------------------------------------------
def test_projection_matches_sfm_horizontal_fov_and_flags_out_of_frame_points():
    from sfm_mcp import qa
    cam = ((0.0, -140.0, 66.0), (0.0, 0.0, 66.0), 44.0)
    centre = qa.project((0.0, 0.0, 66.0), *cam)
    assert centre == pytest.approx((0.5, 0.5), abs=1e-6)
    half_width = 140.0 * math.tan(math.radians(22))                                   # inches visible either side at the subject
    edge = qa.project((half_width, 0.0, 66.0), *cam)
    assert edge[0] == pytest.approx(1.0, abs=1e-6)                                    # SFM fov is HORIZONTAL (measured)
    rep = qa.camera_safe({"inside": [(0, 0, 66)], "outside": [(half_width * 1.2, 0, 66)]}, cam, margin=0.05)
    assert rep["inside"]["n_outside"] == 0 and rep["outside"]["n_outside"] == 1


def test_to_world_respects_yaw():
    from sfm_mcp import qa
    p = qa.to_world((10.0, 0.0, 5.0), (100.0, 0.0, 0.0), 90.0)                       # facing +Y: forward goes +Y
    assert p == pytest.approx((100.0, 10.0, 5.0), abs=1e-6)


def test_pose_to_staggers_body_head_arm_hand_in_that_order():
    """Time at which each part has covered half of its move: torso first, then head, then the arm."""
    p = M.Performer("scout_hwm", M.STYLES["scout"], 80)
    p.pose_to(10, {"torso_rot": (0, 0, 20.0), "head": (0, 0, 20.0), "reach_R": (0.6, -0.3, 0.0)}, dur=8, lag=3.0)
    st = M.STYLES["scout"]
    t_torso = next(f for f in range(8, 40) if p.torso_rot(f)[2] > st.torso_rot[2] + 0.5 * (20.0 - st.torso_rot[2]))
    t_head = next(f for f in range(8, 40) if p.head_rot(f)[2] > st.head_rot[2] + 0.5 * (20.0 - st.head_rot[2]))
    r0 = p.relaxed_reach("R")
    t_arm = next(f for f in range(8, 40) if p.reach_r(f)[0] > r0[0] + 0.5 * (0.6 - r0[0]))
    assert t_torso <= t_head < t_arm                                                   # torso leads, head follows, arm last


def test_emotion_arc_crossfades_without_dropping_to_neutral():
    r = rig()
    fc = F.Face(r, 80)
    fc.arc([(0, "smile", 1.0), (30, "happy", 1.0)], blend=12)
    smile = dict(fc.curves()["Smile#L"])
    assert all(smile[f] > 0.2 for f in range(12, 60))                       # never falls back to 0 at the hand-over (frames 30-42)


def test_stroke_has_no_return_hitch_before_the_move():
    p = M.Performer("scout_hwm", M.STYLES["scout"], 80)
    p.stroke(p.head_rot, 20, 30, (0.0, 0.0, 20.0), anticipation=0.2, overshoot=0.1)
    base = M.STYLES["scout"].head_rot[2]
    yaw = [p.head_rot(f)[2] for f in range(14, 40)]
    lowest, peak = yaw.index(min(yaw)), yaw.index(max(yaw))
    seg = yaw[lowest:peak + 1]
    assert peak > lowest and all(b >= a - 1e-9 for a, b in zip(seg, seg[1:]))   # from the pull-back to the overshoot it only advances


def test_reach_paths_arc_around_the_shoulder():
    p = M.Performer("scout_hwm", M.STYLES["scout"], 80)
    a = p.relaxed_reach("R")
    b = (0.6, -0.3, 0.0)
    p.pose_to(10, {"reach_R": b}, dur=10, lag=3)
    mid = p.reach_r(10 + 3 + 5)
    chord = M.length(M.lerp(a, b, 0.5))
    assert M.length(mid) > chord + 0.03                                       # the path bulges outward, not a straight chord
