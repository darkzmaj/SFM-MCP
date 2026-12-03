# Performance notes: the 5-second interaction (`examples/interaction_5s.py`)

Human review of the previous clips (3 findings that drove this): arms gestured while the body stayed static; Scout's eyes were big, disconnected
from his face; Engineer's expressions were unreadable; in Blender the gesturing hand was enormous and clipped by the camera.

## What changed, and why (each item was checked on consecutive rendered frames, not only sampled ones)
1. **Whole-body key poses** (`Performer.pose_to`): one call sets pelvis, torso, head, both arms/rolls and fingers; they arrive staggered (torso first, head
   +1 frame, arms +3, hands after) with anticipation and overshoot. Scout has 7 key poses ("hold up" brake, wide "all this" sweep, turn back, lean-in point,
   palms-up shrug, hand-on-hip settle); Engineer has 6 (listen, chin lift, nod down/up, amused tilt and lean-back, hand-to-chin, slow nod). Unit test:
   `test_pose_to_staggers_body_head_arm_hand_in_that_order`.
2. **Reference**: peak hand speeds and gesture length stay inside the range measured on TF2's own gesture sequences (docs/ANIMATION_REFERENCE.md). TF2's
   actual poses were NOT copied: its gesture sequences carry gameplay posture. No reference video was available to inspect.
3. **Restrained eyes**: the head carries about 60% of every look direction, the eyes add the rest (<= about 9 degrees), glances are keyed to ideas ("all this"
   look-away, back on "by yourself"), plus fixation micro-drift. The earlier big eye swings are gone.
4. **Face tied to speech**: lip sync (unchanged, verified earlier), brow lifts on stressed vowels, expression changes on idea boundaries (surprise on "hold up",
   amazed on "all this", incredulous on "by yourself", smirk on the shrug) at low weights (0.25-0.45) so they do not look mechanical.
5. **Camera-safe staging** (found by rendering and measuring):
   * SFM's camera fov is the HORIZONTAL field of view (a 34 degree lens showed only ~100 inches at 168 inches distance). `qa.project` models this.
   * Characters facing each other along a line show profiles or backs of heads. Final staging: both bodies turned 24-26 degrees toward the camera, heads turned
     toward each other, camera on the Scout side so both faces are in 3/4 view.
   * A hand held near the camera-side of the face covers it: the "hold up" gesture uses Scout's far-side hand.
   * `qa.camera_safe` projects every hand, forearm and head into the frame for all 120 frames (result in `examples/cinematic/qa_interaction_camera_safe.json`).
     Remaining flags: Engineer's resting left hand hangs just below the frame edge (not a gesture); Scout's right forearm briefly touches the left margin (9 frames).
6. A 13 degree collar lift (from the previous pass) raised hands 4 inches above their IK targets; reduced to 3.5 degrees.

## Not done / honest limits
* **Not watched in motion, not listened to.** Judged from consecutive frames (every 3rd frame around the face, every 5th/10th for the body), joint tracks and audio levels.
* Engineer still has no eye or brow controls; his reaction is head, jaw/cheeks, hand-to-chin and posture.
* Voice is a neutral TTS read of the line; the "acting" is in the body and face, not the voice.
* No lighting rig beyond one soft key light; no depth-of-field; fingers other than point/open palm are generic.
* Blender was not used (as agreed it stays experimental).

---

# v2 polish (same 5-second interaction, same key-pose approach)
Baseline: `renders/clips/interaction_5s_v1.mp4`. New: `renders/clips/interaction_5s_v2.mp4`. Build: `python examples/interaction_5s.py --render`
(`--resynth` regenerates the voice line; otherwise the cached `renders/audio_clips/line100_scout.json` is reused).

