# Animation reference: what was and was not used

## Official TF2 reference VIDEOS: not analysed
No reference footage was available to inspect in this session (no downloader, no local files; see video-library/README.md). Nothing here
claims to match a TF2 video. The "compare against reference" step was done against a different, *accessible* reference instead:

## TF2's own animation sequences (numeric references, inspected)
`tools/extract_reference.py` bakes a stock sequence onto a scratch hwm model in SFM and records the wrist-minus-shoulder path in
arm-length units (output stays local in `renders/references/`, git-ignored, because it derives from Valve data).
Measured on Scout (`gesture_ITEM1_*`, `taunt_*`):

| Sequence | Frames | Peak hand speed (arm lengths/s) | Excursion (arm lengths) | Pull-back before the stroke |
|---|---|---|---|---|
| gesture_ITEM1_help | 25 | 4.7 | 0.55 | 0.22 |
| gesture_ITEM1_go | 25 | 3.6 / 5.9 | 0.35 / 0.75 | 0 |
| gesture_ITEM1_positive | 33 | 3.8 | 0.65 | 0.09 |
| gesture_ITEM1_cheer | 33 | 3.2 / 5.5 | 0.50 / 1.14 | 0.10 |
| taunt_come_and_get_me | 72 | 9.9 | 1.23 | 0 |

Conclusions applied to `motion.py`: a conversational gesture is about one second (25-33 frames), peaks at 3-6 arm-lengths/s, travels
0.4-0.8 arm lengths and often has a small pull-back; the old hand-tuned gestures were 2.5 s phrases that froze between beats. The new `explain`
makes ~1 s phrases (prepare, stroke with overshoot, partial drop, relax) and its measured peak speed is 3.3-3.7 arm-lengths/s, inside the
reference range. This is a calibration of speed/size/duration, not a copy of the poses.

## Not done
* Retargeting the stock gesture sequences themselves (they carry gameplay-stance posture); only their timing statistics were used.
* No finger or torso reference extraction yet (only hands/head were sampled).
