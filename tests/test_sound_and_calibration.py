"""Sound design scheduling, foot-step landing frames and eye calibration data (pure Python, no SFM)."""
import json
from pathlib import Path

import pytest

from sfm_mcp import face as F
from sfm_mcp import motion as M
from sfm_mcp import sound as S

RIGS = Path(__file__).resolve().parents[1] / "sfm_mcp" / "rigs"


def test_footsteps_are_deterministic_and_never_repeat_the_same_file():
    a = S.footsteps([30, 56, 80, 104], 24, seed=5)
    assert [e.sound for e in a] == [e.sound for e in S.footsteps([30, 56, 80, 104], 24, seed=5)]
    assert all(x.sound != y.sound for x, y in zip(a, a[1:]))
    assert [round(e.start, 3) for e in a] == [1.25, 2.333, 3.333, 4.333]


def test_cloth_rustle_leads_the_gesture():
    (e,) = S.cloth([48], 24)
    assert e.start < 2.0 and e.start == pytest.approx(2.0 - 0.08)


def test_ambience_loop_is_unrolled_to_cover_the_clip(monkeypatch, tmp_path):
    import struct
    import wave
    wav = tmp_path / "amb.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(22050)
        w.writeframes(struct.pack("<%dh" % 22050, *([0] * 22050)))                # 1.0 s
    monkeypatch.setattr(S, "resolve", lambda s: wav)
    ev = S.expand([S.SoundEvent("ambient/x.wav", 0.0, 0.3, "Music", loop_to=3.5)])
    assert [round(e.start, 2) for e in ev] == [0.0, 1.0, 2.0, 3.0] and all(e.track == "Music" for e in ev)


def test_resolve_reports_a_missing_sound_instead_of_substituting(monkeypatch, tmp_path):
    class G:
        def __truediv__(self, o):
            return tmp_path / o
    monkeypatch.setattr(S.live, "sfm_game_dir", lambda: G())
    with pytest.raises(FileNotFoundError):
        S.resolve("player/footsteps/nope.wav")


def test_step_lifts_then_lands_on_the_reported_frame():
    p = M.Performer("scout_hwm", M.STYLES["scout"], 100)
    land = p.step("R", 20, (4.0, 0.0), dur=9)
    zs = [p.foot_shift["R"](f)[2] for f in range(18, land + 3)]
    assert max(zs) > 1.5 and p.foot_shift["R"](land)[2] == 0.0 and p.foot_shift["R"](land)[0] == pytest.approx(p.style.foot_R[0] + 4.0)
    assert p.foot_shift["R"](19)[2] == 0.0                          # still planted before the step



@pytest.mark.parametrize("cls", ["scout"])
def test_eye_calibration_file_matches_the_code_defaults(cls):
    d = json.loads((RIGS / f"{cls}_eyes.json").read_text(encoding="utf-8"))
    assert d["neutral"] == F.DEFAULT_EYE_CAL["neutral"] and d["neutral"]["eyes_updown"] < 0.5       # 0.5 would be a downward stare
    assert set(d["limits"]) == {"yaw_deg", "down_deg", "up_deg"}


def test_class_extras_only_use_controls_the_model_has():
    for cls, emos in F.CLASS_EXTRAS.items():
        have = {c["name"] for c in json.loads((RIGS / f"{cls}_hwm_controls.json").read_text(encoding="utf-8"))}
        for emo, ctls in emos.items():
            assert set(ctls) <= have, (cls, emo, set(ctls) - have)


def test_bilabial_closure_ducks_the_smile_and_presses_the_lips():
    rig = F.FaceRig("scout", {"Smile": 0.0, "ZipLips": 0.0, "JawV": 0.5},
                    emotion={"happySmall": {"Smile": (0.8, 0.5)}}, phoneme={"p_m": {"JawV": (0.5, 0.5)}})
    fc = F.Face(rig, 40)
    fc.emotion("happy", 0, 2, 38, 2, 1.0)
    fc.speak([{"phoneme": "m", "start": 0.5, "duration": 0.15, "stress": 0}], offset_frames=0, lead=0)
    cv = fc.curves()
    at = {k: dict(v)[13] for k, v in cv.items() if k in ("Smile#L", "ZipLips#L")}          # frame 13 = inside the closure
    far = dict(cv["Smile#L"])[30]
    assert at["Smile#L"] < far * 0.3 and at["ZipLips#L"] > 0.3
