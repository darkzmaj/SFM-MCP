#!/usr/bin/env python3
"""Validate the reference-video skill library and (optionally) build its index.

Checks, in order:
  1. catalog.json: unique video IDs, allowed categories, footage/audio access
     values consistent with the inspected-portion records.
  2. schema.json: every skill file is validated against the schema (a small
     built-in validator, so no third-party dependency is needed).
  3. Status rules: PROPOSED skills carry no evidence; OBSERVED/INFERRED need
     evidence from footage that is marked VERIFIED in the catalog; TESTED needs
     a real SFM run record.
  4. Cross-references: reference IDs, related_skills and composite components
     must resolve.
  5. Compatibility: each file loads through sfm_mcp.skills.Skill / SkillLibrary,
     the same loader the MCP server uses.
  6. No media files (video, audio, extracted frames) are stored in the library.

Usage:
    python tools/validate_video_library.py                 # validate only
    python tools/validate_video_library.py --write-index   # also write INDEX.json/INDEX.md
    python tools/validate_video_library.py --search "camera shake"

Exit status is 0 when there are no errors, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "video-library"
sys.path.insert(0, str(ROOT))

from sfm_mcp.skills import Skill, SkillLibrary  # noqa: E402

MEDIA_SUFFIXES = {
    ".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v",
    ".mp3", ".wav", ".ogg", ".m4a", ".flac", ".opus",
    ".png", ".jpg", ".jpeg", ".bmp", ".gif",
}
CATEGORIES = {"voice", "animation", "mouth", "sound", "music", "cinematic_vfx", "misc", "composite"}
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


# ---- minimal JSON Schema subset ---------------------------------------------

def _type_ok(value, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    raise ValueError(f"unsupported type in schema: {expected}")


def validate_value(value, schema: dict, path: str, errors: list[str]) -> None:
    """Validate against the subset used by video-library/schema.json."""
    if "type" in schema and not _type_ok(value, schema["type"]):
        errors.append(f"{path}: expected {schema['type']}, got {type(value).__name__}")
        return
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: must equal {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in {schema['enum']}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required key '{key}'")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in props:
                    errors.append(f"{path}: unexpected key '{key}'")
        for key, sub in props.items():
            if key in value:
                validate_value(value[key], sub, f"{path}.{key}", errors)
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            validate_value(item, schema["items"], f"{path}[{i}]", errors)


# ---- library checks -----------------------------------------------------------

def load_catalog(errors: list[str]) -> dict[str, dict]:
    path = LIB / "catalog.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    by_id: dict[str, dict] = {}
    for video in data.get("videos", []):
        vid = video.get("video_id", "")
        where = f"catalog[{vid or '?'}]"
        if not VIDEO_ID_RE.match(vid):
            errors.append(f"{where}: invalid video_id")
        if vid in by_id:
            errors.append(f"{where}: duplicate video_id")
        by_id[vid] = video
        for cat in video.get("categories", []):
            if cat not in CATEGORIES or cat == "composite":
                errors.append(f"{where}: invalid category {cat!r}")
        access = video.get("access", {})
        if access.get("footage") not in {"BLOCKED", "VERIFIED"}:
            errors.append(f"{where}: footage access must be BLOCKED or VERIFIED")
        if access.get("metadata") != "VERIFIED":
            errors.append(f"{where}: metadata access should be VERIFIED")
        if video.get("inspected_portions") and access.get("footage") != "VERIFIED":
            errors.append(f"{where}: inspected portions recorded but footage is not VERIFIED")
        if access.get("footage") == "BLOCKED" and video.get("analysis_report") is not None:
            errors.append(f"{where}: analysis_report set but footage is BLOCKED")
    summary = data.get("summary", {})
    if summary.get("unique_videos") != len(by_id):
        errors.append(f"catalog summary.unique_videos={summary.get('unique_videos')} but {len(by_id)} entries")
    blocked = sum(v["access"]["footage"] == "BLOCKED" for v in by_id.values())
    if summary.get("footage_blocked") != blocked:
        errors.append(f"catalog summary.footage_blocked={summary.get('footage_blocked')} but {blocked} blocked")
    return by_id


def load_skills(errors: list[str], catalog: dict[str, dict]) -> dict[str, dict]:
    schema = json.loads((LIB / "schema.json").read_text(encoding="utf-8"))
    skills: dict[str, dict] = {}
    for path in sorted((LIB / "skills").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}: invalid JSON ({exc})")
            continue
        local: list[str] = []
        validate_value(data, schema, path.name, local)
        if isinstance(data, dict) and data.get("id") != path.stem:
            local.append(f"{path.name}: id {data.get('id')!r} must match filename")
        try:
            Skill(**data)  # the MCP server's own loader
        except (TypeError, ValueError) as exc:
            local.append(f"{path.name}: rejected by sfm_mcp.skills.Skill ({exc})")
        errors.extend(local)
        if not local:
            skills[data["id"]] = data
    return skills


def check_skill_rules(skills: dict[str, dict], catalog: dict[str, dict], errors: list[str]) -> None:
    for sid, s in skills.items():
        p = s["parameters"]
        prov = s["provenance"]
        status = p["status"]
        where = f"{sid}"
        for vid in prov["reference_video_ids"]:
            if vid not in catalog:
                errors.append(f"{where}: reference video {vid} not in catalog")
        for ev in prov["evidence"]:
            vid = ev["video_id"]
            if vid not in catalog:
                errors.append(f"{where}: evidence video {vid} not in catalog")
            elif catalog[vid]["access"]["footage"] != "VERIFIED":
                errors.append(f"{where}: evidence cites {vid}, whose footage is not VERIFIED")
            if vid not in prov["reference_video_ids"]:
                errors.append(f"{where}: evidence video {vid} missing from reference_video_ids")

        if status == "PROPOSED":
            if prov["evidence"]:
                errors.append(f"{where}: PROPOSED skills must not carry evidence")
            if p["confidence"] > 0.3:
                errors.append(f"{where}: PROPOSED confidence must be <= 0.3")
            if p["observed_behavior"] != "none inspected":
                errors.append(f"{where}: PROPOSED observed_behavior must read 'none inspected'")
        if status in ("OBSERVED", "INFERRED") and not prov["evidence"]:
            errors.append(f"{where}: {status} requires evidence")
        if status == "OBSERVED" and prov["source"] != "video_analysis":
            errors.append(f"{where}: OBSERVED requires provenance.source 'video_analysis'")
        if status == "TESTED" and not prov.get("sfm_tests"):
            errors.append(f"{where}: TESTED requires a real SFM run record in provenance.sfm_tests")
        if p["sfm_test_status"] == "passed" and status != "TESTED":
            errors.append(f"{where}: sfm_test_status 'passed' requires status TESTED")
        if status == "TESTED" and p["sfm_test_status"] != "passed":
            errors.append(f"{where}: TESTED requires sfm_test_status 'passed'")

        is_composite = p["category"] == "composite"
        if is_composite != (prov["source"] == "composite"):
            errors.append(f"{where}: composite category and provenance.source 'composite' must agree")
        comps = p.get("components", [])
        if is_composite and len(comps) < 2:
            errors.append(f"{where}: composite needs at least two components")
        if not is_composite and comps:
            errors.append(f"{where}: only composite skills may list components")
        for ref in comps + p["related_skills"]:
            if ref == sid:
                errors.append(f"{where}: references itself")
            elif ref not in skills:
                errors.append(f"{where}: unknown skill reference {ref!r}")


def check_no_media(errors: list[str]) -> None:
    for path in LIB.rglob("*"):
        if path.is_file() and path.suffix.lower() in MEDIA_SUFFIXES:
            errors.append(f"{path.relative_to(ROOT)}: media file must not be stored in the repository")


def build_index(skills: dict[str, dict], catalog: dict[str, dict]) -> None:
    rows = []
    for sid in sorted(skills):
        s = skills[sid]
        p = s["parameters"]
        rows.append({
            "id": sid,
            "name": s["name"],
            "category": p["category"],
            "status": p["status"],
            "confidence": p["confidence"],
            "tags": s["tags"],
            "components": p.get("components", []),
            "related_skills": p["related_skills"],
            "reference_video_ids": s["provenance"]["reference_video_ids"],
            "description": s["description"],
        })
    (LIB / "INDEX.json").write_text(json.dumps({"skills": rows}, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Skill index",
        "",
        "Generated by `tools/validate_video_library.py --write-index`. Do not edit by hand.",
        "",
        "| ID | Category | Status | Confidence | Name |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| `{r['id']}` | {r['category']} | {r['status']} | {r['confidence']} | {r['name']} |")
    lines += ["", "## Reference videos", "", "| Video ID | Title | Footage | Categories |", "|---|---|---|---|"]
    for vid, v in catalog.items():
        lines.append(f"| `{vid}` | {v['title']} | {v['access']['footage']} | {', '.join(v['categories'])} |")
    (LIB / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write-index", action="store_true", help="write INDEX.json and INDEX.md")
    parser.add_argument("--search", metavar="QUERY", help="keyword search via SkillLibrary.search")
    args = parser.parse_args(argv)

    errors: list[str] = []
    catalog = load_catalog(errors)
    skills = load_skills(errors, catalog)
    check_skill_rules(skills, catalog, errors)
    check_no_media(errors)

    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    by_status: dict[str, int] = {}
    by_cat: dict[str, int] = {}
    for s in skills.values():
        by_status[s["parameters"]["status"]] = by_status.get(s["parameters"]["status"], 0) + 1
        by_cat[s["parameters"]["category"]] = by_cat.get(s["parameters"]["category"], 0) + 1
    print(f"OK: {len(catalog)} catalog videos, {len(skills)} skills")
    print(f"  by status:   {dict(sorted(by_status.items()))}")
    print(f"  by category: {dict(sorted(by_cat.items()))}")

    if args.write_index:
        build_index(skills, catalog)
        print("  wrote video-library/INDEX.json and INDEX.md")
    if args.search:
        for score, s in SkillLibrary(LIB / "skills").search(args.search):
            print(f"  {score:5.1f}  {s.id}  {s.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
