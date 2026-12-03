"""MCP tools for the Character Studio manifest importer (validate offline, rebuild in the running SFM)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import character_import, live, manifest
from .live_tools import _safe


def register(mcp) -> None:
    @mcp.tool()
    def sfm_character_validate(path: str) -> dict[str, Any]:
        """Validate a Studio manifest (sfmc.character.manifest v1) and plan the rebuild. Offline checks always run; if
        SFM is running the plan also reports which models are installed. Nothing is executed or spawned."""
        try:
            m = manifest.parse(Path(path))
        except (manifest.ManifestError, OSError) as e:
            return {"ok": False, "error": str(e)}
        try:
            plan = manifest.plan(m, character_import.make_exists(m))
            return {"ok": True, "checked_against": "running SFM file system", "plan": plan}
        except live.BridgeError:
            return {"ok": True, "checked_against": "nothing (SFM not running): structure valid only",
                    "name": m.name, "class": m.class_name, "team": m.team, "skin": m.skin, "bodygroups": m.bodygroups,
                    "cosmetics": [c.name for c in m.cosmetics]}

    @mcp.tool()
    def sfm_live_import_character(path: str, animset: str = "", position: list[float] | None = None, yaw: float = 0.0,
                                  dry_run: bool = False) -> dict[str, Any]:
        """Rebuild a Studio manifest in the running SFM: spawn the high-quality (hwm) class model with the manifest's
        skin and bodygroups. Missing models are reported, never substituted. Cosmetic attachment is NOT implemented."""
        return _safe(lambda: character_import.import_character(Path(path), animset or None, position, yaw, dry_run))
