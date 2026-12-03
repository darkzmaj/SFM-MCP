# Phase 3 plan (not implemented)

Facts below marked **[probed]** were read from the running SFM (build 489744) on 2026-11-17;
the rest are inferences to verify before coding. Priorities run top to bottom.

## What the real SFM exposes

* **Faces [probed]:** Scout's animation set has 121 controls. Non-transform ones include expression
  sliders (`defaultFace`, `happySmall/Big`, `mad`, `scared`, `painSmall/Big`, `+Upper` variants, `blink`,
  `CloseLid`) and 20+ viseme sliders (`AH AE AW EE ER FV GK MB N OH OO PP SH silence T TH UH WQ Y DS`).
  They are plain float controls: `set_control` already keys them. The existing `animate` is bone-only.
* **Eyes [probed]:** `eyes_updown`, `eyes_rightleft`, `eyes_convergence`, `localViewTargetFactor` controls.
  Head/eye aim at a target = our `look_at_angles` math + these sliders (or SFM's AimConstraint in `sfm`).
* **Bodygroups/skins [probed]:** `gameModel` has `GetBodyPartCount()` (5 on Scout), `GetBody/SetBody`, `GetSkin/SetSkin`
  (8 skins). Cosmetics are separate `.mdl` files merged with bonemerge; a bodygroup toggle hides base-mesh parts.
  Not yet tried: does `sfm.CreateModel` of a cosmetic need an attachment/parent call (`sfm.Parent`) to follow bones.
* **Audio [probed names only]:** `vs` has `CDmeSoundClip`, `CDmeSound`, `CDmeGameSound`, `CDmePhonemeMapping`,
  `CDmeTrackGroup/Track`. Shots expose `GetTrackGroup`. Sound clips live on an audio track group; not yet created from Python.
* **Shots [probed]:** `sfmApp.GetShots()`, `movie.FindOrCreateFilmTrack`, `CDmeFilmClip`. Multiple shots = more film clips on the
  film track; per-shot map, camera and animation sets already hang off each clip (`H.session_info` reads them).
* **Not available:** SFM has no scripted phoneme *extraction* from audio (the GUI Phoneme Editor does that with
  Source's speech recognizer). Lip sync from WAV is therefore the riskiest item.

## Priorities and dependencies

| # | Feature | Approach | Depends on | Risk |
|---|---|---|---|---|
| 1 | Reusable animation skills | Make `sfm_live_animate_skill`: a skill (JSON steps = `animate` keys + control keys, parameterised by animset/duration) executed through `scene_call`. Reuse the Scout wave as the first runnable skill; link to `video-library/` schema. | none (builds on verified calls) | low |
| 2 | Facial expressions | `face_pose(animset, {slider: value}, frame, ease)` over `set_control` with smooth ramps; `blink` auto-generator. | verify `set_control` keys multiple frames with easing | low |
| 3 | Eye tracking | `look_at(animset, target_animset/point, frames)`: head+neck aim via `animate`, eyes via `eyes_*` sliders. | 2 | medium (eye-slider ranges) |
| 4 | Multi-character + interaction | Several `create_model`; position/orient helpers (`face_each_other`), eyeline via 3. Test with Scout + Heavy. | 3 | medium (ctx menu needs per-add) |
| 5 | Multiple shots | `add_shot` via film-track API, per-shot camera, shot transitions; render whole movie. | probe `FindOrCreateFilmTrack`/`CDmeFilmClip` creation | medium-high |
| 6 | Audio integration | Create sound clip on audio track for a `.wav`/game sound, offset in time. | probe `CDmeSoundClip` creation | medium |
| 7 | Mouth animation | Viseme track keyed from a timed phoneme list (provided by caller/tool), mapping table from the video-library mouth skills. | 2 | medium |
| 8 | Dialogue lip sync | Audio -> phonemes: use SFM's own Phoneme Editor automation or an external aligner (e.g. a licensed forced aligner) that outputs timed phonemes, fed into 7. | 6, 7 | **high**, decide aligner first |
| 9 | Cosmetics/bodygroups | `set_bodygroup`, `set_skin`; spawn cosmetic `.mdl` and bonemerge; asset search by class. | probe attachment API | medium-high |

## Engineering rules for Phase 3

* Add each capability as a scene function in `sfm_side/sfm_mcp_scene.py` or a new Py2 module, called via `H.call`;
  every one gets a `real_sfm` test that renders a frame and asserts something observable (slider value read back,
  joint position, file produced). No feature is "supported" until that test passes.
* Always render after open/build with a 10-15 s settle (see `docs/WINDOWS_INTEGRATION.md`); keep renders in fresh folders.
* Review actual frames before claiming visual quality; keep a contact-sheet helper in `examples/`.
* Known gaps to fix first: `save_session` after `new_session` leaves the movie named `*.new`; add a rename.
