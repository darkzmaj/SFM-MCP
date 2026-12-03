"""Live control of a running Source Filmmaker through the in-SFM bridge.

Everything here talks to `sfm_side/sfm_mcp_bridge.py` (SFM's embedded Python 2.7)
over a token-authenticated TCP socket on 127.0.0.1. No SFM API is faked: if SFM
is not running every call raises BridgeError. Stdlib only.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
PORT = int(os.environ.get("SFM_MCP_PORT", "9877"))
CONF_DIR = Path.home() / ".sfm_mcp"
TOKEN_FILE = CONF_DIR / "token"
SFM_SIDE = Path(__file__).resolve().parent / "sfm_side"          # bridge source shipped inside the package
HOOK_MARK = "# >>> sfm-mcp bridge >>>"
HOOK_END = "# <<< sfm-mcp bridge <<<"


class BridgeError(RuntimeError):
    pass


# ---- locating SFM ------------------------------------------------------------

def _steam_libraries() -> list[Path]:
    libs: list[Path] = []
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            steam = Path(winreg.QueryValueEx(k, "SteamPath")[0])
        libs.append(steam)
        vdf = steam / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(errors="ignore")):
                libs.append(Path(m.group(1).replace("\\\\", "\\")))
    except Exception:
        pass
    return libs


def sfm_game_dir() -> Path | None:
    """The `...\\SourceFilmmaker\\game` directory (contains sfm.exe), or None."""
    env = os.environ.get("SFM_GAME_DIR")
    if env and Path(env, "sfm.exe").is_file():
        return Path(env)
    for lib in _steam_libraries():
        g = lib / "steamapps" / "common" / "SourceFilmmaker" / "game"
        if (g / "sfm.exe").is_file():
            return g
    return None


def sfm_running() -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq sfm.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, timeout=10).stdout
        return "sfm.exe" in out.lower()
    except Exception:
        return False


# ---- hook install ------------------------------------------------------------

def side_dir(game_dir: Path) -> Path:
    """Where the bridge lives once installed: inside SFM's own usermod folder, so it keeps working when the Python environment
    that installed it moves or is deleted (uvx, pipx, a removed venv)."""
    return game_dir / "usermod" / "scripts" / "sfm" / "sfm_mcp_bridge"


def hook_block(side: Path = SFM_SIDE) -> str:
    return f"""
{HOOK_MARK}
# Starts the sfm-mcp bridge (127.0.0.1 only, token protected).
try:
    import sys as _m_sys
    _m_dir = {Path(side).as_posix()!r}
    if _m_dir not in _m_sys.path:
        _m_sys.path.insert(0, _m_dir)
    import sfm_mcp_bridge
    sfm_mcp_bridge.start()
