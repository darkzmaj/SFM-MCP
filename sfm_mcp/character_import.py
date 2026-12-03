"""Rebuild a validated Studio manifest inside a running SFM (see manifest.py for the safety rules).

Verified here: base model (hwm preferred), skin, bodygroups, availability report. NOT done: cosmetic attachment."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import live
from . import manifest as M


def _c(expr: str, undo: bool = False, label: str | None = None):
    """Run `sfm_mcp_character.<expr>` inside SFM. Arguments are passed as JSON text (never formatted into code)."""
    return live.result(live.run_py("import sfm_mcp_character as C\n" + expr, 60, undo=undo, label=label))


def local_exists(paths: list[str]) -> dict[str, bool]:
    """Ask SFM's file system (loose files and VPKs) which game-relative paths exist."""
    safe = [M.safe_model_path(p) for p in paths]
    return _c("C.files_exist(__import__('json').loads(%r))" % json.dumps(safe)) if safe else {}


def make_exists(m: M.Manifest):
    """Batch-resolve every path the plan may ask about, then answer from the cache."""
    want: list[str] = []
    base = m.model_path or (f"models/player/{m.class_name}.mdl" if m.class_name else None)
    if base:
        want += [M.hwm_path(base), base]
    want += [c.model_path for c in m.cosmetics if c.model_path and c.visible]
    cache = local_exists(sorted(set(want)))
    return lambda p: bool(cache.get(p, False))


def import_character(source: str | Path | dict, animset: str | None = None, position: list[float] | None = None,
                     yaw: float = 0.0, dry_run: bool = False) -> dict[str, Any]:
    """Validate, resolve against the local install, then (unless dry_run) spawn the base model with skin/bodygroups.

    Cosmetics are reported with their status (attachment is not implemented, see below)."""
    m = M.parse(source)
    p = M.plan(m, make_exists(m))
    result: dict[str, Any] = {"plan": p, "spawned": None, "applied": {}, "cosmetics_attached": [], "cosmetics_not_attached": []}
    if dry_run or p["base"]["resolved"] is None:
        return result
    name = animset or (p["name"].replace(" ", "_")[:40] or "character")
    live.show_animset_editor()
    spawned = live.call_ctx("create_model", f"Claude: import {name}", model=p["base"]["resolved"], name=name,
                            position=position, rotation=[0, yaw, 0], skin=m.skin)
    result["spawned"] = spawned
    if m.bodygroups:
        result["applied"]["bodygroups"] = _c("C.set_bodygroups(%r, __import__('json').loads(%r))" % (name, json.dumps(m.bodygroups)),
                                             undo=True, label="Claude: bodygroups")
    result["applied"]["model"] = _c("C.bodygroups(%r)" % name)
    for c in p["cosmetics"]:
        reason = c.get("reason", "")
        if c["status"] == "available":
            # Probed: gameModel has no bone-merge attribute and the scripting API only offers dag parenting, which
            # would misplace hats. Not attaching is honest; floating cosmetics at the origin would be wrong.
            reason = "model is installed, but bone-merge attachment is not implemented (no verified SFM scripting API)"
        result["cosmetics_not_attached"].append({"name": c["name"], "status": c["status"], "reason": reason})
    return result
