# -*- coding: utf-8 -*-
"""sfm-mcp character import helpers (Python 2.7, inside SFM). Called through live.run_py: `import sfm_mcp_character as C`.

Kept apart from sfm_mcp_scene.py so the Character Studio importer does not touch the scene module.
"""
import sys

import sfm_mcp_scene as S


def _m(name):
    return sys.modules[name]



def files_exist(paths):
    """{path: bool} for game-relative paths, asked of SFM's own file system (loose files AND VPK archives)."""
    vs = _m("vs")
    out = {}
    for p in paths:
        p = str(p)
        out[p] = bool(vs.g_pFullFileSystem.FileExists(p, "GAME"))
    return out


def bodygroups(animset, shot=None):
    """Bodygroups of a model animation set: [{name, models, base, index}] plus the combined body value and skin."""
    sh = S._shot(shot)
    a = S._animset(animset, sh)
    gm = a.GetValue("gameModel")
    body = gm.GetBody()
    rows = []
    for i in range(gm.GetBodyPartCount()):
        bp = gm.GetBodyPart(i)
        n, base = int(bp.nummodels), int(bp.base)
        rows.append({"name": S._s(bp.pszName()), "models": n, "base": base, "index": (body // base) % n if n else 0})
    return {"body": int(body), "skin": int(gm.GetSkin()), "skins": int(gm.GetSkinCount()), "groups": rows}


def set_bodygroups(animset, groups, skin=None, shot=None):
    """Apply {bodygroup name: model index} and optionally a skin. Unknown names/indices raise (never ignored)."""
    info = bodygroups(animset, shot)
    sh = S._shot(shot)
    gm = S._animset(animset, sh).GetValue("gameModel")
    by = dict((g["name"], g) for g in info["groups"])
    body = info["body"]
    for name, idx in groups.items():
        g = by.get(name)
        if g is None:
            raise ValueError("model has no bodygroup %r (has: %s)" % (name, sorted(by)))
        if not 0 <= int(idx) < g["models"]:
            raise ValueError("bodygroup %r index %s out of range 0..%d" % (name, idx, g["models"] - 1))
        body += (int(idx) - g["index"]) * g["base"]
    gm.SetBody(int(body))
    if skin is not None:
        if not 0 <= int(skin) < info["skins"]:
            raise ValueError("skin %s out of range 0..%d" % (skin, info["skins"] - 1))
        gm.SetSkin(int(skin))
    return bodygroups(animset, shot)

