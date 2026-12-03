"""Synthesise dialogue with a permissively licensed Piper voice and extract per-phoneme timing.

Run with the isolated TTS environment (piper-tts is GPL-3.0, so it is NOT a dependency of sfm-mcp; it is only run as a
separate tool):    .tts-venv\\Scripts\\python tools\\tts_piper.py --voice voices\\en_US-joe-medium.onnx --text "Hi" --wav out.wav --json out.json

Timing: the stock voices do not export alignments, so this exposes the VITS duration tensor (the graph's `Ceil` node
output, frames of 256 samples) as an extra ONNX output. Those are the model's own per-phoneme durations for exactly the
audio produced; nothing is estimated from the audio. IPA (espeak) phonemes are converted to ARPAbet-style names.
Voice licenses used: en_US-joe-medium CC0, en_US-john/norman/bryce-medium public domain (see docs/VOICES.md).
"""
import argparse
import json
import wave

import numpy as np
import onnx
import onnxruntime as ort
from piper import PiperVoice, SynthesisConfig

HOP = 256
IPA = {"ə": "ax", "ɐ": "ah", "ʌ": "ah", "ɑ": "aa", "æ": "ae", "ɛ": "eh", "ɪ": "ih", "i": "iy", "ɔ": "ao", "o": "ow",
       "ʊ": "uh", "u": "uw", "ɜ": "er", "ɚ": "er", "a": "aa", "e": "ey", "ᵻ": "ih", "ɒ": "aa", "ɝ": "er",
       "p": "p", "b": "b", "t": "t", "d": "d", "k": "k", "ɡ": "g", "g": "g", "f": "f", "v": "v", "θ": "th", "ð": "dh",
       "s": "s", "z": "z", "ʃ": "sh", "ʒ": "zh", "h": "hh", "m": "m", "n": "n", "ŋ": "ng", "l": "l", "ɫ": "l", "ɹ": "r",
       "r": "r", "w": "w", "j": "y", "ɾ": "d", "ʔ": "t", "x": "k", "ɬ": "l"}
DIPH = {"aɪ": "ay", "aʊ": "aw", "ɔɪ": "oy", "eɪ": "ey", "oʊ": "ow", "tʃ": "ch", "dʒ": "jh", "ɪə": "ih", "ɛə": "eh",
        "ʊə": "uh", "əʊ": "ow", "ɑɹ": "aa", "iə": "iy", "ɔɹ": "ao", "ɛɹ": "eh", "ɪɹ": "ih"}
PAUSE = set(".,;:!?—-…")


def with_duration_output(path):
    m = onnx.load(path)
    ceil = [n for n in m.graph.node if n.op_type == "Ceil"]
    if len(ceil) != 1:
        raise SystemExit("unexpected model graph: cannot expose durations")
    m.graph.output.append(onnx.helper.make_tensor_value_info(ceil[0].output[0], onnx.TensorProto.FLOAT, None))
    return ort.InferenceSession(m.SerializeToString())


def to_arpa(ph_list, samples, sr):
    """Pair espeak phoneme symbols with their durations, merging diphthong pairs and attaching stress marks."""
    out, t, stress = [], 0.0, 0
    i = 0
    while i < len(ph_list):
        p, n = ph_list[i], float(samples[i]) / sr
        if p in ("ˈ", "ˌ"):                      # stress marks have ~0 duration; remember for the next vowel
            stress = 1 if p == "ˈ" else 2
            t += n
            i += 1
            continue
        if p == "ː":
            if out:
                out[-1]["duration"] += n
            t += n
            i += 1
            continue
        pair = p + ph_list[i + 1] if i + 1 < len(ph_list) else ""
        if p in DIPH:                              # piper emits diphthongs/affricates as single tokens
            name = DIPH[p]
        elif pair in DIPH:
            name, n = DIPH[pair], n + float(samples[i + 1]) / sr
            i += 1
        elif p in PAUSE or p == " ":
            name = "_"
        else:
            name = IPA.get(p)
        if name:
            out.append({"phoneme": name, "start": round(t, 4), "duration": round(n, 4), "stress": stress if name != "_" else 0})
            if name != "_" and name in ("aa", "ae", "ah", "ao", "aw", "ax", "ay", "eh", "er", "ey", "ih", "iy", "ow", "oy", "uh", "uw"):
                stress = 0
        t += n
        i += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--text", required=True)
    ap.add_argument("--wav", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--speed", type=float, default=1.0, help="1.0 = voice default; 1.2 = 20%% faster")
    ap.add_argument("--noise", type=float, default=0.667, help="expressiveness (noise_scale)")
    ap.add_argument("--noise-w", type=float, default=0.8, help="rhythm variation (noise_w_scale)")
    ap.add_argument("--pause", type=float, default=0.12, help="extra silence between sentences (s)")
    a = ap.parse_args()
    v = PiperVoice.load(a.voice)
    v.session = with_duration_output(a.voice)
    cfg = SynthesisConfig(length_scale=1.0 / a.speed, noise_scale=a.noise, noise_w_scale=a.noise_w)
    audio, events, t0 = [], [], 0.0
    sr = v.config.sample_rate
    for sent in v.phonemize(a.text):
        if not sent:
            continue
        ids = v.phonemes_to_ids(sent)
        # run the model directly so we get both audio and the duration tensor
        args = {"input": np.expand_dims(np.array(ids, dtype=np.int64), 0), "input_lengths": np.array([len(ids)], dtype=np.int64),
                "scales": np.array([cfg.noise_scale, cfg.length_scale, cfg.noise_w_scale], dtype=np.float32)}
        if v.config.num_speakers > 1:
            args["sid"] = np.array([cfg.speaker_id or 0], dtype=np.int64)
        wav, dur = v.session.run(None, args)
        wav = wav.squeeze()
        dur = dur.reshape(-1)
        # ids include the pad (id 0) between phonemes; durations are per id. Pair symbols with their id durations.
        sym = v.phonemes_to_ids  # noqa: F841  (kept for clarity)
        id_map = v.config.phoneme_id_map
        inv = {}
        for k, val in id_map.items():
            inv[val[0]] = k
        syms, samp = [], []
        pad = 0.0
        for idx, d in zip(ids, dur):
            if idx == 0:
                pad += d * HOP                     # blank/pad ids carry real time: give it to the preceding phoneme
                if samp:
                    samp[-1] += d * HOP
                continue
            syms.append(inv.get(idx, ""))
            samp.append(d * HOP)
        ev = to_arpa(syms, samp, sr)
        for e in ev:
            e["start"] = round(e["start"] + t0, 4)
        events += ev
        peak = np.max(np.abs(wav)) or 1.0
        wav16 = (np.clip(wav / max(1.0, peak), -1, 1) * 32767 * 0.9).astype(np.int16)
        audio.append(wav16)
        t0 += len(wav16) / sr
        gap = np.zeros(int(a.pause * sr), dtype=np.int16)
        audio.append(gap)
        t0 += a.pause
    data = np.concatenate(audio)
    with wave.open(a.wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    json.dump({"text": a.text, "voice": a.voice, "sample_rate": sr, "duration": len(data) / sr, "events": events},
              open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
