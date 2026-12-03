"""Tests for the reference-video skill library and its tools.

These tests never touch reference footage. The analyzer test generates its
own synthetic clip with FFmpeg and is skipped when FFmpeg is missing.
"""

import copy
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from sfm_mcp.skills import SkillLibrary

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "video-library"


def _load_tool(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


validator = _load_tool("validate_video_library")
analyzer = _load_tool("analyze_reference")


@pytest.fixture(scope="module")
def catalog():
    errors: list[str] = []
    cat = validator.load_catalog(errors)
    assert errors == []
    return cat


@pytest.fixture(scope="module")
def skills(catalog):
    errors: list[str] = []
    return validator.load_skills(errors, catalog)


def test_full_validator_passes():
    assert validator.main([]) == 0


def test_catalog_lists_unique_videos_and_blocked_footage(catalog):
    data = json.loads((LIB / "catalog.json").read_text(encoding="utf-8"))
    ids = [v["video_id"] for v in data["videos"]]
    assert len(ids) == len(set(ids)) == 16
    assert all(v["access"]["metadata"] == "VERIFIED" for v in data["videos"])
    # No footage has been inspected, so no entry may claim otherwise.
    assert all(v["access"]["footage"] == "BLOCKED" and v["inspected_portions"] == []
               for v in data["videos"])


def test_every_skill_is_proposed_without_evidence(skills):
    assert skills, "library must not be empty"
    for s in skills.values():
        p = s["parameters"]
        assert p["status"] == "PROPOSED"
        assert s["provenance"]["evidence"] == []
        assert p["confidence"] <= 0.3


def test_skills_load_through_existing_skill_library(skills):
    lib = SkillLibrary(LIB / "skills")
    loaded = {s.id for s in lib.list()}
    assert loaded == set(skills)
    hits = [s.id for _, s in lib.search("composite")]
    assert "comp-dialogue-exchange" in hits


def test_composites_reference_existing_components(skills):
    for s in skills.values():
        if s["parameters"]["category"] == "composite":
            for comp in s["parameters"]["components"]:
                assert comp in skills and comp != s["id"]


def _base_skill(**overrides):
    skill = {
        "id": "test-skill",
        "name": "Test skill",
        "description": "d",
        "steps": ["one"],
        "tags": ["t"],
        "parameters": {
            "schema": "sfm-video-skill/1", "category": "animation", "status": "PROPOSED",
            "confidence": 0.2, "purpose": "p", "applicable_characters": [],
            "observed_behavior": "none inspected", "required_assets": [],
            "animation_parameters": "a", "timing_guidance": "t", "camera_lighting": "c",
            "audio_sync_guidance": "s", "prerequisites": [], "known_limitations": [],
            "related_skills": [], "sfm_test_status": "not_run",
        },
        "provenance": {"source": "proposed", "reference_video_ids": [], "evidence": []},
        "created_at": "2026-11-17T00:00:00+00:00",
    }
    skill.update(overrides)
    return skill


def _check(skill, catalog=None):
    errors: list[str] = []
    skills = {skill["id"]: skill}
    validator.check_skill_rules(skills, catalog or {}, errors)
    return errors


def test_rules_reject_proposed_skill_with_evidence(catalog):
    s = _base_skill()
    s["provenance"]["evidence"] = [{"video_id": "jHgZh4GV9G0", "timestamp_range": "00:01-00:04",
                                    "footage_inspected": True}]
    assert any("must not carry evidence" in e for e in _check(s, catalog))


def test_rules_reject_observed_without_footage(catalog):
    s = _base_skill()
    s["parameters"]["status"] = "OBSERVED"
    s["provenance"]["source"] = "video_analysis"
    s["provenance"]["reference_video_ids"] = ["jHgZh4GV9G0"]
    s["provenance"]["evidence"] = [{"video_id": "jHgZh4GV9G0", "timestamp_range": "00:01-00:04",
                                    "footage_inspected": True}]
    errors = _check(s, catalog)
    assert any("not VERIFIED" in e for e in errors)  # catalog says footage is BLOCKED


def test_rules_reject_tested_without_sfm_run():
    s = _base_skill()
    s["parameters"]["status"] = "TESTED"
    s["parameters"]["sfm_test_status"] = "passed"
    assert any("TESTED requires a real SFM run record" in e for e in _check(s))


def test_rules_reject_unknown_related_skill():
    s = _base_skill()
    s["parameters"]["related_skills"] = ["does-not-exist"]
    assert any("unknown skill reference" in e for e in _check(s))


def test_schema_rejects_bad_timestamp_format(catalog):
    s = _base_skill()
    s["provenance"]["evidence"] = [{"video_id": "x", "timestamp_range": "3 seconds",
                                    "footage_inspected": True}]
    schema = json.loads((LIB / "schema.json").read_text(encoding="utf-8"))
    errors: list[str] = []
    validator.validate_value(s, schema, "root", errors)
    assert any("does not match" in e for e in errors)


def test_schema_rejects_unknown_top_level_key():
    s = copy.deepcopy(_base_skill())
    s["extra"] = 1  # would break sfm_mcp.skills.Skill(**data)
    schema = json.loads((LIB / "schema.json").read_text(encoding="utf-8"))
    errors: list[str] = []
    validator.validate_value(s, schema, "root", errors)
    assert any("unexpected key 'extra'" in e for e in errors)


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
                    reason="FFmpeg not installed")
def test_analyzer_on_generated_clip(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=red:s=320x240:d=3",
        "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=3",
        "-f", "lavfi", "-i", "sine=f=440:d=2",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=4",
        "-filter_complex", "[0][1]concat=n=2:v=1:a=0[v];[2][3]concat=n=2:v=0:a=1[a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(clip)], check=True)
    out = tmp_path / "work"
    assert analyzer.main([str(clip), "--out", str(out)]) == 0
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert report["mechanical_measurements_only"] is True
    assert report["footage_inspected"] is False  # the script never claims inspection
    assert any(abs(t - 3.0) < 0.2 for t in report["scene_changes"])
    assert report["silences"] and abs(report["silences"][0]["start"] - 2.0) < 0.2
    assert report["frames"]["sampled"] >= 5
