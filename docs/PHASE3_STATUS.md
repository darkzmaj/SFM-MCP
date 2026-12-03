# Phase 3 status: character acting and cinematics

Verified on real Source Filmmaker (Steam build 489744) on 2026-11-17/18. "Verified" = rendered frames inspected
and/or read back from the live session by `tests/test_real_sfm_phase3.py`.

## What exists

| Area | Tool(s) / code | Status |
|---|---|---|
| Bridge stability | `live.wait_ready`, `recover`, `kill_sfm`, `launch`; render verifies file count and retries once; movie renamed on `new_session` | Verified. A fixed ~12 s settle after loading a session is still required (the engine is not idle when the UI is) |
| Reusable skills | `acting.py`: breathing, head_turn, look, wave, point, nod, shake, talk_gesture; `sfm_live_skill(_batch)`, `sfm_live_seed_skills` (registers them, provenance "hand-authored") | wave, point, nod, shake, talk gestures, head turns seen in the cinematic frames; `breathing` is keyed but too subtle to judge by eye |
| Expressions | `sfm_live_expression`: neutral, happy, smile, angry, surprised, confused, worried (flex sliders `happy*`, `mad*`, `scared*`, `painSmall*`) | happy/smile/confused/worried seen on rendered faces. angry and surprised are keyed but were not inspected on a render |
| Blink / eyes | `sfm_live_blink`, `eye_curves`, `sfm_live_look_at` | Scout only: `blink`, `eyes_rightleft` (1.0 = character's right), `eyes_updown` (1.0 = down) probed by rendering. **Engineer has no blink or eye sliders**; he gets head aim only |
| Multi-character | two models via `create_model`, per-character `animate`/face keys, `look_at` from live head positions | Verified (Scout RED + Engineer BLU) |
| Multi-shot | `sfm_live_blade` (timeline "Blade Clips", real SFM shots), per-shot cameras, `sfm_live_camera_move` | Verified: 4 shots, independent cameras, animation continues across cuts |
| Audio | `sfm_live_speak`: Windows SAPI WAV -> game `sound/sfm_mcp/` -> DmeSoundClip on the Dialog track | Clips exist in the session (read back). Audible playback in SFM itself not checked; the MP4 audio is mixed by ffmpeg from the same WAVs at the clip start times |
| Lip sync | `acting.visemes` + `sfm_mcp/tts_phonemes.ps1`: viseme sliders keyed from the **synthesiser's own phoneme events** | Slider motion verified by test; mouth shapes seen in close-ups. No claim that SFM or this code understands speech; it only works for text we synthesise ourselves |
| Collision-aware placement | not implemented | Characters were placed by hand and the result checked visually |
| TF2 cosmetics / bodygroups | not implemented (API found: `gameModel.SetBody/SetSkin`, `GetBodyPartCount`) | open |

## The cinematic

`examples/build_cinematic.py` builds `examples/cinematic/scout_engineer.dmx` (9 MB, dense keys): Scout and Engineer on
2Fort's bridge, 16.04 s, 4 shots / 3 cuts, original five-line dialogue, placeholder SAPI voices (Hazel/Zira, both female).
`examples/render_cinematic.py --full` renders per shot; `examples/encode_cinematic.py` muxes audio and makes MP4s.

* Native 1920x1080 renders hung or crashed this SFM build, even with SFM launched at `-w 1920 -h 1080`
  (`SFM_LAUNCH_ARGS`). The deliverable is a native **1280x720** render plus a Lanczos **upscale** to 1080p. It is not native 1080p.
* Known visual issues seen in the final frames: Scout's TF2 idle stance is a deep crouch (all of his stances are); in the
  wide shot his head overlaps the Engineer; mild bloom on the hard hat; Scout's gaze in his close-up lands near the
  Engineer's chest more than his eyes; the closing wave is small and partly hidden behind his head.

## SFM facts learned

* Any DME edit outside an undo scope opens a modal dialog and freezes the UI forever: always `undo=True` for writes
  (cost us three SFM restarts; `live.recover()` handles it).
* `controls()` shows a stored value, not the evaluated one; use `slider_value`. `camera()` shows the static camera value, not
  the animated transform; use `get_transform(control="transform", frame=N)`.
* Rendering a frame range right after launch/open can crash SFM; renders larger than the launch window can crash it too.
