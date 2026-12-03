"""Phase 3 MCP tools: acting skills, faces, gaze, dialogue + lip-sync, shots, camera moves, recovery."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import wave
from pathlib import Path
from typing import Any

from . import acting, live
from .live_tools import _safe

from . import PKG, data_root

ROOT = data_root()
TTS = PKG / "tts_phonemes.ps1"
FPS = 24


def _fps() -> float:
    info = live.result(live.run_py("H.session_info()", 15, undo=False))
    return float(info.get("fps") or FPS)


def _world_head(animset: str, shot: str) -> tuple[list[float], float]:
    """(head position in world, root yaw degrees) of a model animation set."""
    root = live.call("get_transform", undo=False, animset=animset, shot=shot)
    pos, rot = root["position"], root["rotation"]
    head = live.call("joints", undo=False, animset=animset, bones=["bip_head"], shot=shot)["joints"]["bip_head"]
    a = math.radians(rot[1])
    return [pos[0] + head[0] * math.cos(a) - head[1] * math.sin(a),
            pos[1] + head[0] * math.sin(a) + head[1] * math.cos(a), pos[2] + head[2]], rot[1]


def register(mcp) -> None:
    @mcp.tool()
    def sfm_live_recover() -> dict[str, Any]:
        """If SFM hung or crashed: kill it, relaunch (SFM_LAUNCH_ARGS honoured) and wait for the bridge."""
        return _safe(live.recover)

    @mcp.tool()
    def sfm_live_wait_ready(timeout: float = 60.0) -> dict[str, Any]:
        """Block until a session is loaded and SFM is idle (no modal dialog, UI answering)."""
        return _safe(lambda: live.wait_ready(timeout))

    @mcp.tool()
    def sfm_live_skills() -> dict[str, Any]:
        """List the reusable acting skills and their parameters (frames are shot-relative)."""
        return {k: {"doc": v["doc"], "params": v["params"]} for k, v in acting.SKILLS.items()}

    @mcp.tool()
    def sfm_live_skill(animset: str, skill: str, params: dict[str, Any], shot: str = "") -> dict[str, Any]:
        """Run an acting skill (breathing, head_turn, look, wave, point, nod, shake, talk_gesture) on a model.
        Applied as an eased additive layer over the baked idle. Skills that touch the same bones in one call
        should be merged: pass several via sfm_live_skill_batch."""
        return _safe(lambda: live.perform(animset, acting.run_skill(skill, **params), shot=shot))

    @mcp.tool()
    def sfm_live_skill_batch(animset: str, skills: list[dict[str, Any]], shot: str = "") -> dict[str, Any]:
        """Run several skills in ONE animate pass: [{"skill": "wave", "params": {...}}, ...] (merged by frame)."""
        return _safe(lambda: live.perform(
            animset, acting.merge(*[acting.run_skill(s["skill"], **s.get("params", {})) for s in skills]), shot=shot))

    @mcp.tool()
    def sfm_live_seed_skills() -> dict[str, Any]:
        """Register the acting skills in the persistent skill library (provenance: hand-authored, SFM-rendered)."""
        from . import server
        return {"ok": True, "result": acting.seed_library(server._library())}

    @mcp.tool()
    def sfm_live_expression(animset: str, expression: str, start: int, rise: int = 8, hold: int = 40, fall: int = 10,
                            weight: float = 1.0, shot: str = "") -> dict[str, Any]:
        """Facial expression ramp: neutral, happy, smile, angry, surprised, confused, worried. Uses the model's own
        flex sliders; sliders a model lacks are reported in `missing` (e.g. Engineer has no blink/eyes)."""
        return _safe(lambda: live.face(animset, acting.expression(expression, start, rise, hold, fall, weight), shot))

    @mcp.tool()
    def sfm_live_blink(animset: str, start: int, end: int, seed: int = 1, shot: str = "") -> dict[str, Any]:
        """Random-interval blinks (slider `blink`). Not available on every model."""
        return _safe(lambda: live.face(animset, acting.blinks(start, end, seed), shot))

    @mcp.tool()
    def sfm_live_look_at(animset: str, target_animset: str, start: int, dur: int = 8, shot: str = "") -> dict[str, Any]:
        """Head+neck turn to look at another character's head (positions read from SFM), plus the eyes where the
        model has eyes_* sliders. Eye contact = call it on both characters."""
        def go():
            src, yaw_root = _world_head(animset, shot)
            tgt, _ = _world_head(target_animset, shot)
            yaw, pitch = acting.gaze_angles(src, yaw_root, tgt)
            out = {"yaw": round(yaw, 1), "pitch": round(pitch, 1),
                   "bones": live.perform(animset, acting.look(start, yaw, pitch, dur), shot=shot)}
            out["eyes"] = live.face(animset, acting.eye_curves([(start, yaw, pitch), (start + dur, yaw, pitch)]), shot)
            return out
        return _safe(go)

    @mcp.tool()
    def sfm_live_speak(animset: str, text: str, start_sec: float, voice: str = "Microsoft Zira Desktop",
                       pitch: int = 0, rate: int = 0, shot: str = "") -> dict[str, Any]:
        """Original dialogue: synthesise with Windows SAPI, put the WAV on SFM's Dialog track at start_sec (movie
        time) and key the speaker's viseme sliders from the synthesiser's own phoneme timing. Placeholder TTS
        voices only; SFM does not analyse speech itself."""
        def go():
            wdir = ROOT / "renders" / "audio"
            wdir.mkdir(parents=True, exist_ok=True)
            stem = "say_" + hashlib.sha1(f"{text}|{voice}|{pitch}|{rate}".encode()).hexdigest()[:10]
            wav, js = wdir / f"{stem}.wav", wdir / f"{stem}.json"
            subprocess.run(["powershell", "-NoProfile", "-File", str(TTS), "-Text", text, "-Wav", str(wav), "-Json",
                            str(js), "-Voice", voice, "-Rate", str(rate), "-Pitch", str(pitch)], check=True,
                           capture_output=True)
            with wave.open(str(wav)) as w:
                dur = w.getnframes() / w.getframerate()
            events = json.loads(js.read_text(encoding="utf-8-sig"))["events"]
            fps = _fps()
            snd = live.install_audio(wav, f"sfm_mcp_{stem}")
            clip = live.add_sound(snd, start_sec, dur, f"{animset}_{stem}")
            vis = live.face(animset, acting.visemes(events, fps, offset_frames=int(round(start_sec * fps))), shot)
            return {"sound": snd, "clip": clip, "duration": round(dur, 2), "phonemes": len(events), "visemes": vis}
        return _safe(go)

    @mcp.tool()
    def sfm_live_blade(times: list[float]) -> dict[str, Any]:
        """Split the shot at movie times (seconds) into real SFM shots/cuts. Each shot gets its own camera set."""
        return _safe(lambda: live.blade(times))

    @mcp.tool()
    def sfm_live_shots() -> dict[str, Any]:
        """List shots: name, start, duration, map, camera, animation sets."""
        return _safe(live.shots)

    @mcp.tool()
    def sfm_live_camera_move(shot: str, camera: str, start_pos: list[float], start_target: list[float],
                             end_pos: list[float], end_target: list[float], fov: float = 40.0) -> dict[str, Any]:
        """Per-shot camera move: aim at start_target/end_target while moving start_pos -> end_pos across the shot."""
        def go():
            info = next(s for s in live.shots() if s["name"] == shot)
            last = max(1, int(round(info["duration"] * _fps())) - 1)
            for fr, p, t in ((0, start_pos, start_target), (last, end_pos, end_target)):
                rot = live.call("look_at_angles", undo=False, src=p, dst=t)
                live.call("set_transform", label="Claude: camera move", animset=camera, control="transform",
                          frame=fr, position=p, rotation=rot, shot=shot)
            return live.call("camera", label="Claude: lens", animset=camera, fov=fov, active=True, shot=shot)
        return _safe(go)