## Transitions (sfm_mcp/motion.py)
1. **Stroke timing shape** (`Performer.stroke`): the pull-back now peaks 1 frame before the move starts and flows straight into it (the extra frame keeps peak hand speed at v1 levels: without it Engineer's explain beat in the subsystems real test stepped 6.4 in/frame and failed the snap check). v1 held the start value after the anticipation, so a hand
   dipped, returned and stopped before moving (a visible hitch). Now: rest -> eased pull-back -> fast middle -> overshoot 1 frame before arrival -> eased
   settle. Test: `test_stroke_has_no_return_hitch_before_the_move`.
2. **Arcs** (`Performer._arc`): every `pose_to` arm move gets 1/3 and 2/3 keys on a spherical path around the shoulder (direction nlerp, length interpolated,
   smoothstep-eased), so hands swing like a pendulum instead of cutting a straight chord. Test: `test_reach_paths_arc_around_the_shoulder`.

## Secondary motion (all derived from the character's own motion; no noise added)
3. **Wrist drag**: the hand points where the forearm pointed ~3 frames ago (45% blend, capped 22 degrees), so a moving hand trails and a stopping hand flicks
   through and settles. A still arm gets none.
4. **Finger trail**: fingers follow the lagged hand direction and curl up to +0.25 while the hand travels fast (not when pointing).
5. **Elbow flare**: the IK pole swings out and down as the hand rises (`Performer._arm`), instead of one fixed elbow direction.
6. **Head stabilisation**: when the chest turns, the head holds its world direction for a few frames, then catches up (<= 4 degrees).
7. **Hip counter-rotation**: the pelvis answers 30% of the arm-driven chest twist, so reaches are carried by the trunk without big hip moves.

## Acting and timing (examples/interaction_5s.py)
8. **Gestures timed to stressed words**: stressed-vowel frames are read from the TTS phoneme events (`stress_frames`); each gesture's hand lands 2 frames
   before its syllable (`arrive`). Frames for the cached line: hold 12.4, up 21.9, built 41.8, all 49.0, this 55.7, self 78.8.
   Scout: palm out on "HOLD", brake hand drops halfway after "up" (v2 first render left it parked in the air for 2 s), arms open on "ALL", small downward
   beat on "this", lean-in point on "SELF", shrug at self+9, hand-on-hip at self+28.
9. **Engineer listening**: reactions trail Scout's words by 2-6 frames (reaction time): chin pulls back after "hold", small proud nod after "built",
   head follows the "all this" sweep and returns, amused tilt/lean-back starts before "self", then hand-to-chin, considering tilt, slow nod.
10. **Emotion arcs** (`Face.arc`): one cross-faded through-line per character instead of isolated presets that drop to neutral between them.
    Scout: smile 0.18 -> surprised 0.32 -> happy 0.30 -> surprised 0.26 -> smile 0.45. Engineer: neutral -> smile 0.20 -> 0.42 -> happy 0.38 -> confused
    0.55 -> smile 0.45. Test: `test_emotion_arc_crossfades_without_dropping_to_neutral`. Brow lifts reduced to 0.22, blinks placed on gaze shifts.
11. **Voice**: "Hold up! You built all this, by yourself?" (punctuation gives pauses), Piper speed 1.08 (was 1.12), noise 0.8, noise_w 0.95, 0.18 s
    sentence pause (`Line.noise_w`, `Line.pause` in sfm_mcp/dialogue.py). Synthesis is cached because Piper's sampling changes the timing every run.

## Framing
12. Actors at x = +-28 (was wider), fov 45, camera 4.5 in lower. `qa.camera_safe` now reports 0 out-of-frame frames for every tracked hand, forearm and head
    across all 120 frames (v1: Scout's right forearm touched the left margin for 9 frames; Engineer's resting hand was below the frame edge).

## Tests
Default suite: 108 passed. Real SFM, each file in a fresh SFM: test_real_sfm 5/5, phase3 7/7, phase4 7/7, subsystems 10/10.
Comparison: `renders/clips/interaction_5s_v1_vs_v2.mp4` (v1 left, v2 right, v2 audio).

## Preserved
Planted feet (IK), calibrated eye neutral (Scout eyes_updown 0.43), lip sync and closure ducking: unchanged code paths.

## Not done / honest limits (v2)
* Judged from frames (every 6th body frame, every 3rd face frame) and joint tracks. **Not watched in motion, not listened to.**
* Engineer still has no eye/brow controls. Voice is still TTS: delivery changes are pacing and pauses, not real performance.
