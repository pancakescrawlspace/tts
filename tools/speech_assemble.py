#!/usr/bin/env python3
"""Put the rendered lines of a speech file together into one WAV per section.

Each line's audio (from speech_render.py's cache) is trimmed to its speech plus
--margin seconds at either end (silence: 10 ms frames more than --trim-db below the
line's loudest frame), and followed by the silence for its class (--gaps, seconds).
The silences are therefore exact, and can be changed without rendering again.
--stretch FACTOR also lengthens the pauses the voice makes inside each line, as
pause_stretch.py does for whole sections (pauses of 0.15 s or more, at most 1.5 s),
without touching the silences between lines.

Defaults (starting points, to be tuned by ear and with pause_check.py):
  heading 0.9, sentence 0.7, paragraph 1.2, quote 0.5, clause 0.35, comma 0.2, word 0.1, end 0.5
(The last line's silence plus join.py's 1 s separate sections, as with pilot_render.py.)

Writes OUTDIR/NNN.wav (16-bit), OUTDIR/NNN.lines.json (per line: text, class,
start and end in the section, and where the kept audio starts in the line's own
file) and OUTDIR/timings.jsonl (render time per section, for pilot_check.py).
Sections with a line not rendered yet are skipped and reported.

usage: .venv-mlx/bin/python tools/speech_assemble.py SPEECH CACHE REF_WAV REF_TXT OUTDIR
           [--vox-mode prompt] [--seed 0] [--gaps sentence=0.8,quote=0.6] [--trim-db 50] [--margin 0.05]
           [--stretch 2.0]
"""
import argparse, json, sys
from pathlib import Path
import numpy as np, soundfile as sf

sys.path.insert(0, str(Path(__file__).parent))
import speechfile
from pause_stretch import stretch

GAPS = {"heading": 0.9, "sentence": 0.7, "paragraph": 1.2, "quote": 0.5, "clause": 0.35, "comma": 0.2, "word": 0.1, "end": 0.5}
ap = argparse.ArgumentParser()
ap.add_argument("speech", type=Path)
ap.add_argument("cache", type=Path)
ap.add_argument("ref_wav")
ap.add_argument("ref_txt", type=Path)
ap.add_argument("outdir", type=Path)
ap.add_argument("--vox-mode", default="prompt", choices=["ref", "prompt", "both"])
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--gaps", default="")
ap.add_argument("--trim-db", type=float, default=50)
ap.add_argument("--margin", type=float, default=0.05)
ap.add_argument("--stretch", type=float)
args = ap.parse_args()
for kv in filter(None, args.gaps.split(",")):
    k, v = kv.split("=")
    if k not in GAPS:
        sys.exit(f"unknown class {k!r}; classes: {', '.join(GAPS)}")
    GAPS[k] = float(v)

voice = speechfile.voice_id(args.ref_wav, args.ref_txt, args.vox_mode, args.seed)
if (args.cache / "DRY_RUN").exists():
    print(f"NOTE: {args.cache} is a dry-run cache: noise, not speech")
timings = {}
if (args.cache / "timings.jsonl").exists():
    for line in (args.cache / "timings.jsonl").read_text().splitlines():
        r = json.loads(line); timings[r["key"]] = r
args.outdir.mkdir(parents=True, exist_ok=True)
tlog = (args.outdir / "timings.jsonl").open("w")
missing, total = [], 0.0


def trim(a, sr):
    """(start, end) sample range of a's speech, plus the margin on either side."""
    hop = int(sr * 0.01)
    n = len(a) // hop
    if n == 0:
        return 0, len(a)
    db = 10 * np.log10(np.mean(a[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    on = np.flatnonzero(db > db.max() - args.trim_db)
    m = int(args.margin * sr)
    return max(0, on[0] * hop - m), min(len(a), (on[-1] + 1) * hop + m)


for i, sec in enumerate(speechfile.read(args.speech)):
    keys = [speechfile.chunk_key(voice, t) for t, _ in sec]
    if not all((args.cache / f"{k}.wav").exists() for k in keys):
        missing.append(i)
        continue
    parts, lines, pos, sr = [], [], 0, None
    for (text, cls), k in zip(sec, keys):
        a, r = sf.read(args.cache / f"{k}.wav", dtype="float32")
        if sr is None:
            sr = r
        assert r == sr, "all lines must share a sample rate"
        s, e = trim(a, sr)
        speech = stretch(a[s:e], sr, args.stretch)[0] if args.stretch else a[s:e]
        gap = np.zeros(int(sr * GAPS[cls]), np.float32)
        parts += [speech, gap]
        lines.append({"text": text, "class": cls, "key": k, "start": round(pos / sr, 3),
                      "end": round((pos + len(speech)) / sr, 3), "src_start": round(s / sr, 3)})
        pos += len(speech) + len(gap)
    audio = np.concatenate(parts)
    sf.write(args.outdir / f"{i:03d}.wav", audio, sr, subtype="PCM_16")
    (args.outdir / f"{i:03d}.lines.json").write_text(json.dumps(lines, indent=0) + "\n")
    ts = [timings[k] for k in keys if k in timings]
    peaks = [t["peak_gb"] for t in ts if t.get("peak_gb") is not None]
    tlog.write(json.dumps({"section": i, "audio_s": round(sum(t["audio_s"] for t in ts), 2),
                           "wall_s": round(sum(t["wall_s"] for t in ts), 2), "calls": len(sec),
                           "peak_gb": max(peaks) if peaks else None, "sr": sr}) + "\n")
    total += len(audio) / sr
done = len(speechfile.read(args.speech)) - len(missing)
print(f"{done} sections, {total / 60:.1f} min" + (f"; not yet rendered: sections {missing}" if missing else ""))
