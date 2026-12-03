"""Audit a model's facial controls by rendering close-ups of each one at 0 and 1 (needs a RUNNING SFM).

    python tools/face_audit.py <animset> <outdir> [--skip-render]

Writes <outdir>/controls.json (control name, default, stereo?) and, unless --skip-render, one contact sheet per
batch of controls. Used to build the per-character control mappings in docs/FACE_AUDIT.md; it does not assume
two models expose the same controls.
"""
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import live  # noqa: E402


def flex_controls(animset):
    rows = live.call("controls", undo=False, animset=animset)["controls"]
    out = []
    for r in rows:
        if "transform" in r or r.startswith(("bip_", "prp_", "def_", "weapon", "medal", "mvm")):
            continue
        m = re.match(r"(\S+) \[(.*)\]", r)
        nums = re.findall(r"[-\d.]+", m.group(2).replace("stereo", ""))
        out.append({"name": m.group(1), "default": m.group(2), "default_value": float(nums[-1] if nums else 0.0)})
    return out


def main(animset, outdir, render=True):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    ctl = flex_controls(animset)
    (out / "controls.json").write_text(json.dumps(ctl, indent=1), encoding="utf-8")
    print(len(ctl), "controls")
    if not render:
        return
    from PIL import Image, ImageDraw
    tiles = []
    for c in ctl:
        if c["name"].startswith(("multi_", "localView")):
            continue
        for val in (1.0,):
            live.call("face_curves", label="audit", animset=animset, curves={c["name"]: [[0, val], [1, val]]})
            d = tempfile.mkdtemp().replace("\\", "/")
            live.render(d + "/f", kind="images", fmt="PNG", width=480, height=270, start=0, end=0, dof=False,
                        motion_blur=False, antialias=False, ambient_occlusion=False, timeout=120)
            img = Image.open(next(Path(d).glob("*.png"))).convert("RGB")
            ImageDraw.Draw(img).text((6, 6), f"{c['name']}={val}", fill="yellow")
            tiles.append(img)
            live.call("face_curves", label="audit", animset=animset,
                      curves={c["name"]: [[0, c["default_value"]], [1, c["default_value"]]]})
    for b in range(0, len(tiles), 12):
        sheet = Image.new("RGB", (480 * 4, 270 * 3))
        for i, t in enumerate(tiles[b:b + 12]):
            sheet.paste(t, ((i % 4) * 480, (i // 4) * 270))
        sheet.save(out / f"sheet{b // 12}.png")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], "--skip-render" not in sys.argv)
