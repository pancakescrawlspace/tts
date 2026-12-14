#!/usr/bin/env python3
"""Render a speech file (speechfile.py, from speech_prep.py) with VoxCPM2: one
generate() call per line, exactly the line's text.

Each line's audio goes to CACHE/<key>.wav (native sample rate, 16-bit), where the
key covers the voice setup (reference audio and transcript, --vox-mode, --seed) and
the line's text. So a line is rendered only once, in whichever variant of a text it
occurs, and lines already in the cache are skipped (resumable). The random seed of
each line is derived from its key, so rendering a line again gives the same audio
whatever else was rendered before it. speech_assemble.py then puts the lines of
each section together with a silence per class.

Voice: VoxCPM2 (mlx-community/VoxCPM2-bf16) cloned from REF_WAV with its transcript
REF_TXT, as in pilot_render.py: --vox-mode ref (audio only), prompt (audio and
transcript as a continuation prompt; the audiobooks use this) or both.

--dry-run writes noise instead of speech (a burst per word, short pauses at
punctuation, 48 kHz) and CACHE/<key>.words.json with the word times, to test the
pipeline without loading a model. Such a cache is marked (CACHE/DRY_RUN), and
dry-run and real renders refuse each other's caches.

Writes one JSON line per rendered line to CACHE/timings.jsonl.

usage: .venv-mlx/bin/python tools/speech_render.py SPEECH CACHE REF_WAV REF_TXT
           [--vox-mode prompt] [--seed 0] [--dry-run]
"""
import argparse, json, re, sys, time, warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import numpy as np, soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
import speechfile

ap = argparse.ArgumentParser()
ap.add_argument("speech", type=Path)
ap.add_argument("cache", type=Path)
ap.add_argument("ref_wav")
ap.add_argument("ref_txt", type=Path)
ap.add_argument("--vox-mode", default="prompt", choices=["ref", "prompt", "both"])
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--dry-run", action="store_true")
args = ap.parse_args()

sections = speechfile.read(args.speech)
voice = speechfile.voice_id(args.ref_wav, args.ref_txt, args.vox_mode, args.seed)
args.cache.mkdir(parents=True, exist_ok=True)
marker = args.cache / "DRY_RUN"                 # dry-run noise must never mix with speech
if args.dry_run:
    if any(args.cache.glob("*.wav")) and not marker.exists():
        sys.exit(f"{args.cache} holds real renders: use another cache for --dry-run")
    marker.touch()
elif marker.exists():
    sys.exit(f"{args.cache} holds dry-run noise: use another cache")
todo = {}
for sec in sections:
    for text, _ in sec:
        k = speechfile.chunk_key(voice, text)
        if not (args.cache / f"{k}.wav").exists():
            todo.setdefault(k, text)
total = sum(len(s) for s in sections)
print(f"{total} lines, {total - len(todo)} already rendered, {len(todo)} to render", flush=True)
if not todo:
    sys.exit(0)

if args.dry_run:
    sr, rng = 48000, np.random.default_rng(0)

    def generate(text):
        out, words, t = [np.zeros(int(sr * 0.08), np.float32)], [], 0.08
        for w in text.split():
            n = int(sr * (0.12 + 0.025 * len(re.sub(r"\W", "", w))))
            out.append((rng.standard_normal(n) * 0.2).astype(np.float32))
            words.append([w, round(t, 3), round(t + n / sr, 3)]); t += n / sr
            gap = 0.35 if re.search(r"[.?!]\W*$", w) else 0.3 if re.search(r"[;:]\W*$", w) \
                else 0.15 if w.endswith(",") else 0.04
            out.append(np.zeros(int(sr * gap), np.float32)); t += gap
        return np.concatenate(out), words
else:
    import mlx.core as mx
    from mlx_audio.tts.utils import load
    t0 = time.time()
    model = load("mlx-community/VoxCPM2-bf16")
    sr = model.sample_rate
    print(f"loaded VoxCPM2 in {time.time() - t0:.1f}s", flush=True)
    kw = {}
    if args.vox_mode in ("ref", "both"):
        kw["ref_audio"] = args.ref_wav
    if args.vox_mode in ("prompt", "both"):
        kw.update(prompt_audio=args.ref_wav, prompt_text=args.ref_txt.read_text(encoding="utf-8").strip())

    def generate(text):
        return np.concatenate([np.asarray(r.audio, dtype=np.float32).reshape(-1)
                               for r in model.generate(text=text, **kw)]), None

log = (args.cache / "timings.jsonl").open("a")
done_audio = done_wall = 0.0
for n, (k, text) in enumerate(todo.items(), 1):
    if not args.dry_run:
        mx.random.seed(int(k[:8], 16))
    t = time.time()
    audio, words = generate(text)
    wall = time.time() - t
    sf.write(args.cache / f"{k}.wav", audio, sr, subtype="PCM_16")
    if words is not None:
        (args.cache / f"{k}.words.json").write_text(json.dumps(words))
    rec = {"key": k, "audio_s": round(len(audio) / sr, 2), "wall_s": round(wall, 2), "sr": sr,
           "peak_gb": None if args.dry_run else round(mx.get_peak_memory() / 1e9, 2)}
    log.write(json.dumps(rec) + "\n"); log.flush()
    done_audio += rec["audio_s"]; done_wall += wall
    print(f"[{n}/{len(todo)}] {rec['audio_s']:5.1f}s in {wall:5.1f}s; so far {done_audio / 60:.1f} min audio "
          f"in {done_wall / 60:.1f} min ({done_audio / max(done_wall, 1e-9):.2f}x realtime) {k[:8]}", flush=True)
