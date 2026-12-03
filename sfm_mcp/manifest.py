"""Safe importer for SFMC Studio character manifests (`sfmc.character.manifest` v1).

Security model (the manifest is untrusted input):
* it is DATA only: parsed with `json`, never evaluated, never turned into code, shell commands or SFM scripts;
* every string that becomes a file reference must be a lowercase, relative, forward-slash `.mdl` path under `models/`
  with no `..`, no drive letters, no backslashes; anything else is rejected, not "cleaned";
* sizes are capped, unknown fields are ignored (not trusted), newer format versions are refused;
* unavailable assets are REPORTED (`missing`); nothing is silently substituted.
The SFM bridge stays on 127.0.0.1; importing a manifest never opens a network connection.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

FORMAT = "sfmc.character.manifest"
SUPPORTED_VERSION = 1
MAX_BYTES = 1_000_000
MAX_COSMETICS = 64
CLASSES = ("scout", "soldier", "pyro", "demoman", "heavy", "engineer", "medic", "sniper", "spy")
# Classes with a high-quality face model + audited rig data in this repo
ACTING_READY = ("scout", "engineer")
_PATH = re.compile(r"^models/[a-z0-9_][a-z0-9_./-]{0,200}\.mdl$")
_NAME = re.compile(r"^[A-Za-z0-9_ .:'()-]{1,80}$")
_BG = re.compile(r"^[a-z0-9_]{1,40}$")


class ManifestError(ValueError):
    """The manifest is malformed, unsafe or from an unsupported version."""


def safe_model_path(p: Any, what: str = "path") -> str:
    if not isinstance(p, str) or not _PATH.match(p) or ".." in p.split("/") or "//" in p:
        raise ManifestError(f"{what}: {p!r} is not a safe game-relative models/*.mdl path")
    return p


def _int(v: Any, what: str, lo: int = 0, hi: int = 10_000) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ManifestError(f"{what}: expected integer {lo}..{hi}, got {v!r}")
    return v


def _vec(v: Any, what: str, n: int = 3, lim: float = 10_000.0) -> list[float]:
    if not isinstance(v, list) or len(v) != n or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) <= lim for x in v):
        raise ManifestError(f"{what}: expected {n} numbers within +-{lim}")
    return [float(x) for x in v]


@dataclass
class Cosmetic:
    uid: str
    name: str
    model_path: str | None
    defindex: int | None
    paint_rgb: list[int] | None
    offset: list[float]
    rotation: list[float]
    scale: float
    visible: bool
    style: str | None = None


@dataclass
class Manifest:
    character_id: str
    name: str
    class_name: str | None
    type_id: str
    model_path: str | None
    team: str
    skin: int
    bodygroups: dict[str, int]
    cosmetics: list[Cosmetic]
    notes: dict[str, str] = field(default_factory=dict)       # personality / voice / animationNotes (text only)
    warnings: list[str] = field(default_factory=list)


def parse(source: str | bytes | Path | dict) -> Manifest:
    """Validate and normalise a manifest from a path, JSON text or an already-decoded dict."""
    if isinstance(source, Path) or (isinstance(source, str) and not source.lstrip().startswith("{")):
        p = Path(source)
        if p.stat().st_size > MAX_BYTES:
            raise ManifestError("manifest too large")
        raw = p.read_text(encoding="utf-8")
    elif isinstance(source, (str, bytes)):
        raw = source.decode("utf-8") if isinstance(source, bytes) else source
        if len(raw) > MAX_BYTES:
            raise ManifestError("manifest too large")
    else:
        raw = None
    try:
        d = source if raw is None else json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise ManifestError(f"not valid JSON: {e}") from None
    if not isinstance(d, dict):
        raise ManifestError("manifest must be a JSON object")
    if d.get("format") != FORMAT:
        raise ManifestError(f"format must be {FORMAT!r}")
    ver = d.get("formatVersion")
    if not isinstance(ver, int) or isinstance(ver, bool):
        raise ManifestError("formatVersion must be an integer")
    if ver > SUPPORTED_VERSION:
        raise ManifestError(f"manifest version {ver} is newer than this importer supports ({SUPPORTED_VERSION})")
    if ver < 1:
        raise ManifestError("unsupported formatVersion")
    for key in ("character", "model", "cosmetics"):
        if key not in d:
            raise ManifestError(f"missing required field {key!r}")
    ch, md = d["character"], d["model"]
    if not isinstance(ch, dict) or not isinstance(md, dict) or not isinstance(d["cosmetics"], list):
        raise ManifestError("character/model must be objects and cosmetics an array")
    warnings: list[str] = []
    profile = ch.get("profile") if isinstance(ch.get("profile"), dict) else {}
    name = str(profile.get("name") or "character")[:80]
    if not _NAME.match(name):
        name = re.sub(r"[^A-Za-z0-9_ .:'()-]", "_", name)[:80] or "character"
        warnings.append("character name contained unusual characters and was sanitised")
    cls = md.get("cosmeticClass")
    if cls is not None and cls not in CLASSES:
        raise ManifestError(f"model.cosmeticClass {cls!r} is not a TF2 class")
    team = md.get("team")
    if team not in ("red", "blu"):
        raise ManifestError("model.team must be 'red' or 'blu'")
    bgs = md.get("bodygroups") or {}
    if not isinstance(bgs, dict) or len(bgs) > 32:
        raise ManifestError("model.bodygroups must be an object (<= 32 entries)")
    bodygroups = {}
    for k, v in bgs.items():
        if not isinstance(k, str) or not _BG.match(k):
            raise ManifestError(f"bodygroup name {k!r} is not allowed")
        bodygroups[k] = _int(v, f"bodygroup {k}", 0, 63)
    model_path = md.get("modelPath")
    if model_path is not None:
        safe_model_path(model_path, "model.modelPath")
    cos_in = d["cosmetics"]
    if len(cos_in) > MAX_COSMETICS:
        raise ManifestError(f"too many cosmetics (max {MAX_COSMETICS})")
    cosmetics, seen = [], set()
    for i, c in enumerate(cos_in):
        if not isinstance(c, dict):
            raise ManifestError(f"cosmetics[{i}] must be an object")
        uid = str(c.get("uid", ""))[:80]
        if not uid or uid in seen:
            raise ManifestError(f"cosmetics[{i}]: missing or duplicate uid")
        seen.add(uid)
        mp = c.get("modelPath")
        if mp is not None:
            safe_model_path(mp, f"cosmetics[{i}].modelPath")
        tr = c.get("transform") if isinstance(c.get("transform"), dict) else {}
        paint = c.get("paint")
        rgb = None
        if isinstance(paint, dict):
            rgb = [_int(x, f"cosmetics[{i}].paint.rgb", 0, 255) for x in paint.get("rgb", [])]
            if len(rgb) != 3:
                raise ManifestError(f"cosmetics[{i}].paint.rgb must have 3 values")
        scale = tr.get("scale", 1)
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0.01 <= scale <= 20:
            raise ManifestError(f"cosmetics[{i}].transform.scale out of range")
        cosmetics.append(Cosmetic(
            uid=uid, name=str(c.get("name", ""))[:80], model_path=mp,
            defindex=_int(c["defindex"], f"cosmetics[{i}].defindex", 0, 10_000_000) if c.get("defindex") is not None else None,
            paint_rgb=rgb, offset=_vec(tr.get("offset", [0, 0, 0]), f"cosmetics[{i}].transform.offset"),
            rotation=_vec(tr.get("rotationDeg", [0, 0, 0]), f"cosmetics[{i}].transform.rotationDeg", lim=3600),
            scale=float(scale), visible=bool(c.get("visible", True)),
            style=(str(c["style"].get("name"))[:60] if isinstance(c.get("style"), dict) and c["style"].get("name") else None)))
    notes = {k: str(profile[k])[:2000] for k in ("personality", "voice", "animationNotes", "outfit") if isinstance(profile.get(k), str)}
    return Manifest(character_id=str(ch.get("id", ""))[:80], name=name, class_name=cls, type_id=str(md.get("typeId", ""))[:80],
                    model_path=model_path, team=team, skin=_int(md.get("skin", 0), "model.skin", 0, 31), bodygroups=bodygroups,
                    cosmetics=cosmetics, notes=notes, warnings=warnings)


def hwm_path(model_path: str) -> str:
    """`models/player/scout.mdl` -> `models/player/hwm/scout.mdl` (the high-quality face model used for acting)."""
    m = re.match(r"^models/player/([a-z_]+)\.mdl$", model_path)
    return f"models/player/hwm/{m.group(1)}.mdl" if m else model_path


def plan(m: Manifest, exists: Callable[[str], bool]) -> dict[str, Any]:
    """Resolve what can be rebuilt locally. `exists(game_relative_path)` answers from the local install.

    Returns {"base": {...}, "cosmetics": [{... "status": "available"|"missing"|"hidden"}], "missing": [...], "warnings": [...]}.
    Nothing is substituted: a missing cosmetic stays missing."""
    warnings = list(m.warnings)
    base_path = m.model_path or (f"models/player/{m.class_name}.mdl" if m.class_name else None)
    base: dict[str, Any] = {"requested": base_path, "class": m.class_name, "team": m.team, "skin": m.skin,
                            "bodygroups": m.bodygroups}
    missing: list[str] = []
    if base_path is None:
        raise ManifestError("manifest has no base model path and no TF2 class")
    chosen = None
    for cand in (hwm_path(base_path), base_path):
        if exists(cand):
            chosen = cand
            break
    if chosen is None:
        missing.append(base_path)
        warnings.append(f"base model {base_path} is not installed locally")
    base["resolved"] = chosen
    base["acting_ready"] = bool(chosen and chosen.startswith("models/player/hwm/") and m.class_name in ACTING_READY)
    if chosen and chosen == base_path and hwm_path(base_path) != base_path:
        warnings.append("high-quality face model (hwm) not found; facial animation will be limited")
    cos_out = []
    for c in m.cosmetics:
        entry = {"uid": c.uid, "name": c.name, "defindex": c.defindex, "model_path": c.model_path, "paint_rgb": c.paint_rgb,
                 "offset": c.offset, "rotation": c.rotation, "scale": c.scale}
        if not c.visible:
            entry["status"] = "hidden"
        elif not c.model_path:
            entry["status"] = "missing"
            entry["reason"] = "manifest has no model path for this item"
            missing.append(c.name or c.uid)
        elif exists(c.model_path):
            entry["status"] = "available"
        else:
            entry["status"] = "missing"
            entry["reason"] = "model not installed locally"
            missing.append(c.model_path)
        cos_out.append(entry)
    return {"base": base, "cosmetics": cos_out, "missing": missing, "warnings": warnings,
            "notes": m.notes, "name": m.name}
