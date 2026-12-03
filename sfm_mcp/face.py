"""Facial animation from the model's OWN control set and preset files (no invented sliders).

Findings that shaped this module (see docs/FACE_AUDIT.md, from rendered audits on the hwm models):
* the `hwm` models expose raw flex controllers (JawV, LipsV, Smile, BrowInV, CloseLid, ...). Many are *bipolar*:
  their neutral value is 0.5, not 0. Presets store absolute values, so blending must be done as deltas from each
  control's default: value = default + sum(weight * (preset_value - default)).
* `blink` is NOT an eyelid control on the Scout (1.0 widens the eyes); lids close with `CloseLid` (stereo).
* Engineer's eyes are behind goggles: no lids, eyes or brow controls exist, so he gets mouth/jaw/cheek/nose
  animation only. Nothing here invents controls a model lacks; missing ones are reported.
* phoneme presets (`p_aa`, `p_b`, ...) and emotion presets ship with the install and are the authoritative shapes.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any

Curve = list[tuple[float, float]]

# emotion name -> [(preset, weight, region)], region 'upper' presets keep acting while the mouth is busy speaking
EMOTIONS: dict[str, list[tuple[str, float]]] = {
    "neutral": [],
    "happy": [("happySmallUpper", 1.0), ("happySmall", 0.9)],
    "smile": [("happySmallUpper", 0.6), ("happySmall", 0.55)],
    "laugh": [("happyBigUpper", 1.0), ("happyBig", 0.9)],
    "angry": [("madUpper", 1.0), ("mad", 0.8)],
    "surprised": [("scaredUpper", 0.9), ("scared", 0.35)],
    "confused": [("painSmallUpper", 0.55), ("madUpper", 0.25), ("painSmall", 0.15)],
    "worried": [("painSmallUpper", 0.8), ("scared", 0.2), ("painSmall", 0.25)],
    "sad": [("painSmallUpper", 1.0), ("painSmall", 0.6)],
    "strain": [("painBigUpper", 1.0), ("painBig", 0.7)],          # effort / stretching / groaning
    "terror": [("scaredUpper", 1.0), ("scared", 1.0)],            # panic (mouth open wide)
    # battle scream: Demoman's own presets (missing presets are skipped for other classes)
    "scream": [("screamingUpper", 1.0), ("openJaw", 0.85), ("madUpper", 0.4), ("scaredUpper", 0.3)],
}

# Calibrated eye model (see sfm_mcp/rigs/<class>_eyes.json). The control default 0.5 for eyes_updown is NOT a centred gaze.
DEFAULT_EYE_CAL = {"neutral": {"eyes_rightleft": 0.5, "eyes_updown": 0.43}, "rightleft_per_deg_left": -0.0051,
                   "updown_per_deg_down": 0.0068, "updown_per_deg_up": -0.0045,
                   "limits": {"yaw_deg": 32, "down_deg": 24, "up_deg": 14}, "lid_follow": {"per_deg_down": 0.004, "per_deg_up": -0.003}}

# Per-class additions to the preset-driven emotions: {class: {emotion: {control: (delta from default, L weight, R weight)}}}.
# Why: the Engineer's goggles hide his eyes/brows, so the shared presets read as a grimace (happy = teeth, confused = neutral).
# Values found by rendering (docs/SUBSYSTEM_REVIEW.md); they only use controls the Engineer really has.
CLASS_EXTRAS: dict[str, dict[str, dict[str, tuple[float, float, float]]]] = {
    "engineer": {
        "happy": {"Smile": (0.55, 1.0, 1.0), "CheekV": (0.35, 1.0, 1.0), "Dimple": (0.3, 1.0, 1.0)},
        "smile": {"Smile": (0.30, 1.0, 1.0), "CheekV": (0.15, 1.0, 1.0)},
        "laugh": {"Smile": (0.7, 1.0, 1.0), "CheekV": (0.5, 1.0, 1.0)},
        # found by rendering candidates in close-up (tools/engineer_confused.py): an asymmetric smirk/frown with pursed lips and the
        # jaw pushed to one side reads as "unsure"; it needs the head tilt from the clip to read at a glance
        "confused": {"Frown": (1.0, 0.0, 1.0), "Smile": (0.95, 1.0, 0.0), "LipCnrTwst": (1.0, 1.0, 0.0), "PuckerLipUp": (0.5, 1.0, 1.0),
                     "PuckerLipLo": (0.5, 1.0, 1.0), "JawH": (0.38, 1.0, 1.0), "CheekV": (0.5, 1.0, 0.0), "NoseV": (-0.3, 0.0, 1.0)},
        "surprised": {"JawV": (0.18, 1.0, 1.0)},
    }}

# Phoneme names the TTS side may produce -> the preset to use when the exact `p_x` is absent
PHONE_FALLBACK = {"k": "g", "ng": "nx", "aw": "ao", "ay": "aa", "oy": "ow", "zh": "sh", "ax": "ah", "hh": "hh",
                  "ae": "ae", "eh": "eh", "ih": "ih", "uh": "uh", "uw": "uw", "iy": "iy", "ow": "ow", "ao": "ao",
                  "aa": "aa", "er": "er", "ey": "ey", "jh": "jh", "ch": "ch", "dh": "dh", "th": "th", "sh": "sh",
                  "b": "b", "d": "d", "f": "f", "g": "g", "l": "l", "m": "m", "n": "n", "p": "p", "r": "r", "s": "s",
                  "t": "t", "v": "v", "w": "w", "y": "y", "z": "z"}
CLOSURE = {"b", "m", "p"}            # lips must fully close here
VOWELS = {"aa", "ae", "ah", "ao", "aw", "ax", "ay", "eh", "er", "ey", "ih", "iy", "ow", "oy", "uh", "uw"}


@dataclass
class FaceRig:
    """What a specific model can do. Build from `tools/face_audit.py` controls.json + the class's .pre files."""
    cls: str
    controls: dict[str, float]                       # name -> default value
    emotion: dict[str, dict[str, tuple[float, float]]] = field(default_factory=dict)
    phoneme: dict[str, dict[str, tuple[float, float]]] = field(default_factory=dict)
    viseme: dict[str, dict[str, tuple[float, float]]] = field(default_factory=dict)
    eye_cal: dict = field(default_factory=lambda: dict(DEFAULT_EYE_CAL))

    @property
    def can_blink(self) -> bool: return "CloseLid" in self.controls
    @property
    def can_look(self) -> bool: return "eyes_rightleft" in self.controls and "eyes_updown" in self.controls
    @property
    def has_brows(self) -> bool: return "BrowInV" in self.controls and self.cls != "engineer"

    def preset_for(self, ph: str) -> dict[str, tuple[float, float]] | None:
        for name in (f"p_{ph}", f"p_{PHONE_FALLBACK.get(ph, ph)}"):
            if name in self.phoneme:
                return self.phoneme[name]
        return self.viseme.get(ph.upper())


