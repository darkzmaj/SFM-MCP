# Windows / real Source Filmmaker integration

Verified 2026-11-17 on Windows 11, Source Filmmaker (Steam build 489744, `sfmApp.Version()` = 0.9.8.15),
SFM's embedded Python 2.7.5 (32-bit), PySide Qt bindings.

## Architecture

```
Claude Code / Codex  --stdio-->  sfm_mcp (Python 3.10+, `sfm_live_*` tools, sfm_mcp/live.py)
                                     |  TCP 127.0.0.1:9877, one JSON line per request, random token
                                     v
                  SFM process: sfm_mcp/sfm_side/sfm_mcp_bridge.py  (Python 2.7, QTimer on the UI thread)
                                     v
                  sfm_mcp/sfm_side/sfm_mcp_scene.py -> vs / sfmApp / sfm  (SFM's real DME + scripting API)
```

* The bridge is loaded by a marked block in `<SFM>/game/usermod/scripts/sfm/sfm_init.py`
  (backed up once as `sfm_init.py.sfm-mcp-backup`). Install/remove with
  `sfm-mcp install-bridge` (or `sfm-mcp uninstall-bridge`), then restart SFM.
* No threads inside SFM (its API is not thread-safe): a `QTimer` polls a non-blocking socket.
* Security: binds `127.0.0.1` only, rejects non-loopback peers, requires the token in
  `%USERPROFILE%\.sfm_mcp\token` (created by the bridge), exclusive port bind.
  `sfm_live_exec` (raw Python in SFM) is **off** unless `SFM_MCP_ALLOW_EXEC=1`.
* Every edit is wrapped in an SFM undo scope (`Claude: ...` entries in Edit > Undo); a failed call rolls back.
* `sfm_compat.py` (legacy exporter adapter) is **still a stub**; live control does not use it.

### Attribution
`sfm_mcp/sfm_side/` is vendored from [alfred-bulgakob-steelfm/sfm-mcp](https://github.com/alfred-bulgakob-steelfm/sfm-mcp)
(MIT, commit `63b68eb`), see `sfm_mcp/sfm_side/NOTICE.md`. Our additions: `sfm_mcp/live.py`, `live_tools.py`,
`install_bridge.py`, the example, and the tests.

## Install (Windows)

```powershell
git clone https://github.com/darkzmaj/SFM-MCP.git; cd SFM-MCP
uv venv; uv pip install -e ".[dev]"          # or: python -m venv .venv ; pip install -e ".[dev]"
.venv\Scripts\python -m sfm_mcp.install_bridge    # adds the hook; use --sfm-dir "<...>\SourceFilmmaker\game" for odd paths
# Claude Code
claude mcp add sfm -s user -- "%CD%\.venv\Scripts\python.exe" -m sfm_mcp
# Codex CLI
codex mcp add sfm -- "%CD%\.venv\Scripts\python.exe" -m sfm_mcp
```

Start SFM (`sfm_live_launch`, or Steam), then ask the client to call `sfm_live_status`.

## Tools (`sfm_live_*`)

`status`, `install_hook`, `launch`, `session_info`, `new_session`, `open_session`, `save_session`,
`setup_shot` (map + duration), `find_assets`, `create_model`, `add_camera`, `add_light`, `render`,
`scene_call` (animsets, controls, get/set_transform, set_control, keys, camera, light, sequences,
apply_animation, pose, animate, joints, set_frame, shift, undo) and the opt-in `exec`.
The offline `scene_*` / `add_*` / `export_legacy_script` tools are unchanged.

## SFM quirks found the hard way

* `SaveDocument`/`OpenDocument` return `0` even when they work; we verify on disk / via `session_info`.
* `NewDocument` onto an existing file silently does nothing: start at a sibling name, then save over the target.
* The start-up *New Session* wizard is modal and blocks everything; it is dismissed with a queued `reject`.
* Models/cameras/lights can only be added from SFM's own Animation Set Editor menus, so that tab is brought
  to the front first (it flashes a context menu briefly).
* After `OpenDocument` the map loads asynchronously; rendering or poking SFM right away produced empty renders
  and one hard crash. `open_session` waits 15 s (`settle`).
* Rendering into a folder that already holds a render log raises an "overwrite?" prompt; `live.render` answers Yes.
  Use a fresh output folder.
* Scout has no wave clip; the wave is hand-keyed with `animate` (eased, layered over the `stand_ITEM1` idle).

## Not supported / not done

* Facial animation (flex controls exist via `set_control`; not exercised), audio clips, particle effects,
  multi-shot timelines, TF2 weapon/cosmetic bodygroups: not implemented or not tested.
* The legacy-script exporter cannot run inside SFM yet (stub adapter).
* Reference-video learning (PR #1 skeleton) is unrelated to this work.
* One SFM instance, Windows only. SFM's UI freezes while a command or render runs.
