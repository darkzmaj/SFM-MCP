"""MCP tools (`sfm_live_*`) that drive a RUNNING Source Filmmaker via sfm_mcp.live.

These are separate from the offline scene-model tools: they act on the real SFM
session. Every tool returns an {"ok": False, "error": ...} dict instead of raising,
so a dead bridge is reported plainly to the client.
"""

from __future__ import annotations

import os
from typing import Any, Callable

from . import live


def _safe(fn: Callable[[], Any]) -> dict[str, Any]:
    try:
        return {"ok": True, "result": fn()}
    except live.BridgeError as e:
        return {"ok": False, "error": str(e)}


def register(mcp) -> None:
    @mcp.tool()
    def sfm_live_status() -> dict[str, Any]:
        """Health check: SFM install dir, hook installed, SFM running, bridge ping (Python 2.7 version)."""
        return live.status()

    @mcp.tool()
    def sfm_live_install_hook(uninstall: bool = False) -> dict[str, Any]:
        """Install (or remove) the localhost bridge hook in SFM's usermod/scripts/sfm/sfm_init.py. Restart SFM after."""
        return _safe(lambda: live.install_hook(uninstall=uninstall))

    @mcp.tool()
    def sfm_live_launch() -> dict[str, Any]:
        """Start SFM through Steam (app 1840) if it is not running."""
        if live.sfm_running():
            return {"ok": True, "result": "already running"}
        os.startfile("steam://rungameid/1840")  # type: ignore[attr-defined]  # Windows only
        return {"ok": True, "result": "launch requested; poll sfm_live_status until bridge is set"}

    @mcp.tool()
    def sfm_live_session_info() -> dict[str, Any]:
        """Current session: movie, fps, shots (map, duration, camera, animation sets)."""
        return _safe(lambda: live.result(live.run_py("H.session_info()", 15, undo=False)))

    @mcp.tool()
    def sfm_live_new_session(path: str, name: str, fps: float = 24.0) -> dict[str, Any]:
        """Create a new SFM session (closes the current one). `path` is the .dmx to save to."""
        return _safe(lambda: live.new_session(path, name, fps))

    @mcp.tool()
    def sfm_live_open_session(path: str) -> dict[str, Any]:
        """Open an existing .dmx session."""
        return _safe(lambda: live.open_session(path))

    @mcp.tool()
    def sfm_live_save_session(path: str) -> dict[str, Any]:
        """Save the session to `path`; success is verified on disk."""
        return _safe(lambda: live.save_session(path))

    @mcp.tool()
    def sfm_live_setup_shot(map_name: str = "", seconds: float | None = None) -> dict[str, Any]:
        """Set the shot's map (e.g. ctf_2fort) and duration in seconds."""
        return _safe(lambda: live.setup_shot(map_name or None, seconds))

    @mcp.tool()
    def sfm_live_find_assets(query: str, kind: str = "models", limit: int = 25) -> dict[str, Any]:
        """Search the game's files: kind models|maps|sounds|particles|materials|sessions."""
        subdir = {"models": ("models", ".mdl"), "maps": ("maps", ".bsp"), "sounds": ("sound", ".wav"),
                  "particles": ("particles", ".pcf"), "materials": ("materials", ".vmt"),
                  "sessions": ("elements/sessions", ".dmx")}.get(kind)
        g = live.sfm_game_dir()
        if not subdir or not g:
            return {"ok": False, "error": "unknown kind or SFM not found"}
        hits: list[str] = []
        for root in (g / "usermod", g / "tf", g / "hl2"):
            base = root / subdir[0]
            if base.is_dir():
                for p in base.rglob("*" + subdir[1]):
                    rel = p.relative_to(root).as_posix()
                    if query.lower() in rel.lower():
                        hits.append(rel)
                        if len(hits) >= limit:
                            return {"ok": True, "result": hits}
        return {"ok": True, "result": hits}

    @mcp.tool()
    def sfm_live_create_model(model: str, name: str = "", position: list[float] | None = None,
                              rotation: list[float] | None = None, skin: int | None = None) -> dict[str, Any]:
        """Add a model, e.g. models/player/scout.mdl (skin 0=RED, 1=BLU for TF2 mercs)."""
        def go():
            live.show_animset_editor()
            return live.call_ctx("create_model", f"Claude: model {name or model}", model=model,
                                 name=name, position=position, rotation=rotation, skin=skin)
        return _safe(go)

    @mcp.tool()
    def sfm_live_add_camera(name: str = "", position: list[float] | None = None,
                            look_at: list[float] | None = None, fov: float = 40.0) -> dict[str, Any]:
        """Create a camera, make it the shot camera. Positions in inches, Z up."""
        def go():
            live.show_animset_editor()
            a = live.new_animset("camera")
            return live.call("camera", label="Claude: camera", animset=a, name=name or a, position=position,
                             look_at=look_at, fov=fov, active=True)
        return _safe(go)

    @mcp.tool()
    def sfm_live_add_light(name: str = "", position: list[float] | None = None,
                           look_at: list[float] | None = None, color: list[float] | None = None,
                           intensity: float = 100.0, fov: float = 45.0, distance: float = 500.0,
                           shadows: bool = True) -> dict[str, Any]:
        """Create a projected light (intensity 0-1000; SFM's default 500 is very bright)."""
        def go():
            live.show_animset_editor()
            a = live.new_animset("light")
            return live.call("light", label="Claude: light", animset=a, name=name or a, position=position,
                             look_at=look_at, color=color, intensity=intensity, fov=fov, distance=distance,
                             shadows=shadows)
        return _safe(go)

    @mcp.tool()
    def sfm_live_scene_call(fn: str, args: dict[str, Any] | None = None, undo: bool = True) -> dict[str, Any]:
        """Call any public scene function in SFM: animsets, controls, get_transform, set_transform, set_control,
        keys, camera, light, sequences, apply_animation, pose, animate, joints, set_frame, shift, undo.
        Frames are shot-relative; rotations are [pitch,yaw,roll] degrees; bones are SFM control names
        (use controls). `animate` layers eased pose keys over existing motion:
        keys=[{"frame":0,"aim":{"bip_upperArm_R":[x,y,z]},"rotate":{"bip_head":[rx,ry,rz]}}, ...]."""
        return _safe(lambda: live.call(fn, undo=undo, label=f"Claude: {fn}", **(args or {})))

    @mcp.tool()
    def sfm_live_render(path: str, kind: str = "images", format: str = "PNG", width: int = 1280,
                        height: int = 720, start: int | None = None, end: int | None = None,
                        dof: bool = True, motion_blur: bool = True, antialias: bool = True) -> dict[str, Any]:
        """Render with SFM's own exporter (blocks until done). Use a fresh output folder; the image sequence is
        written as <path>NNNNNN.png. Convert to MP4 with ffmpeg afterwards."""
        return _safe(lambda: live.render(path, kind=kind, fmt=format, width=width, height=height, start=start,
                                         end=end, dof=dof, motion_blur=motion_blur, antialias=antialias,
                                         ambient_occlusion=False, audio=False))

    @mcp.tool()
    def sfm_live_exec(code: str, undo: bool = True) -> dict[str, Any]:
        """Run Python 2.7 inside SFM. Disabled unless the environment variable SFM_MCP_ALLOW_EXEC=1."""
        if os.environ.get("SFM_MCP_ALLOW_EXEC") != "1":
            return {"ok": False, "error": "sfm_live_exec is disabled; set SFM_MCP_ALLOW_EXEC=1 to enable"}
        return _safe(lambda: live.run_py(code, 120, undo=undo, label="Claude: exec"))