except Exception:
    import traceback as _m_tb
    _m_tb.print_exc()
{HOOK_END}
"""


def strip_hook(text: str) -> str:
    if HOOK_MARK not in text:
        return text
    head, _, rest = text.partition(HOOK_MARK)
    _, _, tail = rest.partition(HOOK_END)
    return head.rstrip("\n") + "\n" + tail.lstrip("\n")


def install_hook(game_dir: Path | None = None, uninstall: bool = False) -> dict[str, Any]:
    """Add/replace (or remove) the marked block in usermod/scripts/sfm/sfm_init.py.

    The original file is backed up once. A stale block with the same markers
    (e.g. from the upstream project) is replaced, so dead paths cannot linger.
    """
    import shutil

    g = game_dir or sfm_game_dir()
    if not g:
        raise BridgeError("SFM not found; set SFM_GAME_DIR to ...\\SourceFilmmaker\\game")
    base = g / "usermod" / "scripts" / "sfm"
    init = base / "sfm_init.py"
    text = init.read_text(encoding="utf-8", errors="replace") if init.is_file() else ""
    menu_dir, animset_dir = base / "mainmenu" / "sfm-mcp", base / "animset"
    side = side_dir(g)
    if uninstall:
        shutil.rmtree(menu_dir, ignore_errors=True)
        shutil.rmtree(side, ignore_errors=True)
        (animset_dir / "sfm_mcp_context.py").unlink(missing_ok=True)
        init.write_text(strip_hook(text), encoding="utf-8", newline="\n")
        return {"hook": "removed", "init": str(init)}
    backup = init.with_name(init.name + ".sfm-mcp-backup")
    base.mkdir(parents=True, exist_ok=True)
    if init.is_file() and not backup.exists():
        shutil.copy2(init, backup)
    menu_dir.mkdir(parents=True, exist_ok=True)
    animset_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SFM_SIDE / "menu" / "sfm_mcp_context.py", menu_dir / "sfm_mcp_context.py")
    shutil.copy2(SFM_SIDE / "menu_animset" / "sfm_mcp_context.py", animset_dir / "sfm_mcp_context.py")
    shutil.rmtree(side, ignore_errors=True)
    shutil.copytree(SFM_SIDE, side, ignore=shutil.ignore_patterns("*.pyc", "__pycache__", "menu", "menu_animset"))
    init.write_text(strip_hook(text).rstrip("\n") + "\n" + hook_block(side), encoding="utf-8", newline="\n")
    return {"hook": "installed", "init": str(init), "side": str(side), "backup": str(backup)}


def hook_installed() -> bool:
    g = sfm_game_dir()
    init = g / "usermod" / "scripts" / "sfm" / "sfm_init.py" if g else None
    if not (init and init.is_file()):
        return False
    t = init.read_text(errors="ignore")
    return HOOK_MARK in t and side_dir(g).as_posix() in t and (side_dir(g) / "sfm_mcp_bridge.py").is_file()


# ---- bridge client -----------------------------------------------------------

def bridge_call(cmd: str, args: dict | None = None, timeout: float = 60.0) -> dict:
    if not TOKEN_FILE.is_file():
        raise BridgeError("No token file: the bridge has never started inside SFM "
                          "(run `python -m sfm_mcp.install_bridge`, then start SFM).")
    token = TOKEN_FILE.read_text().strip()
    try:
        s = socket.create_connection((HOST, PORT), timeout=5)
    except OSError as e:
        raise BridgeError(f"Cannot reach the SFM bridge on {HOST}:{PORT} ({e}). "
                          "SFM is not running, still loading, or the hook is missing.") from None
    try:
        s.settimeout(timeout)
        req = {"id": uuid.uuid4().hex[:12], "token": token, "cmd": cmd, "args": args or {}}
        s.sendall((json.dumps(req) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(1 << 16)
            if not chunk:
                break
            buf += chunk
    except socket.timeout:
        raise BridgeError(f"SFM did not answer within {timeout:.0f}s (UI is blocked while a "
                          "command runs).") from None
    finally:
        s.close()
    if not buf:
        raise BridgeError("Bridge closed the connection without a reply.")
    resp = json.loads(buf)
    if resp.get("error") == "unauthorized":
        raise BridgeError("Bridge rejected the token; restart SFM.")
    return resp


def run_py(code: str, timeout: float = 60.0, undo: bool = True, label: str | None = None) -> dict:
    """Execute Python 2.7 source inside SFM (main thread, one undo step)."""
    return bridge_call("exec", {"code": code, "undo": undo, "label": label}, timeout)


def result(resp: dict) -> Any:
    """Return resp['result'] or raise BridgeError with SFM's traceback."""
    if not resp.get("ok"):
        raise BridgeError(resp.get("error") or "unknown SFM error")
    return resp.get("result")


def _expr(fn: str, args: dict) -> str:
    args = {k: v for k, v in args.items() if v is not None and v != ""}
    return f"H.call({fn!r}, {json.dumps(json.dumps(args))})"


def call(fn: str, undo: bool = True, label: str | None = None, timeout: float = 60.0, **kwargs) -> Any:
    """Call a public function of sfm_side/sfm_mcp_scene.py."""
    return result(run_py(_expr(fn, kwargs), timeout, undo=undo, label=label))


def call_ctx(fn: str, label: str, timeout: float = 60.0, animset: str = "", **kwargs) -> Any:
    """Like call(), inside an animation-set script context (needed by create_model)."""
    code = _expr(fn, kwargs)
    r = run_py(_expr("ctx_start", {"code": code, "label": label, "animset": animset}), 15, undo=False)
    if not r.get("ok"):
        if "no animation sets" in (r.get("error") or ""):
            return result(bridge_call("exec_ctx", {"code": code, "undo": True, "label": label}, timeout + 5))
        raise BridgeError(r.get("error") or "ctx_start failed")
    deadline = time.time() + timeout + 5
    while time.time() < deadline:
        time.sleep(0.2)
        res = result(run_py("H.call('ctx_poll', '{}')", 15, undo=False)) or {}
        if res.get("state") in ("menu", "running"):
            continue
        if res.get("ok") is False:
            raise BridgeError(res.get("error") or "context script failed")
        return res.get("result", res)
    raise BridgeError(f"context script did not finish within {timeout:.0f}s")