def _sample(pts: Curve, f: float) -> float:
    if not pts or f <= pts[0][0]:
        return pts[0][1] if pts else 0.0
    for (f0, v0), (f1, v1) in zip(pts, pts[1:]):
        if f0 <= f <= f1:
            return v0 if f1 == f0 else v0 + (v1 - v0) * (f - f0) / (f1 - f0)
    return pts[-1][1]


class Face:
    def __init__(self, rig: FaceRig, total_frames: int, fps: float = 24.0, seed: int = 1):
        self.rig, self.n, self.fps, self.rng = rig, total_frames, fps, random.Random(seed)
        self.seed_phase = seed * 1.7
        self.closure: list = []                                  # bilabial closure weight curves (b/m/p): lips must meet
        self.extra: list = []                                    # class-specific emotion additions (see CLASS_EXTRAS)
        self.emo: list[tuple[str, Curve, float]] = []          # (preset, weight-curve, speaking_scale)
        self.speech: list[tuple[dict, Curve]] = []              # (preset, weight-curve)
        self.speaking: Curve = []                               # 0/1 curve: lower-face emotion ducks while speaking
        self.direct: dict[str, Curve] = {}                      # control -> delta-from-default curve
        self.blink_pts: Curve = []
        self.gaze: list[tuple[float, float, float]] = []        # (frame, yaw, pitch) of the eyes

    # --- emotions -------------------------------------------------------------------
    def emotion(self, name: str, start: float, rise: float = 8, hold: float = 40, fall: float = 10, weight: float = 1.0) -> None:
        if name not in EMOTIONS:
            raise ValueError(f"unknown emotion {name!r}; have {sorted(EMOTIONS)}")
        for preset, w in EMOTIONS[name]:
            if preset not in self.rig.emotion:
                continue
            curve = [(start, 0.0), (start + rise, w * weight), (start + rise + hold, w * weight),
                     (start + rise + hold + fall, 0.0)]
            self.emo.append((preset, curve, 0.3 if not preset.endswith("Upper") else 1.0))
        self._extras(name, start, rise, hold, fall, weight)

    def _extras(self, name: str, start: float, rise: float, hold: float, fall: float, weight: float) -> None:
        for ctl, (d, wl, wr) in CLASS_EXTRAS.get(self.rig.cls, {}).get(name, {}).items():
            if ctl in self.rig.controls:
                curve = [(start, 0.0), (start + rise, 1.0), (start + rise + hold, 1.0), (start + rise + hold + fall, 0.0)]
                self.extra.append((ctl, d * weight, wl, wr, curve))

    def arc(self, keys: list[tuple[float, str, float]], blend: float = 12) -> None:
        """An emotional through-line instead of isolated presets: keys = [(frame, emotion, weight), ...] in time order.
        Each emotion rises over `blend` frames from its frame and fades out over the same `blend` frames that the next one
        rises in, so feelings cross-fade (and the face never snaps back to neutral between them). 'neutral' = let go."""
        for i, (f, name, w) in enumerate(keys):
            end = keys[i + 1][0] if i + 1 < len(keys) else self.n + blend
            if name != "neutral":
                self.emotion(name, f, blend, max(0.0, end - f - blend), blend, w)

    def brow(self, start: float, amount: float, rise: float = 4, hold: float = 10, fall: float = 8, ctl: str = "BrowInV") -> None:
        """Eyebrow emphasis (raise) if the model has brow controls; amount is a delta from neutral."""
        if not self.rig.has_brows or ctl not in self.rig.controls:
            return
        self.direct.setdefault(ctl, []).extend([(start, 0.0), (start + rise, amount), (start + rise + hold, amount), (start + rise + hold + fall, 0.0)])

    # --- speech -----------------------------------------------------------------------
    def speak(self, events: list[dict[str, Any]], offset_frames: float, articulation: float = 0.9, emphasis: float = 1.0,
              lead: float = 3.0) -> None:
        """events: [{"phoneme": 'aa', "start": s, "duration": d, "stress": 0|1|2}] in seconds from the line start.
        `lead` = frames the mouth is keyed EARLIER than the phoneme onset: the audio-vs-mouth cross-correlation (sfm_mcp.qa)
        showed shapes landing 3-5 frames late without it, and viewers read mouths that lead sound as in sync."""
        offset_frames = offset_frames - lead
        t_first = t_last = None
        for e in events:
            ph = e["phoneme"]
            if ph in ("_", "sil", "pau", ""):
                continue
            preset = self.rig.preset_for(ph)
            if not preset:
                continue
            f0 = offset_frames + e["start"] * self.fps
            f1 = f0 + max(2.0, e["duration"] * self.fps)
            stress = 1.0 + 0.25 * (1 if e.get("stress") else 0) * emphasis
            peak = min(1.0, articulation * stress)
            if ph in CLOSURE:
                curve = [(f0 - 1.5, 0.0), (f0, peak), (f1 - 0.5, peak), (f1 + 1.5, 0.0)]   # closes ON the onset
            elif ph in VOWELS:
                rise = max(1.5, (f1 - f0) * 0.35)
                curve = [(f0 - 2.0, 0.0), (f0 + rise, peak), (f1 - 1.0, peak * 0.85), (f1 + 2.5, 0.0)]
            else:
                curve = [(f0 - 1.5, 0.0), (f0 + 1.0, peak * 0.9), (f1 - 0.5, peak * 0.7), (f1 + 2.0, 0.0)]
            self.speech.append((preset, curve))
            if ph in CLOSURE:
                self.closure.append(curve)
            t_first = f0 if t_first is None else min(t_first, f0)
            t_last = f1 if t_last is None else max(t_last, f1)
        if t_first is not None:
            self.speaking += [(t_first - 6, 0.0), (t_first - 2, 1.0), (t_last + 2, 1.0), (t_last + 8, 0.0)]

    # --- eyes & blinks ------------------------------------------------------------------
    def blink(self, f: float, strength: float = 1.0) -> None:
        if not self.rig.can_blink:
            return
        # fast close (about 2 frames), brief hold, slower open (about 4 frames): the asymmetric shape of a real blink
        self.blink_pts += [(f - 0.5, 0.0), (f + 1.5, strength), (f + 2.0, strength), (f + 6.0, 0.0)]

    def auto_blinks(self, start: float, end: float, avg_gap_s: float = 3.6, at: list[float] | None = None) -> None:
        """Blinks at gaze shifts/line ends (`at`) plus irregular spontaneous ones (about every `avg_gap_s`)."""
        times = list(at or [])
        t = start + self.rng.uniform(0.4, 1.0) * avg_gap_s * self.fps
        while t < end - 8:
            times.append(t)
            if self.rng.random() < 0.15:
                times.append(t + 9)                       # occasional double blink
            t += self.rng.uniform(0.6, 1.4) * avg_gap_s * self.fps
        for f in sorted(times):
            self.blink(f)

    def look(self, f: float, yaw: float, pitch: float) -> None:
        """Eye direction key (degrees; yaw + = character's left, pitch + = down). Eyes lead the head."""
        self.gaze.append((f, yaw, pitch))

    # --- compile -------------------------------------------------------------------------
    def _speech_track(self, frames, ctl_names, smooth: float = 0.5) -> dict[int, dict[str, tuple[float, float, float]]]:
        """Per-frame speech deltas {frame: {control: (delta, left, right)}}, coarticulated.

        Overlapping phoneme weights are normalised (jaw/lips never double-open), then each control's value is smoothed with
        a 3-tap filter so shapes flow into each other instead of popping. Bilabial closures are exempt (they must snap shut
        on the onset)."""
        rig = self.rig
        raw: dict[int, dict[str, list[float]]] = {}
        for f in frames:
            sw = [(p, max(0.0, _sample(c, f))) for p, c in self.speech]
            sw = [(p, w) for p, w in sw if w > 1e-4]
            if not sw:
                continue
            tot = sum(w for _, w in sw)
            norm = 1.0 / tot if tot > 1.0 else 1.0
            row: dict[str, list[float]] = {}
            for preset, w in sw:
                for ctl, (v, bal) in preset.items():
                    if ctl not in ctl_names:
                        continue
                    d = (v - rig.controls[ctl]) * w * norm
                    acc = row.setdefault(ctl, [0.0, 0.0, 0.0])
                    acc[0] += d
                    acc[1] += d * min(1.0, 2 * (1 - bal))
                    acc[2] += d * min(1.0, 2 * bal)
            raw[f] = row
        out: dict[int, dict[str, tuple[float, float, float]]] = {}
        k = smooth
        for f in frames:
            neigh = [raw.get(f - 1, {}), raw.get(f, {}), raw.get(f + 1, {})]
            ctls = set().union(*[n.keys() for n in neigh])
            row = {}
            for ctl in ctls:
                vals = [n.get(ctl, [0.0, 0.0, 0.0]) for n in neigh]
                row[ctl] = tuple(vals[1][i] * (1 - k) + (vals[0][i] + vals[2][i]) * k / 2 for i in range(3))
            if row:
                out[f] = row
        return out

    def curves(self, f0: int = 0, f1: int | None = None) -> dict[str, Curve]:
        f1 = self.n - 1 if f1 is None else f1
        rig = self.rig
        frames = range(f0, f1 + 1)
        out: dict[str, Curve] = {}
        ctl_names = set(rig.controls)
        speech = self._speech_track(frames, ctl_names)
        for f in frames:
            speak_w = _sample(sorted(self.speaking), f) if self.speaking else 0.0
            clo = min(1.0, max([0.0] + [_sample(c, f) for c in self.closure]))      # 1 = lips must be shut on this frame
            delta: dict[str, float] = {}
            side_delta: dict[str, tuple[float, float]] = {}
            for ctl, (d, l_, r_) in speech.get(f, {}).items():
                delta[ctl] = delta.get(ctl, 0.0) + d
                s0 = side_delta.get(ctl, (0.0, 0.0))
                side_delta[ctl] = (s0[0] + l_, s0[1] + r_)
            # emotions: lower-face presets duck while speaking so they cannot fight the phonemes
            for preset, curve, duck in self.emo:
                w = max(0.0, _sample(curve, f))
                if w < 1e-4:
                    continue
                w *= (1 - speak_w * (1 - duck)) * (1 - clo if not preset.endswith("Upper") else 1.0)
                for ctl, (v, bal) in rig.emotion[preset].items():
                    if ctl not in ctl_names:
                        continue
                    d = (v - rig.controls[ctl]) * w
                    delta[ctl] = delta.get(ctl, 0.0) + d
                    l_, r_ = side_delta.get(ctl, (0.0, 0.0))
                    side_delta[ctl] = (l_ + d * min(1.0, 2 * (1 - bal)), r_ + d * min(1.0, 2 * bal))
            for ctl, d, wl, wr, curve in self.extra:
                w = _sample(curve, f) * (1 - clo)
                if w > 1e-4 and ctl in rig.controls:
                    delta[ctl] = delta.get(ctl, 0.0) + d * w
                    s0 = side_delta.get(ctl, (0.0, 0.0))
                    side_delta[ctl] = (s0[0] + d * w * wl, s0[1] + d * w * wr)
            if clo > 1e-3 and "ZipLips" in rig.controls:                 # Scout has a lip-press control: use it for b/m/p
                zd = 0.55 * clo
                delta["ZipLips"] = delta.get("ZipLips", 0.0) + zd
                s0 = side_delta.get("ZipLips", (0.0, 0.0))
                side_delta["ZipLips"] = (s0[0] + zd, s0[1] + zd)
            for ctl, pts in self.direct.items():
                d = _sample(sorted(pts), f)
                delta[ctl] = delta.get(ctl, 0.0) + d
                side_delta[ctl] = (side_delta.get(ctl, (0, 0))[0] + d, side_delta.get(ctl, (0, 0))[1] + d)
            if rig.can_blink and self.blink_pts:
                b = _sample(sorted(self.blink_pts), f)
                if b > 0:
                    d = (1.0 - rig.controls["CloseLid"]) * b
                    delta["CloseLid"] = delta.get("CloseLid", 0.0) + d
                    side_delta["CloseLid"] = (side_delta.get("CloseLid", (0, 0))[0] + d, side_delta.get("CloseLid", (0, 0))[1] + d)
            if rig.can_look and self.gaze:
                cal = rig.eye_cal
                g = sorted(self.gaze)
                # fixation micro-movement: tiny smooth drift (about +-0.7 deg) so the gaze is never a dead, frozen stare
                jy = 0.7 * math.sin(f * 0.61 + self.seed_phase) * math.sin(f * 0.173 + 1.3)
                jp = 0.5 * math.sin(f * 0.47 + 2.1 + self.seed_phase) * math.sin(f * 0.211)
                yaw = max(-cal["limits"]["yaw_deg"], min(cal["limits"]["yaw_deg"], _smooth(g, f, 1) + jy))
                pit = _smooth(g, f, 2) + jp
                pit = max(-cal["limits"]["up_deg"], min(cal["limits"]["down_deg"], pit))
                n_lr, n_ud = cal["neutral"]["eyes_rightleft"], cal["neutral"]["eyes_updown"]
                lr = n_lr + yaw * cal["rightleft_per_deg_left"]
                ud = n_ud + (pit * cal["updown_per_deg_down"] if pit >= 0 else -pit * cal["updown_per_deg_up"])
                # CALIBRATED eyes: neutral is NOT the control default (eyes_updown 0.5 stares downward)
                delta["eyes_rightleft"] = lr - rig.controls["eyes_rightleft"]
                delta["eyes_updown"] = ud - rig.controls["eyes_updown"]
                side_delta["eyes_rightleft"] = (delta["eyes_rightleft"],) * 2
                side_delta["eyes_updown"] = (delta["eyes_updown"],) * 2
                if rig.can_blink:                              # lids follow vertical gaze (down = lids lower)
                    lf = pit * (cal["lid_follow"]["per_deg_down"] if pit >= 0 else -cal["lid_follow"]["per_deg_up"])
                    delta["CloseLid"] = delta.get("CloseLid", 0.0) + lf
                    s0 = side_delta.get("CloseLid", (0.0, 0.0))
                    side_delta["CloseLid"] = (s0[0] + lf, s0[1] + lf)
            for ctl, d in delta.items():
                base = rig.controls[ctl]
                stereo = ctl in _STEREO_HINT
                if stereo and ctl in side_delta:
                    l_, r_ = side_delta[ctl]
                    out.setdefault(ctl + "#L", []).append((f, round(max(0.0, min(1.0, base + l_)), 4)))
                    out.setdefault(ctl + "#R", []).append((f, round(max(0.0, min(1.0, base + r_)), 4)))
                else:
                    out.setdefault(ctl, []).append((f, round(max(0.0, min(1.0, base + d)), 4)))
        return out


