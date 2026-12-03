"""`python -m sfm_mcp.install_bridge [--uninstall] [--sfm-dir DIR]`: install the SFM hook."""
import json
import os
import sys

from . import live


def main() -> int:
    if "--sfm-dir" in sys.argv:
        os.environ["SFM_GAME_DIR"] = sys.argv[sys.argv.index("--sfm-dir") + 1]
    print(json.dumps(live.install_hook(uninstall="--uninstall" in sys.argv), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
