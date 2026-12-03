"""Execute exported scripts against a recording fake of sfm_compat.

This proves the generator emits valid, correctly ordered calls with correct
values. It does NOT prove SFM accepts them; that needs a Windows run.
"""
import types

import pytest

from sfm_mcp.model import Scene, SceneError
from sfm_mcp.script_export import export_script


class FakeCompat(types.ModuleType):
    def __init__(self):
        super().__init__("sfm_compat")
        self.calls = []
        for name in ("new_scene", "add_model", "add_bone", "add_camera", "add_light",
                     "add_audio", "add_effect", "add_shot", "set_key", "finish"):
            setattr(self, name, self._recorder(name))

    def _recorder(self, name):
        def record(*args, **kwargs):
            self.calls.append((name, args, kwargs))
        return record


def run(script: str):
    fake = FakeCompat()
    import sys
    old = sys.modules.get("sfm_compat")
    sys.modules["sfm_compat"] = fake
    try:
        exec(compile(script, "<exported>", "exec"), {"__name__": "exported"})
    finally:
        if old is None:
            del sys.modules["sfm_compat"]
        else:
            sys.modules["sfm_compat"] = old
    return fake.calls


def sample_scene():
    s = Scene("shot_01", fps=30)
    s.add_model("actor", "models/characters/example.mdl")
    s.add_bone("actor", "root")
    s.add_bone("actor", "spine", parent="root")
    s.add_camera("cam1", fov=60.5)
    s.add_light("key", kind="spot", intensity=2.0, color=(255, 200, 100))
    s.add_audio("vo", "sound/vo.wav", start=1.0)
    s.add_effect("quake", "shake", {"amp": 0.2, "freq": 3})
    s.add_shot("wide", 0.0, 2.0, camera="cam1")
    s.add_keyframe("actor.spine", "rot_x", 0.5, 30.0, interp="smooth")
    s.add_keyframe("cam1", "pos_x", 0.0, -1.0)
    return s


def test_script_compiles_and_runs_in_order():
    calls = run(export_script(sample_scene()))
    names = [c[0] for c in calls]
    assert names[0] == "new_scene" and names[-1] == "finish"
    # models before bones before any keyframe that targets them
    assert names.index("add_model") < names.index("add_bone") < names.index("set_key")
    assert calls[0][1] == ("shot_01",) and calls[0][2] == {"fps": 30}


def test_frames_and_values_are_exact():
    calls = run(export_script(sample_scene()))

    def first(name):
        return next(c for c in calls if c[0] == name)

    spine = next(c for c in calls if c[0] == "set_key" and c[1][0] == "actor.spine")
    assert spine[1] == ("actor.spine", "rot_x")
    assert spine[2] == {"frame": 15, "value": 30.0, "interp": "smooth"}
    assert first("add_audio")[2] == {"start_frame": 30}
    assert first("add_camera")[2] == {"fov": 60.5}


def test_bone_parent_emitted_as_none_or_name():
    calls = [c for c in run(export_script(sample_scene())) if c[0] == "add_bone"]
    assert calls[0][2] == {"parent": None}
    assert calls[1][2] == {"parent": "root"}


def test_script_only_imports_adapter():
    code = export_script(sample_scene())
    import_lines = [l for l in code.splitlines() if l.startswith(("import", "from"))]
    assert import_lines == ["import sfm_compat as sfm"]


def test_quotes_and_injection_attempts_cannot_reach_script():
    # Names/paths with quotes or newlines are rejected at the model layer,
    # so they can never be interpolated into generated code.
    s = Scene()
    with pytest.raises(SceneError):
        s.add_model("x", "a'); import os; os.system('x')#")
    with pytest.raises(SceneError):
        s.add_effect("e\n", "shake")


def test_empty_scene_exports_valid_script():
    calls = run(export_script(Scene("empty")))
    assert [c[0] for c in calls] == ["new_scene", "finish"]


def test_stub_adapter_fails_loudly():
    import sfm_mcp.legacy.sfm_compat as adapter
    with pytest.raises(NotImplementedError, match="stub"):
        adapter.new_scene("x")
