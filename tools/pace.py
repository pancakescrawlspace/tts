"""Pace of one section in several render dirs: overall wpm, pauses, speaking rate.

usage: .venv-mlx/bin/python tools/pace.py TEXT SECTION DIR [DIR ...]
Pauses: runs of 20 ms frames more than 40 dB below the section's loudest frame,
at least 0.2 s long, not counting leading/trailing silence.
"""
import re, sys
import numpy as np, soundfile as sf

text = open(sys.argv[1]).read()
text = re.sub(r"\s*\{[^}]*\}", "", text).replace("[", "").replace("]", "")
sections = [s.strip() for s in text.split("\n\n") if s.strip()]
sec = int(sys.argv[2])
words = len(sections[sec].split())

print(f"section {sec}: {words} words")
print("| dir | duration s | wpm | pauses >=0.2 s | pause time s | pause share | speaking rate wpm |")
print("|---|---|---|---|---|---|---|")
for d in sys.argv[3:]:
    a, sr = sf.read(f"{d}/sections/{sec:03d}.wav", dtype="float32")
    hop = int(sr * 0.02)
    n = len(a) // hop
    db = 10 * np.log10(np.mean(a[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    voiced = db > db.max() - 40
    first, last = np.argmax(voiced), n - np.argmax(voiced[::-1])
    runs, cur = [], 0
    for v in voiced[first:last]:
        if not v:
            cur += 1
        else:
            if cur * 0.02 >= 0.2:
                runs.append(cur * 0.02)
            cur = 0
    span = (last - first) * 0.02
    pause = sum(runs)
    print(f"| {d.split('/')[-1]} | {len(a)/sr:.1f} | {words / (len(a)/sr) * 60:.0f} | {len(runs)} | "
          f"{pause:.1f} | {pause / span:.0%} | {words / (span - pause) * 60:.0f} |")
