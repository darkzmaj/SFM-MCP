# SFM-MCP

**Let Claude drive Source Filmmaker.** SFM-MCP is an [MCP](https://modelcontextprotocol.io) server that gives Claude Desktop,
Claude Code, Codex CLI or any other MCP client real control of a running Source Filmmaker. It can:
- set up maps and shots;
- spawn TF2 characters and act with them: body poses, weight shifts and gestures with planted feet, faces and gaze, and
  lip-synced dialogue;
- place lights and moving cameras;
- render stills and movies through SFM's own exporter.

```
Claude / any MCP client --stdio--> sfm-mcp (Python 3.10+)
                                       |  127.0.0.1:9877, random token, localhost only
                                       v
                     Source Filmmaker --> bridge (SFM's own Python 2.7, runs on SFM's UI thread)
```

## Requirements

| | |
|---|---|
| OS | **Windows** (Source Filmmaker is Windows-only). The offline tools also run on macOS and Linux. |
| Source Filmmaker | Free on Steam ([app 1840](https://store.steampowered.com/app/1840/Source_Filmmaker/)). Tested with build 489744 (`0.9.8.15`). |
| Python | 3.10 or newer, **or** [uv](https://docs.astral.sh/uv/), which brings its own Python. |
| MCP client | Claude Desktop, Claude Code, Codex CLI, or anything that speaks MCP over stdio. |

## Install (3 steps)

**1. Install sfm-mcp** (pick one):

```powershell
uv tool install git+https://github.com/darkzmaj/SFM-MCP@v1.0.0
```
```powershell
pip install git+https://github.com/darkzmaj/SFM-MCP@v1.0.0
```

Either one puts an `sfm-mcp` command on your PATH. Check it with `sfm-mcp --version`.

**2. Install the bridge into SFM.** Close SFM first, then run:

```powershell
sfm-mcp install-bridge
```

This copies a small bridge into `SourceFilmmaker\game\usermod\scripts\sfm\` and adds a marked block to SFM's `sfm_init.py`,
backing up the original first.
- SFM is found automatically through Steam.
- If it lives somewhere unusual, run `sfm-mcp install-bridge --sfm-dir "D:\...\SourceFilmmaker\game"`.
- To remove it again, run `sfm-mcp uninstall-bridge`.

**3. Connect your MCP client.**

<details open><summary><b>Claude Desktop</b></summary>

Settings → Developer → Edit Config, then add:

```json
{
  "mcpServers": {
    "sfm": { "command": "sfm-mcp" }
  }
}
```

Restart Claude Desktop. If `sfm-mcp` is not on Claude Desktop's PATH, use the full path printed by `where sfm-mcp`
(e.g. `C:\\Users\\you\\.local\\bin\\sfm-mcp.exe`).
</details>

<details><summary><b>Claude Code</b></summary>

```powershell
claude mcp add sfm -s user -- sfm-mcp
```
</details>

<details><summary><b>Codex CLI</b></summary>

```powershell
codex mcp add sfm -- sfm-mcp
```
</details>

<details><summary><b>Without installing anything (uvx)</b></summary>

```json
{ "mcpServers": { "sfm": { "command": "uvx", "args": ["--from", "git+https://github.com/darkzmaj/SFM-MCP@v1.0.0", "sfm-mcp"] } } }
```

Run `uvx --from git+https://github.com/darkzmaj/SFM-MCP@v1.0.0 sfm-mcp install-bridge` once for step 2.
</details>

**Check everything** with `sfm-mcp doctor`. It tests Python, the SFM install, the bridge and the live connection, and tells you
how to fix the first thing that fails.

## Quick start

Start SFM, or let Claude start it with `sfm_live_launch`. Then ask your client something like:

> Use the sfm tools: new session on ctf_2fort, 6 seconds. Spawn the Scout and the Engineer facing each other on the bridge,
> make the Scout wave and the Engineer nod, put a camera on a slow push-in, then render a 1280x720 MP4 to C:\sfm\test.

Claude chains the tools for you, typically:
1. `sfm_live_new_session` and `sfm_live_setup_shot` to set up the map and shot;
2. `sfm_live_spawn_actor`, `sfm_live_perform_body`, `sfm_live_face_acting` and `sfm_live_look_at` for the acting;
3. `sfm_live_camera_move` for the camera;
4. `sfm_live_render` for the output.

Every edit is a normal SFM undo step (Edit → Undo), so you can inspect and fix things by hand in SFM at any point.

There is a scripted example too: from a clone of this repo, run `python examples/build_scout_wave.py` while SFM is running.

## What it can do

| Area | Tools |
|---|---|
| SFM control | `sfm_live_status`, `sfm_live_launch`, `sfm_live_recover`, `sfm_live_wait_ready`, `sfm_live_new_session`, `sfm_live_open_session`, `sfm_live_save_session`, `sfm_live_session_info`, `sfm_live_find_assets` |
| Scene | `sfm_live_setup_shot`, `sfm_live_create_model`, `sfm_live_spawn_actor`, `sfm_live_add_light`, `sfm_live_add_camera`, `sfm_live_camera_move`, `sfm_live_blade` (cuts), `sfm_live_shots` |
| Acting | `sfm_live_perform_body` (planted-feet IK, weight shifts, gestures with anticipation and overshoot, per-class personality), `sfm_live_skill` / `sfm_live_skill_batch` (wave, point, nod, talk gestures, ...), `sfm_live_look_at`, `sfm_live_face_acting`, `sfm_live_expression`, `sfm_live_blink` |
| Dialogue | `sfm_live_speak` (Windows voices, works out of the box), `sfm_live_dialogue` (Piper neural voices, optional, see below). Both lip-sync from the synthesiser's own phoneme timings. |
| Characters | `sfm_character_validate`, `sfm_live_import_character` (rebuild a character from a JSON manifest) |
| Output | `sfm_live_render` (SFM's exporter: PNG/JPEG/TGA sequences or MP4, DOF, motion blur, AA) |
| Skills | `skill_*` and `sfm_live_skills`: a persistent library of animation techniques the agent can save and reuse |
| Offline | `scene_*`, `add_*`, `set_keyframe`, `export_legacy_script`: a backend-independent scene model, no SFM needed |
| Advanced | `sfm_live_scene_call` (any public bridge function), `sfm_live_exec` (raw Python inside SFM, **off** unless `SFM_MCP_ALLOW_EXEC=1`) |

The Python library behind these tools (`sfm_mcp.motion`, `face`, `locomotion`, `ground`, `dynamics`, `lab`) can also be
scripted directly. See `examples/` and [docs/](docs/).

## Optional: Piper neural voices

`sfm_live_speak` uses the Windows built-in voices and needs no setup. For the better Piper voices used by `sfm_live_dialogue`,
see [docs/VOICES.md](docs/VOICES.md). Piper is GPL-3.0, so it runs in its own venv and is never bundled with this MIT package.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `sfm-mcp: command not found` | Open a new terminal after installing. For `uv tool`, run `uv tool update-shell` once. Or use the full path from `where sfm-mcp`. |
| `SFM not found` | Set `SFM_GAME_DIR` to `...\SourceFilmmaker\game` (the folder containing `sfm.exe`), or pass `--sfm-dir` to `install-bridge`. |
| `Cannot reach the SFM bridge` | SFM must be running with a session loaded. Restart SFM after `install-bridge`, then check `sfm-mcp doctor`. |
| Bridge stops answering mid-job | SFM is busy (loading or rendering) or hung. Ask Claude to run `sfm_live_recover`, which restarts SFM and waits for the bridge. |
| Port 9877 already in use | Another SFM is running, or set `SFM_MCP_PORT` to a free port (in the client config's `env` as well). |
| SFM crashes on render | Keep renders at 1280x720 or below; larger sizes crash this SFM build. |
| Claude Desktop shows no `sfm` tools | Check the JSON is valid, use the full path to `sfm-mcp.exe`, and fully quit and restart Claude Desktop (tray icon). |
| An edit went wrong | Edit → Undo in SFM: every tool call is one undo step. |

Uninstall: `sfm-mcp uninstall-bridge`, then `uv tool uninstall sfm-mcp` (or `pip uninstall sfm-mcp`).

## Security

The bridge listens on `127.0.0.1` only, refuses non-loopback peers, and requires a random token stored in
`%USERPROFILE%\.sfm_mcp\token`. Arbitrary Python inside SFM (`sfm_live_exec`) is disabled unless you set
`SFM_MCP_ALLOW_EXEC=1`.

## Development

```powershell
git clone https://github.com/darkzmaj/SFM-MCP.git; cd SFM-MCP
uv venv; uv pip install -e ".[dev]"
.venv\Scripts\python -m pytest -q                                       # offline suite
.venv\Scripts\python -m pytest -q -m real_sfm tests\test_real_sfm.py    # needs a running SFM; run one file per fresh SFM
```

After editing `sfm_mcp/sfm_side/`, re-run `sfm-mcp install-bridge` to copy the bridge into SFM again. Architecture and status
notes are in [docs/](docs/), starting with [docs/WINDOWS_INTEGRATION.md](docs/WINDOWS_INTEGRATION.md).

## Credits and license

MIT, see [LICENSE](LICENSE). The SFM-side bridge (`sfm_mcp/sfm_side/`) is derived from
[alfred-bulgakob-steelfm/sfm-mcp](https://github.com/alfred-bulgakob-steelfm/sfm-mcp) (MIT), see
[NOTICE](sfm_mcp/sfm_side/NOTICE.md). Source Filmmaker, Team Fortress 2 and their assets belong to Valve. This project ships
none of them and uses only your local install.

Made by [DarkZmaj](https://darkzmaj.com).
