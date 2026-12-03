"""Measure how a model's eye sliders move the irises (needs a RUNNING SFM). Writes sfm_mcp/rigs/<class>_eyes.json.

    python tools/eye_calibrate.py scout

Method: close-up renders of the face at a sweep of `eyes_rightleft` / `eyes_updown` values; the iris/pupil mask (pixels
bluer than red) is found in each eye box and its centroid compared to the neutral render. Results are normalised by each eye's
visible width, so they describe how far the iris travels across the eye (-1 .. +1), not degrees. `iris_area` shows lid occlusion.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from sfm_mcp import lab, live  # noqa: E402

W, H = 1280, 720
# eye boxes (x0, y0, x1, y1) in the 1280x720 render for camera (0,-46,76.5)->(0,0,76.5) fov 9 on the Scout
BOXES = {"R_eye_img_left": (370, 400, 630, 520), "L_eye_img_right": (730, 400, 990, 520)}


def iris(img: Image.Image, box):
    c = img.crop(box).convert("RGB")
    w, h = c.size
    px = c.load()
    xs = ys = n = 0
    minx, maxx = w, 0
    # eye opening = non-skin pixels (white sclera or bluish iris); skin has red >> blue
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if b >= r - 6 and (r + g + b) > 90:
                minx, maxx = min(minx, x), max(maxx, x)
            if b >= r + 8 and (r + g + b) < 520:
                xs += x
                ys += y
                n += 1
    if n < 20:
        return None
    return {"cx": xs / n, "cy": ys / n, "area": n, "width": max(1, maxx - minx)}


def sweep(name, values, set_ctl, base):
    out = []
    for v in values:
        set_ctl(v)
        p = lab.still(0, W, H)
        im = Image.open(p)
        row = {"value": v}
        for k, box in BOXES.items():
            row[k] = iris(im, box)
        out.append(row)
    return out


def main(cls="scout"):
    live.recover()
    lab.make_lab("eye_cal", [cls], 4.0, positions={cls: [0, 0, 0]})
    lab.set_camera([0, -46, 76.5], [0, 0, 76.5], 9)
    nm = cls.title()

    def ctl(**kw):
        for k, v in kw.items():
            live.call("face_curves", label="cal", animset=nm, curves={k: [[0, v], [1, v]]})
    ctl(eyes_rightleft=0.5, eyes_updown=0.5, CloseLid=0.5, localViewTargetFactor=0.0)
    base = Image.open(lab.still(0, W, H))
    neutral = {k: iris(base, b) for k, b in BOXES.items()}
    res = {"class": cls, "neutral": neutral,
           "rightleft": sweep("rl", [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8], lambda v: ctl(eyes_rightleft=v), neutral),
           "updown": []}
    ctl(eyes_rightleft=0.5)
    res["updown"] = sweep("ud", [0.3, 0.4, 0.45, 0.5, 0.55, 0.6, 0.7], lambda v: ctl(eyes_updown=v), neutral)
    ctl(eyes_updown=0.5)
    out = ROOT / "sfm_mcp" / "rigs" / f"{cls}_eyes_raw.json"
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "scout")
