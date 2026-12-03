import pytest

from sfm_mcp.skills import Skill, SkillError, SkillLibrary, slugify


def test_slugify():
    assert slugify("  Camera Dolly -- Push In!  ") == "camera-dolly-push-in"
    with pytest.raises(SkillError):
        slugify("!!!")


def test_create_get_list_delete_roundtrip(tmp_path):
    lib = SkillLibrary(tmp_path)
    s = lib.create("Eye Blink", "Blink with lid and brow follow",
                   steps=["close lids in 3 frames", "open after 4"],
                   tags=["Face", "blink"], parameters={"frames": 3})
    assert s.id == "eye-blink" and s.tags == ["blink", "face"]
    got = lib.get("eye-blink")
    assert got.steps[1] == "open after 4" and got.parameters == {"frames": 3}
    assert [x.id for x in lib.list()] == ["eye-blink"]
    lib.delete("eye-blink")
    assert lib.list() == []


def test_duplicates_need_overwrite(tmp_path):
    lib = SkillLibrary(tmp_path)
    lib.create("Walk", "v1")
    with pytest.raises(SkillError, match="already exists"):
        lib.create("Walk", "v2")
    assert lib.create("Walk", "v2", overwrite=True).description == "v2"


def test_invalid_ids_rejected_including_path_traversal(tmp_path):
    lib = SkillLibrary(tmp_path)
    for bad in ["../evil", "a/b", "", "UPPER", "-lead"]:
        with pytest.raises(SkillError):
            lib.get(bad)
    with pytest.raises(SkillError):
        Skill("../x", "n", "d")


def test_missing_skill_errors(tmp_path):
    lib = SkillLibrary(tmp_path)
    with pytest.raises(SkillError):
        lib.get("nope")
    with pytest.raises(SkillError):
        lib.delete("nope")


def test_search_ranks_tags_above_body(tmp_path):
    lib = SkillLibrary(tmp_path)
    lib.create("Dolly Shot", "smooth camera move", tags=["camera"])
    lib.create("Explosion", "camera shake when it hits", tags=["fx"])
    results = lib.search("camera")
    assert [s.id for _, s in results] == ["dolly-shot", "explosion"]
    assert lib.search("") == []
    assert lib.search("zzzz") == []


def test_persistence_survives_new_instance(tmp_path):
    SkillLibrary(tmp_path).create("Lip Sync", "match phonemes", tags=["face"])
    fresh = SkillLibrary(tmp_path)
    assert fresh.get("lip-sync").description == "match phonemes"
    assert fresh.get("lip-sync").provenance == {"source": "manual"}


def test_empty_directory_lists_nothing(tmp_path):
    assert SkillLibrary(tmp_path / "missing").list() == []
