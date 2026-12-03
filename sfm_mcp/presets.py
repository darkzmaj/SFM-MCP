"""Reader for Source/SFM facial preset files (`*_viseme.pre`, `*_emotion.pre`, ...; DMX keyvalues2 text).

The files ship with the user's own TF2/SFM install and are read locally; nothing from them is copied into this repo.
Each preset is a named set of flex-controller values: {preset: {control: (value, balance)}}.
"""

from __future__ import annotations

import re
from pathlib import Path

_TOKEN = re.compile(r'"([^"]*)"|([\[\]{},])')


def parse_pre(text: str) -> dict[str, dict[str, tuple[float, float]]]:
    """Parse a DmePresetGroup keyvalues2 text into {preset: {control: (value, balance)}}."""
    toks = [m.group(1) if m.group(1) is not None else m.group(2) for m in _TOKEN.finditer(text)]
    presets: dict[str, dict[str, tuple[float, float]]] = {}
    i = 0
    cur = None
    ctl = None
    depth_name = None
    while i < len(toks):
        t = toks[i]
        if t == "DmePreset":
            cur, ctl = None, None
            depth_name = "preset"
        elif t == "name" and i + 2 < len(toks) and toks[i + 1] == "string":
            val = toks[i + 2]
            if depth_name == "preset" and cur is None:
                cur = val
                presets[cur] = {}
                depth_name = "controls"
            elif cur is not None:
                ctl = val
                presets[cur][ctl] = (0.0, 0.5)
            i += 2
        elif t == "value" and toks[i + 1] == "float" and cur is not None and ctl is not None:
            presets[cur][ctl] = (float(toks[i + 2]), presets[cur][ctl][1])
            i += 2
        elif t == "balance" and toks[i + 1] == "float" and cur is not None and ctl is not None:
            presets[cur][ctl] = (presets[cur][ctl][0], float(toks[i + 2]))
            i += 2
        elif t == "DmePreset" or t == "DmePresetGroup":
            pass
        i += 1
    return presets


def load_pre(path: str | Path) -> dict[str, dict[str, tuple[float, float]]]:
    return parse_pre(Path(path).read_text(encoding="utf-8", errors="replace"))


def hwm_dir(game_dir: str | Path) -> Path:
    return Path(game_dir) / "tf" / "models" / "player" / "hwm"


def load_class_presets(game_dir: str | Path, cls: str) -> dict[str, dict[str, dict[str, tuple[float, float]]]]:
    """{'viseme': {...}, 'emotion': {...}, 'phoneme': {...}} for a TF2 class's hwm model, whichever files exist."""
    d = hwm_dir(game_dir)
    um = Path(game_dir) / "usermod" / "models" / "player" / "hwm"      # community models (e.g. femscout) live in usermod
    if not (d / f"{cls}_emotion.pre").is_file() and (um / f"{cls}_emotion.pre").is_file():
        d = um
    out = {}
    for kind, names in (("viseme", (f"{cls}_viseme.pre",)), ("emotion", (f"{cls}_emotion.pre",)),
                        ("phoneme", (f"{cls}_phonemes.pre", f"{cls}_phoneme.pre"))):
        for n in names:
            if (d / n).is_file():
                out[kind] = load_pre(d / n)
                break
    return out
