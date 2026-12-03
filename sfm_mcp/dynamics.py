"""Secondary motion: dangling parts (ponytail, backpack, ribbons, cords, pouches, grenades, flaps) follow the body with inertia.

Each chain is a few point masses hung from an animated joint. Every frame the points are pulled toward where the animation puts
them (spring), keep their momentum (so they lag behind a start and swing past a stop), are damped, and stay at fixed segment
lengths. The result is a per-frame `rotate` (character axes, the bridge's pose spec) for each chain bone, applied as an extra
layer over the finished body animation. Pure Python: the joint tracks come from the bridge (`bone_track`).
"""
from __future__ import annotations

import math

# per character: chains of bones (root first). freq = spring frequency (Hz), zeta = damping ratio, max_deg = swing limit
CHAINS = {
    # only bones that have animation controls on the rig are usable (ponytail_1..4 and the ribbons are not exposed by this model)
    "femscout": [
        {"bones": ["bip_ponytail_0"], "freq": 1.7, "zeta": 0.22, "max_deg": 35.0, "hang": 9.0},
        {"bones": ["bip_packtop", "bip_packmiddle", "bip_packbottom"], "freq": 2.4, "zeta": 0.35, "max_deg": 14.0},
    ] + [{"bones": [b], "freq": 3.0, "zeta": 0.35, "max_deg": 12.0, "hang": 7.0}       # skirt panels
         for b in ("bip_pelvis.001_R.003", "bip_pelvis.001_R.004", "bip_pelvis.001_R.005", "bip_pelvis.001_L.003",
                   "bip_pelvis.001_L.004", "bip_pelvis.001_L.005", "bip_pelvis.004", "bip_pelvis.001")],
    "engineer": [
        {"bones": ["prp_cord"], "freq": 2.2, "zeta": 0.25, "max_deg": 30.0, "hang": 6.0},
        {"bones": ["prp_pouch"], "freq": 2.8, "zeta": 0.35, "max_deg": 18.0, "hang": 5.0},
        {"bones": ["prp_legPouch"], "freq": 3.0, "zeta": 0.35, "max_deg": 14.0, "hang": 4.0},
    ],
    "demo": [
        {"bones": [b], "freq": 3.2, "zeta": 0.3, "max_deg": 22.0, "hang": 3.0}
        for b in ("bip_grenade_2_R_0", "bip_grenade_2_L_0", "bip_grenade_1_R_0", "bip_grenade_1_L_0", "bip_grenade_0_R_0",
                  "bip_grenade_0_L_0")
    ] + [{"bones": [b], "freq": 2.6, "zeta": 0.35, "max_deg": 18.0, "hang": 5.0}
         for b in ("bip_crotchflap_0", "bip_hippouch_0", "bip_stomachpouch_0")],
}


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _len(a):
    return math.sqrt(_dot(a, a))


def _unit(a):
    n = _len(a) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _qrot(q, v):
    x, y, z, w = q
    t = (2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0]))
    return (v[0] + w * t[0] + y * t[2] - z * t[1], v[1] + w * t[1] + z * t[0] - x * t[2], v[2] + w * t[2] + x * t[1] - y * t[0])


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def _qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def _qarc(a, b, max_deg):
    a, b = _unit(a), _unit(b)
    ang = math.degrees(math.acos(max(-1.0, min(1.0, _dot(a, b)))))
    ax = _cross(a, b)
    if ang < 1e-3 or _len(ax) < 1e-9:
        return (0.0, 0.0, 0.0, 1.0), 0.0
    ang = min(ang, max_deg)
    h = math.radians(ang) / 2
    u = _unit(ax)
    return (u[0] * math.sin(h), u[1] * math.sin(h), u[2] * math.sin(h), math.cos(h)), ang


def quat_to_rxyz(q):
    """[rx, ry, rz] degrees with R = Rz*Ry*Rx (the bridge's rotate convention)."""
    x, y, z, w = q
    m00, m10 = 1 - 2 * (y * y + z * z), 2 * (x * y + w * z)
    m20, m21, m22 = 2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)
    ry = math.asin(max(-1.0, min(1.0, -m20)))
    return [math.degrees(math.atan2(m21, m22)), math.degrees(ry), math.degrees(math.atan2(m10, m00))]


def _yawq(deg):
    h = math.radians(deg) / 2
    return (0.0, 0.0, math.sin(h), math.cos(h))


