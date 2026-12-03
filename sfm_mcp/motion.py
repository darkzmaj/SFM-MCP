"""Cinematic body-motion engine (pure Python, no SFM needed to run or test).

Why this exists: baked TF2 gameplay sequences (crouched combat idles) and sparse eased pose keys looked robotic.
This module builds motion from the TF2 *reference pose* (a clean upright A-pose) instead:

* a neutral standing pose with weight shift, breathing and slow organic sway (no gameplay animation);
* two-bone IK for planted feet and for hands (a gesture is a hand path, the elbow/shoulder follow);
* continuous spline timing (cardinal splines, zero velocity only at holds) with anticipation, overshoot and
  settle, and joint lag (hand trails forearm trails shoulder) for follow-through;
* head/eye/torso coordination for gaze changes (eyes lead, head follows, torso trails).

Everything is expressed in character axes (+X forward, +Y left, +Z up, inches/degrees) and compiled to dense
per-frame `animate` keys (aim/rotate/move/twist) for the verified SFM bridge function `animate`.
Tuned numbers are hand-set and were judged on rendered SFM frames, not taken from motion capture.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

V = tuple[float, float, float]
RIGS = Path(__file__).resolve().parent / "rigs"


# ---- small vector/matrix helpers ------------------------------------------------
def add(a: V, b: V) -> V: return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def sub(a: V, b: V) -> V: return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def mul(a: V, k: float) -> V: return (a[0] * k, a[1] * k, a[2] * k)
def dot(a: V, b: V) -> float: return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def length(a: V) -> float: return math.sqrt(dot(a, a))


def unit(a: V) -> V:
    n = length(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-9 else (0.0, 0.0, -1.0)


def cross(a: V, b: V) -> V:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def lerp(a: V, b: V, u: float) -> V:
    return add(mul(a, 1 - u), mul(b, u))


def euler_matrix(e: V):
    """Rotation matrix for [rx, ry, rz] degrees: R = Rz * Ry * Rx (character axes, matches SFM `rotate`)."""
    rx, ry, rz = (math.radians(x) for x in e)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    return ((cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
            (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
            (-sy, cy * sx, cy * cx))


def apply(m, v: V) -> V:
    return (m[0][0] * v[0] + m[0][1] * v[1] + m[0][2] * v[2], m[1][0] * v[0] + m[1][1] * v[1] + m[1][2] * v[2],
            m[2][0] * v[0] + m[2][1] * v[1] + m[2][2] * v[2])


def matmul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def two_bone(root: V, target: V, l1: float, l2: float, pole: V) -> tuple[V, V]:
    """Analytic two-bone IK: returns (middle joint, end joint). The end is pulled in if out of reach."""
    d = sub(target, root)
    dist = max(1e-6, min(length(d), (l1 + l2) * 0.999))
    u = unit(d)
    end = add(root, mul(u, dist))
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    perp = sub(pole, mul(u, dot(pole, u)))
    perp = unit(perp) if length(perp) > 1e-6 else unit(cross(u, (0.0, 0.0, 1.0)))
    return add(add(root, mul(u, a)), mul(perp, h)), end


# ---- timing ------------------------------------------------------------------------
@dataclass
class Key:
    f: float
    v: Any            # float | V
    hold: bool = False  # zero velocity here (ease in/out); otherwise a smooth pass-through


class Track:
    """Scalar or vector animation curve: cardinal-spline through keys, zero tangents at `hold` keys."""

    def __init__(self, default: Any, tension: float = 0.5):
        self.default, self.tension, self.keys = default, tension, []

    def set(self, f: float, v: Any, hold: bool = False) -> "Track":
        # a new key replaces any key within 0.75 frame: near-coincident keys with different values make the
        # spline tangent explode (measured as 24 in/frame hand snaps in the first v2 render)
        self.keys = [k for k in self.keys if abs(k.f - f) > 0.75]
        self.keys.append(Key(float(f), v, hold))
        self.keys.sort(key=lambda k: k.f)
        return self

    def _comp(self, v, i):
        return v[i] if isinstance(v, tuple) else v

    def __call__(self, f: float):
        ks = self.keys
        if not ks:
            return self.default
        if f <= ks[0].f:
            return ks[0].v
        if f >= ks[-1].f:
            return ks[-1].v
        for i in range(len(ks) - 1):
            if ks[i].f <= f <= ks[i + 1].f:
                break
        k0, k1 = ks[i], ks[i + 1]
        dt = k1.f - k0.f
        u = (f - k0.f) / dt
        vec = isinstance(k0.v, tuple)
        n = 3 if vec else 1

        def tangent(k, j):                       # velocity of key j-component per frame
            if k.hold:
                return 0.0
            idx = ks.index(k)
            p = ks[idx - 1] if idx > 0 else k
            q = ks[idx + 1] if idx < len(ks) - 1 else k
            if p is q:
                return 0.0
            return self.tension * 2 * (self._comp(q.v, j) - self._comp(p.v, j)) / max(1e-6, q.f - p.f)
        h00, h10, h01, h11 = (2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2)
        out = [h00 * self._comp(k0.v, j) + h10 * dt * tangent(k0, j) + h01 * self._comp(k1.v, j) + h11 * dt * tangent(k1, j)
               for j in range(n)]
        return tuple(out) if vec else out[0]


def _rodrigues(v: V, axis: V, deg: float) -> V:
    a = math.radians(deg)
    return add(add(mul(v, math.cos(a)), mul(cross(axis, v), math.sin(a))), mul(axis, dot(axis, v) * (1 - math.cos(a))))


def _euler_from_axis_angle(axis: V, deg: float) -> V:
    """[rx, ry, rz] degrees with R = Rz*Ry*Rx (the `rotate` convention) for a rotation of `deg` about unit `axis`."""
    x, y, z = axis
    a = math.radians(deg)
    c, sn, t = math.cos(a), math.sin(a), 1 - math.cos(a)
    m00, m10 = t * x * x + c, t * x * y + sn * z
    m20, m21, m22 = t * x * z - sn * y, t * y * z + sn * x, t * z * z + c
    ry = math.asin(max(-1.0, min(1.0, -m20)))
    return (math.degrees(math.atan2(m21, m22)), math.degrees(ry), math.degrees(math.atan2(m10, m00)))


def noise(f: float, seed: int, periods=(97.0, 61.0, 37.0)) -> float:
    """Smooth, aperiodic-looking value in about [-1, 1] (sum of incommensurate sines): organic sway, not a metronome."""
    s = 0.0
    for i, p in enumerate(periods):
        s += math.sin(2 * math.pi * (f / p) + seed * 1.7 + i * 2.3) / (i + 1.4)
    return s / 1.9


# ---- performer ---------------------------------------------------------------------
@dataclass
class Style:
    """Personality and posture. 1.0 = neutral. Scout: high energy, restless, cocky lean. Engineer: calm, grounded, open palms."""
    energy: float = 1.0       # gesture size and sway amount
    tempo: float = 1.0        # timing speed (higher = snappier)
    restless: float = 1.0     # frequency of small weight shifts / fidgets
    seed: int = 1
    # --- stance (the resting key pose, replaces the plain reference A-pose) ---
    pelvis_off: V = (0.0, 0.0, 0.0)       # inches
    pelvis_rot: V = (0.0, 0.0, 0.0)       # degrees [roll, pitch, yaw]
    torso_rot: V = (0.0, 0.0, 0.0)
    head_rot: V = (0.0, 0.0, 0.0)         # [tilt, pitch(+down), yaw]
    foot_R: V = (0.0, 0.0, 0.0)           # planted foot offsets from the reference pose (dx, dy, 0)
    foot_L: V = (0.0, 0.0, 0.0)
    rest_reach_R: V = (0.03, -0.16, -0.95)   # wrist target relative to shoulder, in arm lengths
    rest_reach_L: V = (0.03, 0.16, -0.95)
    # --- gesture character ---
    palm: float = 1.0          # forearm roll scale and sign for conversational gestures (+ palm-up, - palm-down)
    arm_couple: float = 1.0    # how much reaching arms pull the torso (twist/lean) and lift the collar


STYLES = {
    # Scout: weight on the left leg, hips pushed out, shoulders rolled forward, chin up and cocked, hands loose near the hips,
    # big fast palm-down gestures that drag the whole torso with them.
    "scout": Style(energy=1.3, tempo=1.18, restless=1.7, seed=3,
                   pelvis_off=(0.2, 1.0, -0.5), pelvis_rot=(-1.8, 0.0, 1.5), torso_rot=(2.4, 1.5, -2.0), head_rot=(-4.0, -3.0, 0.0),
                   foot_R=(2.4, -1.2, 0.0), foot_L=(-1.0, 0.6, 0.0),
                   rest_reach_R=(0.06, -0.15, -0.93), rest_reach_L=(0.10, 0.13, -0.92), palm=-1.0, arm_couple=1.5),
    # Engineer: planted wide, upright chest, chin slightly down, elbows out a little, slow open-palm (palm-up) gestures that stay low.
    "engineer": Style(energy=0.85, tempo=0.85, restless=0.45, seed=7,
                      pelvis_off=(0.0, 0.0, -0.3), pelvis_rot=(0.0, 0.0, 0.0), torso_rot=(0.0, -1.6, 0.0), head_rot=(0.0, 2.5, 0.0),
                      foot_R=(0.0, -1.6, 0.0), foot_L=(0.0, 1.6, 0.0),
                      rest_reach_R=(0.02, -0.27, -0.90), rest_reach_L=(0.02, 0.27, -0.90), palm=0.8, arm_couple=0.7),
    # Demoman: heavy, wide and a bit unsteady (drunk sway), shoulders broad, chin forward; big committed moves.
    "demo": Style(energy=1.2, tempo=1.0, restless=1.2, seed=11,
                  pelvis_off=(0.0, 0.0, -0.6), pelvis_rot=(0.0, 0.0, 0.0), torso_rot=(0.0, 3.0, 0.0), head_rot=(0.0, -2.0, 0.0),
                  foot_R=(0.0, -2.0, 0.0), foot_L=(0.0, 2.0, 0.0),
                  rest_reach_R=(0.04, -0.22, -0.92), rest_reach_L=(0.04, 0.22, -0.92), palm=1.0, arm_couple=1.0),
}


def load_rig(name: str) -> dict[str, V]:
    j = json.loads((RIGS / f"{name}.json").read_text(encoding="utf-8"))["joints"]
    return {k: tuple(v) for k, v in j.items()}


@dataclass
class Performer:
    rig_name: str
    style: Style = field(default_factory=Style)
    total_frames: int = 384

    def __post_init__(self):
        self.rig = load_rig(self.rig_name)
        r = self.rig
        self.l_up = length(sub(r["bip_lowerArm_R"], r["bip_upperArm_R"]))
        self.l_fore = length(sub(r["bip_hand_R"], r["bip_lowerArm_R"]))
        self.l_thigh = length(sub(r["bip_knee_R"], r["bip_hip_R"]))
        self.l_shin = length(sub(r["bip_foot_R"], r["bip_knee_R"]))
        self.reach = self.l_up + self.l_fore
        self.pelvis0 = r["bip_pelvis"]
        # tracks (frame -> value). All relative to the neutral standing pose.
        T = Track
        st = self.style
        self.pelvis_off = T(st.pelvis_off)         # inches
        self.pelvis_rot = T(st.pelvis_rot)         # degrees
        self.torso_rot = T(st.torso_rot)           # whole torso on top of pelvis
        self.head_rot = T(st.head_rot)             # head+neck relative to torso (rx tilt, ry=pitch(+down), rz=yaw(+left))
        self.head_beat = T((0.0, 0.0, 0.0))       # additive speech-rhythm nudges (see beat())
        self.reach_r = T(self.relaxed_reach("R"))  # wrist target relative to shoulder, torso axes, in arm lengths
        self.reach_l = T(self.relaxed_reach("L"))
        self.roll_r, self.roll_l = T(0.0), T(0.0)  # forearm twist, degrees
        self.shrug_r, self.shrug_l = T(0.0), T(0.0)
        self.foot_shift = {"R": T(st.foot_R), "L": T(st.foot_L)}                 # planted foot offset (stance + steps)
        self.foot_pitch = {"R": T(0.0), "L": T(0.0)}                             # heel-toe roll while walking (deg, + toe down)
        self.hand_pose_r, self.hand_pose_l = T(0.0), T(0.0)                     # 0 relaxed .. 1 fist (open: <0)

    # --- defaults ------------------------------------------------------------------
    def relaxed_reach(self, side: str) -> V:
        return self.style.rest_reach_R if side == "R" else self.style.rest_reach_L

    # --- authoring helpers -----------------------------------------------------------
    def t(self, frames: float) -> float:
        """Duration in frames adjusted by personality tempo."""
        return frames / self.style.tempo

    def shift_weight(self, f: float, side: str, dur: int = 22, amount: float = 1.0) -> None:
        """Move weight onto the `side` leg: pelvis slides over it, rolls, spine and head counter (balance)."""
        s = -1.0 if side == "R" else 1.0
        dur = self.t(dur)
        e = self.style.energy * amount
        st = self.style
        # relative to the stance: the shift moves the pelvis across the support leg and counter-rolls the chest
        self.pelvis_off.set(f + dur, add(st.pelvis_off, (0.0, s * 1.3 * e - st.pelvis_off[1] * 0.5, -0.35 * e)), hold=True)
        self.pelvis_rot.set(f + dur, add(st.pelvis_rot, (-s * 2.2 * e, 0.0, 0.0)), hold=True)
        self.torso_rot.set(f + dur, add(st.torso_rot, (s * 1.8 * e, 0.0, 0.0)), hold=True)

    def step(self, side: str, f: float, to: tuple[float, float] = (0.0, 0.0), dur: int = 9, lift: float = 2.2) -> int:
        """Re-plant a foot: it lifts, travels `to` (dx, dy inches) and lands; returns the landing frame (for the footstep
        sound). The pelvis should already carry the weight onto the other leg (see shift_weight)."""
        tr = self.foot_shift[side]
        d = self.t(dur)
        cur = tr(f)
        tr.set(f, cur, hold=True)
        tr.set(f + d * 0.5, (cur[0] + to[0] * 0.5, cur[1] + to[1] * 0.5, lift))
        land = f + d
        tr.set(land, (cur[0] + to[0], cur[1] + to[1], 0.0), hold=True)
        return int(round(land))

    thumb_sign = 1.0      # flips the thumbs-up direction if a rig's palm normal is mirrored (checked with stills)

    def rest_feet(self) -> dict:
        """Character-space (x, y) of each planted foot in this character's stance (rig rest + stance offset)."""
        return {sd: (self.rig[f"bip_foot_{sd}"][0] + self.foot_shift[sd](0)[0], self.rig[f"bip_foot_{sd}"][1] + self.foot_shift[sd](0)[1])
                for sd in ("R", "L")}

    def walk(self, gplan: dict, arms: bool = True) -> list:
        """Write a locomotion plan (sfm_mcp.locomotion.plan) into the feet, pelvis, chest and arm tracks, one key per frame.
        The root itself is moved by the caller (rootTransform keys from the same path). Returns the contact frames."""
        base_feet = {sd: self.foot_shift[sd](0) for sd in ("R", "L")}
        rr, rl = self.relaxed_reach("R"), self.relaxed_reach("L")
        for f, fr in sorted(gplan["frames"].items()):
            for sd in ("R", "L"):
                b = base_feet[sd]
                self.foot_shift[sd].set(f, (b[0] + fr[sd][0], b[1] + fr[sd][1], fr[sd][2]))
                if f"pitch_{sd}" in fr:
                    self.foot_pitch[sd].set(f, fr[f"pitch_{sd}"])
            self.pelvis_off.set(f, fr["pelvis"])
            self.pelvis_rot.set(f, (0.0, 0.0, fr["pelvis_yaw"]))
            self.torso_rot.set(f, (0.0, fr["lean"], fr["chest_yaw"]))
            if arms:
                self.reach_r.set(f, (rr[0] + fr["arm_R"], rr[1], rr[2] + 0.25 * abs(fr["arm_R"])))
                self.reach_l.set(f, (rl[0] + fr["arm_L"], rl[1], rl[2] + 0.25 * abs(fr["arm_L"])))
        return gplan["contacts"]

    def pose_to(self, f: float, pose: dict, dur: float = 10, lag: float = 3.0, anticip: float = 0.06, over: float = 0.05) -> None:
        """Move the WHOLE body to a key pose with staggered timing, so nothing moves alone (the review complaint was arms
        gesturing while the body stood still). Order of arrival: pelvis/torso lead (start at f), head follows 1 frame later,
        arms start `lag` frames after the torso, forearm roll 1 and fingers 2 frames after the arms.
        pose keys (all optional): pelvis_off, pelvis_rot, torso_rot, head, reach_R, reach_L, roll_R, roll_L, hand_R, hand_L."""
        d1 = f + dur
        for key, tr in (("pelvis_off", self.pelvis_off), ("pelvis_rot", self.pelvis_rot), ("torso_rot", self.torso_rot)):
            if key in pose:
                self.stroke(tr, f, d1, tuple(pose[key]), anticipation=anticip, overshoot=over, settle=3)
        if "head" in pose:
            self.stroke(self.head_rot, f + 1, d1 + 1, tuple(pose["head"]), anticipation=anticip, overshoot=over, settle=3)
        for side in ("R", "L"):
            if f"reach_{side}" in pose:
                tr = self._reach_track(side)
                a, b = tr(f + lag), tuple(pose[f"reach_{side}"])
                self.stroke(tr, f + lag, d1 + lag, b, anticipation=anticip * 1.6, overshoot=over * 1.4, settle=3)
                self._arc(tr, f + lag, d1 + lag, a, b)
            if f"roll_{side}" in pose:
                self.stroke(self.roll_r if side == "R" else self.roll_l, f + lag + 1, d1 + lag + 1, pose[f"roll_{side}"], anticipation=0.0,
                            overshoot=0.05, settle=2)
            if f"hand_{side}" in pose:
                tr = self.hand_pose_r if side == "R" else self.hand_pose_l
                tr.set(f + lag + 2, tr(f + lag + 2), hold=False)
                tr.set(d1 + lag + 1, pose[f"hand_{side}"], hold=True)

    def _arc(self, tr: Track, f0: float, f1: float, a: V, b: V) -> None:
        """Hand paths swing around the shoulder (the arm is a pendulum), so in-between positions keep roughly the arm's
        extension instead of cutting a straight chord through it. Adds 1/3 and 2/3 keys on the spherical path."""
        la, lb = length(a), length(b)
        if la < 1e-6 or lb < 1e-6 or length(sub(a, b)) < 0.15:
            return
        ua, ub = unit(a), unit(b)
        for u in (1 / 3, 2 / 3):
            fu = f0 + self.t(f1 - f0) * u
            e = u * u * (3 - 2 * u)                                       # follow the eased timing of the stroke
            tr.set(fu, mul(unit(lerp(ua, ub, e)), la + (lb - la) * e), hold=False)

    def hold_pose(self, f: float) -> None:
        for tr in (self.pelvis_off, self.pelvis_rot, self.torso_rot):
            tr.set(f, tr(f), hold=True)

    def stroke(self, track: Track, f0: float, f1: float, to: Any, anticipation: float = 0.12, overshoot: float = 0.06,
               settle: int = 5) -> None:
        """Move `track` to `to`: the move starts at f0 and arrives at f1 (scaled by tempo), then settles.

        Timing shape (v2): rest -> small pull-back that peaks 1 frame before f0 (the extra frame pays for the longer travel) (an ease-out into the anticipation, an ease-in out of it)
        -> fast middle -> overshoot one frame before arrival -> eased settle. v1 placed the pull-back before a held key at the
        start value, so the hand dipped, returned and stopped before moving (a visible hitch)."""
        ant = max(2, int(round(self.t(3)))) if anticipation > 0 else 0
        pk = f0 - 1 if ant else f0
        s0 = pk - ant
        end = f0 + self.t(f1 - f0)
        a = track(s0)
        track.keys = [k for k in track.keys if not (s0 - 0.5 <= k.f <= end + settle + 4)]   # this stroke owns its span (+4: stale keys right after the settle made the spline snap)
        vec = isinstance(a, tuple)
        d = sub(to, a) if vec else to - a
        if ant:
            track.set(s0, a, hold=True)
            track.set(pk, add(a, mul(d, -anticipation)) if vec else a - d * anticipation, hold=True)
        else:
            track.set(f0, a, hold=True)
        if overshoot > 0:
            track.set(end - 1, add(to, mul(d, overshoot)) if vec else to + d * overshoot, hold=False)
            track.set(end + settle, to, hold=True)
        else:
            track.set(end, to, hold=True)

    # --- gestures (hand paths; IK solves the arm) --------------------------------------
    def _reach_track(self, side):
        return self.reach_r if side == "R" else self.reach_l

    def gesture_to(self, side: str, f0: float, f1: float, target: V, roll: float | None = None, **kw) -> None:
        self.stroke(self._reach_track(side), f0, f1, target, **kw)
        if roll is not None:
            self.stroke(self.roll_r if side == "R" else self.roll_l, f0, f1, roll, anticipation=0.0, overshoot=0.05)

    def relax_arm(self, side: str, f0: float, f1: float) -> None:
        self.gesture_to(side, f0, f1, self.relaxed_reach(side), roll=0.0, anticipation=0.04, overshoot=0.02)

    def explain(self, side: str, f0: float, f1: float, beats: int | None = None, size: float = 1.0) -> None:
        """Conversational hand phrases. Calibrated against TF2's own gesture sequences (docs/ANIMATION_REFERENCE.md):
        a phrase is ~1 s (reference gestures run 25-33 frames), peak hand speed 3-6 arm-lengths/s, with a small pull-back
        before the stroke. Each phrase = prepare (hand to chest) -> stroke (beat) -> settle; between phrases the hand
        drops part-way instead of freezing, and the last phrase relaxes the arm."""
        s = -1.0 if side == "R" else 1.0
        e = self.style.energy * size
        tr = self._reach_track(side)
        roll = self.roll_r if side == "R" else self.roll_l
        n = beats or max(1, round((f1 - f0) / 30.0))
        ph = (f1 - f0) / n
        for i in range(n):
            t0 = f0 + i * ph
            k = 0.5 + 0.5 * math.sin(i * 2.4 + self.style.seed)                      # uneven beat sizes, deterministic
            prep = (0.40, s * 0.24, -0.34 + 0.05 * k)
            stroke_to = (0.58 + 0.16 * k * e, s * (0.24 + 0.10 * k), -0.20 + 0.16 * k * e)
            self.stroke(tr, t0, t0 + ph * 0.30, prep, anticipation=0.10, overshoot=0.0, settle=1)
            self.stroke(tr, t0 + ph * 0.34, t0 + ph * 0.52, stroke_to, anticipation=0.14, overshoot=0.10, settle=3)
            self.stroke(roll, t0 + ph * 0.30, t0 + ph * 0.52, s * (22 + 22 * k) * self.style.palm, anticipation=0.0, overshoot=0.05, settle=2)
            if i < n - 1:                                                               # partial drop, not a freeze
                self.stroke(tr, t0 + ph * 0.80, t0 + ph * 0.97, (0.34, s * 0.22, -0.52), anticipation=0.0, overshoot=0.0, settle=1)
        self.relax_arm(side, f1 - 12, f1)

    def hand_to_chin(self, side: str, f0: float, hold: int = 30, rub: bool = True) -> int:
        """Thinking pose: the hand rises to the chin/jaw, optionally rubs side to side, then drops. Returns the frame it is raised.
        Reads as "hmm, confused" with the body alone (the Engineer's goggles hide his brows)."""
        s = -1.0 if side == "R" else 1.0
        tr = self._reach_track(side)
        raised = (0.32, -s * 0.34, 0.07)
        self.gesture_to(side, f0, f0 + 14, raised, roll=s * 70, anticipation=0.10, overshoot=0.04)
        hp = self.hand_pose_r if side == "R" else self.hand_pose_l
        hp.set(f0 + 10, 0.0).set(f0 + 14, 0.5, hold=True)                       # loosely curled fingers
        t = f0 + 20
        if rub:
            for i in range(3):
                tr.set(t, (raised[0], raised[1] + (0.05 if i % 2 == 0 else -0.05) * -s, raised[2] - 0.015), hold=False)
                t += self.t(8)
            tr.set(t, raised, hold=False)
        end = f0 + 14 + hold
        hp.set(end - 2, 0.5).set(end + 8, 0.0, hold=True)
        self.relax_arm(side, end, end + 16)
        return int(f0 + 14)

    def hand_on_hip(self, side: str, f0: float, dur: int = 12) -> None:
        """Key pose for Scout: hand planted on the hip (stays until relax_arm)."""
        s = -1.0 if side == "R" else 1.0
        self.gesture_to(side, f0, f0 + dur, (0.10, -s * 0.12, -0.62), roll=s * 40, anticipation=0.05, overshoot=0.02)

    def point(self, side: str, f0: float, direction: V, hold: int = 18, size: float = 1.0, snap: int = 8) -> None:
        s = -1.0 if side == "R" else 1.0
        d = unit(direction)
        ext = mul(d, 0.97 * size)
        self.gesture_to(side, f0, f0 + snap, ext, roll=-s * 10, anticipation=0.18, overshoot=0.05)
        hp = self.hand_pose_r if side == "R" else self.hand_pose_l
        hp.set(f0 + snap - 3, 0.0).set(f0 + snap, -2.0, hold=True)                    # -2 = pointing hand
        hp.set(f0 + snap + hold, -2.0).set(f0 + snap + hold + 10, 0.0, hold=True)
        self.relax_arm(side, f0 + snap + hold, f0 + snap + hold + 16)

    def wave(self, side: str, f0: float, swings: int = 3, size: float = 1.0) -> None:
        """Raise a relaxed open hand beside the head, wave with decaying amplitude, lower."""
        s = -1.0 if side == "R" else 1.0
        tr = self._reach_track(side)
        base = (0.15, s * 0.42, 0.70)
        self.gesture_to(side, f0, f0 + 16, base, roll=-s * 60, anticipation=0.1, overshoot=0.05)
        t = f0 + 20
        amp = 0.20 * size * self.style.energy
        for i in range(swings * 2):
            sign = 1 if i % 2 == 0 else -1
            tr.set(t, (base[0], base[1] + sign * amp * s * -1, base[2] - 0.03 * (i % 2)), hold=False)
            t += self.t(7)
            amp *= 0.86
        tr.set(t, base)
        self.relax_arm(side, t + 4, t + 22)

    def nod(self, f0: float, count: int = 2, amp: float = 7.0) -> None:
        tr, t = self.head_rot, f0
        base = tr(f0)
        tr.set(f0, base, hold=True)
        for i in range(count):
            a = amp * (1.0 - 0.25 * i)
            tr.set(t + self.t(5), (base[0], base[1] + a, base[2]))
            tr.set(t + self.t(11), (base[0], base[1] - a * 0.25, base[2]))
            t += self.t(11)
        tr.set(t + self.t(6), base, hold=True)

    def shake(self, f0: float, count: int = 2, amp: float = 12.0) -> None:
        tr, t = self.head_rot, f0
        base = tr(f0)
        tr.set(f0, base, hold=True)
        for i in range(count):
            a = amp * (1.0 - 0.2 * i)
            tr.set(t + self.t(4), (base[0], base[1], base[2] + a))
            tr.set(t + self.t(10), (base[0], base[1], base[2] - a))
            t += self.t(12)
        tr.set(t + self.t(5), base, hold=True)

    def look(self, f: float, yaw: float, pitch: float = 0.0, tilt: float = 0.0, dur: int = 10) -> dict[str, float]:
        """Gaze shift: the head turns over `dur` frames and the torso trails with a quarter of the angle, lagging.
        Returns the frame at which the EYES should arrive (they lead the head by ~3 frames)."""
        dur = self.t(dur)
        self.head_rot.set(f, self.head_rot(f), hold=True)
        self.head_rot.set(f + dur, (tilt, pitch, yaw), hold=True)
        cur = self.torso_rot(f)
        self.torso_rot.set(f + 3, cur, hold=True)
        self.torso_rot.set(f + dur + 8, (cur[0], cur[1] * 0.5, cur[2] + yaw * 0.22), hold=True)
        return {"eyes_at": f + 1}

    def beat(self, f: float, amp: float = 2.5, yaw: float = 0.0) -> None:
        """Small head dip on a stressed syllable (speech rhythm); additive on top of other head motion."""
        tr = self.head_beat
        tr.set(f - 2, tr(f - 2), hold=False)
        tr.set(f + 2, (0.0, amp * self.style.energy, yaw), hold=False)
        tr.set(f + 8, (0.0, 0.0, 0.0), hold=False)

    def ambient(self, f0: int, f1: int) -> None:
        """Idle life without gameplay animation: slow weight shifts and organic sway, frequency set by `restless`."""
        rng = self.style.seed
        t, side = f0 + 12, "L" if rng % 2 else "R"
        gap = 110 / self.style.restless
        while t < f1 - 30:
            self.shift_weight(t, side, dur=26, amount=0.8)
            side = "R" if side == "L" else "L"
            t += gap * (0.8 + 0.4 * abs(noise(t, rng)))
        self.hold_pose(f1)

    # --- compile -------------------------------------------------------------------------
    def pelvis_pose(self, f: float) -> tuple[V, V]:
        """Pelvis offset (inches) and rotation (degrees) at f, including the organic sway."""
        st = self.style
        off = add(self.pelvis_off(f), (0.15 * noise(f, st.seed) * st.energy, 0.25 * noise(f + 40, st.seed + 1) * st.energy, 0.0))
        prot = add(self.pelvis_rot(f), (0.0, 0.0, 0.8 * noise(f + 17, st.seed + 2) * st.energy))
        return off, prot

    def spec(self, f: float) -> dict[str, dict[str, list[float]]]:
        """Full-body animate spec (aim/rotate/move/twist) at frame f."""
        st = self.style
        r = self.rig
        breath = math.sin(2 * math.pi * f / (78.0 / st.tempo)) * 0.5 + 0.5
        sway = noise(f, st.seed)
        off, prot = self.pelvis_pose(f)
        trot = add(self.torso_rot(f), (0.0, -0.9 * breath, 0.0))          # breathing lifts the chest
        couple = [0.0, 0.0, 0.0]                                          # what the reaching arms do to the torso
        collar: dict[str, float] = {}
        for sd, reach_t in (("R", self.reach_r), ("L", self.reach_l)):
            rv0 = reach_t(f)
            ss = -1.0 if sd == "R" else 1.0
            rest = self.relaxed_reach(sd)
            fwd = rv0[0] - rest[0]                                        # reaching forward pulls this shoulder forward (torso yaw)
            elev = max(0.0, rv0[2] - rest[2])                             # raising the hand lifts the collar and leans the chest away
            k = self.style.arm_couple
            couple[2] += -ss * 6.0 * fwd * k
            couple[0] += ss * 3.2 * elev * k
            couple[1] += -1.2 * fwd * k
            collar[sd] = ss * 3.5 * min(1.0, elev) * k                    # degrees of collar lift (13 deg lifted the shoulder ~3 in and put hands 4 in above their IK target)
        trot = add(trot, tuple(couple))
        # hips answer the chest a little (counter-rotation), so a reach is carried by the whole trunk, not just the arm
        prot = add(prot, (0.0, 0.0, -0.3 * couple[2]))
        head = add(self.head_rot(f - 1), self.head_beat(f))             # head trails the body by a frame (overlap)
        # head stabilisation: when the chest turns, the head briefly holds its world direction, then catches up (follow-through)
        dyaw = self.torso_rot(f)[2] - self.torso_rot(f - 3)[2]
        head = add(head, (0.0, 0.0, max(-4.0, min(4.0, -0.45 * dyaw))))
        Rp = euler_matrix(prot)
        Rt = matmul(Rp, euler_matrix(trot))
        pelvis_w = add(self.pelvis0, off)
        aim: dict[str, list[float]] = {}
        rot: dict[str, list[float]] = {}
        twist: dict[str, float] = {}
        # legs: feet planted at rest, two-bone IK from the moving hips
        for side in ("R", "L"):
            hip_w = add(pelvis_w, apply(Rp, sub(r[f"bip_hip_{side}"], self.pelvis0)))
            ankle = add(r[f"bip_foot_{side}"], self.foot_shift[side](f))
            knee, ankle = two_bone(hip_w, ankle, self.l_thigh, self.l_shin, (1.0, 0.0, 0.0))
            aim[f"bip_hip_{side}"] = list(unit(sub(knee, hip_w)))
            aim[f"bip_knee_{side}"] = list(unit(sub(ankle, knee)))
            fd = unit(sub(r[f"bip_toe_{side}"], r[f"bip_foot_{side}"]))
            pt = self.foot_pitch[side](f)
            if abs(pt) > 0.01:                      # roll the foot about its own lateral axis (toe down +)
                lat = unit(cross(fd, (0.0, 0.0, 1.0)))
                fd = _rodrigues(fd, lat, pt)
            aim[f"bip_foot_{side}"] = list(fd)
        # arms: shoulder follows pelvis+torso; wrist target is relative to the shoulder in torso axes
        for side, reach, roll, shrug in (("R", self.reach_r, self.roll_r, self.shrug_r), ("L", self.reach_l, self.roll_l, self.shrug_l)):
            sh = add(pelvis_w, apply(Rt, sub(r[f"bip_upperArm_{side}"], self.pelvis0)))
            s = -1.0 if side == "R" else 1.0
            elbow, wrist = self._arm(side, reach(f), sh, Rt)
            fore = unit(sub(wrist, elbow))
            aim[f"bip_upperArm_{side}"] = list(unit(sub(elbow, sh)))
            aim[f"bip_lowerArm_{side}"] = list(fore)
            twist[f"bip_lowerArm_{side}"] = roll(f - 2)                    # forearm roll trails the arm (follow-through)
            # wrist drag: the hand points where the forearm pointed ~3 frames ago (blended), so a moving hand trails and a
            # stopping hand flicks through and settles. Measured only from the arm's own motion: a still arm gets no drag.
            e_prev, w_prev = self._arm(side, reach(f - 3), sh, Rt)
            lagged = unit(lerp(fore, unit(sub(w_prev, e_prev)), 0.45))
            ang = math.degrees(math.acos(max(-1.0, min(1.0, dot(fore, lagged)))))
            if ang > 0.3:
                ax = cross(fore, lagged)
                if length(ax) > 1e-6:
                    rot[f"bip_hand_{side}"] = list(_euler_from_axis_angle(unit(ax), min(ang, 22.0)))
                    lagged = _rodrigues(fore, unit(ax), min(ang, 22.0))
            speed = length(sub(reach(f), reach(f - 1))) * 24.0          # arm lengths per second
            hp = (self.hand_pose_r if side == "R" else self.hand_pose_l)(f)
            if hp > -1.5:                                                # fingers trail and curl a touch while the hand travels
                hp = hp + min(0.25, 0.08 * speed)
            aim.update(self._fingers(side, lagged, roll(f), hp))
            rot[f"bip_collar_{side}"] = [collar[side] + shrug(f) * s, 0.0, 0.0]
        # torso distribution and head/neck
        for bone, share in (("bip_spine_0", 0.15), ("bip_spine_1", 0.25), ("bip_spine_2", 0.3), ("bip_spine_3", 0.3)):
            rot[bone] = [x * share for x in trot]
        rot["bip_pelvis"] = list(prot)
        rot["bip_neck"] = [x * 0.4 for x in head]
        rot["bip_head"] = [x * 0.6 for x in head]
        return {"aim": aim, "rotate": rot, "move": {"bip_pelvis": list(off)}, "twist": twist}

    def _arm(self, side: str, rv: V, sh: V, Rt) -> tuple[V, V]:
        """(elbow, wrist) for a reach target. The elbow flares out and drops as the hand rises (natural shoulder rotation)."""
        s = -1.0 if side == "R" else 1.0
        elev = max(0.0, min(1.0, rv[2] + 0.6))
        wrist = add(sh, apply(Rt, mul(rv, self.reach)))
        pole = apply(Rt, unit((-0.25, s * (0.55 + 0.35 * elev), -0.8 + 0.3 * elev)))
        return two_bone(sh, wrist, self.l_up, self.l_fore, pole)

    def _fingers(self, side: str, d: V, roll_deg: float, pose: float) -> dict[str, list[float]]:
        """Finger segment aims from the forearm direction `d`, the palm normal (follows arm swing and roll) and a
        pose value: 0 relaxed (soft curl), 1 fist, -1 open/flat, -2 pointing (index out, rest curled)."""
        r = self.rig
        s = -1.0 if side == "R" else 1.0
        d0 = unit(sub(r[f"bip_hand_{side}"], r[f"bip_lowerArm_{side}"]))
        n0 = (0.0, -s, 0.0)
        n0 = unit(sub(n0, mul(d0, dot(n0, d0))))

        def rodrigues(v: V, axis: V, deg: float) -> V:
            a = math.radians(deg)
            return add(add(mul(v, math.cos(a)), mul(cross(axis, v), math.sin(a))), mul(axis, dot(axis, v) * (1 - math.cos(a))))
        n = rodrigues(n0, d0, -s * roll_deg)
        axis = cross(d0, d)
        if length(axis) > 1e-6:
            n = rodrigues(n, unit(axis), math.degrees(math.acos(max(-1.0, min(1.0, dot(d0, d))))))
        n = unit(sub(n, mul(d, dot(n, d))))
        thumb_up = pose <= -2.5
        if thumb_up:                                   # -3: thumbs-up (fist, thumb straight out along the hand's side axis)
            curl = {f: (85.0, 100.0) for f in ("index", "middle", "ring", "pinky")}
        elif pose <= -1.5:
            curl = {"index": (0.0, 0.0), "middle": (75.0, 100.0), "ring": (80.0, 100.0), "pinky": (85.0, 100.0)}
        else:
            k = max(-1.0, min(1.0, pose))
            base0, base1 = 9.0, 15.0
            a0 = base0 + (80.0 - base0) * k if k >= 0 else base0 * (1 + k)
            a1 = base1 + (100.0 - base1) * k if k >= 0 else base1 * (1 + k)
            curl = {f: (a0 * (1 + 0.1 * i), a1 * (1 + 0.1 * i)) for i, f in enumerate(("index", "middle", "ring", "pinky"))}
        out = {}
        for fing, (a0, a1) in curl.items():
            for seg, ang in ((0, a0), (1, a0 + a1)):
                th = math.radians(ang)
                out[f"bip_{fing}_{seg}_{side}"] = list(unit(add(mul(d, math.cos(th)), mul(n, math.sin(th)))))
        if thumb_up:
            # thumb straight up (character +z, tilted a touch toward the palm side so it sits on the fist, not floating off it)
            t = unit(add((0.0, 0.0, 1.0), mul(n, -0.15 * self.thumb_sign)))
            for seg in (0, 1):                         # thumb bones are not in the probed rig; the bridge aims them by name (tip follows)
                out[f"bip_thumb_{seg}_{side}"] = list(t)
        return out

    def keys(self, f0: int = 0, f1: int | None = None, step: int = 1) -> list[dict[str, Any]]:
        f1 = self.total_frames - 1 if f1 is None else f1
        out = []
        for f in range(f0, f1 + 1, step):
            k = self.spec(f)
            k["frame"] = f
            out.append(k)
        if out and out[-1]["frame"] != f1:
            k = self.spec(f1)
            k["frame"] = f1
            out.append(k)
        return out
