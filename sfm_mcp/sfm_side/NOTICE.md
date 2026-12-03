# Vendored code

The files in this directory (`sfm_mcp_bridge.py`, `sfm_mcp_helpers.py`,
`sfm_mcp_scene.py`, `menu/`, `menu_animset/`) come from
https://github.com/alfred-bulgakob-steelfm/sfm-mcp at commit
`63b68eb24041fae273a1869d64882bcdc7e5fcba`, MIT License,
Copyright (c) 2026 alfred-bulgakob-steelfm (see `LICENSE.upstream`).
They run inside SFM's embedded Python 2.7. Local changes are listed in git history.

Modification (phase 3): the bottom of `sfm_mcp_scene.py` ("acting" section) adds `face_curves`, `add_sound`,
`sound_clips`, `blade_at`, `shots_info` and extends `PUBLIC`. These are ours, not upstream's.