def simulate(tracks: dict, chain: dict, root_fn, f0: int, parent_of: dict) -> dict[int, dict[str, list[float]]]:
    """tracks: {bone: [[pos(char), quat(char)], ...]} for f0.. (chain bones and their parent). root_fn(f) -> (x, y, yaw).
    Returns {frame: {bone: [rx, ry, rz]}} in character axes."""
    bones = chain["bones"]
    n = len(next(iter(tracks.values())))
    hang = chain.get("hang")
    w0 = 2 * math.pi * chain["freq"]
    k, c = w0 * w0, 2 * chain["zeta"] * w0

    def world(f, p):
        x, y, yaw = root_fn(f)
        r = _qrot(_yawq(yaw), p)
        return (x + r[0], y + r[1], r[2])

    # rest chain points per frame (world): joint of each bone, then a tip
    q0 = tracks[bones[-1]][0][1]
    if hang is not None:                                 # single hanging bone: tip hangs below in the bone's frame-0 attitude
        down_local = _qrot(_qconj(tuple(q0)), (0.0, 0.0, -1.0))
    rest = []
    for i in range(n):
        f = f0 + i
        pts = [world(f, tuple(tracks[b][i][0])) for b in bones]
        if hang is not None:
            d = _qrot(_yawq(root_fn(f)[2]), _qrot(tuple(tracks[bones[-1]][i][1]), down_local))
            pts.append(_add(pts[-1], _mul(_unit(d), hang)))
        else:
            seg = _sub(pts[-1], pts[-2]) if len(pts) > 1 else (0.0, 0.0, -1.0)
            pts.append(_add(pts[-1], _mul(_unit(seg), _len(seg) or 3.0)))
        rest.append(pts)
    L = [_len(_sub(rest[0][j + 1], rest[0][j])) for j in range(len(rest[0]) - 1)]
    P = [list(p) for p in rest[0]]
    V = [(0.0, 0.0, 0.0) for _ in P]
    sub = 6
    dt = 1.0 / 24.0 / sub
    out = {}
    for i in range(n):
        f = f0 + i
        for s in range(sub):
            u = (s + 1) / sub
            R = [tuple(a + (b - a) * u for a, b in zip(rest[max(0, i - 1)][j], rest[i][j])) for j in range(len(P))]
            P[0] = list(R[0])
            for j in range(1, len(P)):
                acc = _sub(_mul(_sub(R[j], tuple(P[j])), k), _mul(V[j], c))
                V[j] = _add(V[j], _mul(acc, dt))
                P[j] = list(_add(tuple(P[j]), _mul(V[j], dt)))
                # keep segment length (rigid parts)
                d = _sub(tuple(P[j]), tuple(P[j - 1]))
                P[j] = list(_add(tuple(P[j - 1]), _mul(_unit(d), L[j - 1])))
        # rotations, root first, accumulated down the chain (children inherit their parents' extra rotation)
        acc_q = (0.0, 0.0, 0.0, 1.0)
        yq = _yawq(root_fn(f)[2])
        frame_rot = {}
        for j, b in enumerate(bones):
            r_seg = _qrot(acc_q, _sub(rest[i][j + 1], rest[i][j]))
            s_seg = _sub(tuple(P[j + 1]), tuple(P[j]))
            dq, _ = _qarc(r_seg, s_seg, chain["max_deg"])
            acc_q = _qmul(dq, acc_q)
            frame_rot[b] = quat_to_rxyz(_qmul(_qconj(yq), _qmul(dq, yq)))      # world -> character axes
        out[f] = frame_rot
    return out


def keys_for(animset: str, cls: str, root_fn, frames, live) -> list[dict]:
    """Bridge keys (one per frame) for all of a character's chains; apply with live.perform(animset, keys, ease="linear")."""
    have = {c.split(" [")[0] for c in live.call("controls", undo=False, animset=animset)["controls"]}
    chains = []
    for ch in CHAINS.get(cls, []):                     # keep each chain up to its first bone without a control
        ok = []
        for b in ch["bones"]:
            if b not in have:
                break
            ok.append(b)
        if ok:
            chains.append(dict(ch, bones=ok, hang=ch.get("hang") if len(ok) == len(ch["bones"]) or len(ok) > 1 else ch.get("hang", 4.0)))
    if not chains:
        return []
    names = sorted({b for ch in chains for b in ch["bones"]})
    tracks = live.call("bone_track", undo=False, timeout=900, animset=animset, bones=names, f0=frames[0], f1=frames[1])
    per_frame: dict[int, dict] = {}
    for ch in chains:
        sim = simulate({b: tracks[b] for b in ch["bones"]}, ch, root_fn, frames[0], {})
        for f, rots in sim.items():
            per_frame.setdefault(f, {}).update(rots)
    return [{"frame": f, "rotate": r} for f, r in sorted(per_frame.items())]


def apply(animset: str, cls: str, root_fn, frames, live) -> int:
    keys = keys_for(animset, cls, root_fn, frames, live)
    if keys:
        live.perform(animset, keys, ease="linear")
    return len(keys)
