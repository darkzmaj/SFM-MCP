"""Walking/running from a root path: footstep plan, planted feet (no sliding), swing arcs, pelvis bob/sway/yaw, counter-rotating
chest and arm swing, and a settling stop. Pure Python (no SFM): it produces per-frame values that Performer.walk() writes into its
tracks, plus the contact frames for footstep sounds.

Conventions: world = floor-relative scene space, root path gives (x, y, yaw deg); character space x forward, y left, z up.
A *step* is one foot moving; the same foot lands again every two steps.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class Gait:
    step_len: float = 13.0      # inches between successive footfalls (left-right), along the path
    lift: float = 2.4           # swing foot clearance (inches)
    bob: float = 0.8            # pelvis vertical bob (inches, half range)
    sway: float = 0.5           # pelvis lateral shift toward the stance foot (inches)
    hip_yaw: float = 5.0        # pelvis yaw toward the swinging leg (deg)
    chest_counter: float = 0.7  # chest yaw against the hips (share of hip_yaw)
    arm_swing: float = 0.16     # wrist travel fore/aft (arm lengths)
    lean: float = 3.0           # forward chest pitch at full speed (deg)
    double_support: float = 0.18  # share of a step both feet are down (walk); <0 = flight phase (run)
    stance_width: float = 1.0   # scales the rest stance width while moving
    toe_off: float = 24.0       # max toe-down pitch just after lift-off (deg), limited by how high the foot already is
    heel_strike: float = 14.0   # max toe-up pitch just before landing (deg)


GAITS = {
    "scout_walk": Gait(step_len=15.0, lift=2.6, bob=0.9, sway=0.6, hip_yaw=6.0, arm_swing=0.20, lean=4.0),
    # fem Scout: brisk and light, feet nearly on one line, more hip sway, softer bob, relaxed arm swing
    "femscout_walk": Gait(step_len=14.0, lift=2.4, bob=0.6, sway=1.1, hip_yaw=8.0, chest_counter=0.8, arm_swing=0.17, lean=2.5,
                          stance_width=0.55),
    "engineer_walk": Gait(step_len=12.0, lift=2.0, bob=0.7, sway=0.8, hip_yaw=4.0, arm_swing=0.12, lean=2.0),
    "demo_charge": Gait(step_len=30.0, lift=7.0, bob=1.6, sway=0.4, hip_yaw=7.0, arm_swing=0.0, lean=16.0, double_support=-0.15,
                        stance_width=0.8),
}


def _smoother(u):
    u = min(1.0, max(0.0, u))
    return u * u * u * (u * (6 * u - 15) + 10)


def _rot(v, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return (c * v[0] - s * v[1], s * v[0] + c * v[1])


def trapezoid(f: float, f0: float, f1: float, ramp_in: float, ramp_out: float) -> float:
    """0..1 progress with a trapezoidal speed profile: eased acceleration over ramp_in frames, constant cruise, eased
    deceleration over ramp_out frames (a person walking, not an S-curve that is always speeding up or slowing down)."""
    if f <= f0:
        return 0.0
    if f >= f1:
        return 1.0
    T, a, b = f1 - f0, ramp_in, ramp_out
    v = 1.0 / (T - 0.5 * a - 0.5 * b)                 # cruise speed so the area under the profile is 1
    t = f - f0
    if t < a:
        return 0.5 * v * t * t / a
    if t <= T - b:
        return 0.5 * v * a + v * (t - a)
    r = T - t
    return 1.0 - 0.5 * v * r * r / b


def plan(root, f0: int, f1: int, gait: Gait, rest_feet: dict, first: str = "R", settle: int = 6, ground=None):
    """root(f) -> (x, y, yaw). rest_feet = {"R": (x, y), "L": (x, y)} foot positions in character space at rest.
    ground(x, y) -> floor height (optional): each foot then follows the floor under IT (ramps, steps), relative to the floor
    under the root (the root itself is grounded by the caller).
    Returns {"frames": {f: {"R": (dx, dy, dz), "L": ..., "pelvis": (x, y, z), "pelvis_yaw": deg, "chest_yaw": deg, "lean": deg,
    "arm_R": dx, "arm_L": dx}}, "contacts": [(frame, side)]} where foot values are offsets from the rest foot in character space."""
    # cumulative progress: path distance plus turning (0.25 in per degree), so a turn on the spot also takes steps
    dist = [0.0]
    for f in range(f0 + 1, f1 + 1):
        a, b = root(f - 1), root(f)
        dist.append(dist[-1] + math.hypot(b[0] - a[0], b[1] - a[1]) + 0.25 * abs((b[2] - a[2] + 180) % 360 - 180))
    total = dist[-1]
    n_steps = max(1, int(round(total / gait.step_len)))
    sl = total / n_steps
    # footfall frames: when the path distance reaches (k + 0.5) step lengths, so the first foot leaves at the start
    falls = []
    for k in range(n_steps):
        target = (k + 1) * sl
        for i, d in enumerate(dist):
            if d >= target - 1e-6:
                falls.append(f0 + i)
                break
    falls = sorted(set(falls))
    side_of = {}
    s = first
    for fr in falls:
        side_of[fr] = s
        s = "L" if s == "R" else "R"

    def world_of(side, f, offset_fwd=0.0):
        x, y, yaw = root(f)
        rx, ry = rest_feet[side]
        lx, ly = _rot((rx + offset_fwd, ry * gait.stance_width), yaw)
        return (x + lx, y + ly)

    # each foot: list of (contact frame, world xy); first entry = its rest plant at f0
    plants = {sd: [(f0, world_of(sd, f0))] for sd in ("R", "L")}
    for i, fr in enumerate(falls):
        sd = side_of[fr]
        last = i >= len(falls) - 2                      # the final two footfalls land in the rest stance at the root's END position
        plants[sd].append((fr, world_of(sd, f1) if last else world_of(sd, fr, 0.25 * sl)))
    step_frames = (falls[1] - falls[0]) if len(falls) > 1 else max(6, f1 - f0)

    def foot_world(sd, f):
        ps = plants[sd]
        for j in range(len(ps) - 1):
            c0, p0 = ps[j]
            c1, p1 = ps[j + 1]
            if c0 <= f <= c1:
                # swing window: starts after double support (walk) or before the other foot lands (run)
                lift_off = max(c0, min(c1 - 2, c0 + (c1 - c0) - step_frames * (1.0 - gait.double_support)))
                if f <= lift_off:
                    return (p0[0], p0[1], 0.0)
                u = (f - lift_off) / max(1e-6, c1 - lift_off)
                e = _smoother(u)
                z = gait.lift * math.sin(math.pi * min(1.0, u * 1.08))     # clears early, lands flat
                return (p0[0] + (p1[0] - p0[0]) * e, p0[1] + (p1[1] - p0[1]) * e, max(0.0, z))
        c, p = ps[-1]
        return (p[0], p[1], 0.0)

    contacts = [(fr, side_of[fr]) for fr in falls]
    out = {}
    end_fall = falls[-1] if falls else f0
    for f in range(f0, f1 + 1):
        x, y, yaw = root(f)
        speed = (dist[min(len(dist) - 1, f - f0 + 1)] - dist[max(0, f - f0 - 1)]) / 2.0 * 24.0   # in/s
        gate = min(1.0, speed / max(1e-6, gait.step_len * 24.0 / max(1, step_frames)))          # 0 at rest, 1 at cruise
        # step phase u in [0, 1) between the previous and next footfall, and which foot is in stance
        prev = max([fr for fr in falls if fr <= f], default=f0 - step_frames)
        nxt = min([fr for fr in falls if fr > f], default=prev + step_frames)
        u = (f - prev) / max(1, nxt - prev)
        stance = side_of.get(prev, "L" if first == "R" else "R")
        sgn = 1.0 if stance == "L" else -1.0            # +y = character left
        fr = {}
        for sd in ("R", "L"):
            # heel-toe: the toe drops as the foot peels off and rises before the heel lands, never more than the lift allows
            wz0 = foot_world(sd, f)[2]
            rising = foot_world(sd, f + 1)[2] >= wz0
            if wz0 > 1e-3 and gait.lift > 0:
                h = math.asin(min(1.0, wz0 / gait.lift)) / math.pi            # swing phase from the height (0..0.5 rising)
                ph = h if rising else 1.0 - h
                sn = math.sin(math.pi * ph)
                fr[f"pitch_{sd}"] = 2.0 * sn * (gait.toe_off * (1.0 - ph) - gait.heel_strike * ph)   # continuous through the apex
            else:
                fr[f"pitch_{sd}"] = 0.0
            wx, wy, wz = foot_world(sd, f)
            if ground is not None:
                wz += ground(wx, wy) - ground(x, y)
            lx, ly = _rot((wx - x, wy - y), -yaw)
            rx, ry = rest_feet[sd]
            fr[sd] = (lx - rx, ly - ry, wz)
        g = gate if f < end_fall + settle else 0.0
        fr["pelvis"] = (0.0, sgn * gait.sway * math.sin(math.pi * u) * g, -gait.bob * math.cos(2 * math.pi * (u - 0.1)) * g)
        swing_fwd = 1.0 if stance == "L" else -1.0       # R leg swinging forward -> pelvis yaws left (+)
        fr["pelvis_yaw"] = swing_fwd * gait.hip_yaw * math.cos(math.pi * u) * g
        fr["chest_yaw"] = -gait.chest_counter * fr["pelvis_yaw"]
        fr["lean"] = gait.lean * g
        fr["arm_R"] = -swing_fwd * gait.arm_swing * math.cos(math.pi * u) * g     # right arm swings with the left leg
        fr["arm_L"] = swing_fwd * gait.arm_swing * math.cos(math.pi * u) * g
        out[f] = fr
    return {"frames": out, "contacts": contacts, "step_frames": step_frames}