def status() -> dict[str, Any]:
    """Health check: SFM install, hook, process, bridge ping."""
    g = sfm_game_dir()
    out: dict[str, Any] = {"sfm_game_dir": str(g) if g else None, "hook_installed": hook_installed(),
                           "sfm_running": sfm_running(), "bridge": None, "port": PORT}
    try:
        out["bridge"] = result(bridge_call("ping", timeout=5))
    except BridgeError as e:
        out["bridge_error"] = str(e)
    return out


def render(path: str, kind: str = "images", timeout: float = 900, **opts) -> dict:
    """Render and verify output exists. The first export after loading a session sometimes finishes
    instantly with no files (engine still warming up); that is detected and retried once."""
    import glob

    def outputs():
        return [f for f in glob.glob(glob.escape(path) + "*") if not f.lower().endswith(".txt")]

    for attempt in (1, 2):
        out = _render_once(path, kind, timeout, **opts)
        files = outputs()
        want = (opts["end"] - opts["start"] + 1) if kind == "images" and opts.get("start") is not None             and opts.get("end") is not None else 1
        if len(files) >= want:
            return {**out, "files": len(files), "attempts": attempt}
        time.sleep(2)
    raise BridgeError(f"render produced {len(outputs())} files at {path}*, expected more, after 2 attempts")


def _render_once(path: str, kind: str = "images", timeout: float = 900, **opts) -> dict:
    """Run SFM's own File > Export > Movie and block until it finishes."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    head = run_py("import sfmApp\nsfmApp.GetHeadTimeInSeconds()", 10, undo=False)  # movie time: survives shot changes
    call("render_start", undo=False, timeout=15, path=path, kind=kind, **opts)
    t0, state = time.time(), {}
    while time.time() - t0 < timeout:
        time.sleep(1.0)
        try:
            state = result(run_py("H.call('render_poll', '{}')", 30, undo=False)) or {}
        except BridgeError:
            continue  # SFM is busy rendering
        if state.get("state") in ("done", "error"):
            break
        if state.get("modal") == "QMessageBox":
            run_py(_ANSWER_OVERWRITE, 10, undo=False)
    if head.get("ok") and head.get("result") is not None:
        run_py("import sfmApp\nsfmApp.SetHeadTimeInSeconds(%r)" % float(head["result"]), 10, undo=False)
    if state.get("state") in ("done", "error"):
        run_py("H.call('render_restore', '{}')", 15, undo=True, label="Claude: restore export settings")
    if state.get("state") != "done":
        raise BridgeError(f"render did not finish: {state}")
    return {"state": "done", "seconds": round(time.time() - t0, 1), "settings": state.get("settings")}


# ---- session / shot management (SFM-side snippets, Python 2.7) ----------------

def new_session(path: str, name: str, fps: float = 24.0) -> dict:
    """Create a fresh SFM session document (closes the current one).

    SFM silently refuses NewDocument onto an existing file, so when `path`
    exists the new document starts at a throwaway sibling name; save_session(path)
    then overwrites `path`.
    """
    target = Path(path)
    start = target if not target.exists() else target.with_name(f"{target.stem}.new{target.suffix}")
    code = ("import sfmApp\nsfmApp.NewDocument(filename=%r, name=%r, framerate=%r, defaultContent=True)\n"
            "H.session_info()" % (start.as_posix(), name, float(fps)))
    show_animset_editor()  # also dismisses the start-up New Session wizard
    info = result(run_py(code, 60, undo=False))
    set_sfm_movie_name(name)
    info = result(run_py("H.session_info()", 15, undo=False))
    if not info.get("has_document"):
        raise BridgeError(f"SFM did not create a session at {start}")
    return info


def open_session(path: str, settle: float = 12.0) -> dict:
    code = (f"import sfmApp\nok = sfmApp.OpenDocument(filename={path!r})\n"
            "{'opened': ok, 'session': H.session_info()}")
    out = result(run_py(code, 120, undo=False))
    show_animset_editor()
    wait_ready(min_settle=settle)  # map loads asynchronously; poll real state instead of sleeping
    return out


def save_session(path: str | None = None) -> dict:
    """Save the open session (to `path` if given, else its own path).

    SFM's SaveDocument return value is unreliable (0 even on success), so
    success is judged by the file on disk: it must exist and be newer.
    """
    target = Path(path) if path else None
    if target is None:
        info = result(run_py("H.session_info()", 15, undo=False))
        raise BridgeError("save_session needs a path (current movie: %s)" % info.get("movie"))
    before = target.stat().st_mtime_ns if target.exists() else 0
    arg = f"filename={target.as_posix()!r}"
    run_py(f"import sfmApp\nsfmApp.SaveDocument({arg})", 60, undo=False)
    ok = target.exists() and target.stat().st_mtime_ns > before
    if not ok:
        raise BridgeError(f"SFM did not write {target}")
    return {"path": str(target), "bytes": target.stat().st_size}


def setup_shot(map_name: str | None = None, seconds: float | None = None, shot: str = "") -> dict:
    """Set the shot's map and duration, loading the map into the engine."""
    code = ["import sfmApp, vs", "s = H.S._shot(%r or None)" % shot]
    if seconds is not None:
        code.append(f"s.SetDuration(vs.DmeTime_t(int({float(seconds)!r} * 10000)))")
    if map_name:
        code += [f"s.mapname = {map_name!r}", f"sfmApp.LoadMap({map_name!r})"]
    code.append("{'map': str(s.mapname), 'duration': s.GetDuration().GetSeconds()}")
    return result(run_py("\n".join(code), 300, undo=True, label="Claude: shot setup"))


