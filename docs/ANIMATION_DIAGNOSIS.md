# Why the first cinematic looked bad (diagnosis, measured)

Inspected: `examples/build_cinematic.py` (Phase 3) and its rendered frames. Each cause below was confirmed, not guessed.

| Symptom | Cause | Evidence |
|---|---|---|
| Crouched, tense bodies, fists up, "gameplay" feel | The base was baked TF2 combat idles (`stand_ITEM1`, `stand_MELEE`) for the whole 16 s. All Scout stances are deep crouches. | Stance comparison renders (Scout in every `stand_*` sequence is crouched). The hwm reference pose is a clean upright A-pose. |
| Robotic gesture timing | `animate` eases (smoothstep) between *sparse* keys: velocity returns to zero at every key. `talk_gesture` repeated identical beats with random gaps. | Key lists in `acting.py`; stop-start motion visible in frame sequences. |
| Arms stiff / floating, no shoulders | Arms were aimed with direction vectors only: no elbow solving, no weight, no torso link, no hands/fingers. | Frame inspection; rig has collars, twist bones, finger chains that were unused. |
| Facial animation weak and wrong | Used the old `models/player/<class>.mdl` (preset-style sliders, no real face rig). `blink` was assumed to close the lids: **it widens them** (lids are `CloseLid`, bipolar around 0.5). Bipolar controls were treated as 0-neutral. | `tools/face_audit.py` renders (docs/FACE_AUDIT.md). |
| Mouth worse on Scout than Engineer | Scout's mouth sliders were summed with smile/anger sliders that also drive the mouth, so expressions overrode phonemes; Engineer's weaker expressions masked it. Mouth also landed 3-5 frames **late** (audio/mouth cross-correlation, `sfm_mcp/qa.py`). | Correlation at zero lag 0.25-0.38 before lead compensation; 0.45-0.77 after. |
| Placeholder voices | Two female Windows SAPI voices. | docs/VOICES.md |
| Characters visually merge in the wide shot | Camera 65 inches from the foreground character, 110 from the other; Scout's head overlapped the Engineer's. | Wide-shot stills. |
| Engineer has no blinks/eye contact | Engineer's eyes are behind goggles that are part of the base mesh: **no** lid, eye or brow controls exist on any variant (bodygroups only toggle the helmet). | face audit + bodygroup probe. |
