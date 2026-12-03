"""MCP server exposing Source Filmmaker scene authoring to Claude Code and Codex CLI.

Transport: stdio. Run with `python -m sfm_mcp` (see README for client setup).
State: one current scene per server process, plus a persistent skill library
under $SFM_MCP_HOME (default ~/.sfm-mcp).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import __version__
from . import live_acting_tools, live_character_tools, live_phase4_tools, live_tools
from .script_export import export_script
from .model import Scene, SceneError
from .skills import SkillError, SkillLibrary

mcp = FastMCP("sfm")

_home: Path = Path(os.environ.get("SFM_MCP_HOME", Path.home() / ".sfm-mcp"))
_scene: Scene = Scene()


def set_home(path: str | Path) -> None:
    """Point skill storage at a directory (used by tests and config)."""
    global _home
    _home = Path(path)


def _library() -> SkillLibrary:
    return SkillLibrary(_home / "skills")


def _reset_scene(scene: Scene | None = None) -> None:
    global _scene
    _scene = scene or Scene()


# ---- scene lifecycle -------------------------------------------------------

@mcp.tool()
def scene_new(name: str = "untitled", fps: int = 30) -> dict[str, Any]:
    """Discard the current scene and start an empty one at `fps`."""
    _reset_scene(Scene(name, fps))
    return _scene.summary()


@mcp.tool()
def scene_load(path: str) -> dict[str, Any]:
    """Load a scene JSON file (sfm-mcp schema) as the current scene."""
    _reset_scene(Scene.load(path))
    return _scene.summary()


@mcp.tool()
def scene_save(path: str) -> dict[str, Any]:
    """Save the current scene to a JSON file."""
    saved = _scene.save(path)
    return {"saved_to": str(saved), **_scene.summary()}


@mcp.tool()
def scene_summary() -> dict[str, Any]:
    """Describe the current scene: entities, track count, keyframe count, duration."""
    return _scene.summary()


# ---- entities ---------------------------------------------------------------

@mcp.tool()
def add_model(name: str, path: str) -> dict[str, Any]:
    """Add a model reference (asset path such as models/characters/x.mdl)."""
    _scene.add_model(name, path)
    return {"model": name, "path": path}


@mcp.tool()
def add_bone(model: str, bone: str, parent: str | None = None) -> dict[str, Any]:
    """Add a bone to a model. `parent` must already exist on that model."""
    b = _scene.add_bone(model, bone, parent)
    return {"model": model, "bone": b.name, "parent": b.parent}


@mcp.tool()
def add_camera(name: str, fov: float = 75.0) -> dict[str, Any]:
    """Add a camera with a field of view in degrees (1..179)."""
    c = _scene.add_camera(name, fov)
    return {"camera": c.name, "fov": c.fov}


@mcp.tool()
def add_light(name: str, kind: str = "point", intensity: float = 1.0,
              color: list[int] | None = None) -> dict[str, Any]:
    """Add a light: kind is point, spot or directional; color is [r, g, b] 0..255."""
    kwargs: dict[str, Any] = {"kind": kind, "intensity": intensity}
    if color is not None:
        if len(color) != 3:
            raise SceneError("color must have exactly three components")
        kwargs["color"] = tuple(int(c) for c in color)
    light = _scene.add_light(name, **kwargs)
    return {"light": light.name, "kind": light.kind, "intensity": light.intensity,
            "color": list(light.color)}


@mcp.tool()
def add_audio(name: str, path: str, start: float = 0.0) -> dict[str, Any]:
    """Add an audio clip placed at `start` seconds on the timeline."""
    a = _scene.add_audio(name, path, start)
    return {"audio": a.name, "path": a.path, "start": a.start}


@mcp.tool()
def add_effect(name: str, kind: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Add a named effect (e.g. kind='shake' or 'particle') with free-form params."""
    e = _scene.add_effect(name, kind, params)
    return {"effect": e.name, "kind": e.kind, "params": e.params}


@mcp.tool()
def add_shot(name: str, start: float, end: float, camera: str | None = None) -> dict[str, Any]:
    """Add a timeline shot from `start` to `end` seconds, optionally using a camera."""
    s = _scene.add_shot(name, start, end, camera)
    return {"shot": s.name, "start": s.start, "end": s.end, "camera": s.camera}


# ---- animation ---------------------------------------------------------------

@mcp.tool()
def set_keyframe(target: str, channel: str, time: float, value: float,
                 interp: str = "linear") -> dict[str, Any]:
    """Set a keyframe. target is e.g. 'camera1' or 'actor.spine'; channel is
    pos_x|pos_y|pos_z|rot_x|rot_y|rot_z|scale|value. interp: linear|step|smooth
    (describes the segment into this key). Replaces a key at the same time."""
    key = _scene.add_keyframe(target, channel, time, value, interp)
    return {"target": target, "channel": channel, "time": key.time,
            "value": key.value, "interp": key.interp}


