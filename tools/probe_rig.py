"""Record a model's rest-pose joint positions (character space, inches) from a RUNNING SFM into sfm_mcp/rigs/.

    python tools/probe_rig.py <animset> <rig-name>      e.g.  python tools/probe_rig.py Scout scout_hwm

Used by the motion solver (limb lengths, planted feet). Numbers only; no game assets are stored.
The animation set must hold the model in its reference pose (no baked animation) at frame 0.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import live  # noqa: E402

BONES = ["bip_pelvis", "bip_spine_0", "bip_spine_1", "bip_spine_2", "bip_spine_3", "bip_neck", "bip_head",
         "bip_hip_R", "bip_knee_R", "bip_foot_R", "bip_toe_R", "bip_hip_L", "bip_knee_L", "bip_foot_L", "bip_toe_L",
         "bip_collar_R", "bip_upperArm_R", "bip_lowerArm_R", "bip_hand_R",
         "bip_collar_L", "bip_upperArm_L", "bip_lowerArm_L", "bip_hand_L"]


def main(animset, name):
    j = live.call("joints", undo=False, animset=animset, bones=BONES, frame=0)["joints"]
    out = {"animset_probed": animset, "units": "inches, character space, +X forward, +Y left, +Z up", "joints": j}
    p = ROOT / "sfm_mcp" / "rigs" / f"{name}.json"
    p.write_text(json.dumps(out, indent=1, sort_keys=True), encoding="utf-8")
    print("wrote", p)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
