"""Open the saved cinematic session in SFM and render it (or inspection stills).

    python examples/render_cinematic.py --stills   # 3 stills per shot (960x540) -> renders/cine_preview
    python examples/render_cinematic.py --full     # 1920x1080 sequence -> renders/cinematic
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sfm_mcp import live  # noqa: E402

SESSION = (ROOT / "examples" / "cinematic" / (sys.argv[sys.argv.index("--session") + 1] if "--session" in sys.argv else "scout_engineer.dmx")).as_posix()
FPS = 24
# Native 1920x1080 proved unstable in this SFM build (hangs/instant "done"); 1280x720 is reliable.
# Pass --1080 to try anyway (launch SFM with SFM_LAUNCH_ARGS="-sw -w 1920 -h 1080").
W, H = (1920, 1080) if "--1080" in sys.argv else (1280, 720)


def main():
    live.recover()
    live.reload_helpers()
    live.open_session(SESSION)
    shots = live.shots()
    total = sum(s["duration"] for s in shots)
    print("shots", [(s["name"], round(s["start"], 2), round(s["duration"], 2)) for s in shots], "total", round(total, 2))
    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 15, undo=False)
    if "--stills" in sys.argv:
        pdir = ROOT / "renders" / (sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "cine_preview")
        for k, sh in enumerate(shots):
            for j, frac in enumerate((0.15, 0.5, 0.85)):
                f = int((sh["start"] + sh["duration"] * frac) * FPS)
                live.render((pdir / f"s{k + 1}_{j}_").as_posix(), kind="images", fmt="PNG", width=960, height=540,
                            start=f, end=f, dof=False, motion_blur=False, antialias=False, ambient_occlusion=False,
                            timeout=300)
    if "--full" in sys.argv:
        # One chunk per shot: a crash then costs one shot, not the whole film. Frame files keep absolute numbers.
        out = (ROOT / "renders" / (sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "cinematic") / "frame").as_posix()
        only = [int(x) for x in sys.argv[sys.argv.index("--shots") + 1].split(",")] if "--shots" in sys.argv else None
        for k, sh in enumerate(shots):
            if only and (k + 1) not in only:
                continue
            f0, f1 = int(round(sh["start"] * FPS)), int(round((sh["start"] + sh["duration"]) * FPS)) - 1
            for attempt in (1, 2, 3):
                try:
                    r = live.render(out, kind="images", fmt="PNG", width=W, height=H, start=f0, end=f1,
                                    dof=True, motion_blur=True, antialias=True, ambient_occlusion=False, timeout=3600)
                    print(f"shot {k + 1} frames {f0}-{f1}: {r}", flush=True)
                    break
                except live.BridgeError as e:
                    print(f"shot {k + 1} attempt {attempt} failed: {str(e)[:100]}; recovering", flush=True)
                    live.recover()
                    live.reload_helpers()
                    live.open_session(SESSION)
                    live.run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(0.0)", 15, undo=False)
            else:
                raise SystemExit(f"shot {k + 1} could not be rendered")
        # A frame that straddles a cut is a 50/50 blend of both shots when motion blur is on (found in the v2 render):
        # re-render the frames around every cut without motion blur, DOF or AA (the frame on the cut still ghosted with only MB off).
        for sh in shots[1:]:
            b = int(round(sh["start"] * FPS))
            for f in (b - 1, b):
                live.render(out, kind="images", fmt="PNG", width=W, height=H, start=f, end=f, dof=False, motion_blur=False,
                            antialias=False, ambient_occlusion=False, timeout=600)
                print(f"cut frame {f} re-rendered without motion blur", flush=True)


if __name__ == "__main__":
    main()
