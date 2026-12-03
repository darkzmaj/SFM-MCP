# Reference-video skill library

Status: **structure and tooling only. No reference footage has been analysed.**

Every skill in `skills/` is `PROPOSED`, carries no evidence, and has never been run in
Source Filmmaker. Nothing here should be read as a technique observed in the
reference videos.

## What is here

| Path | Purpose |
|---|---|
| `catalog.json` | 16 unique reference videos: public metadata, footage and audio access status |
| `schema.json` | Schema for skill files (a compatible extension of `sfm_mcp.skills.Skill`) |
| `skills/*.json` | 17 skills: 14 atomic, 3 composite. All `PROPOSED` |
| `INDEX.md`, `INDEX.json` | Generated index (`tools/validate_video_library.py --write-index`) |
| `../tools/validate_video_library.py` | Schema, evidence-rule, cross-reference and loader validation |
| `../tools/analyze_reference.py` | Mechanical analysis of a video the user supplies locally |
| `../tests/test_video_library.py` | Tests for the above |

## Access report

Checked on 2026-11-17.

- **Metadata: 16 of 16 verified.** The public YouTube oEmbed endpoint returned title and
  uploader for every ID.
- **Footage: 0 of 16 accessible. All 16 BLOCKED.** This container has no authorised
  media source for these videos. `yt-dlp` is not installed, and downloading from YouTube
  was not attempted. The brief asks for legitimate access only, and downloading
  from YouTube is outside that. No DRM or access control was touched.
- **Audio: 0 of 16 inspected.** Because footage is blocked, no voice, music or effects
  analysis has been done.
- **Duration: not recorded.** oEmbed does not return duration. It will be filled in
  when footage is supplied.
- **Video count: 16, not 15.** The supplied lists contain 16 unique YouTube IDs.
  The overlaps are deduplicated: `Pmb0APDIIl8`, `GLlLQ3LmZWU`, `QsMpFrkuQ9g`,
  `ys9gKn1fqro` and `E2zw44B7ztU` each appear under more than one category.

| Video ID | Title | Uploader | Categories | Footage |
|---|---|---|---|---|
| jHgZh4GV9G0 | Meet the Heavy | Valve | voice, mouth | BLOCKED |
| 36lSzUMBJnc | Meet the Medic | teamfortress | voice, mouth | BLOCKED |
| GLlLQ3LmZWU | Expiration Date | teamfortress | voice, animation, mouth | BLOCKED |
| Pmb0APDIIl8 | ,,Magnificent Nine" [SFM/TF2 Movie] | Hoovy Tube | voice, animation, mouth, cinematic_vfx | BLOCKED |
| ggzikAPENqg | Your Eternal Revenge [SFM] | The Winglet | animation | BLOCKED |
| ys9gKn1fqro | [SFM] WAR OF THE COMMUNITIES: TF2 VS FORTNITE [Remastered] | Hoovy Tube | animation, cinematic_vfx | BLOCKED |
| E2zw44B7ztU | Endless Rust 2 [SFM] | FlyToRay | animation, cinematic_vfx | BLOCKED |
| QsMpFrkuQ9g | An Australian Christmas Bloody Miracle [SFM] | The Winglet | animation, cinematic_vfx, sound, music, misc | BLOCKED |
| C4cfo0f88Ug | Mann vs. Machine | teamfortress | cinematic_vfx | BLOCKED |
| 6aLjwVVNq4s | End of the Line [SFM] | McVee | cinematic_vfx | BLOCKED |
| apO1Vr3-tiY | The Red, the Blu, and the Ugly (2022 Edit) [SFM] | The Winglet | cinematic_vfx | BLOCKED |
| ZSQJbA9ZuL0 | Live and Let Spy [SFM] | The Winglet | misc, sound, music | BLOCKED |
| CWcY7PFjBYY | Mann's Final Stand- Teaser [SFM] | The Winglet | misc, sound, music | BLOCKED |
| Bv34X90Gn8s | Hiking Trip [SFM] | The Winglet | misc, sound, music | BLOCKED |
| NZnpbXwlCc4 | Endless Rust [SFM] | FlyToRay | misc, sound, music | BLOCKED |
| jr0sdu3uJFg | Overwatch vs. TF2 [SFM] | The Winglet | misc, sound, music | BLOCKED |

Categories follow the brief's lists. `mouth` is added to the voice-list videos as a
candidate only. It is not confirmed by footage.

## How to unblock: importing videos you supply

You can unblock a video by supplying a local file you have the right to analyse. Do not
commit the file to this repository.

1. Put the file on a machine with FFmpeg and ffprobe installed.
2. Run the mechanical pass. It writes frames and a JSON report to a work folder
   outside the repository:

   ```bash
   python tools/analyze_reference.py "/path/to/clip.mp4" --out reference-work/jHgZh4GV9G0 --video-id jHgZh4GV9G0
   ```

