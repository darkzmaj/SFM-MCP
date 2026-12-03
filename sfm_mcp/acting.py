"""Reusable, parameterised acting skills. Pure Python: they only compute key lists.

Output feeds SFM through `live.perform` (bones, via the verified `animate` layer) and
`live.face` (flex sliders). Frames are shot-relative at the session fps (24).
Bone axes are *character axes*: +X forward, +Y = character's left, +Z up. Rotation
triples are [rx, ry, rz] degrees about those axes (rz = yaw, + turns toward +Y;
ry = pitch, + looks DOWN).

Nothing here is motion-captured or taken from the reference-video library; the
numbers are hand-tuned and were only checked by rendering real SFM frames.
"""

from __future__ import annotations

import math
import random
from typing import Any

Key = dict[str, Any]
Curve = list[tuple[float, float]]

REST_UPPER = [0.05, 0.2, -1.0]   # y sign is for the LEFT arm; flipped for the right
REST_LOWER = [0.3, 0.12, -0.95]


def _y(hand: str) -> float:
    return -1.0 if hand.upper() == "R" else 1.0


def _arm(hand: str, upper, lower) -> dict[str, list[float]]:
    h = hand.upper()
    return {f"bip_upperArm_{h}": list(upper), f"bip_lowerArm_{h}": list(lower)}


def rest_arm(hand: str) -> dict[str, list[float]]:
    s = _y(hand)
    return _arm(hand, [REST_UPPER[0], abs(REST_UPPER[1]) * s, REST_UPPER[2]],
                [REST_LOWER[0], abs(REST_LOWER[1]) * s, REST_LOWER[2]])


def merge(*key_lists: list[Key]) -> list[Key]:
    """Combine key lists: keys on the same frame are merged (later lists win per bone)."""
    by: dict[int, Key] = {}
    for kl in key_lists:
        for k in kl:
            m = by.setdefault(int(k["frame"]), {"frame": int(k["frame"])})
            for part in ("aim", "rotate", "twist", "move"):
                if part in k:
                    m.setdefault(part, {}).update(k[part])
    return [by[f] for f in sorted(by)]


# ---- bone skills --------------------------------------------------------------

def wave(start: int, hand: str = "R", swings: int = 4, period: int = 12, raise_frames: int = 14,
         lower_frames: int = 16, amplitude: float = 1.0) -> list[Key]:
    """Raise the arm, swing the forearm side to side `swings` times, lower back to rest."""
    s = _y(hand)
    h = hand.upper()
    up = [0.2, 0.88 * s, 0.3]
    out_ = [0.1, (0.42 * amplitude) * s, 0.90]
    in_ = [0.1, -0.08 * s, 0.99]
    rest = rest_arm(hand)
    keys = [{"frame": start, "aim": dict(rest)},
            {"frame": start + raise_frames, "aim": {f"bip_upperArm_{h}": up, f"bip_lowerArm_{h}": [0.3, 0.35 * s, 0.5]}}]
    t = start + raise_frames + period // 2
    for i in range(swings * 2):
        keys.append({"frame": t, "aim": {f"bip_upperArm_{h}": up, f"bip_lowerArm_{h}": in_ if i % 2 == 0 else out_}})
        t += period // 2
    keys.append({"frame": t + 2, "aim": {f"bip_upperArm_{h}": [0.1, 0.55 * s, -0.6], f"bip_lowerArm_{h}": [0.3, 0.2 * s, -0.9]}})
    keys.append({"frame": t + lower_frames, "aim": dict(rest)})
    return keys


def point(start: int, direction: list[float], hand: str = "R", raise_frames: int = 10, hold: int = 20,
          lower_frames: int = 12) -> list[Key]:
    """Extend the arm toward `direction` (character axes), hold, return to rest."""
    h = hand.upper()
    d = list(direction)
    rest = rest_arm(hand)
    ext = {f"bip_upperArm_{h}": d, f"bip_lowerArm_{h}": d}
    return [{"frame": start, "aim": dict(rest)},
            {"frame": start + raise_frames, "aim": ext},
            {"frame": start + raise_frames + hold, "aim": ext},
            {"frame": start + raise_frames + hold + lower_frames, "aim": dict(rest)}]


