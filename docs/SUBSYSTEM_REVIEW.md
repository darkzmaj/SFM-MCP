# Subsystem review (five test clips)

**Limitation:** I cannot play video or listen to audio. Every verdict below comes from consecutive rendered frames (every frame around the
event, not every 8th), numeric joint/slider read-back, and audio-envelope measurements. Nothing was reviewed in motion or by ear.
Clips: `renders/clips/clip1_body.mp4`, `clip2_eyes.mp4`, `clip3_face_scout.mp4`, `clip3_face_engineer.mp4`, `clip4_lip_scout.mp4`,
`clip4_lip_engineer.mp4`, `clip5_sound.mp4` (git-ignored). Builder: `examples/subsystems.py`. Tests: `tests/test_real_sfm_subsystems.py`.

## Audit: what was being misused
| Control | Finding (rendered) | Fix |
|---|---|---|
| `eyes_updown` default 0.5 | irises sit LOW: a dead downward stare | calibrated neutral 0.43 (`rigs/scout_eyes.json`) |
| `eyes_convergence` (-0.22 before) | pupils diverged, looked blank/white | left at default |
| `viewTarget` / `localViewTargetFactor` | tried to drive gaze with SFM's look-at target: renders unchanged / irises forward only. Not usable from the scripting layer here | not used; calibrated sliders instead |
| `blink` | widens eyes | `CloseLid` |
| eyelids vs gaze | lids stayed fixed while eyes moved | lids follow vertical gaze (down = lower) |
| shared emotion presets on Engineer | grimace (happy = teeth), confused = neutral | `CLASS_EXTRAS` using only controls he has |
| smile vs bilabials | m/b/p showed teeth: lips never met | emotion ducks to 0 on closure; Scout `ZipLips` pressed |
| per-frame speech weights | jaw/lip pops | normalise + 3-tap smoothing (coarticulation) |

## Results
1. **Body** (`clip1_body`): hwm reference-pose actors, feet planted (0.00 in drift), no snaps, weight shifts, gesture phrases calibrated to TF2 gesture timing. Visual: reads as relaxed, upright standing with small gestures. Still stiff: arms swing as a unit (no shoulder/collar drive), no finger polish, hands look plain.
2. **Eyes** (`clip2_eyes`): irises are centred, saccades to targets with the head following 3 frames later, lids follow gaze, blinks are 2-frame close / 4-frame open. Verified on consecutive frames 37-46 (blink). Limits: eye direction is not a true look-at (calibrated sliders, +-32 deg yaw); Engineer has no eyes.
3. **Faces** (`clip3_*`): Scout neutral/happy/angry/confused/surprised are distinct and read correctly in stills; transitions are 6 frames. Engineer: happy now a smile, angry readable, surprised readable (jaw), **confused is nearly indistinguishable from neutral** (goggles hide the brows; only the mouth corners move).
4. **Lip sync** (`clip4_*`): bilabial closure verified on consecutive frames (Scout 'm': open vowel f55-56 -> closed f59, onset 59.9). Shapes are the model's own presets. Weaknesses: speech is neutral TTS, wide vowels look similar on Scout, teeth show a lot; no tongue animation.
5. **Sound** (`clip5_sound`): 10 clips in SFM (3 footsteps landing on the measured foot-landing frames 30/56/49, cloth rustle before gestures, looped desert wind, crow/creak accents, dialogue), mixed into the MP4 with ffmpeg. Audio levels measured (RMS -19 to -25 dB, no clipping). Not listened to. Game sound files are Valve's and are not in the repo.

## Update: body acting pass and Engineer confused (human review pending)
* **Per-character stances** (`motion.STYLES`): Scout = weight on one leg, hips out, shoulders rolled, chin up and cocked, hands near the hips, big palm-down gestures; Engineer = wide grounded stance, chest up, chin down, elbows slightly out, slow low palm-up gestures. Weight shifts are relative to each stance.
* **Coordination**: reaching arms now lift the collar and pull the torso (twist toward the reaching shoulder, lean away from a raised arm); forearm roll trails the arm by 2 frames; the head settles 1 frame after the body.
* **New key poses**: `hand_on_hip` (Scout) and `hand_to_chin` with a rub (Engineer, a "thinking/unsure" body pose that does not depend on his hidden eyes).
* **Engineer confused**: candidates were rendered in close-up (`tools/engineer_confused.py`); the chosen mix is an asymmetric smirk/frown, side-shifted jaw and pursed lips plus a 9 degree head tilt. In close-up it is clearly different from neutral but still **subtle**; the chin pose in the body clip reads much more clearly.
* Collar-lift sign and hand-to-chin height were checked on rendered frames (the chin pose reads clearly; the collar lift is small). **Not judged in motion.**
* `examples/compare_video.py` builds `renders/clips/subsystem_review.mp4`: all clips in one labeled video with title cards, for human review.

## Verdict
Measurably better than the first cinematic (no gameplay poses, no snaps, correct eyes/lids/closures, class-specific faces), but **not** at official TF2 cinematic quality:
body motion is still generic, the Engineer's face is limited by his model, voices are neutral synthetic TTS, and nothing was judged in motion. No new 15-20 s cinematic was built.
