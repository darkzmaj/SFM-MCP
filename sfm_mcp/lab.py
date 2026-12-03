"""Small SFM lab sessions for testing ONE animation subsystem at a time (needs a running SFM with the bridge)."""

from __future__ import annotations

import glob
import math
import tempfile
from pathlib import Path
from typing import Any

from . import ground, live

from . import data_root

ROOT = data_root()
LAB_DIR = ROOT / "renders" / "lab"
POS = {"scout": [-30.0, 0.0, 0.0], "engineer": [30.0, 0.0, 0.0]}
FLOOR_Z = 0.0          # world height of the floor the scene is built on; scene coordinates (cameras, lights) are floor-relative
STEP_PROBE = 48.0      # a floor is searched from this far above the requested height (finds the deck, not the roof)


def game_file(rel: str) -> Path:
    g = live.sfm_game_dir()
    for mod in ("usermod", "tf", "hl2"):
        f = g / mod / rel
        if f.is_file():
            return f
    raise FileNotFoundError(rel)


def floor_for(map_name: str) -> ground.Floor:
    return _floors.setdefault(map_name, ground.Floor(game_file(f"maps/{map_name}.bsp")))


_floors: dict[str, ground.Floor] = {}


def lift(p) -> list[float]:
    """Floor-relative point -> world point."""
    return [p[0], p[1], p[2] + FLOOR_Z]


def grounded_z(map_name: str, model: str, x: float, y: float, hint: float = 0.0) -> float:
    """World root height that puts `model`'s soles on the map floor under (x, y) (searched down from hint + STEP_PROBE)."""
    fl, probe = floor_for(map_name), FLOOR_Z + hint + STEP_PROBE
    if fl.height(x, y, probe) is None:
        # e.g. inside a doorway whose floor is a brush entity: use the nearest world floor within 48 in
        for r in (8, 16, 24, 32, 48):
            for a in range(0, 360, 30):
                xx, yy = x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))
                if fl.height(xx, yy, probe) is not None:
                    return ground.root_z(fl, xx, yy, game_file(model), probe)
    return ground.root_z(fl, x, y, game_file(model), probe)


def make_lab(name: str, actors: list[str] | None = None, seconds: float = 6.0, map_name: str = "ctf_2fort",
             yaw: float | dict = -90.0, camera: tuple | None = None, positions: dict | None = None, fps: int = 24,
             ground_actors: bool = True, skins: dict | None = None) -> dict[str, Any]:
    """New session with hwm actors in their reference pose (no gameplay animation), one camera, no extra lights.

    actors: ['scout', 'engineer'] (animsets are named 'Scout', 'Engineer'). Returns the session info.
    ground_actors: positions/camera are floor-relative; each actor's root is set from the map's real floor under it and the
    model's measured sole height (sfm_mcp.ground), so feet neither sink nor float."""
    global FLOOR_Z
    actors = actors or ["scout"]
    first = (positions or POS).get(actors[0], POS.get(actors[0], [0, 0, 0]))
    FLOOR_Z = 0.0
    if ground_actors:
        FLOOR_Z = floor_for(map_name).height(first[0], first[1], first[2] + STEP_PROBE) or 0.0
        if FLOOR_Z < -50.0:                       # a pit or the moat under the first actor is not the scene's floor
            FLOOR_Z = 0.0
    LAB_DIR.mkdir(parents=True, exist_ok=True)
    live.reload_helpers()
    live.new_session((LAB_DIR / f"{name}.dmx").as_posix(), name, fps)
    live.show_animset_editor()
    live.setup_shot(map_name, seconds)
    cam = live.new_animset("camera")
    pos, look, fov = camera or ([0, -190, 56], [0, 0, 56], 38)
    live.call("camera", label="Claude: lab camera", animset=cam, name="cam", position=lift(pos), look_at=lift(look), fov=fov,
              exposure=0.8, active=True)
    for who in actors:
        live.show_animset_editor()
        nm = who.title()
        live.call_ctx("create_model", f"Claude: {nm}", model=f"models/player/hwm/{who}.mdl", name=nm,
                      skin=(skins or {}).get(who, 0 if who == "scout" else 1))   # 0 = RED, 1 = BLU
        p = list((positions or POS).get(who, POS.get(who, [0, 0, 0])))
        p[2] = grounded_z(map_name, f"models/player/hwm/{who}.mdl", p[0], p[1], p[2]) if ground_actors else p[2]
        y = yaw.get(who, -90.0) if isinstance(yaw, dict) else yaw
        live.call("set_transform", label=f"Claude: place {nm}", animset=nm, position=p, rotation=[0, y, 0])
    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 15, undo=False)
    return live.wait_ready(timeout=90, min_settle=6)


