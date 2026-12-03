#!/usr/bin/env python3
"""Mechanical measurements for a reference video the user supplies locally.

This script does NOT interpret footage. It records facts that FFmpeg can
measure reliably, so a human or agent can then watch the sampled frames and
write observations with timestamps:

  - container and stream metadata (ffprobe)
  - scene-change timestamps (FFmpeg scene score)
  - silence intervals and loudness (silencedetect, EBU R128)
  - sampled still frames at a fixed rate

Output goes to a work directory that must NOT be committed. Only the JSON
report, after review, belongs in the repository (as an analysis report
referenced from catalog.json). Do not upload the source video to this repo.

Requires ffmpeg and ffprobe on PATH.

Example:
    python tools/analyze_reference.py "C:/refs/clip.mp4" --out reference-work/clip
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCHEMA = "sfm-reference-analysis/1"
LIMITATIONS = [
    "Mechanical measurements only. No visual or audio interpretation is made here.",
    "Scene-change detection depends on the threshold; cuts inside low-contrast shots can be missed.",
    "Silence detection reports quiet intervals, not speech, music or sound-effect content.",
    "Frames are sampled at a fixed rate; movements shorter than one sample interval are not captured.",
    "Loudness covers the whole file and cannot separate dialogue from music or effects.",
]


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        sys.exit(f"error: {tool} not found on PATH. Install FFmpeg (https://ffmpeg.org) and retry.")
    return path


def probe(ffprobe: str, src: Path) -> dict:
    proc = _run([ffprobe, "-v", "error", "-print_format", "json",
                 "-show_format", "-show_streams", str(src)])
    if proc.returncode != 0:
        sys.exit(f"ffprobe failed: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    streams = []
    for s in data.get("streams", []):
        entry = {"type": s.get("codec_type"), "codec": s.get("codec_name")}
        if s.get("codec_type") == "video":
            entry.update(width=s.get("width"), height=s.get("height"),
                         avg_frame_rate=s.get("avg_frame_rate"))
        if s.get("codec_type") == "audio":
            entry.update(sample_rate=s.get("sample_rate"), channels=s.get("channels"))
        streams.append(entry)
    fmt = data.get("format", {})
    return {
        "duration_seconds": float(fmt["duration"]) if "duration" in fmt else None,
        "format": fmt.get("format_name"),
        "streams": streams,
    }


def scene_changes(ffmpeg: str, src: Path, threshold: float) -> list[float]:
    proc = _run([ffmpeg, "-hide_banner", "-nostats", "-i", str(src), "-an",
                 "-vf", f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"])
    if proc.returncode != 0:
        sys.exit(f"scene detection failed: {proc.stderr[-500:]}")
    return [round(float(t), 3) for t in re.findall(r"pts_time:([0-9.]+)", proc.stderr)]


def silences(ffmpeg: str, src: Path, noise_db: float, min_dur: float) -> list[dict]:
    proc = _run([ffmpeg, "-hide_banner", "-nostats", "-i", str(src), "-vn",
                 "-af", f"silencedetect=noise={noise_db}dB:d={min_dur}", "-f", "null", "-"])
    if proc.returncode != 0:
        return []  # file without audio: report no silences rather than failing
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", proc.stderr)]
    ends = [(float(e), float(d)) for e, d in
            re.findall(r"silence_end: ([0-9.]+) \| silence_duration: ([0-9.]+)", proc.stderr)]
    out = []
    for i, start in enumerate(starts):
        if i < len(ends):
            end, dur = ends[i]
            out.append({"start": round(start, 3), "end": round(end, 3), "duration": round(dur, 3)})
        else:  # silence runs to end of file
            out.append({"start": round(start, 3), "end": None, "duration": None})
    return out


def loudness(ffmpeg: str, src: Path) -> dict | None:
    proc = _run([ffmpeg, "-hide_banner", "-nostats", "-i", str(src), "-vn",
                 "-af", "ebur128=peak=true", "-f", "null", "-"])
    if proc.returncode != 0:
        return None
    # The summary block is the last occurrence of these labels.
    integrated = re.findall(r"I:\s+(-?[0-9.]+) LUFS", proc.stderr)
    lra = re.findall(r"LRA:\s+([0-9.]+) LU", proc.stderr)
    peak = re.findall(r"Peak:\s+(-?[0-9.]+) dBFS", proc.stderr)
    if not integrated:
        return None
    return {
        "integrated_lufs": float(integrated[-1]),
        "loudness_range_lu": float(lra[-1]) if lra else None,
        "true_peak_dbfs": float(peak[-1]) if peak else None,
    }


def sample_frames(ffmpeg: str, src: Path, out_dir: Path, fps: float, max_frames: int) -> int:
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    proc = _run([ffmpeg, "-hide_banner", "-nostats", "-y", "-i", str(src),
                 "-vf", f"fps={fps},scale=640:-2", "-frames:v", str(max_frames),
                 "-q:v", "4", str(frames_dir / "%06d.jpg")])
    if proc.returncode != 0:
        sys.exit(f"frame sampling failed: {proc.stderr[-500:]}")
    return len(list(frames_dir.glob("*.jpg")))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path, help="local video file you have the right to analyse")
    parser.add_argument("--out", type=Path, required=True, help="work directory (do not commit)")
    parser.add_argument("--fps", type=float, default=1.0, help="frame sampling rate (default 1)")
    parser.add_argument("--max-frames", type=int, default=900, help="cap on sampled frames")
    parser.add_argument("--scene-threshold", type=float, default=0.3, help="scene score threshold 0-1")
    parser.add_argument("--silence-db", type=float, default=-35.0, help="silence noise floor in dB")
    parser.add_argument("--silence-min", type=float, default=0.4, help="minimum silence length in seconds")
    parser.add_argument("--video-id", help="catalog video_id, recorded in the report if given")
    parser.add_argument("--no-frames", action="store_true", help="skip frame sampling")
    args = parser.parse_args(argv)

    src = args.video
    if not src.is_file():
        sys.exit(f"error: {src} is not a file")
    ffmpeg, ffprobe = _require("ffmpeg"), _require("ffprobe")
    args.out.mkdir(parents=True, exist_ok=True)

    report: dict = {
        "schema": SCHEMA,
        "video_id": args.video_id,
        "source_file": src.name,
        "source_sha256": sha256(src),
        "probe": probe(ffprobe, src),
        "scene_changes": scene_changes(ffmpeg, src, args.scene_threshold),
        "silences": silences(ffmpeg, src, args.silence_db, args.silence_min),
        "loudness": loudness(ffmpeg, src),
        "frames": {"sampled": 0, "fps": args.fps, "dir": None},
        "parameters": {
            "scene_threshold": args.scene_threshold,
            "silence_db": args.silence_db,
            "silence_min_seconds": args.silence_min,
        },
        "mechanical_measurements_only": True,
        "footage_inspected": False,
        "audio_inspected": False,
        "limitations": LIMITATIONS,
    }
    if not args.no_frames:
        count = sample_frames(ffmpeg, src, args.out, args.fps, args.max_frames)
        report["frames"] = {"sampled": count, "fps": args.fps, "dir": str(args.out / "frames")}

    report_path = args.out / "report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {report_path}")
    print(f"  duration={report['probe']['duration_seconds']}s scene_changes={len(report['scene_changes'])} "
          f"silences={len(report['silences'])} frames={report['frames']['sampled']}")
    print("  NOTE: these are mechanical measurements. Watch the frames and record observations before "
          "setting footage_inspected or audio_inspected to true.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
