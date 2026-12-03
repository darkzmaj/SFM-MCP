"""Character grounding from real geometry (no hand-tuned vertical offsets).

* `Floor(bsp)`: the walkable surface height under any (x, y), from the map's brush faces (BSP v20, lumps 1/3/7/12/13).
* `sole_heights(mdl)`: how far below the model origin the lowest mesh vertex of each foot is in the reference pose (from .vvd + .mdl).
* `root_z(floor, xy, model)`: the root height that puts the soles on the floor.

Both are pure file parsing: they run without SFM and are unit-testable against the installed game files.
"""
from __future__ import annotations

import math
import struct
from functools import lru_cache
from pathlib import Path

# ---------------------------------------------------------------- BSP floor


class Floor:
    """Upward-facing brush faces of a BSP, queried by vertical ray. Faces steeper than `max_slope_deg` are ignored."""

    def __init__(self, bsp: str | Path, max_slope_deg: float = 50.0):
        b = Path(bsp).read_bytes()
        ident, ver = struct.unpack_from("<4si", b, 0)
        if ident != b"VBSP":
            raise ValueError(f"not a BSP: {bsp}")
        lump = lambda i: struct.unpack_from("<iiii", b, 8 + 16 * i)[:2]  # noqa: E731  (offset, length)
        o, n = lump(1)
        planes = [struct.unpack_from("<4f", b, o + 20 * k) for k in range(n // 20)]
        o, n = lump(3)
        verts = [struct.unpack_from("<3f", b, o + 12 * k) for k in range(n // 12)]
        o, n = lump(12)
        edges = [struct.unpack_from("<2H", b, o + 4 * k) for k in range(n // 4)]
        o, n = lump(13)
        surfedges = struct.unpack_from(f"<{n // 4}i", b, o)
        to, _ = lump(6)
        do, _ = lump(2)
        sto, _ = lump(44)
        sdo, _ = lump(43)

        def texname(ti: int) -> str:
            td = struct.unpack_from("<i", b, to + 72 * ti + 68)[0]
            sid = struct.unpack_from("<i", b, do + 32 * td + 12)[0]
            s = sdo + struct.unpack_from("<i", b, sto + 4 * sid)[0]
            return b[s:b.index(b"\0", s)].decode("ascii", "replace").upper()

        # world model only (model 0): brush-entity models are stored at their local origin and would put phantom floors at
        # the map origin. shortcut: doors/func_brush floors are ignored; add them with their entity origin if a shot needs one.
        mo, _ = lump(14)
        first, count = struct.unpack_from("<ii", b, mo + 40)
        o, n = lump(7)
        cos_max = math.cos(math.radians(max_slope_deg))
        self.faces = []                                   # (nx, ny, nz, d, poly[(x, y)], bbox)
        for k in range(first, first + count):
            pnum, side, onnode, firstedge, numedges, texinfo = struct.unpack_from("<HBBiHh", b, o + 56 * k)
            if texinfo < 0 or texname(texinfo).startswith("TOOLS/"):
                continue
            nx, ny, nz, d = planes[pnum]
            if side:
                nx, ny, nz, d = -nx, -ny, -nz, -d
            if nz < cos_max or numedges < 3:
                continue
            poly = []
            for e in surfedges[firstedge:firstedge + numedges]:
                v = verts[edges[e][0]] if e >= 0 else verts[edges[-e][1]]
                poly.append(v)
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            self.faces.append((nx, ny, nz, d, [(p[0], p[1]) for p in poly], (min(xs), min(ys), max(xs), max(ys))))

    def height(self, x: float, y: float, below: float = 1e9) -> float | None:
        """Highest walkable surface at (x, y) that is at or below `below` (a ray cast down from `below`)."""
        best = None
        for nx, ny, nz, d, poly, (x0, y0, x1, y1) in self.faces:
            if not (x0 - 1e-3 <= x <= x1 + 1e-3 and y0 - 1e-3 <= y <= y1 + 1e-3) or not _inside(poly, x, y):
                continue
            z = (d - nx * x - ny * y) / nz
            if z <= below + 1e-3 and (best is None or z > best):
                best = z
        return best


def _inside(poly, x, y) -> bool:
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        (xi, yi), (xj, yj) = poly[i], poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            c = not c
        j = i
    return c


# ---------------------------------------------------------------- model soles


@lru_cache(maxsize=None)
def bone_names(mdl: str) -> list[str]:
    b = Path(mdl).read_bytes()
    nbones, boneindex = struct.unpack_from("<ii", b, 156)
    out = []
    for i in range(nbones):
        base = boneindex + 216 * i
        (nameoff,) = struct.unpack_from("<i", b, base)
        s = base + nameoff
        out.append(b[s:b.index(b"\0", s)].decode("ascii", "replace"))
    return out


@lru_cache(maxsize=None)
def ref_vertices(mdl: str) -> list[tuple[tuple[float, float, float], tuple[int, ...], tuple[float, ...]]]:
    """Reference-pose vertices of the model's LOD0 mesh: (position, bone ids, weights). Position components are (a, b, height)
    in inches above the model origin."""
    v = Path(mdl).with_suffix(".vvd").read_bytes()
    ident, ver, chk, nlods = struct.unpack_from("<4siii", v, 0)
    if ident != b"IDSV":
        raise ValueError("not a VVD")
    nverts0 = struct.unpack_from("<i", v, 16)[0]
    nfix, fixoff, vertoff = struct.unpack_from("<iii", v, 48)
    up, sign = _up_axis(mdl)
    out = []
    order = _lod0_order(v, nverts0, nfix, fixoff)
    for idx in order:
        o = vertoff + 48 * idx
        w = struct.unpack_from("<3f", v, o)
        bones = struct.unpack_from("<3B", v, o + 12)
        nb = v[o + 15]
        p = struct.unpack_from("<3f", v, o + 16)
        h = sign * p[up]
        out.append(((p[0], p[1], h) if up != 2 else p, bones[:nb], w[:nb]))   # 3rd component is always height
    return out


@lru_cache(maxsize=None)
def _up_axis(mdl: str) -> tuple[int, float]:
    """Mesh up axis. hwm models are authored Y-up (studiomdl rotates them at load), so read it from the root bone's bind
    position (the pelvis is ~40 in above the origin along the up axis)."""
    b = Path(mdl).read_bytes()
    _, boneindex = struct.unpack_from("<ii", b, 156)
    m = struct.unpack_from("<12f", b, boneindex + 96)                  # bone 0 poseToBone (inverse bind, 3x4)
    r, t = (m[0:3], m[4:7], m[8:11]), (m[3], m[7], m[11])
    pos = [-(r[0][k] * t[0] + r[1][k] * t[1] + r[2][k] * t[2]) for k in range(3)]
    k = max(range(3), key=lambda i: abs(pos[i]))
    return k, (1.0 if pos[k] > 0 else -1.0)


def _lod0_order(v, nverts0, nfix, fixoff):
    if nfix == 0:
        return range(nverts0)
    order = []
    for k in range(nfix):
        lod, src, cnt = struct.unpack_from("<iii", v, fixoff + 12 * k)
        if lod >= 0:
            order.extend(range(src, src + cnt))
    return order


def sole_heights(mdl: str | Path, min_weight: float = 0.5) -> dict[str, float]:
    """Lowest reference-pose vertex z (model space) of the mesh bound to each foot (foot + toe bones), per side, plus 'min'."""
    names = bone_names(str(mdl))
    res: dict[str, float] = {}
    for side in ("R", "L"):
        ids = {i for i, n in enumerate(names) if n.endswith(f"_foot_{side}") or n.endswith(f"_toe_{side}")}
        zs = [p[2] for p, bones, w in ref_vertices(str(mdl)) if any(b in ids and wt >= min_weight for b, wt in zip(bones, w))]
        if zs:
            res[side] = min(zs)
    allz = [p[2] for p, _, _ in ref_vertices(str(mdl))]
    res["min"] = min(allz)
    return res


def root_z(floor: Floor, x: float, y: float, mdl: str | Path, probe_from: float = 1e9) -> float:
    """Root height that puts the lower sole of `mdl` exactly on the floor under (x, y)."""
    z = floor.height(x, y, probe_from)
    if z is None:
        raise ValueError(f"no walkable surface under ({x}, {y})")
    s = sole_heights(mdl)
    return z - min(s.get("R", s["min"]), s.get("L", s["min"]))
