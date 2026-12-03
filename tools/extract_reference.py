"""Extract hand/head/torso motion from TF2's OWN animation sequences as numeric references (needs a RUNNING SFM).

    python tools/extract_reference.py scout gesture_ITEM1_help taunt_come_and_get_me ...

Each sequence is baked onto a scratch hwm model in a lab session, then joint positions are sampled per frame (24 fps).
Output (local only, git-ignored: it is derived from Valve animation data, so it is not redistributed):
    renders/references/<class>_<sequence>.json   {fps, frames, reach_R, reach_L, head_rot, stats}
`reach_*` = wrist minus shoulder, in character axes, divided by arm length (the same units `motion.Performer` uses).
`stats` = duration, peak hand speed, time-to-peak, anticipation (backward travel before the stroke): the numbers the
procedural gestures are compared against (docs/ANIMATION_REFERENCE.md).
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import lab, live  # noqa: E402
from sfm_mcp import motion  # noqa: E402

OUT = ROOT / "renders" / "references"
BONES = ["bip_upperArm_R", "bip_lowerArm_R", "bip_hand_R", "bip_upperArm_L", "bip_lowerArm_L", "bip_hand_L", "bip_head",
         "bip_neck", "bip_spine_3", "bip_pelvis"]


def sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def stats(reach):
    sp = [math.dist(reach[i + 1], reach[i]) * 24 for i in range(len(reach) - 1)]
    if not sp:
        return {}
    pk = max(range(len(sp)), key=lambda i: sp[i])
    start = reach[0]
    far = max(range(len(reach)), key=lambda i: math.dist(reach[i], start))
    # anticipation: how far the hand moves AWAY from its eventual direction before the main stroke
    d = [reach[far][k] - start[k] for k in range(3)]
    n = math.sqrt(sum(x * x for x in d)) or 1.0
    proj = [sum((reach[i][k] - start[k]) * d[k] / n for k in range(3)) for i in range(far + 1)]
    return {"frames": len(reach), "peak_speed_arm_lengths_per_s": round(sp[pk], 2), "frame_of_peak_speed": pk,
            "max_excursion_arm_lengths": round(math.dist(reach[far], start), 3), "anticipation_arm_lengths": round(-min(proj + [0.0]), 3),
            "hold_at_end_frames": sum(1 for s in sp[-12:] if s < 0.05)}


def main(cls, seqs):
    OUT.mkdir(parents=True, exist_ok=True)
    live.recover()
    lab.make_lab("ref_extract", [cls], 6.0, positions={cls: [0, 0, 0]})
    nm = cls.title()
    rig = motion.load_rig(f"{cls}_hwm")
    arm = motion.length(motion.sub(rig["bip_hand_R"], rig["bip_lowerArm_R"])) + motion.length(motion.sub(rig["bip_lowerArm_R"], rig["bip_upperArm_R"]))
    for seq in seqs:
        try:
            r = live.call("apply_animation", label=f"ref {seq}", animset=nm, animation=seq, start_frame=0, end_frame=120,
                          root_motion=False, timeout=120)
        except live.BridgeError as e:
            print(seq, "FAILED", str(e)[-120:])
            continue
        n = int(r.get("anim_frames", 0) * 24 / max(1.0, float(r.get("anim_fps", 30)))) or 120
        n = min(n, 119)
        t = live.call("joint_track", undo=False, timeout=300, animset=nm, bones=BONES, f0=0, f1=n)
        reach = {}
        for side in ("R", "L"):
            reach[side] = [[round(c / arm, 4) for c in sub(w, s)] for w, s in zip(t[f"bip_hand_{side}"], t[f"bip_upperArm_{side}"])]
        head = t["bip_head"]
        res = {"class": cls, "sequence": seq, "fps": 24, "frames": n + 1, "arm_length_in": round(arm, 2), "reach_R": reach["R"],
               "reach_L": reach["L"], "head_pos": head, "stats": {"R": stats(reach["R"]), "L": stats(reach["L"])}}
        (OUT / f"{cls}_{seq}.json").write_text(json.dumps(res), encoding="utf-8")
        print(seq, res["stats"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
