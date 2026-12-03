"""Dialogue synthesis with licensed Piper voices and scheduling of lines on a timeline.

Voices (see docs/VOICES.md for the license of each): public-domain / CC0 LibriVox-derived Piper models, run through
`sfm_mcp/tts_piper.py` inside the isolated `.tts-venv` (piper-tts is GPL-3.0 and is not linked into this package).
No voice here imitates a real person or a game character's voice actor.
"""

from __future__ import annotations

import json
import os
import subprocess
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import PKG, data_root

ROOT = data_root()
TTS_PY = ROOT / ".tts-venv" / "Scripts" / "python.exe"
TTS_TOOL = PKG / "tts_piper.py"
VOICE_DIR = ROOT / "voices"

# personality -> voice + delivery. speed >1 faster; noise = expressiveness; noise_w = rhythm variation.
VOICES = {
    "scout": {"voice": "en_US-bryce-medium", "speed": 1.12, "noise": 0.78, "noise_w": 0.9},      # highest voice (F0 ~139 Hz), quick
    "engineer": {"voice": "en_US-norman-medium", "speed": 0.93, "noise": 0.6, "noise_w": 0.7},   # deepest voice (F0 ~96 Hz), slow
}


@dataclass
class Line:
    speaker: str
    text: str
    gap_before: float = 0.25            # seconds of silence before the line starts (after the previous ends)
    speed: float | None = None          # per-line override (e.g. a rushed or drawled line)
    noise: float | None = None
    noise_w: float | None = None        # rhythm variation override
    pause: float | None = None          # silence after each sentence (seconds)
    emotion: str = "neutral"
    start: float = 0.0                  # filled by schedule()
    duration: float = 0.0
    wav: Path | None = None
    events: list[dict[str, Any]] = field(default_factory=list)


def synth(line: Line, out_dir: Path, index: int) -> Line:
    out_dir.mkdir(parents=True, exist_ok=True)
    v = VOICES[line.speaker]
    wav, js = out_dir / f"line{index}_{line.speaker}.wav", out_dir / f"line{index}_{line.speaker}.json"
    cmd = [str(TTS_PY), str(TTS_TOOL), "--voice", str(VOICE_DIR / f"{v['voice']}.onnx"), "--text", line.text,
           "--wav", str(wav), "--json", str(js), "--speed", str(line.speed or v["speed"]),
           "--noise", str(line.noise or v["noise"]), "--noise-w", str(line.noise_w or v["noise_w"])]
    if line.pause is not None:
        cmd += ["--pause", str(line.pause)]
    subprocess.run(cmd, check=True, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    data = json.loads(js.read_text(encoding="utf-8"))
    line.wav, line.duration, line.events = wav, float(data["duration"]), data["events"]
    return line


def load(line: Line, out_dir: Path, index: int) -> Line:
    """Reuse an already synthesised line (same naming as synth) without running the TTS again."""
    wav, js = out_dir / f"line{index}_{line.speaker}.wav", out_dir / f"line{index}_{line.speaker}.json"
    data = json.loads(js.read_text(encoding="utf-8"))
    line.wav, line.duration, line.events = wav, float(data["duration"]), data["events"]
    return line


def trim_silence(line: Line) -> float:
    """Seconds of leading silence in the line's audio (before the first non-pause phoneme)."""
    for e in line.events:
        if e["phoneme"] != "_":
            return float(e["start"])
    return 0.0


def schedule(lines: list[Line], start: float = 0.4) -> float:
    """Place lines back to back (gap_before between them, leading silence trimmed so gaps are what you ask for).
    Returns the end time of the last line."""
    t = start
    for ln in lines:
        lead = trim_silence(ln)
        ln.start = t + ln.gap_before - lead
        t = ln.start + lead + (ln.duration - lead)
    return t


def wav_seconds(path: Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def game_vo(path: str | Path) -> dict:
    """A game voice line with Valve's own lip-sync data (the VDAT chunk TF2 wavs carry: transcript, word and phoneme timings).
    Returns {"wav", "text", "duration", "events"} with events in the same form as the TTS lines (seconds from the line start), so
    Face.speak drives the mouth from the recording's real phonemes. The first vowel of each word is marked stressed (brow/emphasis
    beats); VDAT has no stress field."""
    import re
    import struct
    import wave

    p = Path(path)
    b = p.read_bytes()
    o, vdat = 12, None
    while o + 8 <= len(b):
        cid, sz = struct.unpack_from("<4sI", b, o)
        if cid == b"VDAT":
            vdat = b[o + 8:o + 8 + sz].decode("latin1")
        o += 8 + sz + (sz & 1)
    if vdat is None:
        raise ValueError(f"{p.name} has no VDAT lip-sync chunk")
    with wave.open(str(p)) as w:
        dur = w.getnframes() / w.getframerate()
    text = (re.search(r"PLAINTEXT\s*\{\s*([^}]*)\}", vdat) or [None, ""])[1].strip()
    events = []
    for word in re.finditer(r"WORD\s+\S+\s+[\d.]+\s+[\d.]+\s*\{([^}]*)\}", vdat):
        first = True
        for m in re.finditer(r"^\s*\d+\s+(\S+)\s+([\d.]+)\s+([\d.]+)", word.group(1), re.M):
            ph, t0, t1 = m.group(1), float(m.group(2)), float(m.group(3))
            vowel = ph in {"aa", "ae", "ah", "ao", "aw", "ax", "ay", "eh", "er", "ey", "ih", "iy", "ow", "oy", "uh", "uw"}
            events.append({"phoneme": ph, "start": t0, "duration": t1 - t0, "stress": 1 if (vowel and first) else 0})
            first = first and not vowel
    return {"wav": p, "text": text, "duration": dur, "events": events}


def _onset_offset(wav: Path, thresh: float = 0.04) -> tuple[float, float]:
    """(first, last) time in seconds where the signal envelope exceeds `thresh` of its peak (speech start/end)."""
    import array
    import wave
    with wave.open(str(wav)) as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        return 0.0, len(raw) / (sr * ch * sw)
    a = array.array("h", raw)[::ch]
    win = max(1, sr // 100)
    env = [max(abs(x) for x in a[i:i + win]) for i in range(0, len(a), win)]
    pk = max(env) or 1
    on = [i for i, e in enumerate(env) if e > thresh * pk]
    return (on[0] * win / sr, (on[-1] + 1) * win / sr) if on else (0.0, len(a) / sr)


def recast_vo(new_wav: str | Path, timing_from: str | Path) -> dict:
    """A re-recorded line (same words, other voice: e.g. the FemmeScout pack) lip-synced with the ORIGINAL line's Valve phonemes,
    stretched so the original's speech span maps onto the new recording's speech span (measured from both envelopes)."""
    src = game_vo(timing_from)
    a0, a1 = _onset_offset(Path(timing_from))
    b0, b1 = _onset_offset(Path(new_wav))
    k = (b1 - b0) / max(1e-3, a1 - a0)
    ev = [dict(e, start=b0 + (e["start"] - a0) * k, duration=e["duration"] * k) for e in src["events"]]
    import wave
    with wave.open(str(new_wav)) as w:
        dur = w.getnframes() / w.getframerate()
    return {"wav": Path(new_wav), "text": src["text"], "duration": dur, "events": ev}
