"""Scout + Engineer cinematic, v2: reference-pose acting (no TF2 gameplay animations), IK-planted feet, spline gestures,
preset-driven faces with phoneme-timed lip sync, licensed Piper voices, 4 real SFM shots.

    python examples/build_cinematic_v2.py            # build + save the session
    python examples/render_cinematic.py --stills     # (uses examples/cinematic/scout_engineer_v2.dmx via --session)

Needs: SFM running with the bridge, `.tts-venv` + `voices/` (see docs/VOICES.md).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import acting as A  # noqa: E402
from sfm_mcp import dialogue as D  # noqa: E402
from sfm_mcp import face as F  # noqa: E402
from sfm_mcp import live  # noqa: E402
from sfm_mcp import motion as M  # noqa: E402

FPS = 24
GAME = str(live.sfm_game_dir())
OUT = ROOT / "examples" / "cinematic"
SESSION = (OUT / "scout_engineer_v2.dmx").as_posix()
AUDIO = ROOT / "renders" / "audio_v2"

POS = {"scout": ([0, -55, 0], 90), "engineer": ([0, 55, 0], -90)}   # facing each other along the bridge (Y axis)
HEAD = {"scout": (0.0, -55.0, 73.5), "engineer": (0.0, 55.0, 69.0)}
SKIN = {"scout": 0, "engineer": 1}                                    # RED Scout, BLU Engineer

LINES = [
    D.Line("engineer", "Evenin', son. You lost?", gap_before=0.2, emotion="smile"),
    D.Line("scout", "Lost? Pfft. I'm checkin' if this bridge holds.", gap_before=0.12, emotion="angry", speed=1.18),
    D.Line("engineer", "Holds fine. Till somebody pushes it.", gap_before=0.22, emotion="smile"),
    D.Line("scout", "Ha! Then I'll walk real slow.", gap_before=0.15, emotion="laugh", speed=1.1),
    D.Line("engineer", "Smart boy.", gap_before=0.2, emotion="smile", speed=0.88),
]


def sf(sec):
    return int(round(sec * FPS))


def stressed(line):
    return [e for e in line.events if e.get("stress") and e["phoneme"] in F.VOWELS]


def direct(lines, total_f):
    P = {w: M.Performer(f"{w}_hwm", M.STYLES[w], total_f) for w in ("scout", "engineer")}
    FC = {w: F.Face(F.load_rig(w, GAME), total_f, FPS, seed=3 if w == "scout" else 7) for w in P}
    for w in P:
        P[w].ambient(0, total_f - 1)
    L = lines
    s = [sf(l.start) for l in L]
    e = [sf(l.start + l.duration) for l in L]
    # ---- speech: lips, jaw, emphasis beats ------------------------------------------------
    for l in L:
        w = l.speaker
        FC[w].speak(l.events, offset_frames=l.start * FPS, articulation=1.0 if w == "scout" else 0.85, emphasis=1.2,
                       lead=2.5 if w == "scout" else 4.5)
        for ev in stressed(l):
            P[w].beat(l.start * FPS + ev["start"] * FPS + 1, amp=2.2)
    # ---- gaze: characters look at each other; glances away carry thought -----------------
    def to_other(w, f, dur=8, away=None):
        o = "engineer" if w == "scout" else "scout"
        yaw, pit = A.gaze_angles(HEAD[w], POS[w][1], HEAD[o])
        if away:
            yaw, pit = yaw + away[0], pit + away[1]
        P[w].look(f, yaw * 0.6, pit * 0.6, dur=dur)               # the head takes 60%, the eyes the rest
        FC[w].look(f + dur, yaw - yaw * 0.6, pit - pit * 0.6)
        return f
    for w in P:
        FC[w].look(0, 0, 0)
    # Scout arrives looking around the bridge, then locks on to the Engineer
    P["scout"].look(0, 30, 6, dur=1)
    FC["scout"].look(4, 25, 4)
    P["scout"].look(12, -22, 8, dur=10)
    FC["scout"].look(18, -18, 6)
    to_other("scout", s[0] - 8, dur=9)
    FC["scout"].look(s[0] + 2, 0, -4)
    to_other("engineer", 0, dur=1)
    # Scout glances away (dismissive) on "Pfft", then back on "bridge"
    pfft = s[1] + int(0.55 * FPS)
    P["scout"].look(pfft, 14, 12, dur=7)
    FC["scout"].look(pfft + 7, 22, 10)
    to_other("scout", pfft + int(0.8 * FPS), dur=8)
    # Engineer follows the Scout's speech with small head moves; looks down at the bridge on "pushes it"
    P["engineer"].look(s[2] + int(1.6 * FPS), 0, 14, tilt=0, dur=10)
    to_other("engineer", s[2] + int(2.4 * FPS), dur=10)
    # ---- gestures ---------------------------------------------------------------------------
    P["engineer"].explain("R", s[0] + 8, e[0] - 2, beats=1, size=0.55)
    P["scout"].explain("R", s[1] + 3, s[1] + int(1.4 * FPS), beats=2, size=1.0)
    P["scout"].explain("L", s[1] + int(1.2 * FPS), e[1] + 2, beats=2, size=0.9)
    P["engineer"].explain("R", s[2] + 4, s[2] + int(1.2 * FPS), beats=2, size=0.7)
    P["engineer"].point("L", s[2] + int(1.55 * FPS), (0.45, 0.28, -0.85), hold=16, size=0.9)
    P["scout"].shift_weight(s[1] - 4, "R", dur=18)
    P["scout"].explain("R", s[3] + 6, e[3] - 2, beats=1, size=0.8)
    P["scout"].wave("R", e[3] + 4, swings=2, size=0.7)
    P["engineer"].nod(s[4] + 3, count=2, amp=6.0)
    P["engineer"].shift_weight(s[3], "L", dur=22, amount=0.7)
    # ---- faces ---------------------------------------------------------------------------------
    fs, fe = FC["scout"], FC["engineer"]
    fe.emotion("smile", s[0], 8, e[0] - s[0], 12, 0.7)
    fs.emotion("surprised", s[0] + 6, 5, 14, 8, 0.6)              # startled by "You lost?"
    fs.brow(s[0] + 6, 0.35, 4, 14, 10)
    fs.emotion("angry", s[1] - 2, 8, int(0.9 * FPS), 10, 0.55)      # "Lost? Pfft."
    fs.emotion("smile", s[1] + int(1.2 * FPS), 10, e[1] - s[1] - int(1.2 * FPS), 12, 0.45)
    fe.emotion("confused", s[1] + 4, 8, e[1] - s[1], 12, 0.5)
    fe.emotion("smile", s[2], 8, e[2] - s[2], 12, 0.9)
    fs.emotion("worried", s[2] + int(1.9 * FPS), 8, 20, 10, 0.5)
    fs.emotion("laugh", s[3], 6, int(0.6 * FPS), 10, 0.8)
    fs.emotion("smile", s[3] + int(0.6 * FPS), 10, total_f - s[3], 14, 0.7)
    fe.emotion("happy", s[4], 8, e[4] - s[4] + 24, 14, 0.6)
    for ln in L:
        if ln.speaker == "scout":
            fs.brow(sf(ln.start) + 4, 0.18, 3, 8, 8)
    # blinks: at gaze shifts and line ends, plus spontaneous
    fs.auto_blinks(0, total_f, 3.4, at=[12, s[0] - 7, pfft, pfft + 20] + [x + 2 for x in e])
    return P, FC


def scout_closeup_light(shots):
    """Shot 2 (Scout medium close-up) was dark. Each shot owns a copy of the fill light, so brighten only that one: a
    key from behind the camera side, tested at intensity 12 (base), 60 (chosen), 120 (arm/face over-bright)."""
    live.call("light", label="Claude: Scout close-up key", animset="fill", shot=shots[1]["name"], position=[-10, 80, 120],
              look_at=[0, -55, 66], intensity=60, color=[255, 240, 225], fov=45, distance=500, shadows=True)


def patch_lighting():
    """Apply the close-up light fix to the saved v2 session without rebuilding it."""
    live.reload_helpers()
    live.open_session(SESSION)
    scout_closeup_light(live.shots())
    print("saved:", live.save_session(SESSION))


def build(stills: bool = False):
    OUT.mkdir(parents=True, exist_ok=True)
    lines = [D.synth(l, AUDIO, i) for i, l in enumerate(LINES)]
    end = D.schedule(lines, start=0.5)
    total = end + 1.6
    total_f = sf(total)
    print("lines:", [(l.speaker, round(l.start, 2), round(l.duration, 2)) for l in lines], "total", round(total, 2))
    assert 15 <= total <= 20, "cinematic must be 15-20 s"
    P, FC = direct(lines, total_f)

    print("sfm:", live.recover())
    live.reload_helpers()
    live.new_session(SESSION, "scout_engineer_v2", fps=FPS)
    live.show_animset_editor()
    live.setup_shot("ctf_2fort", total)
    cam = live.new_animset("camera")
    live.call("camera", label="Claude: camera", animset=cam, name="cam", position=[-78, -120, 70], look_at=[0, 0, 58],
              fov=48, exposure=0.8, active=True)
    names = {"scout": "Scout", "engineer": "Engineer"}
    for w, nm in names.items():
        live.show_animset_editor()
        live.call_ctx("create_model", f"Claude: {nm}", model=f"models/player/hwm/{w}.mdl", name=nm, skin=SKIN[w])
        pos, yaw = POS[w]
        live.call("set_transform", label=f"Claude: place {nm}", animset=nm, position=pos, rotation=[0, yaw, 0])
    live.show_animset_editor()
    light = live.new_animset("light")
    live.call("light", label="Claude: fill", animset=light, name="fill", position=[60, -10, 140], look_at=[0, 0, 60],
              color=[255, 236, 215], intensity=12, fov=70, distance=600, shadows=True)

    for w, nm in names.items():
        print(nm, "body", live.perform(nm, P[w].keys(), ease="linear"))
        print(nm, "face", live.face(nm, FC[w].curves())["missing"])
    for i, ln in enumerate(lines):
        snd = live.install_audio(ln.wav, f"sfm_mcp_v2_line{i}")
        live.add_sound(snd, ln.start, ln.duration, f"{names[ln.speaker]}_{i}")

    cut_times = [lines[1].start - 0.15, lines[2].start - 0.1, lines[3].start - 0.1]
    shots = live.blade(cut_times)
    print("shots:", [(s["name"], round(s["start"], 2), round(s["duration"], 2)) for s in shots])
    cams = [
        ([-56, -190, 72], [0, 0, 58], 36, [-52, -170, 71], [0, 0, 59]),            # wide 3/4 establishing shot, slow push
        ([-22, 94, 73], [0, -55, 66], 24, [-18, 88, 72], [0, -55, 66]),            # over Engineer -> Scout medium close-up
        ([22, -94, 75], [0, 55, 63], 24, [18, -88, 74], [0, 55, 63]),              # over Scout -> Engineer medium close-up
        ([72, -168, 66], [0, 12, 66], 40, [64, -150, 65], [0, 12, 66]),                # closing wide from the opposite side, slow push
    ]
    for sh, (p0, t0, fov, p1, t1) in zip(shots, cams):
        n = max(1, sf(sh["duration"]) - 1)
        for fr, p, t in ((0, p0, t0), (n, p1, t1)):
            rot = live.call("look_at_angles", undo=False, src=p, dst=t)
            live.call("set_transform", label="Claude: camera move", animset="cam", control="transform", frame=fr,
                      position=p, rotation=rot, shot=sh["name"])
        live.call("camera_fov", label="Claude: lens", animset="cam", keys=[[0, fov], [n, fov]], shot=sh["name"])
        live.call("camera", label="Claude: active", animset="cam", active=True, shot=sh["name"])
    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 15, undo=False)
    print("saved:", live.save_session(SESSION))


def qa():
    """Offline lip-sync check on the cached lines (no SFM needed): audio envelope vs keyed mouth opening."""
    import json
    from sfm_mcp import qa as Q
    lines = [D.load(l, AUDIO, i) for i, l in enumerate(LINES)]
    end = D.schedule(lines, start=0.5)
    total_f = sf(end + 1.6)
    P, FC = direct(lines, total_f)
    rep = []
    for i, ln in enumerate(lines):
        fc = FC[ln.speaker]
        r = Q.lipsync_report(fc.curves(), fc.rig.controls, ln.wav, ln.start, FPS)
        rep.append({"line": i, "speaker": ln.speaker, "text": ln.text, **r})
        print(rep[-1])
    (OUT / "qa_lipsync_v2.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")


if __name__ == "__main__":
    qa() if "--qa" in sys.argv else patch_lighting() if "--patch-lighting" in sys.argv else build()
