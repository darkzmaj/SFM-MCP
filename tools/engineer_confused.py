"""Close-up test sheet of candidate 'confused' combinations on the Engineer, using only controls his model really has.

    python tools/engineer_confused.py        (needs a running SFM, writes renders/out/engineer_confused.png)

Each tile sets absolute control values (defaults restored between tiles) and optionally a head tilt, then renders one close-up frame.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import lab, live  # noqa: E402
from sfm_mcp import motion as M  # noqa: E402

DEF = {"Smile": 0.0, "Frown": 0.0, "LipCnrTwst": 0.0, "NoseV": 0.5, "CheekV": 0.0, "CheekH": 0.5, "JawV": 0.5, "JawH": 0.5, "LipsV": 0.5,
       "LipUpV": 0.5, "LipLoV": 0.5, "Dimple": 0.0, "PuckerLipUp": 0.0, "PuckerLipLo": 0.0, "FoldLipUp": 0.5, "FoldLipLo": 0.5,
       "ScalpD": 0.5, "Platysmus": 0.0, "PuffLips": 0.0, "NostrilFlare": 0.5}
# (label, {control: (left, right)} or {control: value}, head tilt (roll, pitch, yaw))
CANDIDATES = [
    ("neutral", {}, (0, 0, 0)),
    ("tilt only 9deg", {}, (9, 0, 0)),
    ("one-side frown+smirk", {"Frown": (0.0, 0.9), "Smile": (0.5, 0.0), "LipCnrTwst": (0.6, 0.0)}, (6, 0, 0)),
    ("lip pucker + jaw side", {"PuckerLipUp": 0.5, "PuckerLipLo": 0.5, "JawH": 0.8, "Frown": 0.6}, (7, 2, 0)),
    ("nose wrinkle + frown", {"NoseV": (0.1, 0.1), "Frown": 0.9, "CheekV": 0.5}, (5, 3, 0)),
    ("mouth to the side", {"JawH": 0.9, "LipCnrTwst": (0.9, 0.0), "Frown": (0.0, 0.6), "FoldLipLo": 0.9}, (8, 0, 0)),
    ("scalp raise+lips press", {"ScalpD": 0.1, "Frown": 0.5, "FoldLipUp": 0.2, "FoldLipLo": 0.2, "JawV": 0.45}, (7, -3, 0)),
    ("combo A", {"Frown": (0.0, 0.9), "Smile": (0.4, 0.0), "LipCnrTwst": (0.7, 0.0), "NoseV": (0.3, 0.1), "JawH": 0.7, "ScalpD": 0.2}, (9, 2, 0)),
]


def main():
    live.recover()
    lab.make_lab("eng_confused", ["engineer"], 4.0, positions={"engineer": [0, 0, 0]}, camera=([0, -56, 69.0], [0, 0, 68.5], 26))
    P = M.Performer("engineer_hwm", M.STYLES["engineer"], 96)
    tiles = []
    for i, (label, ctl, head) in enumerate(CANDIDATES):
        for k, v in DEF.items():
            live.call("face_curves", label="reset", animset="Engineer", curves={k: [[0, v], [1, v]]})
        for k, v in ctl.items():
            if isinstance(v, tuple):
                live.call("face_curves", label="c", animset="Engineer", curves={k + "#L": [[0, v[0]], [1, v[0]]], k + "#R": [[0, v[1]], [1, v[1]]]})
            else:
                live.call("face_curves", label="c", animset="Engineer", curves={k: [[0, v], [1, v]]})
        P.head_rot = M.Track(head)
        live.perform("Engineer", P.keys(0, 2), ease="linear")
        tiles.append((label, lab.still(0, 960, 540)))
    lab.contact_sheet(tiles, 4, 480, 270, ROOT / "renders" / "out" / "engineer_confused.png", crop=(180, 0, 780, 340))


if __name__ == "__main__":
    main()