@mcp.tool()
def sample_track(target: str, channel: str, time: float) -> dict[str, Any]:
    """Evaluate an animated channel at `time` seconds (useful for previewing curves)."""
    return {"target": target, "channel": channel, "time": time,
            "value": _scene.sample(target, channel, time)}


# ---- output ------------------------------------------------------------------

@mcp.tool()
def export_legacy_script(path: str) -> dict[str, Any]:
    """Write the current scene as a legacy SFM Python script at `path`.

    The script imports the `sfm_compat` adapter. That adapter is a stub until
    its functions are mapped to SFM's API on Windows; see docs/TESTING.md.
    """
    code = export_script(_scene)
    compile(code, path, "exec")  # fail fast on any generation bug
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(code, encoding="utf-8")
    return {"script": str(p), "lines": code.count("\n"), "verified_in_sfm": False}


@mcp.tool()
def render(output_dir: str) -> dict[str, Any]:
    """Render the scene. NOT IMPLEMENTED in this build: no SFM render path is
    verified yet, so this reports status instead of launching anything."""
    return {"status": "not_implemented", "output_dir": output_dir,
            "detail": "Export the script and run it in SFM on Windows; "
                      "automated render needs the verified sfm_compat adapter."}


# ---- skill library -----------------------------------------------------------

@mcp.tool()
def skill_create(name: str, description: str, steps: list[str] | None = None,
                 tags: list[str] | None = None, parameters: dict[str, Any] | None = None,
                 overwrite: bool = False) -> dict[str, Any]:
    """Save an animation technique as a persistent skill."""
    skill = _library().create(name, description, steps, tags, parameters, overwrite)
    return {"id": skill.id, "name": skill.name, "tags": skill.tags}


@mcp.tool()
def skill_list() -> list[dict[str, Any]]:
    """List all saved skills (id, name, tags)."""
    return [{"id": s.id, "name": s.name, "tags": s.tags} for s in _library().list()]


@mcp.tool()
def skill_get(skill_id: str) -> dict[str, Any]:
    """Return a full skill including steps and parameters."""
    from dataclasses import asdict
    return asdict(_library().get(skill_id))


@mcp.tool()
def skill_search(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Keyword search over skills (tags weigh most, then name, description, steps)."""
    return [{"score": score, "id": s.id, "name": s.name, "tags": s.tags}
            for score, s in _library().search(query, limit)]


@mcp.tool()
def skill_delete(skill_id: str) -> dict[str, Any]:
    """Delete a saved skill."""
    _library().delete(skill_id)
    return {"deleted": skill_id}


@mcp.tool()
def server_info() -> dict[str, Any]:
    """Server version and capability status, so clients can see what is verified."""
    return {
        "version": __version__,
        "skill_home": str(_home),
        "capabilities": {
            "scene_model": "tested",
            "legacy_script_export": "tested_off_platform",
            "sfm_execution": "not_verified",
            "sfm_live_tools": "verified_on_windows_with_running_sfm (see docs/TESTING.md); offline tools above are unchanged",
            "render": "not_implemented",
            "video_skill_learning": "not_implemented",
        },
    }


live_tools.register(mcp)
live_character_tools.register(mcp)
live_acting_tools.register(mcp)
live_phase4_tools.register(mcp)


USAGE = """sfm-mcp: MCP server for Source Filmmaker.

  sfm-mcp                    run the MCP server on stdio (what Claude Desktop / Claude Code / Codex start)
  sfm-mcp install-bridge     install the SFM bridge into Source Filmmaker (run once; SFM must be closed)
  sfm-mcp uninstall-bridge   remove it again
  sfm-mcp doctor             check Python, the SFM install, the bridge and the connection
  sfm-mcp --version
"""


def main() -> None:
    import sys
    args = sys.argv[1:]
    if not args:
        mcp.run()
        return
    cmd = args[0]
    if cmd in ("-h", "--help", "help"):
        print(USAGE)
    elif cmd in ("-V", "--version"):
        print(__version__)
    elif cmd in ("install-bridge", "uninstall-bridge"):
        from . import install_bridge
        sys.argv = ["install_bridge"] + (["--uninstall"] if cmd.startswith("un") else []) + args[1:]
        raise SystemExit(install_bridge.main())
    elif cmd == "doctor":
        from . import doctor
        raise SystemExit(doctor.main())
    else:
        print(USAGE)
        raise SystemExit(2)
