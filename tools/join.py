#!/usr/bin/env python3
"""Join per-section WAVs (from render.py) into one WAV, with 1 s of silence
after each section, and write an ffmpeg metadata file with tags and one
chapter per section: "Title", "Greeting", "Chapter 1"... Chapter boundaries
are in samples (TIMEBASE=1/<sample rate>) so they land exactly on the joins.
The sample rate is taken from the first WAV (Kokoro 24 kHz, VoxCPM2 48 kHz);
all sections must share it.

By default the tags and chapter names are those of 1 Clement. For another book:
  --text TEXT   chapter names from the rendered text: a section whose first line
                is a heading ("Chapter 12.", "Preface.": speechfile.HEADING) is named
                after it ("Chapter 12"); the first section without one is "Title",
                later ones "Section N".
  --titles      with --text: the line after a "Chapter N." heading is the chapter's
                title, and the chapter is named "Chapter 12: Its title".
  --tag K=V     a tag (title, artist, album, genre, ...); repeatable. Given at
                least once, it replaces all of the 1 Clement tags.

usage: .venv/bin/python -I tools/join.py WAVDIR OUT.wav META.txt [--text TEXT [--titles]] [--tag K=V ...]
       (or .venv-mlx/bin/python; it only needs numpy and soundfile)
"""
import re, sys
from pathlib import Path
import numpy as np, soundfile as sf
sys.path.insert(0, str(Path(__file__).parent))
import speechfile
args = sys.argv[1:]
text, tags = None, []
titles = "--titles" in args
if titles:
    args.remove("--titles")
while "--text" in args:
    k = args.index("--text"); text = args[k + 1]; del args[k:k + 2]
while "--tag" in args:
    k = args.index("--tag"); tags.append(args[k + 1]); del args[k:k + 2]
wavdir, out_wav, meta = Path(args[0]), args[1], args[2]
files = sorted(wavdir.glob("*.wav"))
SR = sf.info(files[0]).samplerate
pause = np.zeros(int(SR * 1.0), dtype=np.float32)
if text:
    blocks = [b.strip() for b in Path(text).read_text().split("\n\n") if b.strip()]
    names = []
    for i, b in enumerate(blocks):
        head, *rest = b.split("\n")
        if rest and speechfile.heading(head):
            title = rest[0].rstrip(".") if titles and head.startswith("Chapter ") and len(rest) > 1 else ""
            names.append(speechfile.heading(head) + (f": {title}" if title else ""))
        else:
            names.append("Title" if "Title" not in names else f"Section {i + 1}")
    if len(names) != len(files):
        sys.exit(f"{len(names)} sections in {text}, but {len(files)} WAVs in {wavdir}")
else:
    names = ["Title", "Greeting"] + [f"Chapter {n}" for n in range(1, len(files) - 1)]
if not tags:
    tags = ["title=The First Epistle of Clement to the Corinthians", "artist=Clement of Rome",
            "album=1 Clement (tr. J. B. Lightfoot)", "genre=Audiobook"]
lines = [";FFMETADATA1"] + tags
chunks, t = [], 0
for name, f in zip(names, files):
    a, sr = sf.read(f, dtype="float32"); assert sr == SR
    a = np.concatenate([a, pause])
    start, t = t, t + len(a)
    lines += ["[CHAPTER]", f"TIMEBASE=1/{SR}", f"START={start}", f"END={t}", f"title={name}"]
    chunks.append(a)
sf.write(out_wav, np.concatenate(chunks), SR)
Path(meta).write_text("\n".join(lines) + "\n")
print(f"{len(files)} sections, {t/SR/60:.1f} min")
