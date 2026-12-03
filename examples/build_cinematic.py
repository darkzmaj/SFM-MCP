"""Scout + Engineer cinematic on 2Fort, built entirely through sfm_mcp.live into a RUNNING Source Filmmaker.

    python examples/build_cinematic.py [--preview] [--render]

--preview  render one still per shot (small) for inspection
--render   render the full 1920x1080 image sequence (then run ffmpeg, see docs)

Dialogue is original text, spoken by Windows' built-in SAPI voices (placeholder voices, not voice acting).
Lip-sync timing comes from the synthesiser's own phoneme events (sfm_mcp/tts_phonemes.ps1).
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import acting as A  # noqa: E402
from sfm_mcp import live  # noqa: E402

FPS = 24
OUT = ROOT / "examples" / "cinematic"
AUDIO = ROOT / "renders" / "audio"
SESSION = (OUT / "scout_engineer.dmx").as_posix()

# speaker, text, voice, pitch%, rate
LINES = [
    ("Engineer", "Evenin', son. You lost?", "Microsoft Hazel Desktop", -25, 1),
    ("Scout", "Nope. Just checkin' if this bridge holds.", "Microsoft Zira Desktop", 15, 3),
    ("Engineer", "Holds fine. Till somebody pushes it.", "Microsoft Hazel Desktop", -25, 1),
    ("Scout", "Ha! Then I'll walk real slow.", "Microsoft Zira Desktop", 15, 3),
    ("Engineer", "Smart boy.", "Microsoft Hazel Desktop", -25, 1),
]
POS = {"Scout": ([0, -48, 0], 90), "Engineer": ([0, 48, 0], -90)}   # facing each other along Y
HEAD = {"Scout": [0, -48, 62], "Engineer": [0, 48, 69]}
SKIN = {"Scout": 0, "Engineer": 1}   # Scout RED, Engineer BLU
BASE_ANIM = {"Scout": "stand_ITEM1", "Engineer": "stand_MELEE"}   # chosen by comparing rendered stances
LIGHT_I = 14


def synth():
    AUDIO.mkdir(parents=True, exist_ok=True)
    out = []
    t = 0.5
    for i, (who, text, voice, pitch, rate) in enumerate(LINES):
        wav, js = AUDIO / f"line{i}.wav", AUDIO / f"line{i}.json"
        subprocess.run(["powershell", "-NoProfile", "-File", str(ROOT / "sfm_mcp" / "tts_phonemes.ps1"), "-Text", text,
                        "-Wav", str(wav), "-Json", str(js), "-Voice", voice, "-Rate", str(rate), "-Pitch", str(pitch)],
                       check=True, capture_output=True)
        with wave.open(str(wav)) as w:
            dur = w.getnframes() / w.getframerate()
        ev = json.loads(js.read_text(encoding="utf-8-sig"))["events"]
        out.append({"who": who, "text": text, "wav": wav, "start": t, "dur": dur, "events": ev, "i": i})
        t += dur + 0.35
    return out, t + 0.9   # total seconds


def cuts(lines):
    return [lines[1]["start"] - 0.3, lines[2]["start"] - 0.2, lines[3]["start"] - 0.2]


def sf(sec):
    return int(round(sec * FPS))


def plan(lines, total_f):
    """Per-character bone keys and face curves from the dialogue timeline."""
    bones = {"Scout": [], "Engineer": []}
    face = {"Scout": [], "Engineer": []}
    for who in bones:
        bones[who].append(A.breathing(0, total_f - 1, period=80 if who == "Scout" else 96, amp=1.0))
        face[who].append(A.blinks(0, total_f, seed=3 if who == "Scout" else 7))
        bones[who].append([{"frame": 0, "aim": A.rest_arm("L") | A.rest_arm("R")},
                           {"frame": total_f - 1, "aim": A.rest_arm("L") | A.rest_arm("R")}])
    eyes = {"Scout": [], "Engineer": []}
    for ln in lines:
        who = ln["who"]
        other = "Engineer" if who == "Scout" else "Scout"
        s0, s1 = sf(ln["start"]), sf(ln["start"] + ln["dur"])
        # speaker: lip sync + gestures + expression
        face[who].append(A.visemes(ln["events"], FPS, offset_frames=s0))
        bones[who].append(A.talk_gesture(s0, s1, hand="R" if ln["i"] % 2 == 0 else "L", seed=ln["i"] + 1))
        # listener: gaze at speaker (computed from positions), reaction expression
        yaw, pitch = A.gaze_angles(HEAD[other], POS[other][1], HEAD[who])
        bones[other].append(A.look(max(0, s0 - 6), yaw, pitch, 8))
        eyes[other].append((max(0, s0 - 6), yaw, pitch))
    # --- specific beats -------------------------------------------------------------
    L = lines
    # Scout glances around the bridge at the start, then makes eye contact with the Engineer
    yaw0, pit0 = A.gaze_angles(HEAD["Scout"], POS["Scout"][1], HEAD["Engineer"])
    bones["Scout"].append(A.head_turn(0, 35, 8, dur=1) + A.head_turn(10, -30, 4, dur=10) +
                          A.head_turn(sf(L[0]["start"]) - 4, yaw0, pit0, dur=8))
    eyes["Scout"] += [(0, 35, 8), (10, -30, 4), (sf(L[0]["start"]) - 4, yaw0, pit0)]
    face["Scout"].append(A.expression("surprised", sf(L[0]["start"]) + 4, 6, 14, 14, 0.8))   # startled by "You lost?"
    face["Scout"].append(A.expression("confused", sf(L[0]["start"] + L[0]["dur"]) - 4, 8, 20, 12, 0.9))
    bones["Scout"].append(A.shake(sf(L[1]["start"]), count=2, amp=10))                       # "Nope."
    face["Scout"].append(A.expression("smile", sf(L[1]["start"]) + 8, 10, sf(L[1]["dur"]) - 16, 10, 0.9))
    face["Engineer"].append(A.expression("confused", sf(L[1]["start"]) + 10, 10, 24, 14, 0.7))
    face["Engineer"].append(A.expression("smile", sf(L[2]["start"]), 8, sf(L[2]["dur"]) - 6, 12, 0.9))
    bones["Engineer"].append(A.point(sf(L[2]["start"]) + sf(L[2]["dur"]) - 36, [0.7, -0.3, -0.45], hand="R", hold=20))  # "pushes it"
    face["Scout"].append(A.expression("worried", sf(L[2]["start"]) + 20, 10, 26, 14, 0.8))
    face["Scout"].append(A.expression("happy", sf(L[3]["start"]), 8, sf(L[3]["dur"]) - 4, 14, 0.9))  # "Ha!"
    bones["Engineer"].append(A.nod(sf(L[4]["start"]) + 2, count=2, amp=8))                  # "Smart boy."
    face["Engineer"].append(A.expression("happy", sf(L[4]["start"]), 8, sf(L[4]["dur"]) + 10, 14, 0.7))
    face["Scout"].append(A.expression("smile", sf(L[4]["start"]), 8, total_f - sf(L[4]["start"]) - 20, 12, 0.8))
    bones["Scout"].append(A.wave(sf(L[4]["start"] + L[4]["dur"]) - 4, "R", swings=2, period=10))      # parting wave
    return ({w: A.merge(*k) for w, k in bones.items()}, {w: A.sum_curves(*c) for w, c in face.items()},
            {w: A.eye_curves(sorted(set(e))) if e else {} for w, e in eyes.items()})


def build(preview: bool, render: bool):
    OUT.mkdir(parents=True, exist_ok=True)
    lines, total = synth()
    total_f = sf(total)
    print("lines:", [(l["who"], round(l["start"], 1), round(l["dur"], 1)) for l in lines], "total s", round(total, 1))
    assert 15 <= total <= 20, "cinematic must be 15-20 s"

    print("sfm:", live.recover())
    live.reload_helpers()
    live.new_session(SESSION, "scout_engineer", fps=FPS)
    live.show_animset_editor()
    live.setup_shot("ctf_2fort", total)
    cam = live.new_animset("camera")
    live.call("camera", label="Claude: camera", animset=cam, name="cam", position=[170, 0, 62], look_at=[0, 0, 52],
              fov=40, exposure=0.8, active=True)
    for who in ("Scout", "Engineer"):
        live.show_animset_editor()
        live.call_ctx("create_model", f"Claude: {who}", model=f"models/player/{who.lower()}.mdl", name=who,
                      skin=SKIN[who])
        pos, yaw = POS[who]
        live.call("set_transform", label=f"Claude: place {who}", animset=who, position=pos, rotation=[0, yaw, 0])
        live.call("apply_animation", label=f"Claude: idle {who}", animset=who, animation=BASE_ANIM[who],
                  start_frame=0, end_frame=total_f - 1)
    live.show_animset_editor()
    light = live.new_animset("light")
    live.call("light", label="Claude: key light", animset=light, name="key_light", position=[60, -10, 140],
              look_at=[0, 0, 60], color=[255, 232, 205], intensity=LIGHT_I, fov=70, distance=600, shadows=True)

    bones, face, eyes = plan(lines, total_f)
    for who in ("Scout", "Engineer"):
        print(who, "bones", live.perform(who, bones[who]))
        curves = A.sum_curves(face[who], eyes[who])
        print(who, "face", live.face(who, curves))
    for ln in lines:
        snd = live.install_audio(ln["wav"], f"sfm_mcp_line{ln['i']}")
        live.add_sound(snd, ln["start"], ln["dur"], f"{ln['who']}_{ln['i']}")

    cut_times = cuts(lines)
    shots = live.blade(cut_times)
    print("shots:", [(s["name"], round(s["start"], 2), round(s["duration"], 2)) for s in shots])
    cams = [  # per shot: (camera position, look_at, fov, end position, end look_at). The corridor is narrow:
        # cameras stay inside the bridge rails (|x| < ~80) and look along the Y axis.
        ([36, -170, 78], [0, 30, 56], 42, [26, -140, 74], [0, 30, 58]),            # wide: over Scout's back, Engineer facing us
        ([-24, 100, 70], [0, -48, 62], 24, [-20, 94, 69], [0, -48, 62]),           # over Engineer's shoulder -> Scout
        ([24, -100, 73], [0, 48, 68], 24, [20, -94, 72], [0, 48, 68]),             # over Scout's shoulder -> Engineer
        ([-82, 0, 58], [0, 0, 57], 72, [-72, 0, 58], [0, 0, 57]),                # medium two-shot from the side, slow push
    ]
    for sh, (p0, t0, fov, p1, t1) in zip(shots, cams):
        n = max(1, sf(sh["duration"]) - 1)
        for fr, p, t in ((0, p0, t0), (n, p1, t1)):
            rot = live.call("look_at_angles", undo=False, src=p, dst=t)
            live.call("set_transform", label="Claude: camera move", animset="cam", control="transform", frame=fr,
                      position=p, rotation=rot, shot=sh["name"])
        live.call("camera", label="Claude: lens", animset="cam", fov=fov, active=True, shot=sh["name"])
    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 15, undo=False)
    print("saved:", live.save_session(SESSION))

    if preview or render:
        import time
        time.sleep(3)
        pdir = ROOT / "renders" / "cine_preview"
        if preview:
            for k, sh in enumerate(shots):
                mid = sf(sh["start"] + sh["duration"] / 2)
                live.render((pdir / f"shot{k + 1}_").as_posix(), kind="images", fmt="PNG", width=960, height=540,
                            start=mid, end=mid, dof=False, motion_blur=False, antialias=False,
                            ambient_occlusion=False, timeout=300)
        if render:
            r = live.render((ROOT / "renders" / "cinematic" / "frame").as_posix(), kind="images", fmt="PNG",
                            width=1920, height=1080, start=0, end=total_f - 1, dof=True, motion_blur=True,
                            antialias=True, ambient_occlusion=False, timeout=3600)
            print("render:", r)


if __name__ == "__main__":
    build("--preview" in sys.argv, "--render" in sys.argv)
