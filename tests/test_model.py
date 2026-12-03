import json

import pytest

from sfm_mcp.model import Scene, SceneError, Track


def make_scene():
    s = Scene("demo", fps=24)
    s.add_model("actor", "models/characters/example.mdl")
    s.add_bone("actor", "root")
    s.add_bone("actor", "spine", parent="root")
    s.add_camera("cam1", fov=60)
    return s


def test_scene_defaults_and_summary():
    s = Scene()
    assert s.name == "untitled" and s.fps == 30
    assert s.summary()["keyframes"] == 0 and s.duration == 0.0


@pytest.mark.parametrize("fps", [0, 241])
def test_fps_bounds(fps):
    with pytest.raises(SceneError):
        Scene("x", fps=fps)


def test_duplicate_names_rejected():
    s = make_scene()
    with pytest.raises(SceneError, match="already exists"):
        s.add_camera("cam1")
    with pytest.raises(SceneError, match="already exists"):
        s.add_bone("actor", "spine")


def test_bone_parent_must_exist():
    s = make_scene()
    with pytest.raises(SceneError, match="parent"):
        s.add_bone("actor", "hand", parent="missing")


def test_forbidden_characters_rejected():
    s = Scene()
    for bad in ["a'b", 'a"b', "a\\b", "a\nb", "   "]:
        with pytest.raises(SceneError):
            s.add_camera(bad)


def test_fov_range():
    s = Scene()
    with pytest.raises(SceneError):
        s.add_camera("c", fov=0)
    with pytest.raises(SceneError):
        s.add_camera("c", fov=float("nan"))


def test_keyframe_requires_known_target_and_valid_channel():
    s = make_scene()
    s.add_keyframe("actor.spine", "rot_x", 0.0, 10.0)
    with pytest.raises(SceneError, match="unknown target"):
        s.add_keyframe("actor.hand", "rot_x", 0.0, 1.0)
    with pytest.raises(SceneError):
        Track("cam1", "bogus")
    with pytest.raises(SceneError):
        s.add_keyframe("cam1", "rot_x", -1.0, 1.0)  # negative time


def test_keys_sorted_and_replaced_at_same_time():
    s = make_scene()
    s.add_keyframe("cam1", "pos_x", 2.0, 5.0)
    s.add_keyframe("cam1", "pos_x", 0.5, 1.0)
    s.add_keyframe("cam1", "pos_x", 2.0, 9.0)  # replaces
    keys = s.tracks[("cam1", "pos_x")].keys
    assert [k.time for k in keys] == [0.5, 2.0]
    assert keys[1].value == 9.0


def test_sample_linear_and_clamping():
    s = make_scene()
    s.add_keyframe("cam1", "pos_x", 0.0, 0.0)
    s.add_keyframe("cam1", "pos_x", 2.0, 10.0)
    assert s.sample("cam1", "pos_x", 1.0) == pytest.approx(5.0)
    assert s.sample("cam1", "pos_x", -5.0) == 0.0
    assert s.sample("cam1", "pos_x", 99.0) == 10.0


def test_sample_step_holds_previous_value():
    s = make_scene()
    s.add_keyframe("cam1", "pos_x", 0.0, 0.0)
    s.add_keyframe("cam1", "pos_x", 2.0, 10.0, interp="step")
    assert s.sample("cam1", "pos_x", 1.9) == 0.0
    assert s.sample("cam1", "pos_x", 2.0) == 10.0


def test_sample_smooth_is_eased_and_midpoint_matches():
    s = make_scene()
    s.add_keyframe("cam1", "pos_x", 0.0, 0.0)
    s.add_keyframe("cam1", "pos_x", 2.0, 10.0, interp="smooth")
    assert s.sample("cam1", "pos_x", 1.0) == pytest.approx(5.0)
    # smoothstep at t=0.125 is 3t^2 - 2t^3 = 0.04296875, scaled by the 10-unit delta
    assert s.sample("cam1", "pos_x", 0.25) == pytest.approx(10 * 0.04296875)
    assert s.sample("cam1", "pos_x", 0.25) < 10 * 0.125  # eased below linear


def test_sample_without_track_errors():
    with pytest.raises(SceneError):
        make_scene().sample("cam1", "pos_y", 0.0)


def test_shot_validation_and_camera_reference():
    s = make_scene()
    s.add_shot("intro", 0.0, 3.0, camera="cam1")
    with pytest.raises(SceneError):
        s.add_shot("bad", 3.0, 3.0)
    with pytest.raises(SceneError, match="camera"):
        s.add_shot("bad2", 0.0, 1.0, camera="nope")


def test_light_validation():
    s = Scene()
    with pytest.raises(SceneError):
        s.add_light("l", kind="laser")
    with pytest.raises(SceneError):
        s.add_light("l2", color=(256, 0, 0))
    with pytest.raises(SceneError):
        s.add_light("l3", intensity=-1)


def test_duration_and_frame_conversion():
    s = make_scene()
    s.add_keyframe("cam1", "pos_x", 1.5, 1.0)
    s.add_shot("s", 0.0, 4.0)
    assert s.duration == 4.0
    assert s.frame_of(1.5) == 36  # 24 fps


def test_save_load_roundtrip(tmp_path):
    s = make_scene()
    s.add_keyframe("actor.spine", "rot_x", 0.5, 30.0, interp="smooth")
    s.add_light("key", kind="spot", intensity=2.5, color=(255, 200, 100))
    s.add_audio("vo", "sound/vo.wav", start=1.0)
    s.add_effect("quake", "shake", {"amp": 0.2})
    s.add_shot("wide", 0.0, 5.0, camera="cam1")
    path = s.save(tmp_path / "scene.json")
    loaded = Scene.load(path)
    assert loaded.to_dict() == s.to_dict()
    assert json.loads(path.read_text())["schema_version"] == 1


def test_load_rejects_bad_schema_and_cycles(tmp_path):
    data = make_scene().to_dict()
    data["schema_version"] = 99
    with pytest.raises(SceneError, match="schema_version"):
        Scene.from_dict(data)

    data = make_scene().to_dict()
    data["models"]["actor"]["bones"] = {
        "a": {"name": "a", "parent": "b"},
        "b": {"name": "b", "parent": "a"},
    }
    with pytest.raises(SceneError, match="cycle"):
        Scene.from_dict(data)


def test_atomic_save_leaves_no_tmp_file(tmp_path):
    make_scene().save(tmp_path / "s.json")
    assert [p.name for p in tmp_path.iterdir()] == ["s.json"]