def new_animset(kind: str) -> str:
    """Add a camera or light animation set via SFM's own Animation Set Editor command."""
    existing = set(call("add_element", undo=False, timeout=15, kind=kind)["existing"])
    for _ in range(40):
        time.sleep(0.25)
        names = result(run_py("[str(a.GetName()) for a in H.S._shot().animationSets]", 10, undo=False))
        new = [n for n in names if n not in existing]
        if new:
            return new[-1]
    raise BridgeError(f"SFM did not create the {kind} (is the Animation Set Editor open?)")


_SHOW_EDITOR = '''
from PySide import QtCore, QtGui
import sfm_mcp_scene as S
app = QtGui.QApplication.instance()
modal = app.activeModalWidget()
if modal is not None and modal.objectName() == "NewSessionWizard":
    QtCore.QMetaObject.invokeMethod(modal, "reject", QtCore.Qt.QueuedConnection)
ok = False
for w in app.allWidgets():
    if w.metaObject().className() == "CQTabbedWindowTabBar" and w.isVisible():
        tb = S._wrap(w, QtGui.QTabBar)
        for i in range(tb.count()):
            if tb.tabText(i) == "Animation Set Editor":
                tb.setCurrentIndex(i)
                ok = True
app.processEvents()
ok
'''


def show_animset_editor() -> bool:
    """Bring the Animation Set Editor tab to the front (SFM only offers its menus when visible)
    and dismiss a stray New Session wizard."""
    ok = bool(result(run_py(_SHOW_EDITOR, 15, undo=False)))
    time.sleep(0.5)  # let the queued wizard rejection run
    return ok


_ANSWER_OVERWRITE = '''
from PySide import QtGui
m = QtGui.QApplication.instance().activeModalWidget()
if m is not None and "overwrite" in unicode(m.text()).lower():
    for b in m.buttons():
        if unicode(b.text()).replace("&", "") == "Yes":
            b.click()
'''


# ---- lifecycle: launch, kill, recover, readiness -----------------------------

def kill_sfm() -> bool:
    """Force-close sfm.exe (e.g. after a hang). Unsaved session changes are lost."""
    r = subprocess.run(["taskkill", "/F", "/IM", "sfm.exe"], capture_output=True, text=True)
    time.sleep(2)
    return not sfm_running() or r.returncode == 0


