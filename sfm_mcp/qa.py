"""Objective animation checks that do not need a human eye (they complement, never replace, looking at frames).

* lipsync_report: cross-correlates the audio loudness envelope with the mouth-opening signal that was keyed.
* motion_report: speed/acceleration/jerk statistics and spike detection for sampled joint tracks (e.g. read back
  from SFM with `joints`), plus foot-slide measurement.

Limits: these measure timing and smoothness of DATA. They cannot judge appearance, and the mouth-opening signal is the
keyed curve, not pixels from the render.
"""

from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Any, Sequence

import struct


def audio_envelope(wav_path: str | Path, fps: float = 24.0) -> list[float]:
    """RMS loudness per video frame (0..1) of a 16-bit mono WAV."""
    with wave.open(str(wav_path)) as w:
        sr, n = w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    samples = struct.unpack("<%dh" % n, raw)
    per = max(1, int(sr / fps))
    env = []
    for i in range(0, len(samples) - per + 1, per):
        seg = samples[i:i + per]
        env.append(math.sqrt(sum(s * s for s in seg) / per) / 32768.0)
    m = max(env) or 1.0
    return [e / m for e in env]


def mouth_opening(curves: dict[str, list[tuple[float, float]]], defaults: dict[str, float], f0: int, f1: int) -> list[float]:
    """Mouth-opening signal per frame from keyed controls: jaw drop plus lip separation (deltas from neutral)."""
    sig = []
    for f in range(f0, f1 + 1):
        v = 0.0
        for ctl, w in (("JawV", 1.0), ("JawD", 0.5), ("LipsV", 0.5), ("LipUpV", 0.3), ("LipLoV", 0.3)):
            for key in (ctl, ctl + "#L"):
                pts = curves.get(key)
                if pts:
                    val = next((val for fr, val in pts if fr == f), None)
                    if val is not None:
                        v += w * abs(val - defaults.get(ctl, 0.0))
                    break
        sig.append(v)
    m = max(sig) or 1.0
    return [s / m for s in sig]


def _corr(a: Sequence[float], b: Sequence[float]) -> float:
    n = min(len(a), len(b))
    if n < 3:
        return 0.0
    a, b = a[:n], b[:n]
    ma, mb = sum(a) / n, sum(b) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return num / den if den > 1e-9 else 0.0


def lipsync_report(curves: dict[str, list[tuple[float, float]]], defaults: dict[str, float], wav_path: str | Path,
                   start_s: float, fps: float = 24.0, max_lag: int = 6) -> dict[str, Any]:
    """Best lag (frames; + = mouth lags the audio) and correlation between audio envelope and mouth opening."""
    env = audio_envelope(wav_path, fps)
    f0 = int(round(start_s * fps))
    mouth = mouth_opening(curves, defaults, f0, f0 + len(env) - 1)
    best = max(range(-max_lag, max_lag + 1),
               key=lambda lag: _corr(env[max(0, -lag):], mouth[max(0, lag):]))
    return {"best_lag_frames": best, "correlation": round(_corr(env[max(0, -best):], mouth[max(0, best):]), 3),
            "correlation_at_zero": round(_corr(env, mouth), 3), "frames": len(env)}


