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

Cut-off endings: now and then VoxCPM2's stop predictor ends a line in the middle of
its last word (Irenaeus, Demonstration c. 3: "the things that are" with "are" cut
short; both recognisers still wrote "are"). Such a line is still loud at its very
end: the loudest 5 ms frame of its last 20 ms of sound (after trailing digital
silence) is above --end-db (-30 dB of the line's loudest frame), where a word that
ends naturally has faded. Such a line is rendered again with the next seeds (key
seed +1, +2: up to --retries more), and the version that ends most quietly is kept.
Lines already in the cache are measured too, and retried the same way: the replaced
audio goes to CACHE/replaced/<key>.wav, and CACHE/<key>.end.json records the tries,
so a line is retried only once.

Chosen seeds: --seeds TSV (key or its first characters, offset, reason; # comments)
gives single lines another starting seed, key seed + offset, for a line that the
voice misreads with its own seed. A cached version made with another offset goes to
CACHE/replaced/ and the line is rendered again; CACHE/<key>.seed records the offset.

Writes one JSON line per rendered line to CACHE/timings.jsonl, after its WAV.

Stops: a WAV is written as CACHE/<key>.wav.part and renamed when complete, so a
stop (Ctrl-C, a kill, a reboot) never leaves a cut-off WAV under a line's name;
leftover .part files are deleted at the start. A WAV newer than timings.jsonl was
written after the last logged line (a stop while writing, before this rule, or
between the WAV and its log line): it is moved to CACHE/unfinished/ and the line is
rendered again.

usage: .venv-mlx/bin/python tools/speech_render.py SPEECH CACHE REF_WAV REF_TXT
           [--vox-mode prompt] [--seed 0] [--end-db -30] [--retries 2] [--seeds TSV] [--dry-run]
"""
import argparse, json, os, re, sys, time, warnings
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
ap.add_argument("--end-db", type=float, default=-30.0)
ap.add_argument("--retries", type=int, default=2)
ap.add_argument("--seeds", type=Path)
ap.add_argument("--dry-run", action="store_true")
args = ap.parse_args()


def end_db(audio, sr):
    """Loudest 5 ms frame in the last 20 ms of sound, in dB of the loudest frame."""
    a = np.asarray(audio, np.float32).reshape(-1)
    peak = np.abs(a).max() if len(a) else 0
    if peak == 0:
        return -120.0
    a = a[: np.nonzero(np.abs(a) > peak * 1e-4)[0][-1] + 1]      # without trailing digital silence
    hop = max(1, sr // 200)
    if len(a) < 4 * hop:
        return 0.0
    e = np.sqrt((a[: len(a) // hop * hop].reshape(-1, hop) ** 2).mean(1))
    return round(float(20 * np.log10(e[-4:].max() / e.max() + 1e-12)), 1)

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
for p in args.cache.glob("*.wav.part"):         # writes cut off by a stop
    p.unlink()
timings = args.cache / "timings.jsonl"
if timings.exists():                             # WAVs written after the last logged line
    t_log = timings.stat().st_mtime_ns
    for p in sorted(args.cache.glob("*.wav")):
        if p.stat().st_mtime_ns > t_log:
            (args.cache / "unfinished").mkdir(exist_ok=True)
            p.rename(args.cache / "unfinished" / p.name)
            print(f"{p.stem[:8]}: written after the last logged line (a stop while writing?): "
                  f"moved to unfinished/, rendered again", flush=True)
lines = {}
for sec in sections:
    for text, _ in sec:
        lines.setdefault(speechfile.chunk_key(voice, text), text)
seeds = {}                                       # {key: chosen seed offset}
if args.seeds:
    for row in args.seeds.read_text(encoding="utf-8").splitlines():
        if row.strip() and not row.startswith("#"):
            prefix, offset = row.split("\t")[:2]
            seeds.update({k: int(offset) for k in lines if k.startswith(prefix)})
for k, offset in seeds.items():
    wav, mark = args.cache / f"{k}.wav", args.cache / f"{k}.seed"
    if wav.exists() and not (mark.exists() and mark.read_text().strip() == str(offset)):
        (args.cache / "replaced").mkdir(exist_ok=True)
        wav.rename(args.cache / "replaced" / wav.name)
        (args.cache / f"{k}.end.json").unlink(missing_ok=True)
        print(f"{k[:8]}: rendered again with the chosen seed +{offset}", flush=True)
todo = {k: t for k, t in lines.items() if not (args.cache / f"{k}.wav").exists()}
recheck = {}                                     # cached lines that end loud: {key: (audio, sr, dB)}
if not args.dry_run:
    for k in lines:
        if k not in todo and not (args.cache / f"{k}.end.json").exists():
            a, r = sf.read(args.cache / f"{k}.wav", dtype="float32")
            if end_db(a, r) > args.end_db:
                recheck[k] = (a, r, end_db(a, r))
total = sum(len(s) for s in sections)
print(f"{total} lines, {total - len(todo)} already rendered, {len(todo)} to render; "
      f"{len(recheck)} rendered lines end loud (last 20 ms above {args.end_db:g} dB) and are tried again", flush=True)
if not todo and not recheck:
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
jobs = [k for k in lines if k in todo or k in recheck]
still_loud = []
for n, k in enumerate(jobs, 1):
    text, wall, base = lines[k], 0.0, seeds.get(k, 0)
    tries = []                                   # (seed offset, audio, words, end dB)
    if k in recheck:
        a, r, db = recheck[k]
        tries.append((base, a, None, db))
    while not tries or (not args.dry_run and min(x[3] for x in tries) > args.end_db
                        and len(tries) <= args.retries):
        off = base + len(tries)
        if not args.dry_run:
            mx.random.seed(int(k[:8], 16) + off)
        t = time.time()
        audio, words = generate(text)
        wall += time.time() - t
        tries.append((off, audio, words, -120.0 if args.dry_run else end_db(audio, sr)))
    off, audio, words, db = min(tries, key=lambda x: x[3])
    if k in recheck and off != base:
        (args.cache / "replaced").mkdir(exist_ok=True)
        (args.cache / f"{k}.wav").rename(args.cache / "replaced" / f"{k}.wav")
    if k not in recheck or off != base:
        if k in seeds:
            (args.cache / f"{k}.seed").write_text(f"{base}\n")
        part = args.cache / f"{k}.wav.part"
        sf.write(part, audio, sr, subtype="PCM_16", format="WAV")
        os.replace(part, args.cache / f"{k}.wav")
    if words is not None:
        (args.cache / f"{k}.words.json").write_text(json.dumps(words))
    if len(tries) > 1:
        (args.cache / f"{k}.end.json").write_text(json.dumps(
            {"end_db": [x[3] for x in tries], "seed_offsets": [x[0] for x in tries], "kept": off,
             "threshold": args.end_db, "first_cached": k in recheck}))
    if db > args.end_db:
        still_loud.append(k)
    new = [x for x in tries if not (k in recheck and x[0] == base)]
    rec = {"key": k, "audio_s": round(sum(len(x[1]) for x in new) / sr, 2), "wall_s": round(wall, 2), "sr": sr,
           "peak_gb": None if args.dry_run else round(mx.get_peak_memory() / 1e9, 2),
           "end_db": [x[3] for x in tries], "kept": off}
    log.write(json.dumps(rec) + "\n"); log.flush()
    done_audio += rec["audio_s"]; done_wall += wall
    note = "" if len(tries) == 1 else (" | end " + ", ".join(f"{x[3]:.0f}" for x in tries) +
                                       f" dB: kept {'the cached one' if k in recheck and off == base else f'seed +{off}'}")
    print(f"[{n}/{len(jobs)}] {len(audio) / sr:5.1f}s in {wall:5.1f}s; so far {done_audio / 60:.1f} min audio "
          f"in {done_wall / 60:.1f} min ({done_audio / max(done_wall, 1e-9):.2f}x realtime) {k[:8]}{note}", flush=True)
retried = sum(1 for k in jobs if (args.cache / f"{k}.end.json").exists())
print(f"retried {retried} lines for a loud end; {len(still_loud)} still end loud after {args.retries} more tries"
      + (": " + " ".join(k[:8] for k in still_loud) if still_loud else ""), flush=True)
