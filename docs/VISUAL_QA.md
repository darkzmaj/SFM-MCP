# Visual quality control: checklist and report (cinematic v2)

**Limitation, stated plainly:** I cannot play video or hear audio. Everything below comes from (a) sequential frames pulled from the
finished MP4 (every 8th frame, i.e. 3 per second, all 16 s, plus denser stills during gestures), (b) numeric motion analysis of joint positions read
back from the real SFM session, and (c) audio-vs-mouth cross-correlation. I did not watch the animation in motion or listen to it. Items marked
"unverified" below need a human pass.

## Checklist (run before calling an animation done)

| # | Check | How | Result (v2) |
|---|---|---|---|
| 1 | No gameplay sequences as the base | actors are `models/player/hwm/*` in reference pose; `tests/test_real_sfm_phase4.py` | pass |
| 2 | Feet planted (no slide) | joint_track of feet over all frames, `qa.foot_slide` | 0.00 in drift, both characters |
| 3 | No teleporting limbs | `qa.motion_report.snap_frames` for hands and head, all frames | none (max hand step 4.5 in/frame, max hand speed 107 in/s). A real snap bug (24 in/frame) was found by this check in the first v2 build and fixed |
| 4 | Gesture readability | frame sequences of each gesture | readable: open-hand explaining, point down at the bridge, nod, wave. The explaining hand read as a fist until the relaxed finger curl was reduced |
| 5 | Weight and balance | frame sequences, pelvis excursion <= 3.4 in/s | plausible: weight shifts with counter-rotation; unverified in motion |
| 6 | Head/eye coordination | stills; eye sliders verified by audit render | Scout head leads, eyes follow; **Engineer has no eye controls (goggles)** so no eye contact is possible for him; head orientation carries it |
| 7 | Facial sync | `sfm_mcp/qa.py` cross-correlation of audio envelope vs keyed mouth opening, per line | best lag within +-2 frames on all 5 lines (before lead compensation: 3-5 frames late); correlation 0.56-0.85. Measures keyed data, not pixels; not a listening test |
| 8 | Lip closure on bilabials (b/m/p) | unit test: full closure keyed at the onset; close-up stills | pass in data; seen in stills |
| 9 | Character overlap / intersection | wide + close stills | none seen (110 in separation; arm reach 25 in) |
| 10 | Camera framing | stills per shot | 4 shots; closing wide re-framed twice (first version cut both characters at the frame edge; second clipped the raised wave hand) |
| 11 | Lighting/exposure | stills | balanced; camera exposure 0.8, one weak fill light; no blown skin seen |
| 12 | Joint deformation | close-ups of shoulders/elbows | no pinching seen at the poses used (Scout's thin arms look long; that is the model) |
| 13 | Audio sync in the MP4 | clips placed by session start times; mixed with ffmpeg `adelay` | placement exact by construction; **unverified by ear** |

## Unresolved / known problems

* Engineer: no blinks, eye direction or brow movement (model limitation, see docs/FACE_AUDIT.md).
* Voices are neutral read-speech synthetic voices; emotion comes from speed/rhythm and the animation, not acted delivery. Not listened to.
* No true 1080p: renders larger than SFM's window crashed/hung this build; the 1080p MP4 is a Lanczos upscale of a native 1280x720 render.
* Establishing shot: the characters are small and Scout's back dominates the frame.
* Fingers: relaxed/point/fist presets exist; thumbs are not posed.
* Cosmetics are not attached (no SFM bone-merge API found); see docs/CHARACTER_IMPORT.md.
* Eye-contact quality could not be judged for Scout beyond stills (eyes are small in the 3 s/frame sampling).