def motion_report(track: Sequence[Sequence[float]], fps: float = 24.0, spike_factor: float = 4.0,
                  snap_in: float = 6.0) -> dict[str, Any]:
    """Statistics for a sampled 3D point track (one row per frame): max speed, max |acceleration|, jerk spikes.

    A snap = a single-frame displacement above `snap_in` inches (a hand teleporting). A spike = a frame whose jerk exceeds `spike_factor` times the median nonzero jerk (an abrupt change of acceleration
    reads as a robotic snap)."""
    def d(rows):
        return [tuple((b[i] - a[i]) * fps for i in range(3)) for a, b in zip(rows, rows[1:])]
    vel = d(track)
    acc = d(vel)
    jerk = d(acc)
    mag = lambda v: math.sqrt(sum(c * c for c in v))  # noqa: E731
    j = [mag(x) for x in jerk]
    nz = sorted(x for x in j if x > 1e-6)
    med = nz[len(nz) // 2] if nz else 0.0
    spikes = [i + 3 for i, x in enumerate(j) if med and x > spike_factor * med and x > 50.0]
    steps = [(mag(v) / fps, i + 1) for i, v in enumerate(vel)]
    snaps = [i for st, i in steps if st > snap_in]
    return {"max_frame_step_in": round(max((st for st, _ in steps), default=0.0), 2), "snap_frames": snaps[:20],
            "max_speed": round(max((mag(v) for v in vel), default=0.0), 1),
            "max_accel": round(max((mag(a) for a in acc), default=0.0), 1),
            "median_jerk": round(med, 1), "jerk_spike_frames": spikes[:20], "frames": len(track)}


def foot_slide(track: Sequence[Sequence[float]]) -> dict[str, float]:
    """Max horizontal drift (inches) of a planted foot over the sampled frames, relative to its first position."""
    x0, y0 = track[0][0], track[0][1]
    d = [math.hypot(p[0] - x0, p[1] - y0) for p in track]
    return {"max_drift_in": round(max(d), 2), "mean_drift_in": round(sum(d) / len(d), 2)}


def project(point, cam_pos, cam_target, hfov_deg, aspect=16 / 9):
    """Normalised screen position (x 0..1 left to right, y 0..1 top to bottom) of a world point, or None if behind the camera.
    SFM's camera fov is the HORIZONTAL field of view (found by measurement: a 34 degree lens showed only ~100 in at 168 in)."""
    fwd = _norm3([cam_target[i] - cam_pos[i] for i in range(3)])
    right = _norm3(_cross3(fwd, (0.0, 0.0, 1.0)))
    up = _cross3(right, fwd)
    v = [point[i] - cam_pos[i] for i in range(3)]
    z = sum(v[i] * fwd[i] for i in range(3))
    if z <= 1e-6:
        return None
    t = math.tan(math.radians(hfov_deg) / 2)
    x = sum(v[i] * right[i] for i in range(3)) / (z * t)
    y = sum(v[i] * up[i] for i in range(3)) / (z * t / aspect)
    return (0.5 + 0.5 * x, 0.5 - 0.5 * y)


def _cross3(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm3(a):
    n = math.sqrt(sum(x * x for x in a)) or 1.0
    return tuple(x / n for x in a)


def to_world(local, root_pos, yaw_deg):
    """Character-space point (+X forward, +Y left) to world, for a model placed at root_pos facing yaw_deg."""
    a = math.radians(yaw_deg)
    return (root_pos[0] + local[0] * math.cos(a) - local[1] * math.sin(a), root_pos[1] + local[0] * math.sin(a) + local[1] * math.cos(a),
            root_pos[2] + local[2])


def camera_safe(world_tracks, cams, margin=0.06):
    """Check that tracked points stay inside the frame with a margin. world_tracks = {name: [(x,y,z) per frame]},
    cams = [(pos, target, hfov) per frame] (or one tuple). Returns {name: {'min_x','max_x','min_y','max_y','outside_frames'}}."""
    out = {}
    for name, tr in world_tracks.items():
        xs, ys, bad = [], [], []
        for i, p in enumerate(tr):
            cam = cams[i] if isinstance(cams, list) else cams
            s = project(p, *cam)
            if s is None:
                bad.append(i)
                continue
            xs.append(s[0])
            ys.append(s[1])
            if not (margin <= s[0] <= 1 - margin and margin <= s[1] <= 1 - margin):
                bad.append(i)
        out[name] = {"min_x": round(min(xs), 3), "max_x": round(max(xs), 3), "min_y": round(min(ys), 3), "max_y": round(max(ys), 3),
                     "outside_frames": bad[:15], "n_outside": len(bad)}
    return out
