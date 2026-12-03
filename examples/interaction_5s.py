"""ONE 5-second interaction: Scout speaks, Engineer reacts (needs a running SFM with the bridge).

    python examples/interaction_5s.py [--render]      -> renders/clips/interaction_5s.mp4 (1280x720, audio)

What is different from the earlier clips (see docs/PERFORMANCE_NOTES.md):
* whole-body KEY POSES (`Performer.pose_to`): pelvis/torso lead, head 1 frame later, arms 3 frames later, hands after that;
* both characters stand at a 3/4 angle to the camera and turn only their heads toward each other (faces readable, eye line clear);
* eyes are restrained: the head carries the direction, the eyes add at most 9 degrees, glances are tied to the beat;
* face acting is tied to the words: brow lifts and lid narrowing on stressed syllables, expression changes on idea changes;
* gestures are staged for the camera and checked: every hand must stay inside the safe area of the frame (qa.camera_safe).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import dialogue as D  # noqa: E402
from sfm_mcp import face as F  # noqa: E402
from sfm_mcp import lab, live  # noqa: E402
from sfm_mcp import motion as M  # noqa: E402
from sfm_mcp import sound as SND  # noqa: E402

FPS = 24
N = 5 * FPS                        # 120 frames
GAME = str(live.sfm_game_dir())
POS = {"scout": [-28.0, 0.0, 0.0], "engineer": [28.0, 0.0, 0.0]}   # v2: 2 in closer each (v1 forearms touched the frame edges)
# Staging lesson (docs/PERFORMANCE_NOTES.md): when two people look at each other along an axis the camera sees profiles or backs of heads.
# So: Scout's body is 3/4 to the camera and only his head turns to Engineer (face visible, eye line readable); Engineer is shown in clean
# profile on the near side (his nods/smile/hand-to-chin read as silhouette), camera placed so Scout's face is 3/4 front.
YAW = {"scout": -24.0, "engineer": -156.0}
CAM0 = ([0, -142, 62], [0, 0, 58.5], 45)    # v2: 4.5 in lower so Engineer's resting hand is not cut by the frame edge; fov is HORIZONTAL in SFM
CAM1 = ([-4, -124, 62], [0, 0, 59.5], 45)                      # slow push-in over the 5 s
LINE = "Hold up! You built all this, by yourself?"     # "!" and "," give the TTS the pauses a person would take
HEAD_Z = {"scout": 73.5, "engineer": 69.0}
OUT_NAME = "interaction_5s_v2"


STRESS_WORDS = ["hold", "up", "built", "all", "this", "self"]    # the line's stressed vowels, in order (checked against the TTS events)


def stress_frames(events, start_f):
    """Frame of each stressed vowel, keyed by word. Gestures are timed from these, not from hand-picked frames."""
    vf = [start_f + e["start"] * FPS for e in events if e.get("stress") == 1 and e["phoneme"] in F.VOWELS]
    if len(vf) != len(STRESS_WORDS):
        raise SystemExit(f"expected {len(STRESS_WORDS)} stressed vowels, got {len(vf)}: re-check STRESS_WORDS against the TTS output")
    return dict(zip(STRESS_WORDS, vf))


def arrive(stress_f, dur, lag=3.0, early=2.0):
    """pose_to start frame so the HAND lands `early` frames before the stressed syllable (a gesture stroke leads the word)."""
    return stress_f - early - dur - lag


def beats(sf):
    """Scout (S) and Engineer (E) as whole-body key poses. Each pose is timed to a stressed word (sf = stress frames)."""
    S = M.Performer("scout_hwm", M.STYLES["scout"], N)
    E = M.Performer("engineer_hwm", M.STYLES["engineer"], N)
    S.ambient(0, N - 1)
    E.ambient(0, N - 1)
    # ---------------- Scout ----------------
    S.pose_to(0.5, {"head": (-4, -3, 8.4), "torso_rot": (2.4, 1.5, 4.0)}, dur=6)                       # glance, cocky stance
    # "HOLD up": far-side palm out, chest pulls back, weight onto the back foot. The hand lands on "hold".
    S.pose_to(arrive(sf["hold"], 8), {"torso_rot": (1.0, -4.0, 8.0), "pelvis_off": (-0.6, 1.0, -0.5), "head": (-6, -3, 15.6),
                                       "reach_L": (0.64, 0.26, -0.14), "roll_L": -62.0, "hand_L": -1.0}, dur=8)
    # after "up": the brake hand drops halfway and the chest comes forward again (the stop is made; v2 review found the hand
    # parked in the air for 2 s otherwise)
    S.pose_to(sf["up"] + 3, {"torso_rot": (2.0, 0.5, 6.0), "pelvis_off": (-0.2, 1.0, -0.5), "head": (-4, -2, 12.0),
                             "reach_L": (0.30, 0.24, -0.58), "roll_L": -20.0, "hand_L": 0.0}, dur=9, anticip=0.0)
    # "you built ALL this": open both arms on "all" while the chest turns to take in the place; eyes/head go with it
    S.pose_to(arrive(sf["all"], 11), {"torso_rot": (2.0, 0.0, -8.0), "pelvis_rot": (-1.8, 0.0, -3.0), "head": (-2, -2, -3.6),
                                       "reach_R": (0.26, -0.50, -0.32), "reach_L": (0.42, 0.58, 0.00), "roll_R": 30.0, "roll_L": -30.0,
                                       "hand_R": -1.0, "hand_L": -1.0}, dur=11)
    # "this": a small downward beat of both open hands (punctuates the word, keeps the arms alive in the hold)
    S.pose_to(arrive(sf["this"], 5, lag=2), {"reach_R": (0.26, -0.48, -0.40), "reach_L": (0.42, 0.56, -0.08)}, dur=5, lag=2,
              anticip=0.0, over=0.0)
    # "by your-SELF?": turn back on him, lean in and point. The point lands on "self".
    S.pose_to(arrive(sf["self"], 9), {"torso_rot": (-0.5, 3.5, 13.0), "pelvis_off": (1.2, 1.2, -0.8), "pelvis_rot": (-1.8, 0.0, 2.0),
                                       "head": (-4, 3, 19.8), "reach_R": (0.80, 0.30, 0.02), "roll_R": 8.0, "hand_R": -2.0,
                                       "reach_L": (0.20, 0.30, -0.50), "roll_L": 0.0, "hand_L": 0.0}, dur=9)
    # after the question: hold the point a beat, then release into a palms-up shrug ("seriously?")
    S.pose_to(sf["self"] + 9, {"torso_rot": (-3.0, -1.0, 7.0), "pelvis_off": (0.0, 1.0, -0.5), "head": (-9, -2, 18.0),
                               "reach_R": (0.40, -0.44, -0.42), "reach_L": (0.42, 0.46, -0.40), "roll_R": -35.0, "roll_L": 35.0,
                               "hand_R": -1.0, "hand_L": -1.0}, dur=10)
    # settle: hand on hip, weight back
    S.pose_to(sf["self"] + 28, {"torso_rot": (2.4, 1.5, 6.0), "pelvis_off": (0.2, 1.0, -0.5), "head": (-5, -2, 15.6),
                                "reach_R": (0.07, -0.15, -0.92), "roll_R": 0.0, "reach_L": (0.12, 0.12, -0.60), "roll_L": 40.0,
                                "hand_R": 0.0, "hand_L": 0.0}, dur=14)
    # ---------------- Engineer (listening, then reacting) ----------------
    E.pose_to(0.5, {"head": (0, 2.5, -13.2), "torso_rot": (0, -1.6, -5.0)}, dur=6)                    # listening, eyes on Scout
    # "hold up": registers it - chin pulls back a touch, chest straightens (4 frames after the word: reaction time)
    E.pose_to(sf["hold"] + 4, {"head": (0, -1.5, -13.2), "torso_rot": (0, -2.6, -5.0)}, dur=7)
    # "built": a small proud nod, timed just after the word
    E.pose_to(sf["built"] + 3, {"head": (0, 3.5, -13.8)}, dur=5, anticip=0.0)
    E.pose_to(sf["built"] + 8, {"head": (1, 0.5, -13.8)}, dur=6, anticip=0.0)
    # "all this": his head follows Scout's sweep out to the place, then comes back to him (he's showing it off)
    E.pose_to(sf["all"] + 2, {"head": (2, 1.0, -4.0), "torso_rot": (0, -2.0, -3.5)}, dur=8)
    E.pose_to(sf["this"] + 6, {"head": (2, 1.5, -14.4), "torso_rot": (0, -2.2, -5.0)}, dur=8)
    # anticipating the question: amused tilt and lean back starts before "self"
    E.pose_to(sf["self"] - 12, {"head": (7, 0.0, -16.2), "torso_rot": (1.5, -3.2, -7.0), "pelvis_off": (-0.4, 0.0, -0.3)}, dur=12)
    # answer forming: hand to chin, considering tilt, then a slow nod
    E.hand_to_chin("R", sf["self"] + 3, hold=int(N - sf["self"] - 20), rub=True)
    E.pose_to(sf["self"] + 10, {"head": (8, 2.0, -14.4)}, dur=12)
    E.pose_to(N - 18, {"head": (2, 3.5, -15.0), "torso_rot": (0.5, -1.6, -6.0)}, dur=8)
    E.pose_to(N - 10, {"head": (4, 0.5, -14.4)}, dur=7, anticip=0.0)
    return S, E


def faces(S_events, start_f, sf):
    fs = F.Face(F.load_rig("scout", GAME), N, FPS, seed=11)
    fe = F.Face(F.load_rig("engineer", GAME), N, FPS, seed=13)
    for fc in (fs, fe):
        fc.look(0, 0, 0)
    fs.speak(S_events, offset_frames=start_f, articulation=0.8, emphasis=1.0, lead=2.5)
    # one emotional through-line (cross-faded) instead of isolated presets:
    # cocky calm -> startled "hold up" -> impressed "all this" -> incredulous "by yourself" -> smirk
    fs.arc([(0, "smile", 0.18), (sf["hold"] - 8, "surprised", 0.32), (sf["built"] - 6, "happy", 0.30),
            (sf["self"] - 10, "surprised", 0.26), (sf["self"] + 8, "smile", 0.45)], blend=10)
    for ev in S_events:                                                  # brow lifts on the stressed syllables
        if ev.get("stress") and ev["phoneme"] in F.VOWELS:
            fs.brow(start_f + ev["start"] * FPS - 2, 0.22, 3, 6, 8)
    # restrained eyes, keyed to attention: on Engineer, out to the place on "all this", back to him on "self"
    fs.look(0, 0, 1); fs.look(4, 6, 0)
    fs.look(sf["all"] - 4, -8, 1); fs.look(sf["this"] + 2, -2, 0); fs.look(sf["self"] - 8, 7, -1); fs.look(sf["self"], 8, -2)
    fs.look(sf["self"] + 14, 5, 0); fs.look(sf["self"] + 30, 4, 1)
    fs.auto_blinks(0, N, 3.6, at=[sf["all"] - 5, sf["self"] - 9, sf["self"] + 20])   # blinks ride the gaze shifts
    # Engineer (no eye/brow controls): a warm smile that BUILDS while he listens, a thinking mouth on the question, back to warm
    fe.arc([(0, "neutral", 0.0), (sf["hold"] + 6, "smile", 0.20), (sf["built"], "smile", 0.42), (sf["all"] + 4, "happy", 0.38),
            (sf["self"] - 2, "confused", 0.55), (N - 22, "smile", 0.45)], blend=12)
    return fs, fe


def safety_report():
    """Project every hand, elbow and head into the frame for the whole clip (camera pushes in linearly)."""
    from sfm_mcp import qa
    cams = []
    for f in range(N):
        u = f / (N - 1)
        pos = [CAM0[0][i] + (CAM1[0][i] - CAM0[0][i]) * u for i in range(3)]
        tgt = [CAM0[1][i] + (CAM1[1][i] - CAM0[1][i]) * u for i in range(3)]
        cams.append((pos, tgt, CAM0[2]))
    tracks = {}
    for who, nm in (("scout", "Scout"), ("engineer", "Engineer")):
        t = live.call("joint_track", undo=False, timeout=300, animset=nm,
                      bones=["bip_hand_R", "bip_hand_L", "bip_lowerArm_R", "bip_lowerArm_L", "bip_head"], f0=0, f1=N - 1)
        for b, tr in t.items():
            tracks[f"{who}.{b}"] = [qa.to_world(p, POS[who], YAW[who]) for p in tr]
    return qa.camera_safe(tracks, cams, margin=0.05)


def build(render=False):
    ln = D.Line("scout", LINE, speed=1.08, noise=0.8, noise_w=0.95, pause=0.18)  # a touch slower, more pitch/rhythm variation
    adir = ROOT / "renders" / "audio_clips"
    # Piper's sampling noise makes every synthesis slightly different: synthesise once, then reuse it so renders are comparable
    ln = D.load(ln, adir, 100) if (adir / "line100_scout.json").is_file() and "--resynth" not in sys.argv else D.synth(ln, adir, 100)
    start_s = 0.40
    lead = D.trim_silence(ln)
    start = start_s - lead
    sf = stress_frames(ln.events, start * FPS)
    print("stress frames:", {k: round(v, 1) for k, v in sf.items()})
    S, E = beats(sf)
    fs, fe = faces(ln.events, start * FPS, sf)
    live.kill_sfm()          # a fresh SFM per build: creating a session over a loaded one with sound clips crashed it
    live.launch()
    lab.make_lab("interaction_5s", ["scout", "engineer"], N / FPS, yaw=YAW, positions=POS, camera=CAM0)
    live.perform("Scout", S.keys(), ease="linear")
    live.perform("Engineer", E.keys(), ease="linear")
    live.face("Scout", fs.curves())
    live.face("Engineer", fe.curves())
    # slow push-in
    for fr, (p, t, fov) in ((0, CAM0), (N - 1, CAM1)):
        p, t = lab.lift(p), lab.lift(t)                                  # scene coordinates are floor-relative
        rot = live.call("look_at_angles", undo=False, src=p, dst=t)
        live.call("set_transform", label="Claude: camera", animset="cam", control="transform", frame=fr, position=p, rotation=rot)
    live.call("camera_fov", label="Claude: lens", animset="cam", keys=[[0, CAM0[2]], [N - 1, CAM0[2]]])
    # fill light so faces are not flat: one soft key from camera-left
    live.show_animset_editor()
    li = live.new_animset("light")
    live.call("light", label="Claude: key", animset=li, name="key", position=lab.lift([-90, -140, 120]), look_at=lab.lift([0, 0, 62]),
              color=[255, 238, 222], intensity=18, fov=60, distance=500, shadows=True)
    # sound: dialogue + restrained ambience and a few cloth rustles on the big gestures
    snd = live.install_audio(ln.wav, "sfm_mcp_interaction_line")
    live.add_sound(snd, start, ln.duration, "Scout_line")
    ev = SND.cloth([round(sf["hold"]), round(sf["all"]), round(sf["self"]), round(sf["self"] + 14)], FPS, gain=0.45) + SND.ambience(N / FPS, gain=0.22, accents=1)
    SND.to_sfm(ev)
    audio = SND.ffmpeg_inputs(ev) + [(ln.wav, start, 1.0)]
    json.dump({"line_start_s": start, "line_dur": ln.duration, "events": ln.events}, open(ROOT / "renders" / "clips" / "interaction_5s_line.json", "w"))
    safe = safety_report()
    print("camera-safe report:", json.dumps({k: [v["n_outside"], v["min_x"], v["max_x"], v["min_y"], v["max_y"]] for k, v in safe.items()}))
    json.dump(safe, open(ROOT / "examples" / "cinematic" / "qa_interaction_camera_safe.json", "w"), indent=1)
    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 15, undo=False)
    if render:
        print(lab.render_clip(OUT_NAME, 0, N - 1, audio_clips=audio, mb=True))


if __name__ == "__main__":
    build("--render" in sys.argv)
