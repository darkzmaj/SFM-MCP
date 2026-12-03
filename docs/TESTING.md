# Testing status

Every capability is listed with the evidence behind it. "Tested" means an
automated test in `tests/` exercises it on Linux. Nothing in the "not verified"
column has been run inside Source Filmmaker.

| Capability | Status | Evidence |
|---|---|---|
| Scene model (entities, validation, keyframes, sampling, timeline) | Tested | `tests/test_model.py` (mutation-checked) |
| Scene save/load (schema v1, atomic writes) | Tested | `tests/test_model.py` |
| Legacy script export | Tested off-platform | `tests/test_script_export.py` executes output against a fake adapter |
| MCP tools (in-process) | Tested | `tests/test_server.py` |
| MCP over stdio (real protocol round trip) | Tested | `tests/test_server.py::test_stdio_roundtrip` |
| Persistent skill library | Tested | `tests/test_skills.py` |
| Live bridge client (fake socket server, hook editing) | Tested, **no SFM** | `tests/test_live_offline.py` |
| `sfm_live_*` MCP tools registered, exec gated | Tested | `tests/test_live_offline.py` |
| Bridge runs inside real SFM (Python 2.7), SFM API reachable | **Verified on real SFM** 2026-11-17 | `tests/test_real_sfm.py` (`-m real_sfm`) |
| Real Scout (RED) with hand-keyed wave, camera, light; session saved + reopened | **Verified on real SFM** | `examples/build_scout_wave.py`, `tests/test_real_sfm.py` |
| Render 8 s image sequence through SFM exporter, MP4 via ffmpeg | **Verified** (192 frames, 64 s) | manual run, see docs/WINDOWS_INTEGRATION.md |
| Claude Code discovers and calls `sfm_live_*` against real SFM | **Verified** | `claude -p` call to `sfm_live_session_info` returned the real session |
| Codex CLI | Registered (`codex mcp add/get`), **tool call not run** | |
| Acting skills, gaze math, viseme mapping, skill-library seeding (pure) | Tested | `tests/test_acting.py` |
| Phase 3 in real SFM: 4 shots, 5 dialogue clips, lip-sync sliders, expressions, per-shot cameras, stills per shot | **Verified on real SFM** | `tests/test_real_sfm_phase3.py` (see docs/PHASE3_STATUS.md) |
| Character manifest validation (37 hostile/malformed cases) and local-asset planning | Tested | `tests/test_manifest.py` |
| Manifest import in real SFM: hwm Scout, skin, bodygroup, missing cosmetic reported | **Verified on real SFM** | `tests/test_real_sfm_character.py` |
| Cosmetic attachment, paint tint | **Not implemented** | no bone-merge scripting API found |
| Motion engine (IK planted feet, splines, anticipation/overshoot, personality), face blending (bipolar deltas, ducking, blink/eye rules), QA metrics, dialogue scheduling | Tested | `tests/test_motion.py` |
| Phase 4 acting in real SFM: hwm actors, planted feet, no hand snaps, dialogue clips, jaw motion, CloseLid blinks, per-shot stills | **Verified on real SFM** | `tests/test_real_sfm_phase4.py` |
| Sound design scheduling, step landing frames, eye calibration data, class extras, bilabial closure | Tested | `tests/test_sound_and_calibration.py` |
| Five subsystem test beds in real SFM (body, eyes, faces x2 models, lip sync closure, sound clips placed) | **Verified on real SFM** | `tests/test_real_sfm_subsystems.py`, review in docs/SUBSYSTEM_REVIEW.md |
| `sfm_compat` adapter -> real SFM calls | **Not verified** | Stubs raise `NotImplementedError` by design |
| Running exported scripts inside SFM | **Not verified** | Requires Windows + SFM |
| Rendering | **Not implemented** | `render` tool reports `not_implemented` |
| Learning skills from reference videos | **Not implemented** | Only the `provenance` field is reserved |
| Reference-video skill library (17 PROPOSED skills, catalog of 16 videos) | Tested for structure only | `tests/test_video_library.py`, `tools/validate_video_library.py`. No footage analysed; see `video-library/README.md` |
| Reference-video mechanical analysis (`tools/analyze_reference.py`) | Tested on a generated clip | `tests/test_video_library.py::test_analyzer_on_generated_clip`. Not run on reference footage |

## Test tiers

| Tier | Command | Needs |
|---|---|---|
| Unit + MCP protocol (incl. stdio) + offline bridge client | `python -m pytest -q` | nothing |
| Real SFM + rendering | `python -m pytest -m real_sfm -o addopts=""` | Windows, SFM running with hook, example session built |

Last run: 102 passed (default). Real SFM, one file at a time: phase 2 5, phase 3 7, phase 4 7, subsystems 10 passed. Run each real file separately and restart SFM between them: after the phase 4 file the same process still answered ping but the subsystem file failed 10/10 until SFM was restarted; running all real files in one pytest process also crashed SFM earlier.

## Running the tests

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q
```

## Verifying inside SFM (Windows, manual)

1. Implement each function in `sfm_mcp/legacy/sfm_compat.py` using SFM's Python API.
2. Copy `sfm_compat.py` onto SFM's Python path.
3. Export a scene and run the script in SFM. Record the SFM version, the script
   path, and the result here before changing any status above to "Verified".