def set_camera(pos, look, fov, exposure=0.8, animset="cam", shot=None) -> None:
    live.call("camera", label="Claude: lab camera", animset=animset, position=lift(pos), look_at=lift(look), fov=fov,
              exposure=exposure, active=True, shot=shot)


def still(frame: int, w: int = 960, h: int = 540, shot_offset: int = 0) -> Path:
    """Render one frame (no DOF/MB/AA) and return the PNG path (temp folder)."""
    d = tempfile.mkdtemp().replace("\\", "/")
    live.render(d + "/f", kind="images", fmt="PNG", width=w, height=h, start=frame, end=frame, dof=False,
                motion_blur=False, antialias=False, ambient_occlusion=False, timeout=180)
    return Path(glob.glob(d + "/*.png")[0])


def contact_sheet(tiles: list[tuple[str, Path]], cols: int, tile_w: int, tile_h: int, out: Path, crop: tuple | None = None) -> Path:
    from PIL import Image, ImageDraw
    rows = (len(tiles) + cols - 1) // cols
    im = Image.new("RGB", (tile_w * cols, tile_h * rows))
    for i, (label, p) in enumerate(tiles):
        t = Image.open(p).convert("RGB")
        if crop:
            t = t.crop(crop)
        t = t.resize((tile_w, tile_h))
        ImageDraw.Draw(t).text((5, 5), label, fill="yellow")
        im.paste(t, ((i % cols) * tile_w, (i // cols) * tile_h))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


RENDER_FPS = 24        # output frame rate; animation is authored (and keyed) at the session's 24 fps


def _set_rate(r: float) -> None:
    code = "import sfmApp\n" + 'sfmApp.GetDocumentRoot().GetValue("settings").GetValue("renderSettings").SetValue("frameRate", %r)' % float(r)
    live.run_py(code, 15, label="Claude: frame rate")


def render_clip(out_name: str, f0: int, f1: int, w: int = 1280, h: int = 720, mb: bool = False, dof: bool = False,
                audio_clips: list | None = None, fps: int = 24) -> Path:
    """Render frames f0..f1 (authoring frames at `fps`) of the open session and encode renders/clips/<out_name>.mp4 (silent
    unless audio_clips given as [(wav_path, start_seconds)]). With RENDER_FPS above `fps` the session's frame rate is raised
    for the export only: keys live in seconds, so SFM samples the motion in between the authored frames (smoother), then the
    rate is restored."""
    import subprocess
    out_fps = max(fps, RENDER_FPS)
    if out_fps != fps:
        k = out_fps / fps
        r0, r1 = int(round(f0 * k)), int(round((f1 + 1) * k)) - 1
        _set_rate(out_fps)
        try:
            return _render_frames(out_name, r0, r1, w, h, mb, dof, audio_clips, out_fps)
        finally:
            _set_rate(fps)
    return _render_frames(out_name, f0, f1, w, h, mb, dof, audio_clips, fps)


def _render_frames(out_name, f0, f1, w, h, mb, dof, audio_clips, fps):
    import subprocess
    frames = ROOT / "renders" / "clips" / out_name
    if frames.exists():
        import shutil
        shutil.rmtree(frames)
    frames.mkdir(parents=True)
    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 15, undo=False)
    live.render((frames / "frame").as_posix(), kind="images", fmt="PNG", width=w, height=h, start=f0, end=f1, dof=dof,
                motion_blur=mb, antialias=True, ambient_occlusion=False, timeout=3600)
    mp4 = ROOT / "renders" / "clips" / f"{out_name}.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-start_number", str(f0), "-i",
           str(frames / "frame%06d.png")]
    if audio_clips:
        for clip in audio_clips:
            cmd += ["-i", str(clip[0])]
        flt = ";".join(f"[{i + 1}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume={clip[2] if len(clip) > 2 else 1.0},"
                       f"adelay={int(clip[1] * 1000)}|{int(clip[1] * 1000)}[a{i}]" for i, clip in enumerate(audio_clips))
        mix = "".join(f"[a{i}]" for i in range(len(audio_clips))) + f"amix=inputs={len(audio_clips)}:normalize=0,apad[aout]"
        cmd += ["-filter_complex", flt + ";" + mix, "-map", "0:v", "-map", "[aout]", "-c:a", "aac", "-b:a", "160k",
                "-t", str((f1 - f0 + 1) / fps)]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", str(mp4)]
    subprocess.run(cmd, check=True)
    return mp4
