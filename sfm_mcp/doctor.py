"""`sfm-mcp doctor`: check everything a new user needs, in order, and say how to fix the first problem."""
import platform
import sys

from . import __version__, live


def main() -> int:
    ok = True

    def line(good: bool, what: str, fix: str = "") -> None:
        nonlocal ok
        ok = ok and good
        print(("  OK    " if good else "  FAIL  ") + what + ("" if good or not fix else f"\n        -> {fix}"))

    print(f"sfm-mcp {__version__}  (Python {platform.python_version()}, {platform.system()})")
    line(sys.version_info >= (3, 10), "Python 3.10 or newer", "install Python 3.10+ (or use `uvx`, which brings its own)")
    line(platform.system() == "Windows", "Windows (Source Filmmaker is Windows-only)",
         "offline tools (scene model, script export, skills) still work; live SFM control needs Windows")
    g = live.sfm_game_dir()
    line(g is not None, f"Source Filmmaker found{': ' + str(g) if g else ''}",
         "install SFM from Steam (app 1840), or set SFM_GAME_DIR to ...\\SourceFilmmaker\\game")
    if g is None:
        return 1
    line(live.hook_installed(), "bridge installed in SFM", "close SFM, then run: sfm-mcp install-bridge")
    running = live.sfm_running()
    line(running, "SFM is running", "start Source Filmmaker (or let the agent call sfm_live_launch)")
    if running:
        try:
            live.bridge_call("ping", timeout=5)
            line(True, "bridge answers on 127.0.0.1:%d" % live.PORT)
        except live.BridgeError as e:
            line(False, "bridge answers on 127.0.0.1:%d" % live.PORT,
                 f"{e}. If you just installed the bridge, restart SFM; wait until SFM has fully loaded a session.")
    print("\nAll good." if ok else "\nFix the first FAIL above, then run `sfm-mcp doctor` again.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
