#!/usr/bin/env python3
"""Find errors that two transcriptions share, by reading a text against the OCR of one or
more scans of the printed book. text_compare.py only sees where the transcriptions
differ; when both copy the same misreading (they often descend from one electronic
text), only the scan can show it.

Every word of TEXT should be covered by a run of 4 words that also occurs in some OCR
text. For each run of words that isn't, the place is looked up in each OCR text by the
3 words before and the 3 words after it, and the OCR's words in between are shown.
Most such runs are OCR trouble (Greek, "Æons" read as "yEons", footnote marks, page
breaks); the ones to look at are marked SUSPECT: every OCR text that has the place
reads the same, and differently from TEXT.

Words are normalized as in text_compare.py (lowercase, no punctuation or accents, æ = ae).

usage: python3 -I tools/ocr_check.py TEXT.txt --ocr OCR.txt:START:END [--ocr ...] [--all]
Output: a table of the SUSPECT places (with --all, of every uncovered place), then counts.
Standard library only.
"""
import re, sys, unicodedata
from collections import defaultdict

args = sys.argv[1:]
specs = []
while "--ocr" in args:
    k = args.index("--ocr"); specs.append(args[k + 1]); del args[k:k + 2]
show_all = "--all" in args
args = [a for a in args if a != "--all"]
if len(args) != 1 or not specs:
    sys.exit(__doc__)


def norm(w):
    w = w.lower().replace("æ", "ae").replace("œ", "oe").replace("’", "'").replace("‘", "'")
    w = "".join(c for c in unicodedata.normalize("NFKD", w) if not unicodedata.combining(c))   # ë -> e
    return re.sub(r"[^a-z0-9']", "", w).strip("'")


def words(s):
    return [n for m in re.finditer(r"[^\s—–]+", s) if (n := norm(m.group().replace("-", "")))]


ocrs = []
for spec in specs:
    path, start, end = spec.rsplit(":", 2)
    lines = open(path, encoding="utf-8").read().split("\n")[int(start) - 1:int(end)]
    w = words(re.sub(r"-\s*\n\s*", "", "\n".join(lines)))
    at = defaultdict(list)
    for i in range(len(w) - 2):
        at[tuple(w[i:i + 3])].append(i)
    ocrs.append((w, at, {tuple(w[i:i + 4]) for i in range(len(w) - 3)}))
grams = set().union(*(g for _, _, g in ocrs))


def ocr_reading(w, at, L, R, span):
    """The OCR's words between L and R, if L occurs once and R follows within reach."""
    hits = at.get(tuple(L), [])
    if len(hits) != 1:
        return None
    p = hits[0] + 3
    for q in range(p, min(p + span + 8, len(w) - 2)):
        if w[q:q + 3] == R:
            return w[p:q]
    return None


print("| Section | Text | " + " | ".join(f"OCR {k + 1}" for k in range(len(ocrs))) + " | |")
print("|---|---|" + "---|" * len(ocrs) + "---|")
n_runs = n_words = n_suspect = 0
for block in open(args[0], encoding="utf-8").read().strip().split("\n\n"):
    if "\n" not in block:
        continue                                   # a title section: no heading, not in the scan
    head, body = block.split("\n", 1)
    w = words(body)
    cov = [False] * len(w)
    for i in range(len(w) - 3):
        if tuple(w[i:i + 4]) in grams:
            cov[i:i + 4] = [True] * 4
    i = 0
    while i < len(w):
        if cov[i]:
            i += 1
            continue
        j = i
        while j < len(w) and not cov[j]:
            j += 1
        n_runs += 1; n_words += j - i
        L, R = w[max(0, i - 3):i], w[j:j + 3]
        readings = [ocr_reading(ow, at, L, R, j - i) if len(L) == 3 and len(R) == 3 else None
                    for ow, at, _ in ocrs]
        known = [r for r in readings if r is not None]
        suspect = bool(known) and all(r == known[0] for r in known) and known[0] != w[i:j]
        n_suspect += suspect
        if suspect or show_all:
            shown = [" ".join(r) if r is not None else "?" for r in readings]
            print(f"| {head.rstrip('.')} | {' '.join(L)} **{' '.join(w[i:j])}** {' '.join(R)} | "
                  + " | ".join(shown) + f" | {'SUSPECT' if suspect else ''} |")
        i = j
print(f"\n{n_words} words in {n_runs} places not covered by the OCR; {n_suspect} SUSPECT")
