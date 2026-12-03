"""Mux the rendered PNG sequence with the dialogue clips placed exactly as in the SFM session.

    python examples/encode_cinematic.py      # needs SFM running with the session open (reads its sound clips)

Writes renders/out/scout_engineer_720p.mp4 (native render) and ..._1080p_upscaled.mp4 (Lanczos upscale).
Audio is the same WAVs the session plays, mixed with ffmpeg at the clips' start times.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import live  # noqa: E402


def main(frames_dir="cinematic", name="scout_engineer"):
    clips = sorted(live.result(live.run_py("H.call('sound_clips','{}')", 10, undo=False)), key=lambda c: c["start"])
    snd = live.sfm_game_dir() / "usermod" / "sound"
    out = ROOT / "renders" / "out"
    out.mkdir(parents=True, exist_ok=True)
    inputs, flt = [], []
    for i, c in enumerate(clips, start=1):          # input 0 is the image sequence
        inputs += ["-i", str(snd / c["sound"])]
        ms = int(c["start"] * 1000)
        flt.append(f"[{i}:a]adelay={ms}|{ms}[a{i}]")
    mix = "".join(f"[a{i}]" for i in range(1, len(clips) + 1)) + f"amix=inputs={len(clips)}:normalize=0,apad[aout]"
    frames = len(list((ROOT / "renders" / frames_dir).glob("frame*.png")))
    base = out / f"{name}_720p.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "24", "-i",
                    str(ROOT / "renders" / frames_dir / "frame%06d.png"), *inputs, "-filter_complex",
                    ";".join(flt) + ";" + mix, "-map", "0:v", "-map", "[aout]", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", "17", "-c:a", "aac", "-b:a", "160k", "-t", str(frames / 24), str(base)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(base), "-vf", "scale=1920:1080:flags=lanczos",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-c:a", "copy",
                    str(out / f"{name}_1080p_upscaled.mp4")], check=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0] if a else "cinematic", a[1] if len(a) > 1 else "scout_engineer")
