# Facial control audit (hwm models, rendered)

Method: `tools/face_audit.py <animset> <out>` renders a close-up of every control at 1.0 on a clean model. Findings are
from those renders; sfm_mcp/rigs/<class>_hwm_controls.json holds the control lists and default values.

* **Bipolar controls**: many default to 0.5 (e.g. `JawV`, `LipsV`, `BrowInV`, `CloseLid`, `NoseV`, `eyes_*`). Preset values are absolute,
  so blending uses `default + sum(weight * (preset - default))` (`sfm_mcp/face.py`).
* **Scout (43 controls)**: `CloseLid` closes the lids (stereo), `blink` widens them (do not use for blinks), `BrowInV` raises inner
  brows (worried), `BrowOutV` outer, `Frown` furrows (angry), `NoseV` sneer, `InnerSquint`/`OuterSquint` lids, jaw/lip/tongue sets,
  `ZipLips`, `eyes_updown` (1.0 = down), `eyes_rightleft` (1.0 = the character's right), `eyes_convergence`.
* **Engineer (32 controls)**: jaw, lips, tongue, cheeks, nose, `Smile`, `Frown`, `ScalpD`. **No** `CloseLid`, `blink`, `eyes_*`, `BrowOutV`;
  his eyes sit behind goggles that are part of the mesh (bodygroup `hat` only removes the helmet). `BrowInV`/`OuterSquint` show no visible
  change behind the goggles. Expressiveness therefore comes from mouth, cheeks, head and body.
* **Presets**: `<class>_phonemes.pre` (`p_aa`, `p_b`, ...), `<class>_viseme.pre`, `<class>_emotion.pre` ship with the install and are used as the
  authoritative shapes. They are read locally and not redistributed.
