# Architecture

```
MCP client (Claude Code / Codex CLI)
        │ stdio (JSON-RPC)
        ▼
sfm_mcp/server.py     tools: scene, entities, keyframes, export, skills, server_info
        │
        ├── model.py          Scene is the single source of truth (no SFM dependency)
        ├── script_export.py  Scene -> legacy SFM Python script (plain Python)
        │        └─ imports sfm_compat  (adapter; stubs until verified in SFM)
        └── skills.py         One JSON file per skill, persistent across sessions
```

## Design decisions

- **Scene model first.** Every backend consumes the same model, so it can be tested on any OS.
- **Legacy compatibility via generated plain Python.** Exported scripts import only
  `sfm_compat`. Users who script SFM by hand keep the same scripting environment.
- **The adapter is the single risk point.** It is a loud stub until verified,
  so an unverified call can never be mistaken for a working one.
- **Validation at the model boundary.** Names cannot contain quotes or newlines,
  so exported code cannot be injected through entity names or paths.
- **Skills are plain JSON.** Easy to diff in git and edit by hand. The reserved
  `provenance` field is where a future video-learning pipeline would record
  where a technique came from.

## Roadmap (not implemented)

1. Windows SFM adapter, verified against a real SFM install.
2. Bone-level keyframe import/export and facial (flex) channels.
3. Render orchestration once a verified launch path exists.
4. Reference-video analysis that proposes skills for human review before saving.

## Reference landscape (research, June 2026 snapshot)

- No existing Source Filmmaker MCP server was found in search.
- `srctools` (TeamSpen210) is a Python library for Valve formats (VMF, DMX/KV2).
  Its MDL/VMDL and animation coverage is limited. Not used yet; license and
  fit still need checking before any dependency is added.
- KiwifruitDev's SFM Python tools (`sfm_autoinit`, `sfm-bridge`, `sfm_extended_ase`)
  show community SFM scripting in practice. Their licenses were not verified,
  so no code was copied from them.
- Valve's wiki pages "Animating with Python" and "Python script commands" describe the
  legacy scripting surface the adapter targets. Those specifics still need checking
  against a real install before the adapter is implemented.
