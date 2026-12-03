"""Five short test clips, each isolating ONE animation subsystem (needs a running SFM with the bridge).

    python examples/subsystems.py body|eyes|face|lipsync|sound [--render]

Each builds a small lab session (reference-pose hwm actors, no gameplay animation), applies one subsystem, optionally renders
and encodes renders/clips/<name>.mp4. They are test beds, not a film; see docs/SUBSYSTEM_REVIEW.md.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import face as F  # noqa: E402
from sfm_mcp import lab, live  # noqa: E402
from sfm_mcp import motion as M  # noqa: E402

FPS = 24
GAME = str(live.sfm_game_dir())
SESS = ROOT / "examples" / "subsystems"


def apply_body(P, name):
    return live.perform(name, P.keys(), ease="linear")


def apply_face(fc, name):
    return live.face(name, fc.curves())


def clip_body(render=False):  # noqa: D103
    """Body acting, two characters with different postures. Scout (left): cocky hip-shot stance, hand on hip, big palm-down
    gestures that pull the torso and lift the shoulder. Engineer (right): grounded stance, slow palm-up explaining, then a
    hand-to-chin 'thinking' pose. Weight shifts are relative to each stance. Face: calibrated neutral eyes + blinks only."""
    N = 8 * FPS
    lab.make_lab("clip_body", ["scout", "engineer"], N / FPS, yaw={"scout": 90.0, "engineer": -90.0},
                 positions={"scout": [0, -42, 0], "engineer": [0, 42, 0]}, camera=([-96, 0, 58], [0, 0, 56], 74))
    sc = M.Performer("scout_hwm", M.STYLES["scout"], N)
    en = M.Performer("engineer_hwm", M.STYLES["engineer"], N)
    sc.ambient(0, N - 1)
    en.ambient(0, N - 1)
    # Scout: hand on hip (key pose), then an explaining phrase, a point, then back to the hip
    sc.hand_on_hip("L", 6)
    sc.shift_weight(14, "R", dur=16)
    sc.explain("R", 30, 80, beats=2, size=1.0)
    sc.look(26, 0, -3, dur=8)
    sc.point("R", 96, (0.55, -0.15, -0.55), hold=14, size=1.0, snap=7)
    sc.shift_weight(120, "L", dur=16)
    sc.hand_on_hip("R", 140)
    # Engineer: listens (small head nods), explains with an open palm, then hand to chin
    en.look(10, 0, 2, dur=10)
    en.nod(40, count=2, amp=5.0)
    en.explain("R", 78, 128, beats=2, size=0.8)
    en.hand_to_chin("L", 134, hold=36)
    en.shift_weight(100, "R", dur=20, amount=0.8)
    for who, P in (("Scout", sc), ("Engineer", en)):
        apply_body(P, who)
    for who, cls in (("Scout", "scout"), ("Engineer", "engineer")):
        fc = F.Face(F.load_rig(cls, GAME), N, FPS, seed=5)
        fc.look(0, 0, 0)
        fc.auto_blinks(0, N, 3.4)
        apply_face(fc, who)
    return lab.render_clip("clip1_body", 0, N - 1, mb=True) if render else None


def cu_camera(who):
    """Close-up on the face: Scout head ~73.5, Engineer ~69 (inches)."""
    z = 73.5 if who == "scout" else 69.0
    return ([0, -56, z], [0, 0, z - 0.5], 26)


def gaze(P, fc, f, yaw, pitch, dur=8, head_share=0.55):
    """Eyes arrive first (f), the head follows (f+dur): eye contact shifts the way people actually look around."""
    P.look(f + 2, yaw * head_share, pitch * head_share, dur=dur)
    fc.look(f, yaw * (1 - head_share) + (yaw * head_share) * 0.0 + yaw * head_share * 0.5, pitch)


def clip_eyes(render=False):
    """Eyes: calibrated gaze, saccades, head/eye coordination, fixation drift, lids that follow gaze, natural blinks."""
    N = 5 * FPS
    lab.make_lab("clip_eyes", ["scout"], N / FPS, positions={"scout": [0, 0, 0]}, camera=cu_camera("scout"))
    P = M.Performer("scout_hwm", M.STYLES["scout"], N)
    P.ambient(0, N - 1)
    fc = F.Face(F.load_rig("scout", GAME), N, FPS, seed=4)
    fc.look(0, 0, 0)
    seq = [(18, 24, 0), (40, 0, 0), (56, -20, 12), (76, 0, 0), (92, 14, -8), (110, 0, 0)]
    for f, yaw, pit in seq:
        P.look(f - 3, yaw * 0.5, pit * 0.5, dur=9)                 # head takes half, starts 3 frames after the eyes
        fc.look(f, yaw * 0.5, pit * 0.5)                           # eyes: the other half, relative to the head
    fc.auto_blinks(0, N, 3.6, at=[f - 2 for f, _, _ in seq[:4]])
    apply_body(P, "Scout")
    apply_face(fc, "Scout")
    return lab.render_clip("clip2_eyes", 0, N - 1, mb=False) if render else None


EXPRESSIONS_TEST = ["neutral", "happy", "angry", "confused", "surprised"]


def clip_face(who="scout", render=False):
    """Facial acting: neutral, happy, angry, confused, surprised, each held ~1 s with 0.25 s transitions."""
    seg = 32
    N = seg * len(EXPRESSIONS_TEST) + 8
    lab.make_lab(f"clip_face_{who}", [who], N / FPS, positions={who: [0, 0, 0]}, camera=cu_camera(who))
    P = M.Performer(f"{who}_hwm", M.STYLES[who], N)
    P.ambient(0, N - 1)
    fc = F.Face(F.load_rig(who, GAME), N, FPS, seed=6)
    fc.look(0, 0, 0)
    for i, name in enumerate(EXPRESSIONS_TEST):
        start = 4 + i * seg
        if name != "neutral":
            fc.emotion(name, start, 6, seg - 14, 6, 1.0)
        if name == "confused":
            P.head_rot.set(start + 8, (9.0, 3.0, 0.0), hold=True)
            P.head_rot.set(start + seg - 6, (0.0, 0.0, 0.0), hold=True)
        if name == "surprised":
            P.head_rot.set(start + 3, (0.0, -4.0, 0.0), hold=False)
            P.head_rot.set(start + seg - 6, (0.0, 0.0, 0.0), hold=True)
    fc.auto_blinks(0, N, 3.2, at=[4 + i * seg - 1 for i in range(1, len(EXPRESSIONS_TEST))])
    apply_body(P, who.title())
    apply_face(fc, who.title())
    return lab.render_clip(f"clip3_face_{who}", 0, N - 1) if render else None


def clip_lipsync(who="scout", render=False, line_idx=None):
    """Lip sync: one spoken line, close-up, audio muxed. Mouth = preset phoneme shapes, coarticulated, bilabials close fully."""
    from sfm_mcp import dialogue as D
    idx = line_idx if line_idx is not None else (1 if who == "scout" else 2)
    text = {1: "Lost? Pfft. I'm checkin' if this bridge holds.", 2: "Holds fine. Till somebody pushes it."}[idx]
    ln = D.Line(who, text, speed=1.18 if who == "scout" else None)
    ln = D.synth(ln, ROOT / "renders" / "audio_clips", idx)
    start = 0.4
    N = int((start + ln.duration + 0.6) * FPS)
    lab.make_lab(f"clip_lip_{who}", [who], N / FPS, positions={who: [0, 0, 0]}, camera=cu_camera(who))
    P = M.Performer(f"{who}_hwm", M.STYLES[who], N)
    P.ambient(0, N - 1)
    fc = F.Face(F.load_rig(who, GAME), N, FPS, seed=8)
    fc.look(0, 0, 0)
    fc.speak(ln.events, offset_frames=start * FPS, articulation=1.0 if who == "scout" else 0.9, emphasis=1.2,
             lead=2.5 if who == "scout" else 4.5)
    for ev in ln.events:
        if ev.get("stress") and ev["phoneme"] in F.VOWELS:
            P.beat(start * FPS + ev["start"] * FPS + 1, amp=2.0)
    fc.emotion("smile" if who == "engineer" else "happy", 2, 8, N - 20, 10, 0.45)
    fc.auto_blinks(0, N, 3.4)
    apply_body(P, who.title())
    apply_face(fc, who.title())
    live.add_sound(live.install_audio(ln.wav, f"sfm_mcp_lip_{who}"), start, ln.duration, f"{who}_line")
    json.dump([{"phoneme": e["phoneme"], "start_frame": round(start * FPS + e["start"] * FPS, 1)} for e in ln.events],
              open(ROOT / "renders" / "clips" / f"clip4_lip_{who}_events.json", "w"))
    return lab.render_clip(f"clip4_lip_{who}", 0, N - 1, audio_clips=[(ln.wav, start)]) if render else None


def clip_sound(render=False):
    """Sound design: planted-foot re-steps with footsteps, cloth rustle on gestures, wind ambience, accents, plus a line of dialogue."""
    from sfm_mcp import dialogue as D
    from sfm_mcp import sound as SND
    ln = D.Line("engineer", "Holds fine. Till somebody pushes it.")
    ln = D.synth(ln, ROOT / "renders" / "audio_clips", 2)
    N = 7 * FPS
    lab.make_lab("clip_sound", ["scout", "engineer"], N / FPS, yaw={"scout": 90.0, "engineer": -90.0},
                 positions={"scout": [0, -42, 0], "engineer": [0, 42, 0]}, camera=([-90, 0, 58], [0, 0, 56], 76))
    sc = M.Performer("scout_hwm", M.STYLES["scout"], N)
    en = M.Performer("engineer_hwm", M.STYLES["engineer"], N)
    sc.ambient(0, N - 1)
    en.ambient(0, N - 1)
    sc.shift_weight(14, "L", dur=12)
    land1 = sc.step("R", 22, (4.0, 0.0), dur=9)
    sc.shift_weight(40, "R", dur=12)
    land2 = sc.step("L", 48, (3.0, 0.0), dur=9)
    sc.explain("R", 66, 128, beats=2)
    en.shift_weight(30, "R", dur=14)
    land3 = en.step("L", 38, (-3.0, 0.0), dur=9)
    en.point("L", 100, (0.45, 0.28, -0.85), hold=14, size=0.9)
    for who, P in (("Scout", sc), ("Engineer", en)):
        apply_body(P, who)
    fc = F.Face(F.load_rig("engineer", GAME), N, FPS, seed=3)
    fc.speak(ln.events, offset_frames=0.6 * FPS, lead=4.5)
    apply_face(fc, "Engineer")
    ev = (SND.footsteps([land1, land2], FPS, gain=0.9) + SND.footsteps([land3], FPS, seed=9, gain=0.9)
          + SND.cloth([66 + 10, 66 + 40, 100 + 6], FPS) + SND.ambience(N / FPS))
    live.add_sound(live.install_audio(ln.wav, "sfm_mcp_snd_line"), 0.6, ln.duration, "Engineer_line")
    placed = SND.to_sfm(ev)
    print("sound clips placed in SFM:", placed, "| footstep frames:", land1, land2, land3)
    mix = SND.ffmpeg_inputs(ev) + [(ln.wav, 0.6, 1.0)]
    return lab.render_clip("clip5_sound", 0, N - 1, audio_clips=mix) if render else None


CLIPS = {"body": clip_body, "eyes": clip_eyes, "face": lambda r: clip_face("scout", r), "face_engineer": lambda r: clip_face("engineer", r),
         "lipsync": lambda r: clip_lipsync("scout", r), "sound": clip_sound, "lipsync_engineer": lambda r: clip_lipsync("engineer", r)}

if __name__ == "__main__":
    live.recover()
    print(CLIPS[sys.argv[1]]("--render" in sys.argv))
