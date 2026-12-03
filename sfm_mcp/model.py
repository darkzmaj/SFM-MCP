"""Backend-independent scene model.

The scene is the single source of truth. Backends (legacy SFM script export,
recording/mock backend, future live bridge) consume it; nothing here touches
Source Filmmaker itself, so this layer is fully testable on any OS.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
INTERPOLATIONS = ("linear", "step", "smooth")
CHANNELS = ("pos_x", "pos_y", "pos_z", "rot_x", "rot_y", "rot_z", "scale", "value")


class SceneError(ValueError):
    """Raised for invalid scene operations (bad names, times, duplicates)."""


def _check_name(name: str, kind: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise SceneError(f"{kind} name must be a non-empty string")
    if any(c in name for c in "\r\n\t\"'\\"):
        raise SceneError(f"{kind} name contains forbidden characters: {name!r}")
    return name.strip()


def _check_finite(value: float, what: str) -> float:
    try:
        f = float(value)
    except (TypeError, ValueError) as exc:
        raise SceneError(f"{what} must be a number") from exc
    if not math.isfinite(f):
        raise SceneError(f"{what} must be finite")
    return f


@dataclass
class Keyframe:
    time: float  # seconds
    value: float
    interp: str = "linear"

    def __post_init__(self) -> None:
        self.time = _check_finite(self.time, "keyframe time")
        if self.time < 0:
            raise SceneError("keyframe time must be >= 0")
        self.value = _check_finite(self.value, "keyframe value")
        if self.interp not in INTERPOLATIONS:
            raise SceneError(f"interp must be one of {INTERPOLATIONS}")


@dataclass
class Track:
    """Animated channel of one target (a bone, model, camera, light, ...)."""

    target: str  # e.g. "actor.spine" or "camera1"
    channel: str  # one of CHANNELS
    keys: list[Keyframe] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.channel not in CHANNELS:
            raise SceneError(f"channel must be one of {CHANNELS}")

    def set_key(self, time: float, value: float, interp: str = "linear") -> Keyframe:
        key = Keyframe(time, value, interp)
        # Replace an existing key at (nearly) the same time, else insert sorted.
        for i, existing in enumerate(self.keys):
            if abs(existing.time - key.time) < 1e-9:
                self.keys[i] = key
                return key
        self.keys.append(key)
        self.keys.sort(key=lambda k: k.time)
        return key

    def sample(self, time: float) -> float:
        """Evaluate the track at `time` honoring each segment's interpolation."""
        if not self.keys:
            raise SceneError(f"track {self.target}.{self.channel} has no keys")
        keys = self.keys
        if time <= keys[0].time:
            return keys[0].value
        if time >= keys[-1].time:
            return keys[-1].value
        # A key's interp describes the segment *into* that key (from the previous key).
        for a, b in zip(keys, keys[1:]):
            if a.time <= time <= b.time:
                if b.interp == "step":
                    return a.value
                t = (time - a.time) / (b.time - a.time)
                if b.interp == "smooth":
                    t = t * t * (3 - 2 * t)  # smoothstep ease
                return a.value + (b.value - a.value) * t
        return keys[-1].value  # pragma: no cover - unreachable


@dataclass
class Bone:
    name: str
    parent: str | None = None


@dataclass
class Model:
    name: str
    path: str  # asset path, e.g. "models/characters/example.mdl"
    bones: dict[str, Bone] = field(default_factory=dict)

    def add_bone(self, name: str, parent: str | None = None) -> Bone:
        name = _check_name(name, "bone")
        if name in self.bones:
            raise SceneError(f"bone {name!r} already exists on model {self.name!r}")
        if parent is not None and parent not in self.bones:
            raise SceneError(f"parent bone {parent!r} does not exist")
        self.bones[name] = Bone(name, parent)
        return self.bones[name]


@dataclass
class Camera:
    name: str
    fov: float = 75.0