# Stereo controls (left/right channels) on the hwm models, from the audit; others are mono.
_STEREO_HINT = {"CloseLid", "InnerSquint", "OuterSquint", "BrowInV", "BrowOutV", "Frown", "NoseV", "NostrilFlare", "CheekV",
                "CheekH", "LipsV", "LipUpV", "LipLoV", "Smile", "Platysmus", "FoldLipUp", "FoldLipLo", "PuckerLipUp",
                "PuckerLipLo", "LipCnrTwst", "Dimple", "PuffLipUp", "PuffLipLo", "ScalpD", "ZipLips"}


def _smooth(keys: list[tuple[float, float, float]], f: float, idx: int) -> float:
    """Eased gaze interpolation (smoothstep over the last 5 frames before each key: a quick saccade)."""
    if f <= keys[0][0]:
        return keys[0][idx]
    for a, b in zip(keys, keys[1:]):
        if a[0] <= f < b[0]:
            span = min(5.0, b[0] - a[0])
            u = max(0.0, min(1.0, (f - (b[0] - span)) / span)) if span > 0 else 1.0
            u = u * u * (3 - 2 * u)
            return a[idx] + (b[idx] - a[idx]) * u
    return keys[-1][idx]


def load_rig(cls: str, game_dir: str) -> FaceRig:
    """FaceRig for an hwm class from the audited control list (sfm_mcp/rigs/<cls>_hwm_controls.json) and the install's presets."""
    from . import presets

    ctl = json.loads((Path(__file__).parent / "rigs" / f"{cls}_hwm_controls.json").read_text(encoding="utf-8"))
    p = presets.load_class_presets(game_dir, cls)
    rig = FaceRig(cls, {c["name"]: c["default_value"] for c in ctl}, p.get("emotion", {}), p.get("phoneme", {}), p.get("viseme", {}))
    cal = Path(__file__).parent / "rigs" / f"{cls}_eyes.json"
    if cal.is_file():
        rig.eye_cal = json.loads(cal.read_text(encoding="utf-8"))
    return rig
