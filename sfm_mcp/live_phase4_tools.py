"""Phase 4 MCP tools: reference-pose acting, preset-driven faces, licensed-voice dialogue.

Everything here is data-driven (whitelisted action names), never evaluated code.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from . import data_root
from . import dialogue, face, live, motion
from .live_tools import _safe

FPS = 24
_BODY_ACTIONS = {"shift_weight", "explain", "point", "wave", "nod", "shake", "look", "ambient", "relax_arm", "beat"}
_FACE_ACTIONS = {"emotion", "brow", "blink", "auto_blinks", "look"}


def _h(text: str) -> int:
    return int(hashlib.sha1(text.encode()).hexdigest()[:7], 16) % 10**6


def _rig_name(cls: str) -> str:
    return f"{cls}_hwm"


def register(mcp) -> None:
    @mcp.tool()
    def sfm_live_spawn_actor(cls: str, name: str, team: str = "red", position: list[float] | None = None, yaw: float = 0.0) -> dict[str, Any]:
        """Spawn a TF2 class model (hwm face model preferred) in its clean reference pose: no gameplay animation."""
        def go():
            red = team.lower() != "blu"
            path = f"models/player/hwm/{cls}.mdl"
            live.show_animset_editor()
            return live.call_ctx("create_model", f"Claude: {name}", model=path, name=name, position=position,
                                 rotation=[0, yaw, 0], skin=0 if red else 1)
        return _safe(go)

    @mcp.tool()
    def sfm_live_probe_rig(animset: str, cls: str) -> dict[str, Any]:
        """Record an hwm model's rest-pose joints into sfm_mcp/rigs/<cls>_hwm.json (needed once per class for acting)."""
        def go():
            import json
            from . import motion as mo
            bones = ["bip_pelvis", "bip_spine_0", "bip_spine_1", "bip_spine_2", "bip_spine_3", "bip_neck", "bip_head",
                     "bip_hip_R", "bip_knee_R", "bip_foot_R", "bip_toe_R", "bip_hip_L", "bip_knee_L", "bip_foot_L",
                     "bip_toe_L", "bip_collar_R", "bip_upperArm_R", "bip_lowerArm_R", "bip_hand_R", "bip_collar_L",
                     "bip_upperArm_L", "bip_lowerArm_L", "bip_hand_L"]
            j = live.call("joints", undo=False, animset=animset, bones=bones, frame=0)["joints"]
            p = mo.RIGS / f"{cls}_hwm.json"
            p.write_text(json.dumps({"animset_probed": animset, "joints": j}, indent=1, sort_keys=True), encoding="utf-8")
            return {"written": str(p)}
        return _safe(go)

    @mcp.tool()
    def sfm_live_perform_body(animset: str, cls: str, total_frames: int, actions: list[dict[str, Any]], personality: str = "",
                              shot: str = "") -> dict[str, Any]:
        """Reference-pose body acting: planted feet, weight shifts, IK gestures with anticipation/overshoot, gaze. `actions` is
        a list like {"do": "explain", "side": "R", "f0": 30, "f1": 90, "beats": 3} (do: ambient, shift_weight, explain, point,
        wave, nod, shake, look, relax_arm, beat). personality: scout|engineer|'' (energy, tempo, restlessness)."""
        def go():
            p = motion.Performer(_rig_name(cls), motion.STYLES.get(personality or cls, motion.Style()), total_frames)
            for a in actions:
                a = dict(a)
                kind = a.pop("do", None)
                if kind not in _BODY_ACTIONS:
                    raise live.BridgeError(f"unknown action {kind!r}; allowed: {sorted(_BODY_ACTIONS)}")
                if "direction" in a:
                    a["direction"] = tuple(a["direction"])
                getattr(p, kind)(**a)
            return live.perform(animset, p.keys(), ease="linear", shot=shot)
        return _safe(go)

    @mcp.tool()
    def sfm_live_face_acting(animset: str, cls: str, total_frames: int, items: list[dict[str, Any]], seed: int = 1,
                             shot: str = "") -> dict[str, Any]:
        """Preset-driven facial acting from the model's own controls. items: {"do": "emotion", "name": "smile", "start": 10,
        "hold": 40, "weight": 0.8}, {"do": "brow", ...}, {"do": "auto_blinks", "start": 0, "end": 300}, {"do": "look", "f": 40,
        "yaw": 10, "pitch": 0}. Controls a model lacks (e.g. Engineer: no blink/eyes) are skipped and reported."""
        def go():
            from . import live as lv
            game = str(lv.sfm_game_dir())
            fc = face.Face(face.load_rig(cls, game), total_frames, FPS, seed)
            for it in items:
                it = dict(it)
                kind = it.pop("do", None)
                if kind not in _FACE_ACTIONS:
                    raise live.BridgeError(f"unknown face action {kind!r}; allowed: {sorted(_FACE_ACTIONS)}")
                getattr(fc, kind)(**it)
            return live.face(animset, fc.curves(), shot)
        return _safe(go)

    @mcp.tool()
    def sfm_live_dialogue(animset: str, cls: str, role: str, text: str, start_sec: float, total_frames: int,
                          speed: float = 0.0, shot: str = "") -> dict[str, Any]:
        """Speak a line with a licensed Piper voice (role scout|engineer), put the WAV on the Dialog track and key lips/jaw from
        the voice model's own phoneme durations (lead-compensated). Needs .tts-venv and voices/ (docs/VOICES.md)."""
        def go():
            ln = dialogue.Line(role, text, speed=speed or None)
            ln = dialogue.synth(ln, data_root() / "renders" / "dialogue", _h(text))
            fc = face.Face(face.load_rig(cls, str(live.sfm_game_dir())), total_frames, FPS)
            fc.speak(ln.events, offset_frames=start_sec * FPS, lead=2.5 if role == "scout" else 4.5)
            snd = live.install_audio(ln.wav, f"sfm_mcp_{role}_{_h(text)}")
            clip = live.add_sound(snd, start_sec, ln.duration, f"{animset}_line")
            return {"clip": clip, "duration": round(ln.duration, 2), "face": live.face(animset, fc.curves(), shot)}
        return _safe(go)
