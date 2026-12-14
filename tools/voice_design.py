#!/usr/bin/env python3
"""Design a voice with VoxCPM2 from a text description: one take per seed.

VoxCPM2 can invent a voice from a description (its "instruct" mode). No recording of a
person goes in, so the voice may be published (Apache 2.0; docs/licensed-voices-2026-11.md).
Each seed gives a different voice for the same description, so listen to several takes.
A take you like becomes a reference voice for cloning, with TEXTFILE as its transcript.
That's how the British elder was made (docs/1clement-audiobook-british-elder.md).

Writes OUTDIR/take_seedN.wav (48 kHz, 16-bit) for each seed, and OUTDIR/ref.txt (the text
read, i.e. the transcript of every take).

usage: .venv-mlx/bin/python tools/voice_design.py DESCRIPTION TEXTFILE OUTDIR [--seeds 0,1]
"""
import argparse, shutil, time, warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import numpy as np, soundfile as sf
import mlx.core as mx
from mlx_audio.tts.utils import load

ap = argparse.ArgumentParser()
ap.add_argument("description")
ap.add_argument("textfile", type=Path)
ap.add_argument("outdir", type=Path)
ap.add_argument("--seeds", default="0,1")
args = ap.parse_args()

text = args.textfile.read_text(encoding="utf-8").strip()
seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
args.outdir.mkdir(parents=True, exist_ok=True)
if args.textfile.resolve() != (args.outdir / "ref.txt").resolve():
    shutil.copyfile(args.textfile, args.outdir / "ref.txt")

t = time.time()
tts = load("mlx-community/VoxCPM2-bf16")
print(f"loaded VoxCPM2 in {time.time() - t:.1f}s", flush=True)
for n, seed in enumerate(seeds, 1):
    mx.random.seed(seed)
    t = time.time()
    a = np.concatenate([np.asarray(r.audio, dtype=np.float32).reshape(-1)
                        for r in tts.generate(text=text, instruct=args.description)])
    f = args.outdir / f"take_seed{seed}.wav"
    sf.write(f, a, tts.sample_rate, subtype="PCM_16")
    print(f"[{n}/{len(seeds)}] seed {seed}: {len(a) / tts.sample_rate:.1f}s of audio in "
          f"{time.time() - t:.1f}s -> {f}", flush=True)