@dataclass
class Light:
    name: str
    kind: str = "point"  # point | spot | directional
    intensity: float = 1.0
    color: tuple[int, int, int] = (255, 255, 255)

    def __post_init__(self) -> None:
        if self.kind not in ("point", "spot", "directional"):
            raise SceneError("light kind must be point, spot or directional")
        if self.intensity < 0:
            raise SceneError("light intensity must be >= 0")
        if any(not 0 <= c <= 255 for c in self.color):
            raise SceneError("light color components must be 0..255")


@dataclass
class AudioClip:
    name: str
    path: str
    start: float = 0.0  # seconds on the timeline

    def __post_init__(self) -> None:
        self.start = _check_finite(self.start, "audio start")
        if self.start < 0:
            raise SceneError("audio start must be >= 0")


@dataclass
class Effect:
    name: str
    kind: str  # e.g. "particle", "shake", "fade"
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class Shot:
    name: str
    start: float
    end: float
    camera: str | None = None

    def __post_init__(self) -> None:
        self.start = _check_finite(self.start, "shot start")
        self.end = _check_finite(self.end, "shot end")
        if self.start < 0 or self.end <= self.start:
            raise SceneError("shot must satisfy 0 <= start < end")


class Scene:
    def __init__(self, name: str = "untitled", fps: int = 30) -> None:
        if not 1 <= int(fps) <= 240:
            raise SceneError("fps must be between 1 and 240")
        self.name = _check_name(name, "scene")
        self.fps = int(fps)
        self.models: dict[str, Model] = {}
        self.cameras: dict[str, Camera] = {}
        self.lights: dict[str, Light] = {}
        self.audio: dict[str, AudioClip] = {}
        self.effects: dict[str, Effect] = {}
        self.shots: dict[str, Shot] = {}
        self.tracks: dict[tuple[str, str], Track] = {}

    # --- entities -----------------------------------------------------------
    def _new_unique(self, table: dict, name: str, kind: str) -> str:
        name = _check_name(name, kind)
        if name in table:
            raise SceneError(f"{kind} {name!r} already exists")
        return name

    def add_model(self, name: str, path: str) -> Model:
        name = self._new_unique(self.models, name, "model")
        self.models[name] = Model(name, _check_name(path, "model path"))
        return self.models[name]

    def add_bone(self, model: str, bone: str, parent: str | None = None) -> Bone:
        return self._get(self.models, model, "model").add_bone(bone, parent)

    def add_camera(self, name: str, fov: float = 75.0) -> Camera:
        name = self._new_unique(self.cameras, name, "camera")
        fov = _check_finite(fov, "fov")
        if not 1 <= fov <= 179:
            raise SceneError("fov must be in 1..179 degrees")
        self.cameras[name] = Camera(name, fov)
        return self.cameras[name]

    def add_light(self, name: str, **kwargs: Any) -> Light:
        name = self._new_unique(self.lights, name, "light")
        self.lights[name] = Light(name, **kwargs)
        return self.lights[name]

    def add_audio(self, name: str, path: str, start: float = 0.0) -> AudioClip:
        name = self._new_unique(self.audio, name, "audio")
        self.audio[name] = AudioClip(name, _check_name(path, "audio path"), start)
        return self.audio[name]

    def add_effect(self, name: str, kind: str, params: dict[str, Any] | None = None) -> Effect:
        name = self._new_unique(self.effects, name, "effect")
        self.effects[name] = Effect(name, _check_name(kind, "effect kind"), dict(params or {}))
        return self.effects[name]

    def add_shot(self, name: str, start: float, end: float, camera: str | None = None) -> Shot:
        name = self._new_unique(self.shots, name, "shot")
        if camera is not None and camera not in self.cameras:
            raise SceneError(f"camera {camera!r} does not exist")
        self.shots[name] = Shot(name, start, end, camera)
        return self.shots[name]

    # --- keyframes ----------------------------------------------------------
    def _targets(self) -> set[str]:
        names: set[str] = set(self.cameras) | set(self.lights) | set(self.models)
        names |= set(self.effects) | set(self.audio)
        for m in self.models.values():
            names |= {f"{m.name}.{b}" for b in m.bones}
        return names

    def add_keyframe(
        self,
        target: str,
        channel: str,
        time: float,
        value: float,
        interp: str = "linear",
    ) -> Keyframe:
        if target not in self._targets():
            raise SceneError(f"unknown target {target!r}")
        key = (target, channel)
        track = self.tracks.get(key) or Track(target, channel)
        result = track.set_key(time, value, interp)
        self.tracks[key] = track
        return result

    def sample(self, target: str, channel: str, time: float) -> float:
        track = self.tracks.get((target, channel))
        if track is None:
            raise SceneError(f"no track for {target}.{channel}")
        return track.sample(time)

    # --- timeline -----------------------------------------------------------
    @property
    def duration(self) -> float:
        ends = [s.end for s in self.shots.values()]
        ends += [k.time for t in self.tracks.values() for k in t.keys]
        ends += [a.start for a in self.audio.values()]
        return max(ends, default=0.0)

    def frame_of(self, seconds: float) -> int:
        return int(round(seconds * self.fps))

    # --- helpers ------------------------------------------------------------
    @staticmethod
    def _get(table: dict, name: str, kind: str):
        if name not in table:
            raise SceneError(f"{kind} {name!r} does not exist")
        return table[name]

    def summary(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "fps": self.fps,
            "duration_seconds": round(self.duration, 6),
            "models": {n: {"path": m.path, "bones": len(m.bones)} for n, m in self.models.items()},
            "cameras": sorted(self.cameras),
            "lights": sorted(self.lights),
            "audio": sorted(self.audio),
            "effects": sorted(self.effects),
            "shots": sorted(self.shots),
            "tracks": len(self.tracks),
            "keyframes": sum(len(t.keys) for t in self.tracks.values()),
        }

    # --- persistence --------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "name": self.name,
            "fps": self.fps,
            "models": {n: {"name": m.name, "path": m.path,
                           "bones": {b.name: asdict(b) for b in m.bones.values()}}
                       for n, m in self.models.items()},
            "cameras": {n: asdict(c) for n, c in self.cameras.items()},
            "lights": {n: asdict(light) for n, light in self.lights.items()},
            "audio": {n: asdict(a) for n, a in self.audio.items()},
            "effects": {n: asdict(e) for n, e in self.effects.items()},
            "shots": {n: asdict(s) for n, s in self.shots.items()},
            "tracks": [
                {"target": t.target, "channel": t.channel, "keys": [asdict(k) for k in t.keys]}
                for t in self.tracks.values()
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scene:
        version = data.get("schema_version")
        if version != SCHEMA_VERSION:
            raise SceneError(f"unsupported schema_version {version!r}")
        scene = cls(data["name"], data["fps"])
        for m in data.get("models", {}).values():
            model = scene.add_model(m["name"], m["path"])
            # Parents must be added before children; topological order is enforced here.
            pending = dict(m.get("bones", {}))
            while pending:
                progressed = False
                for bname, b in list(pending.items()):
                    if b.get("parent") is None or b["parent"] in model.bones:
                        model.add_bone(bname, b.get("parent"))
                        del pending[bname]
                        progressed = True
                if not progressed:
                    raise SceneError(f"bone hierarchy has a cycle or missing parent in {model.name}")
        for c in data.get("cameras", {}).values():
            scene.add_camera(c["name"], c["fov"])
        for light in data.get("lights", {}).values():
            scene.add_light(light["name"], kind=light["kind"], intensity=light["intensity"],
                            color=tuple(light["color"]))
        for a in data.get("audio", {}).values():
            scene.add_audio(a["name"], a["path"], a["start"])
        for e in data.get("effects", {}).values():
            scene.add_effect(e["name"], e["kind"], e.get("params"))
        for s in data.get("shots", {}).values():
            scene.add_shot(s["name"], s["start"], s["end"], s.get("camera"))
        for t in data.get("tracks", []):
            for k in t["keys"]:
                scene.add_keyframe(t["target"], t["channel"], k["time"], k["value"], k["interp"])
        return scene

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(p)  # atomic on POSIX and Windows
        return p

    @classmethod
    def load(cls, path: str | Path) -> Scene:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