def launch(wait: float = 240.0, args: str | None = None) -> dict[str, Any]:
    """Start SFM through Steam and wait until the bridge answers; dismisses the start-up wizard."""
    if not sfm_running():
        # SFM renders crash if the output is larger than its window/backbuffer, so allow launch args
        # (default from SFM_LAUNCH_ARGS, e.g. "-sw -w 1920 -h 1080").
        extra = (args if args is not None else os.environ.get("SFM_LAUNCH_ARGS", "")).split()
        steam = next((Path(p) / "steam.exe" for p in [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
                      if (Path(p) / "steam.exe").is_file()), None)
        if extra and steam:
            subprocess.Popen([str(steam), "-applaunch", "1840", *extra])
        else:
            os.startfile("steam://rungameid/1840")  # type: ignore[attr-defined]  # Windows only
    t0 = time.time()
    while time.time() - t0 < wait:
        try:
            result(bridge_call("ping", timeout=3))
            show_animset_editor()
            return {"ready": True, "seconds": round(time.time() - t0, 1)}
        except BridgeError:
            time.sleep(3)
    raise BridgeError(f"SFM bridge did not come up within {wait:.0f}s")


def recover() -> dict[str, Any]:
    """If the bridge is hung or dead: kill SFM and start it again. Returns what was done."""
    try:
        result(bridge_call("ping", timeout=5))
        return {"action": "none", "reason": "bridge healthy"}
    except BridgeError as e:
        why = str(e)
    if sfm_running():
        kill_sfm()
    out = launch()
    return {"action": "restarted", "reason": why, **out}


def wait_ready(timeout: float = 60.0, min_settle: float = 2.0) -> dict[str, Any]:
    """Block until a session is loaded and SFM is idle (no modal dialog, UI answering, shot has a camera).

    Replaces the old fixed sleeps: polls the real state and requires three consecutive good polls.
    """
    probe = ("from PySide import QtGui\nm = QtGui.QApplication.instance().activeModalWidget()\n"
             "info = H.session_info()\n{'modal': (m.objectName() if m is not None else None), 'info': info}")
    t0, good = time.time(), 0
    while time.time() - t0 < timeout:
        try:
            r = result(run_py(probe, 10, undo=False))
            info = r["info"]
            shots = info.get("shots") or []
            ok = (r["modal"] is None and info.get("has_document") and shots
                  and all(isinstance(s.get("camera"), str) and not s["camera"].startswith("<error") for s in shots))
            if r["modal"] == "NewSessionWizard":
                show_animset_editor()
            good = good + 1 if ok else 0
            if good >= 3 and time.time() - t0 >= min_settle:
                return {"ready": True, "seconds": round(time.time() - t0, 1), "shots": len(shots)}
        except BridgeError:
            good = 0
        time.sleep(0.7)
    raise BridgeError(f"SFM session not ready after {timeout:.0f}s")


# ---- acting layer (phase 3) ----------------------------------------------------

def reload_helpers() -> Any:
    """Re-import sfm_side modules inside SFM (after editing them)."""
    return result(bridge_call("reload"))


def face(animset: str, curves: dict[str, list], shot: str = "") -> dict:
    """Key flex sliders: curves = {control: [(frame, value), ...]} (see acting.expression/blinks/visemes)."""
    cl = {k: [[f, v] for f, v in pts] for k, pts in curves.items() if len(pts) >= 2}
    return call("face_curves", label=f"Claude: face {animset}", timeout=120, animset=animset, curves=cl, shot=shot)


def perform(animset: str, keys: list[dict], ease: str = "smooth", shot: str = "") -> dict:
    """Apply merged bone keys (acting.merge(...)) as an eased additive layer."""
    return call("animate", label=f"Claude: perform {animset}", timeout=120, animset=animset, keys=keys, ease=ease, shot=shot)


def install_audio(wav: str | Path, name: str | None = None) -> str:
    """Copy a WAV into <SFM>/game/usermod/sound/sfm_mcp/ and return its soundname ('sfm_mcp/<name>.wav')."""
    import shutil

    g = sfm_game_dir()
    if not g:
        raise BridgeError("SFM not found")
    dest_dir = g / "usermod" / "sound" / "sfm_mcp"
    dest_dir.mkdir(parents=True, exist_ok=True)
    nm = (name or Path(wav).stem) + ".wav"
    shutil.copy2(wav, dest_dir / nm)
    return f"sfm_mcp/{nm}"


def add_sound(soundname: str, start_sec: float, duration_sec: float, name: str = "", track: str = "Dialog") -> dict:
    return call("add_sound", label=f"Claude: sound {soundname}", path=soundname, start_sec=start_sec,
                duration_sec=duration_sec, name=name, track=track)


def blade(times: list[float], settle: float = 0.8) -> list[dict]:
    """Split the shot at each movie time (seconds), producing real SFM shots. Returns shots_info()."""
    for t in sorted(times):
        call("blade_at", undo=False, seconds=t)
        time.sleep(settle)
    return result(run_py("H.call('shots_info','{}')", 15, undo=False))


def shots() -> list[dict]:
    return result(run_py("H.call('shots_info','{}')", 15, undo=False))


def set_sfm_movie_name(name: str) -> None:
    run_py(f"import sfmApp\nsfmApp.GetMovie().SetName({name!r})", 15, undo=True, label="Claude: rename movie")
