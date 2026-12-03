"""Sound design from the user's own TF2/SFM install (nothing is copied into the repo).

Events (footsteps on foot landings, cloth rustle on gestures, looped ambience, crow/creak accents) become DmeSoundClips on
SFM's own sound tracks (Effects / Music) AND an ffmpeg mix for the MP4. Game sounds are Valve's property: they are referenced by
their game path and played from the local install; do not redistribute renders made with them without checking the licence.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from . import live

# game-relative sound paths verified to exist in this install (loose files under tf/ or hl2/)
FOOTSTEPS_WOOD = [f"player/footsteps/wood{i}.wav" for i in (1, 2, 3, 4)]
CLOTH = ["player/taunt_clothes_rustle.wav", "player/taunt_clothes_swipe.wav", "player/taunt_clothes_swipe2.wav"]
AMBIENCE = "ambient/desert_wind_low.wav"
ACCENTS = ["ambient/crow1.wav", "ambient/crow2.wav", "ambient/creak01.wav", "ambient/creak02.wav"]


@dataclass
class SoundEvent:
    sound: str            # game path under sound/
    start: float          # seconds (movie time)
    gain: float = 1.0
    track: str = "Effects"
    loop_to: float | None = None   # repeat the file back-to-back until this time (ambience)


def resolve(sound: str) -> Path:
    """Absolute path of a game sound in the local install (loose files only)."""
    g = live.sfm_game_dir()
    for root in (g / "usermod", g / "tf", g / "hl2"):
        p = root / "sound" / sound
        if p.is_file():
            return p
    raise FileNotFoundError(f"sound not found in the local install: {sound}")


def duration(path: Path) -> float:
    import wave
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def footsteps(landing_frames: list[int], fps: float = 24.0, seed: int = 1, gain: float = 0.8) -> list[SoundEvent]:
    rng = random.Random(seed)
    last = None
    out = []
    for f in landing_frames:
        pick = rng.choice([s for s in FOOTSTEPS_WOOD if s != last])
        last = pick
        out.append(SoundEvent(pick, f / fps, gain * rng.uniform(0.85, 1.0)))
    return out


def cloth(gesture_frames: list[int], fps: float = 24.0, seed: int = 2, gain: float = 0.55) -> list[SoundEvent]:
    """Cloth rustle just BEFORE each gesture's peak (fabric moves with the arm, not after it)."""
    rng = random.Random(seed)
    return [SoundEvent(rng.choice(CLOTH), max(0.0, f / fps - 0.08), gain * rng.uniform(0.8, 1.0)) for f in gesture_frames]


def ambience(total_seconds: float, gain: float = 0.35, accents: int = 2, seed: int = 3) -> list[SoundEvent]:
    rng = random.Random(seed)
    out = [SoundEvent(AMBIENCE, 0.0, gain, track="Music", loop_to=total_seconds)]
    for _ in range(accents):
        out.append(SoundEvent(rng.choice(ACCENTS), rng.uniform(0.15, 0.85) * total_seconds, 0.25, track="Effects"))
    return out


def expand(events: list[SoundEvent]) -> list[SoundEvent]:
    """Unroll looped events into back-to-back copies (SFM clips and ffmpeg both want explicit instances)."""
    out: list[SoundEvent] = []
    for e in events:
        if e.loop_to is None:
            out.append(e)
            continue
        d = duration(resolve(e.sound))
        t = e.start
        while t < e.loop_to:
            out.append(SoundEvent(e.sound, t, e.gain, e.track))
            t += d
    return out


def to_sfm(events: list[SoundEvent]) -> int:
    """Place every event on SFM's sound tracks. Returns the number of clips."""
    n = 0
    for e in expand(events):
        live.add_sound(e.sound, e.start, duration(resolve(e.sound)), Path(e.sound).stem, track=e.track)
        n += 1
    return n


def ffmpeg_inputs(events: list[SoundEvent]) -> list[tuple[Path, float, float]]:
    """[(wav path, start seconds, gain)] for lab.render_clip."""
    return [(resolve(e.sound), e.start, e.gain) for e in expand(events)]
