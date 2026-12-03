# Character Studio -> SFM-MCP import

Workflow (all local; the SFM bridge stays on 127.0.0.1 and nothing is exposed to the internet):

1. SFMC Studio: customise the character, **Export > Manifest** (`sfmc.character.manifest` v1).
2. `sfm_character_validate <file>`: strict validation plus an availability report (asks the running SFM which models are installed).
3. `sfm_live_import_character <file> [animset] [position] [yaw]`: spawns the class's **hwm** model (falls back to the standard model with a warning)
   with the manifest's skin and bodygroups, and returns the full plan.
4. Animate with `sfm_live_perform_body`, `sfm_live_face_acting`, `sfm_live_dialogue` (acting rig data exists for Scout and Engineer; other classes need
   `sfm_live_probe_rig` once).

## Safety (`sfm_mcp/manifest.py`, tested in `tests/test_manifest.py`)

* The manifest is parsed as JSON data. Nothing in it is evaluated, run, or interpolated into scripts or shell commands.
* Model paths must match `models/<lowercase>/.../*.mdl` (no `..`, drive letters, backslashes, URLs, double slashes, length > 200); anything else is
  **rejected**, not "fixed". Bodygroup names `[a-z0-9_]{1,40}`, indices 0-63, skin 0-31, <= 64 cosmetics, numeric ranges and 1 MB size capped.
* `formatVersion` newer than 1 is refused. Unknown fields are ignored.
* Unavailable assets are **reported** (`missing`, with the path); nothing is substituted.
* Asset existence is asked of SFM's own file system via a whitelisted scene function (`files_exist`) that only checks existence.

## Verified vs not

| Item | Status |
|---|---|
| Validation, hostile inputs, planning | tested (`tests/test_manifest.py`, 37 cases) |
| Spawn hwm Scout with skin + bodygroup from a manifest, report missing cosmetic, in real SFM | `tests/test_real_sfm_phase4.py::test_manifest_import_...` |
| Cosmetic attachment (bone-merge) | **not implemented**: SFM's `gameModel` has no bone-merge attribute; the dag parenting API would misplace hats. Cosmetics are listed with status, never floated at the origin |
| Paint colours, cosmetic transforms | parsed and validated, **not applied** (material tinting is not scripted here) |
| Classes other than Scout/Engineer for acting | import works; acting rig data not recorded |