def head_turn(start: int, yaw: float, pitch: float = 0.0, dur: int = 10, hold: int = 0, back: bool = False,
              neck_share: float = 0.4) -> list[Key]:
    """Turn head (and a share of it on the neck) to yaw/pitch degrees, optionally back to neutral."""
    def rot(k):
        return {"bip_head": [0, pitch * k * (1 - neck_share), yaw * (1 - neck_share)],
                "bip_neck": [0, pitch * neck_share, yaw * neck_share]} if k else \
               {"bip_head": [0, 0, 0], "bip_neck": [0, 0, 0]}
    keys = [{"frame": start, "rotate": rot(0)}, {"frame": start + dur, "rotate": rot(1)}]
    end = start + dur + hold
    if hold:
        keys.append({"frame": end, "rotate": rot(1)})
    if back:
        keys.append({"frame": end + dur, "rotate": rot(0)})
    return keys


def nod(start: int, count: int = 2, amp: float = 9.0, period: int = 10) -> list[Key]:
    keys = [{"frame": start, "rotate": {"bip_head": [0, 0, 0]}}]
    t = start
    for _ in range(count):
        keys.append({"frame": t + period // 2, "rotate": {"bip_head": [0, amp, 0]}})
        keys.append({"frame": t + period, "rotate": {"bip_head": [0, -amp * 0.3, 0]}})
        t += period
    keys.append({"frame": t + period // 2, "rotate": {"bip_head": [0, 0, 0]}})
    return keys


def shake(start: int, count: int = 2, amp: float = 14.0, period: int = 12) -> list[Key]:
    keys = [{"frame": start, "rotate": {"bip_head": [0, 0, 0]}}]
    t = start
    for _ in range(count):
        keys.append({"frame": t + period // 4, "rotate": {"bip_head": [0, 0, amp]}})
        keys.append({"frame": t + 3 * period // 4, "rotate": {"bip_head": [0, 0, -amp]}})
        t += period
    keys.append({"frame": t + period // 4, "rotate": {"bip_head": [0, 0, 0]}})
    return keys


def breathing(start: int, end: int, period: int = 72, amp: float = 1.2) -> list[Key]:
    """Slow chest rise/fall on the spine; layered over whatever idle animation is baked."""
    keys, t, up = [{"frame": start, "rotate": {"bip_spine_2": [0, 0, 0]}}], start, True
    while t + period // 2 < end:
        t += period // 2
        keys.append({"frame": t, "rotate": {"bip_spine_2": [0, -amp if up else amp * 0.2, 0]}})
        up = not up
    keys.append({"frame": end, "rotate": {"bip_spine_2": [0, 0, 0]}})
    return keys


def talk_gesture(start: int, end: int, hand: str = "R", seed: int = 1, size: float = 1.0) -> list[Key]:
    """Small conversational hand beats: forearm lifts a little at irregular intervals. Deterministic per seed."""
    rng = random.Random(seed)
    h, s = hand.upper(), _y(hand)
    rest = rest_arm(hand)
    keys, t = [{"frame": start, "aim": dict(rest)}], start
    while True:
        t += rng.randint(8, 14)
        if t + 20 > end:
            break
        lift = 0.45 * size
        keys.append({"frame": t, "aim": {f"bip_upperArm_{h}": [0.15, 0.25 * s, -0.95],
                                         f"bip_lowerArm_{h}": [0.55, 0.15 * s, -0.55 + lift]}})
        keys.append({"frame": t + 7, "aim": {f"bip_upperArm_{h}": [0.2, 0.3 * s, -0.9],
                                             f"bip_lowerArm_{h}": [0.6, 0.2 * s, -0.25 + lift]}})
        keys.append({"frame": t + 14, "aim": dict(rest)})
        t += 14
    keys.append({"frame": end, "aim": dict(rest)})
    return keys


# ---- gaze ---------------------------------------------------------------------

def gaze_angles(src: list[float], src_yaw_deg: float, tgt: list[float]) -> tuple[float, float]:
    """(yaw, pitch) in degrees from `src` (looking along its own +X, yawed src_yaw_deg in the world) to `tgt`.
    yaw > 0 = toward the character's left (+Y local); pitch > 0 = look DOWN (matches `ry` in head keys)."""
    dx, dy, dz = (tgt[i] - src[i] for i in range(3))
    a = math.radians(-src_yaw_deg)
    lx, ly = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
    yaw = math.degrees(math.atan2(ly, lx))
    pitch = -math.degrees(math.atan2(dz, math.hypot(lx, ly)))
    return yaw, pitch


def look(start: int, yaw: float, pitch: float, dur: int = 8, max_head: float = 60.0) -> list[Key]:
    """Head/neck key aimed at (yaw, pitch); angles beyond max_head are left to the eyes (see eye_curves)."""
    return head_turn(start, max(-max_head, min(max_head, yaw)), max(-25.0, min(25.0, pitch)), dur)


def eye_curves(points: list[tuple[int, float, float]], head_yaw_pitch: list[tuple[float, float]] | None = None,
               range_deg: float = 30.0, sign: float = -1.0) -> dict[str, Curve]:
    """Eye sliders from (frame, yaw, pitch) gaze keys. 0.5 = centred. Verified on the TF2 Scout in SFM: eyes_rightleft 1.0 = the character's RIGHT (so sign=-1 for
    yaw>0=left) and eyes_updown 1.0 = DOWN. Eyes take the residual after the head's share (yaw*0.6)."""
    lr: Curve = []
    ud: Curve = []
    for i, (f, yaw, pitch) in enumerate(points):
        res_y = yaw * 0.35
        res_p = pitch * 0.35
        lr.append((f, 0.5 + sign * max(-1, min(1, res_y / range_deg)) * 0.5))
        ud.append((f, 0.5 + max(-1, min(1, res_p / range_deg)) * 0.5))
    return {"eyes_rightleft": lr, "eyes_updown": ud}


# ---- face ---------------------------------------------------------------------

EXPRESSIONS: dict[str, dict[str, float]] = {
    "neutral": {},
    "happy": {"happyBig": 0.8, "happyBigUpper": 0.6},
    "smile": {"happySmall": 0.8, "happySmallUpper": 0.6},
    "angry": {"mad": 0.9, "madUpper": 0.9},
    "surprised": {"scared": 0.55, "scaredUpper": 0.9, "AH": 0.35},
    "confused": {"madUpper": 0.35, "painSmallUpper": 0.45, "happySmall": 0.1},
    "worried": {"scared": 0.5, "painSmallUpper": 0.6},
}


def _ramp(name: str, start: int, rise: int, hold: int, fall: int, weight: float) -> dict[str, Curve]:
    if name not in EXPRESSIONS:
        raise ValueError(f"unknown expression {name!r}; have {sorted(EXPRESSIONS)}")
    out: dict[str, Curve] = {}
    for ctl, v in EXPRESSIONS[name].items():
        w = v * weight
        out[ctl] = [(start, 0.0), (start + rise, w), (start + rise + hold, w), (start + rise + hold + fall, 0.0)]
    return out


def _eval(curve: Curve, f: float) -> float:
    if not curve or f <= curve[0][0]:
        return 0.0 if not curve or curve[0][1] == 0 or f < curve[0][0] else curve[0][1]
    for (f0, v0), (f1, v1) in zip(curve, curve[1:]):
        if f0 <= f <= f1:
            return v0 if f1 == f0 else v0 + (v1 - v0) * (f - f0) / (f1 - f0)
    return curve[-1][1]


def sum_curves(*dicts: dict[str, Curve]) -> dict[str, Curve]:
    """Add slider curves from several sources (clamped 0..1)."""
    per: dict[str, list[Curve]] = {}
    for d in dicts:
        for ctl, c in d.items():
            per.setdefault(ctl, []).append(sorted(c))
    out: dict[str, Curve] = {}
    for ctl, curves in per.items():
        frames = sorted({f for c in curves for f, _ in c})
        out[ctl] = [(f, round(max(0.0, min(1.0, sum(_eval(c, f) for c in curves))), 4)) for f in frames]
    return out


def expression(name: str, start: int, rise: int = 8, hold: int = 40, fall: int = 10, weight: float = 1.0) -> dict[str, Curve]:
    return _ramp(name, start, rise, hold, fall, weight)


def blinks(start: int, end: int, seed: int = 1, every: tuple[int, int] = (50, 90), dur: int = 5) -> dict[str, Curve]:
    rng = random.Random(seed)
    pts: Curve = []
    t = start + rng.randint(*every) // 2
    while t + dur < end:
        pts += [(t, 0.0), (t + dur // 2, 1.0), (t + dur, 0.0)]
        t += rng.randint(*every)
    return {"blink": pts} if pts else {}


# ---- lip sync -----------------------------------------------------------------

# SAPI en-US phoneme ids (Microsoft "American English Phoneme Representation"), id -> symbol.
SAPI_PHONEMES = ("x - ! & , . ? _ 1 2 aa ae ah ao aw ax ay b ch d dh eh er ey f g h ih iy jh k l m n ng ow oy p r s sh t "
                 "th uh uw v w y z zh").split()  # index == SAPI id (0 = none)

# phone -> (viseme slider on the TF2 models, peak weight)
VISEME_MAP: dict[str, tuple[str, float]] = {
    "aa": ("AH", 0.9), "ae": ("AE", 0.9), "ah": ("UH", 0.7), "ao": ("OH", 0.9), "aw": ("AW", 0.9), "ax": ("UH", 0.5),
    "ay": ("AH", 0.8), "b": ("MB", 1.0), "ch": ("SH", 0.7), "d": ("T", 0.7), "dh": ("TH", 0.7), "eh": ("AE", 0.6),
    "er": ("ER", 0.7), "ey": ("EE", 0.6), "f": ("FV", 1.0), "g": ("GK", 0.6), "h": ("AH", 0.3), "ih": ("EE", 0.5),
    "iy": ("EE", 0.8), "jh": ("SH", 0.7), "k": ("GK", 0.6), "l": ("N", 0.6), "m": ("MB", 1.0), "n": ("N", 0.6),
    "ng": ("GK", 0.5), "ow": ("OH", 0.9), "oy": ("OH", 0.8), "p": ("PP", 1.0), "r": ("ER", 0.5), "s": ("DS", 0.6),
    "sh": ("SH", 0.8), "t": ("T", 0.7), "th": ("TH", 0.8), "uh": ("OO", 0.7), "uw": ("OO", 0.9), "v": ("FV", 1.0),
    "w": ("WQ", 0.9), "y": ("Y", 0.6), "z": ("DS", 0.6), "zh": ("SH", 0.7),
}


def phone_name(ph: Any) -> str:
    """Accept a SAPI id (int), the one-character string .NET returns for it, or a phone name like 'aa'."""
    if isinstance(ph, int):
        i = ph
    elif isinstance(ph, str) and len(ph) == 1 and ord(ph) < 64:
        i = ord(ph)
    else:
        return str(ph)
    return SAPI_PHONEMES[i] if 0 <= i < len(SAPI_PHONEMES) else "_"


def visemes(events: list[dict[str, Any]], fps: float, offset_frames: int = 0, strength: float = 0.85) -> dict[str, Curve]:
    """events: [{"phoneme": IPA, "start": seconds, "duration": seconds}, ...] -> slider curves.

    Each phoneme ramps up over ~1/3 of its length and releases; neighbouring phonemes blend linearly.
    Timing comes straight from the speech synthesiser's phoneme events (sfm_mcp/tts_phonemes.ps1), not from
    analysing audio."""
    curves: dict[str, Curve] = {}
    for e in events:
        ph = phone_name(e["phoneme"])
        if ph not in VISEME_MAP:
            continue
        ctl, w = VISEME_MAP[ph]
        f0 = offset_frames + e["start"] * fps
        f1 = f0 + max(1.5, e["duration"] * fps)
        peak = min(1.0, w * strength)
        pts = [(f0 - 1, 0.0), (f0 + (f1 - f0) * 0.35, peak), (f1 - 0.5, peak * 0.7), (f1 + 1.5, 0.0)]
        curves.setdefault(ctl, []).extend((round(f, 2), v) for f, v in pts)
    return {c: _dedupe(sorted(p)) for c, p in curves.items()}


def _dedupe(curve: Curve) -> Curve:
    """Remove overlapping segments of the same slider by taking the max where times collide."""
    out: Curve = []
    for f, v in curve:
        if out and f <= out[-1][0]:
            out[-1] = (out[-1][0], max(out[-1][1], v))
        else:
            out.append((f, v))
    return out


# ---- skill registry --------------------------------------------------------------

SKILLS: dict[str, dict[str, Any]] = {
    "breathing": {"fn": breathing, "doc": "Slow chest rise/fall on the spine over a frame range.",
                  "params": {"start": "int frame", "end": "int frame", "period": "frames/breath (72)", "amp": "degrees (1.2)"}},
    "head_turn": {"fn": head_turn, "doc": "Turn head+neck to yaw/pitch, optionally hold and return.",
                  "params": {"start": "int", "yaw": "deg, + = character's left", "pitch": "deg, + = down", "dur": "frames",
                             "hold": "frames", "back": "bool"}},
    "look": {"fn": look, "doc": "Aim head at yaw/pitch computed from gaze_angles (excess is left to the eyes).",
             "params": {"start": "int", "yaw": "deg", "pitch": "deg", "dur": "frames"}},
    "wave": {"fn": wave, "doc": "Raise an arm, wave `swings` times, lower.",
             "params": {"start": "int", "hand": "R|L", "swings": "int", "period": "frames", "amplitude": "float"}},
    "point": {"fn": point, "doc": "Extend an arm toward a character-space direction, hold, return.",
              "params": {"start": "int", "direction": "[x,y,z]", "hand": "R|L", "hold": "frames"}},
    "nod": {"fn": nod, "doc": "Head nod(s).", "params": {"start": "int", "count": "int", "amp": "deg"}},
    "shake": {"fn": shake, "doc": "Head shake (no).", "params": {"start": "int", "count": "int", "amp": "deg"}},
    "talk_gesture": {"fn": talk_gesture, "doc": "Small conversational hand beats over a range, deterministic per seed.",
                     "params": {"start": "int", "end": "int", "hand": "R|L", "seed": "int", "size": "float"}},
}


def run_skill(name: str, **params: Any) -> list[Key]:
    if name not in SKILLS:
        raise ValueError(f"unknown skill {name!r}; have {sorted(SKILLS)}")
    return SKILLS[name]["fn"](**params)


def seed_library(lib) -> list[str]:
    """Register the acting skills in a sfm_mcp SkillLibrary. Provenance states exactly what was verified:
    these are hand-authored and were checked on rendered SFM frames only; none derives from the reference videos."""
    from .skills import Skill

    ids = []
    for name, meta in SKILLS.items():
        sk = Skill(id=f"acting-{name.replace('_', '-')}", name=f"acting: {name}", description=meta["doc"],
                   steps=[f"sfm_live_skill(animset, '{name}', params)"], tags=["acting", "implemented", "sfm-live"],
                   parameters=meta["params"],
                   provenance={"source": "hand-authored", "verified": "rendered in real SFM (Scout/Engineer cinematic)",
                               "video_reference": "none; the proposed video-library skills are NOT motion data"})
        lib.add(sk, overwrite=True)
        ids.append(sk.id)
    return ids
