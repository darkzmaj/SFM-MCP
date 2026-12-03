"""Adapter contract between exported scripts and Source Filmmaker.

Every function here is a STUB. Each one raises NotImplementedError until it is
implemented against SFM's real scripting API on Windows and verified there.
Keeping the stubs loud means an unverified export can never silently "succeed".

To implement: copy this module into SFM's Python path, replace each body with
the matching SFM API call, and run an exported script inside SFM. Record the
result in docs/TESTING.md.
"""

_MSG = "sfm_compat.{} is a stub: map it to SFM's API and verify inside SFM (Windows)."


def _stub(name: str):
    raise NotImplementedError(_MSG.format(name))


def new_scene(name, fps=30):
    _stub("new_scene")


def add_model(name, path):
    _stub("add_model")


def add_bone(model, bone, parent=None):
    _stub("add_bone")


def add_camera(name, fov=75.0):
    _stub("add_camera")


def add_light(name, kind="point", intensity=1.0, color=(255, 255, 255)):
    _stub("add_light")


def add_audio(name, path, start_frame=0):
    _stub("add_audio")


def add_effect(name, kind, params=None):
    _stub("add_effect")


def add_shot(name, start_frame, end_frame, camera=None):
    _stub("add_shot")


def set_key(target, channel, frame, value, interp="linear"):
    _stub("set_key")


def finish():
    _stub("finish")
