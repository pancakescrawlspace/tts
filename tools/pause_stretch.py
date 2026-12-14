"""Lengthen the pauses a voice already makes, leaving the speech untouched.

usage: .venv-mlx/bin/python tools/pause_stretch.py IN_DIR OUT_DIR FACTOR [MIN_PAUSE_S] [MAX_PAUSE_S]
Every internal pause of at least MIN_PAUSE_S (default 0.15 s: longer than a stop
consonant's closure) is lengthened to FACTOR times its length, at most MAX_PAUSE_S
(default 1.5 s), by inserting digital silence at its midpoint. Pauses: runs of
20 ms frames more than 40 dB below the section's loudest frame.
(speech_assemble.py --stretch uses stretch() on each line.)
"""
import sys
from pathlib import Path
import numpy as np, soundfile as sf


def stretch(a, sr, factor, min_p=0.15, max_p=1.5):
    """(audio with its internal pauses lengthened, pauses lengthened, seconds added)."""
    hop = int(sr * 0.02)
    n = len(a) // hop
    db = 10 * np.log10(np.mean(a[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    voiced = db > db.max() - 40
    first, last = int(np.argmax(voiced)), int(n - np.argmax(voiced[::-1]))
    out, pos, i, added, count = [], 0, first, 0.0, 0
    while i < last:
        if voiced[i]:
            i += 1
            continue
        j = i
        while j < last and not voiced[j]:
            j += 1
        length = (j - i) * 0.02
        if length >= min_p:
            extra = min(length * factor, max_p) - length
            if extra > 0:
                mid = (i + j) // 2 * hop
                out += [a[pos:mid], np.zeros(int(extra * sr), dtype=np.float32)]
                pos = mid
                added += extra
                count += 1
        i = j
    out.append(a[pos:])
    return np.concatenate(out), count, added


if __name__ == "__main__":
    src, dst, factor = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
    min_p = float(sys.argv[4]) if len(sys.argv) > 4 else 0.15
    max_p = float(sys.argv[5]) if len(sys.argv) > 5 else 1.5
    dst.mkdir(parents=True, exist_ok=True)
    for f in sorted(src.glob("*.wav")):
        a, sr = sf.read(f, dtype="float32")
        b, count, added = stretch(a, sr, factor, min_p, max_p)
        sf.write(dst / f.name, b, sr, subtype="PCM_16")
        print(f"{f.name}: {count} pauses lengthened, +{added:.1f} s")
