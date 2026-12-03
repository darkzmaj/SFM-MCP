"""sfm-mcp: MCP server for authoring Source Filmmaker scenes."""

__version__ = "1.0.0"

import os as _os
from pathlib import Path as _Path

PKG = _Path(__file__).resolve().parent
_REPO = PKG.parent


def data_root() -> _Path:
    """Writable working folder for renders, generated audio and the optional Piper voices: the repo checkout when run from
    one (developers), otherwise $SFM_MCP_HOME (default ~/.sfm-mcp) so a pip/uvx install never writes into site-packages."""
    if (_REPO / "pyproject.toml").is_file() and (_REPO / "sfm_mcp").is_dir():
        return _REPO
    home = _Path(_os.environ.get("SFM_MCP_HOME", _Path.home() / ".sfm-mcp"))
    home.mkdir(parents=True, exist_ok=True)
    return home
