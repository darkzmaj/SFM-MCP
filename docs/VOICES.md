# Dialogue voices

Windows SAPI placeholder voices were replaced by [Piper](https://github.com/OHF-Voice/piper1-gpl) neural voices run by `sfm_mcp/tts_piper.py`
in a separate environment (piper-tts is GPL-3.0, so it is not a dependency of this package):

```bash
uv venv .tts-venv && uv pip install --python .tts-venv/Scripts/python.exe piper-tts onnx
.tts-venv/Scripts/python -m piper.download_voices --data-dir voices en_US-bryce-medium en_US-norman-medium
```

| Role | Voice | Dataset license (from the voice's MODEL_CARD) | Measured median F0 |
|---|---|---|---|
| Scout | `en_US-bryce-medium`, speed 1.12-1.18 | public domain | ~139 Hz (highest of the permissive voices tried) |
| Engineer | `en_US-norman-medium`, speed 0.88-0.93 | public domain (LibriVox) | ~96 Hz (deepest) |

Rejected for licensing: `en_US-ryan-high` and `en_US-hfc_male-medium` (CC BY-NC-SA). `en_US-joe-medium` is CC0 and `john` public domain (usable).
Voices are generic synthetic speakers: nothing clones or imitates a game voice actor. They are neutral read-speech voices, so "expressive"
is limited to speed, rhythm variation (`noise_w`), pauses and the animation, not acted emotion. Check each MODEL_CARD yourself before redistributing audio.
Model files (`voices/`) are not committed.

**Timing**: the stock voices export no alignment, so the tool exposes the VITS duration tensor (graph `Ceil` node) as an extra ONNX output:
per-phoneme durations of exactly the audio produced.
