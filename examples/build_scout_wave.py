"""Build the Scout wave test animation in a RUNNING Source Filmmaker, from scratch.

    python examples/build_scout_wave.py [--render]

Requires SFM running with the sfm-mcp bridge hook installed (see README).
Every step goes through sfm_mcp.live -> the in-SFM bridge -> SFM's real API.
Output: examples/scout_wave/scout_wave.dmx (the SFM session), optional render.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import live  # noqa: E402

OUT = ROOT / "examples" / "scout_wave"
SESSION = (OUT / "scout_wave.dmx").as_posix()
FPS = 24
END = 8 * FPS - 1  # 191

# Relaxed arms down at the sides (character axes: +X forward, -Y = Scout's right, +Z up).
RELAX = {
    "aim": {
        "bip_upperArm_R": [0.05, -0.2, -1.0], "bip_lowerArm_R": [0.3, -0.12, -0.95],
        "bip_upperArm_L": [0.05, 0.2, -1.0], "bip_lowerArm_L": [0.3, 0.12, -0.95],
    },
}


def key(frame, **spec):
    return {"frame": frame, **spec}


def relaxed(frame, head=None, extra_rot=None):
    k = key(frame, aim=dict(RELAX["aim"]))
    rot = {}
    if head is not None:
        rot["bip_head"] = head
    if extra_rot:
        rot.update(extra_rot)
    if rot:
        k["rotate"] = rot
    return k


def wave_keys():
    up = {"bip_upperArm_R": [0.2, -0.88, 0.3]}
    fore_a = [0.1, -0.42, 0.90]   # forearm leaning out
    fore_b = [0.1, 0.08, 0.99]    # forearm leaning in
    keys = [
        relaxed(0, head=[0, 0, 28]),            # neutral, gaze off to the side
        relaxed(22, head=[0, 0, 28]),
        relaxed(40, head=[0, 0, 0]),            # turns to look at the camera
        relaxed(46, head=[0, 0, 0]),
        # arm lifts (upper arm leads, forearm follows ~4 frames later), body leans a touch
        key(58, aim={**up, "bip_lowerArm_R": [0.3, -0.35, 0.5], "bip_upperArm_L": RELAX["aim"]["bip_upperArm_L"],
                     "bip_lowerArm_L": RELAX["aim"]["bip_lowerArm_L"]},
            rotate={"bip_head": [0, -4, 0], "bip_spine_2": [0, 0, -3]}),
    ]
    t = 70
    for i, f in enumerate([fore_b, fore_a, fore_b, fore_a, fore_b, fore_a]):
        keys.append(key(t, aim={**up, "bip_lowerArm_R": f, "bip_upperArm_L": RELAX["aim"]["bip_upperArm_L"],
                                "bip_lowerArm_L": RELAX["aim"]["bip_lowerArm_L"]},
                        rotate={"bip_head": [0, -4 if i % 2 else 4, 0], "bip_spine_2": [0, 0, -3 if i % 2 else -5]}))
        t += 12
    # t == 142: arm lowers
    keys.append(key(150, aim={"bip_upperArm_R": [0.1, -0.55, -0.6], "bip_lowerArm_R": [0.3, -0.2, -0.9],
                              "bip_upperArm_L": RELAX["aim"]["bip_upperArm_L"],
                              "bip_lowerArm_L": RELAX["aim"]["bip_lowerArm_L"]},
                 rotate={"bip_head": [0, 0, 0], "bip_spine_2": [0, 0, -1]}))
    keys.append(relaxed(166, head=[0, 0, 0], extra_rot={"bip_spine_2": [0, 0, 0]}))
    keys.append(relaxed(END, head=[0, 0, 0], extra_rot={"bip_spine_2": [0, 0, 0]}))
    return keys


def main(render: bool = False) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    print("status:", live.status()["bridge"]["python"])
    live.new_session(SESSION, "scout_wave", fps=FPS)
    live.show_animset_editor()
    print("shot:", live.setup_shot("ctf_2fort", 8.0))
    cam = live.new_animset("camera")
    live.call("camera", label="Claude: camera", animset=cam, name="cam_medium",
              position=[0, -165, 66], look_at=[0, 0, 62], fov=38, exposure=0.8, active=True)
    live.show_animset_editor()
    live.call_ctx("create_model", "Claude: Scout", model="models/player/scout.mdl", name="Scout", skin=0)
    live.call("set_transform", label="Claude: place Scout", animset="Scout", position=[0, 0, 0], rotation=[0, -90, 0])
    live.call("apply_animation", label="Claude: base idle", animset="Scout", animation="stand_ITEM1",
              start_frame=0, end_frame=END)
    # key light from camera-left, warm; the map's own lighting provides the fill
    light = live.new_animset("light")
    live.call("light", label="Claude: key light", animset=light, name="key_light", position=[-70, -110, 120],
              look_at=[0, 0, 60], color=[255, 232, 205], intensity=25, fov=45, distance=500, shadows=True)
    print("pose:", live.call("animate", label="Claude: wave animation", animset="Scout", keys=wave_keys(), ease="smooth"))
    # slow dolly-in over the whole shot
    for fr, y in ((0, -165.0), (END, -135.0)):
        live.call("set_transform", label="Claude: camera move", animset="cam_medium", control="transform",
                  frame=fr, position=[0, y, 66], rotation=[1.7, 90, 0])
    live.call("set_frame", undo=False, frame=0)
    print("saved:", live.save_session(SESSION))
    if render:
        import time
        time.sleep(10)  # let SFM settle after the build; an immediate render came out empty
        r = live.render((ROOT / "renders" / "scout_wave" / "frame").as_posix(), kind="images", fmt="PNG",
                        width=1280, height=720, start=0, end=END, dof=True, motion_blur=True,
                        antialias=True, ambient_occlusion=False, timeout=1800)
        print("render:", r)


if __name__ == "__main__":
    main("--render" in sys.argv)
