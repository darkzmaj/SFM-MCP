"""Assemble the five subsystem clips into ONE labeled comparison MP4 for human review (ffmpeg + Pillow only, no SFM).

    python examples/compare_video.py            # -> renders/clips/subsystem_review.mp4

Every section gets a 2.5 s title card (what to look for) and a persistent banner with the section name, so you can tell what
you are judging. Clips are conformed to 1280x720, 24 fps, stereo 44.1 kHz AAC (silent where a clip has no audio).
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CLIPS = ROOT / "renders" / "clips"
OUT = CLIPS / "subsystem_review.mp4"
W, H, FPS = 1280, 720, 24
FONT = "C:/Windows/Fonts/arial.ttf"
FONT_B = "C:/Windows/Fonts/arialbd.ttf"

# (section, file, "look for" text)
SECTIONS = [
    ("1  BODY ACTING", "clip1_body.mp4",
     ["Scout (left of frame, red) and Engineer (blue) in clean standing poses, no gameplay idle.",
      "Look for: different stances (Scout hip-shot and cocky, Engineer grounded), weight shifts,",
      "shoulders/torso following the arm, anticipation before gestures, readable hand gestures."]),
    ("2  EYES", "clip2_eyes.mp4",
     ["Scout close-up. Gaze shifts to targets, head follows a few frames after the eyes.",
      "Look for: centred iris at rest (not a downward stare), lids following gaze, natural blinks, no dead stare."]),
    ("3a EXPRESSIONS: SCOUT", "clip3_face_scout.mp4",
     ["Neutral > happy > angry > confused > surprised, ~1 s each.", "Look for: does each one read on its own?"]),
    ("3b EXPRESSIONS: ENGINEER", "clip3_face_engineer.mp4",
     ["Same five. His eyes and brows are hidden behind goggles: no eye/brow controls exist.",
      "Look for: is CONFUSED readable now (mouth corners, jaw, head tilt)?"]),
    ("4a LIP SYNC: SCOUT (sound on)", "clip4_lip_scout.mp4",
     ["Look for: mouth closes on b/m/p, shapes flow into each other, jaw and lips match the words."]),
    ("4b LIP SYNC: ENGINEER (sound on)", "clip4_lip_engineer.mp4",
     ["Look for: same checks; compare with Scout. Voices are neutral synthetic TTS (placeholder acting)."]),
    ("5  SOUND DESIGN (sound on)", "clip5_sound.mp4",
     ["Footsteps on foot landings, cloth rustle before gestures, wind ambience, dialogue line.",
      "Look for: do the steps line up with the feet touching down?"]),
]


def font(sz, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT, sz)


def title_card(path, title, lines):
    im = Image.new("RGB", (W, H), (18, 20, 26))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 14, H), fill=(255, 176, 0))
    d.text((70, 210), title, font=font(54, True), fill=(255, 255, 255))
    for i, ln in enumerate(lines):
        d.text((72, 300 + i * 40), ln, font=font(26), fill=(200, 205, 215))
    im.save(path)


def banner(path, text):
    im = Image.new("RGBA", (W, 54), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 54), fill=(0, 0, 0, 150))
    d.text((18, 9), text, font=font(30, True), fill=(255, 255, 255, 255))
    im.save(path)


def run(cmd):
    subprocess.run(cmd, check=True)


def has_audio(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout
    return bool(out.strip())


def main():
    tmp = Path(tempfile.mkdtemp())
    parts = []
    for i, (title, fn, lines) in enumerate(SECTIONS):
        src = CLIPS / fn
        if not src.is_file():
            print("missing", src)
            continue
        card_png, bn = tmp / f"card{i}.png", tmp / f"banner{i}.png"
        title_card(card_png, title, lines)
        banner(bn, title)
        card = tmp / f"card{i}.mp4"
        run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", "3.5", "-i", str(card_png),
             "-f", "lavfi", "-t", "3.5", "-i", "anullsrc=r=44100:cl=stereo", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-shortest", str(card)])
        body = tmp / f"body{i}.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-i", str(bn)]
        if not has_audio(src):
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
            amap = ["-map", "2:a", "-shortest"]
        else:
            amap = ["-map", "0:a"]
        cmd += ["-filter_complex", f"[0:v]scale={W}:{H},fps={FPS}[v];[v][1:v]overlay=0:0[o]", "-map", "[o]", *amap,
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-ar", "44100", "-ac", "2", "-c:a", "aac", str(body)]
        run(cmd)
        # a 0.5 s hold of the first frame is not needed; just play the clip, then a 1 s pause before the next card
        parts += [card, body]
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(OUT)])
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(OUT)],
                         capture_output=True, text=True).stdout.strip()
    print(OUT, dur, "s")


if __name__ == "__main__":
    sys.exit(main())