3. Watch the sampled frames and listen to the audio. Write each observation with a
   timestamp range. Mechanical results alone do not count as analysis.
4. Set the catalog entry's `access.footage` to `VERIFIED`, `access.audio` to `VERIFIED`
   if you listened, fill in `inspected_portions`, and add the report (without media) under
   `analysis_report` as a file in `video-library/reports/`.
5. Turn skills into `OBSERVED` or `INFERRED` only with evidence entries that cite that
   video's timestamp ranges (`footage_inspected: true`). The validator rejects anything
   else.
6. Run `python tools/validate_video_library.py --write-index`.

The tool itself records `footage_inspected: false` and `audio_inspected: false`. It
never sets them to true.

## Skill schema

A skill file is a plain `sfm_mcp.skills.Skill` object, so the existing MCP loader
reads it unchanged. The brief's fields map as follows:

| Brief field | Where it lives |
|---|---|
| Skill ID, name | `id`, `name` |
| Description | `description` |
| Implementation procedure | `steps` |
| Category, status, confidence, purpose | `parameters.category`, `.status`, `.confidence`, `.purpose` |
| Characters, required assets | `parameters.applicable_characters`, `.required_assets` |
| Observed behaviour | `parameters.observed_behavior` |
| Animation, timing, camera/lighting, audio sync | `parameters.animation_parameters`, `.timing_guidance`, `.camera_lighting`, `.audio_sync_guidance` |
| Prerequisites, limitations, related skills | `parameters.prerequisites`, `.known_limitations`, `.related_skills` |
| Components (composites) | `parameters.components` |
| Reference videos, timestamp evidence, SFM runs | `provenance.reference_video_ids`, `provenance.evidence`, `provenance.sfm_tests` |

The top-level keys must match the `Skill` dataclass exactly. Anything extra breaks the
loader, so the extension lives inside `parameters` and `provenance`.

Status rules, enforced by the validator:

- **PROPOSED**: no evidence, confidence ≤ 0.3, `observed_behavior` is "none inspected".
- **INFERRED**: evidence required, from footage marked `VERIFIED`.
- **OBSERVED**: evidence required, and `provenance.source` must be `video_analysis`.
- **TESTED**: requires a real SFM run record in `provenance.sfm_tests` and
  `sfm_test_status: passed`. No skill qualifies today.

Confidence is a rough self-assessment, not a statistic. No numeric value in a PROPOSED
skill is a measurement. Each is either marked "UNMEASURED" or described as a proposal.

## Using the skills with the MCP server

Skills are stored flat in `video-library/skills/` because `SkillLibrary` reads only
top-level `*.json` files. To make them available to the MCP:

```bash
cp video-library/skills/*.json "${SFM_MCP_HOME:-$HOME/.sfm-mcp}/skills/"
```

The copy will not overwrite existing skills if you use `cp -n`. Then `skill_list`,
`skill_get` and `skill_search` work on them unchanged. The MCP server itself was not
modified.

## Prioritised list for real SFM testing

Nothing here is tested. Work the list top-down. Testability in SFM and dependence on
missing evidence decide the order.

1. `cine-shake-decay`: keyable camera transform, easy to check visually.
2. `anim-idle-weight-shift`: needs only a full-body rig.
3. `anim-head-turn-with-overshoot`: head and neck controls.
4. `anim-eye-target-tracking`: eye aim controls.
5. `anim-anticipation-before-action`: a simple swing or throw is enough to test.
6. `cine-two-shot-eyeline`: two characters and a camera.
7. `sound-impact-offset-delay`: needs a licensed or self-made sound effect.
8. `mouth-jaw-open-close-transition`: needs a jaw control and dialogue audio.
9. `mouth-viseme-set-mapping`: needs rig flexes and an accurate phoneme source.
10. `voice-line-pause-beats`: needs dialogue audio.
11. `voice-reaction-latency`: needs dialogue audio and two characters.
12. `voice-breath-before-long-line`: needs a rig with breath controls.
13. `music-cut-on-beat`: needs a track whose licence allows the use.
14. `misc-comedic-silence-hold`: needs dialogue audio.
15. Composites (`comp-combat-exchange`, `comp-dialogue-exchange`, `comp-music-montage`):
   only after their components pass.

Each test should record the SFM version, the script used, and the result under
`provenance.sfm_tests`. Only then may a skill move to `TESTED`.

## Limitations

- No reference footage has been viewed. The library describes what to test, not what
  the videos show.
- No SFM run has been performed. The `sfm_compat` adapter remains a stub, as described
  in `docs/TESTING.md`.
- The mouth and voice skills depend on audio that has not been analysed, so they are
  the least grounded.
- Music is referenced by marker times only. No track or recording is stored here.
