#!/usr/bin/env python3
"""Make the reading text of the Demonstration of the Apostolic Preaching: the merged
transcription (irenaeus_compare.py --merge) with the fixes in FIXES.tsv applied, and
a spoken title line first. The words and punctuation stay those of Robinson's 1920
printing (with his own correction of c. 96/97); nothing is changed for speech yet.

The result has the layout pilot_render.py and render.py read: blocks separated by
blank lines, the title, then "Chapter N." and the chapter's text on the next line.

Standard library only.

usage: python3 -I tools/irenaeus_prepare.py MERGED.txt FIXES.tsv OUT.txt
"""
import sys

merged, fixes_file, dst = sys.argv[1:4]
blocks = open(merged, encoding="utf-8").read().strip().split("\n\n")
chapters = {int(b.split("\n", 1)[0].split()[1].rstrip(".")): b for b in blocks}
for line in open(fixes_file, encoding="utf-8"):
    if not line.strip() or line.startswith("#"):
        continue
    ch, old, new, _why = line.rstrip("\n").split("\t")
    text = chapters[int(ch)]
    if text.count(old) != 1:
        sys.exit(f"chapter {ch}: {old!r} occurs {text.count(old)} times")
    chapters[int(ch)] = text.replace(old, new)
title = ("The Demonstration of the Apostolic Preaching, by Saint Irenaeus of Lyons. "
         "Translated from the Armenian by J. Armitage Robinson.")
out = [title] + [chapters[n] for n in sorted(chapters)]
open(dst, "w", encoding="utf-8").write("\n\n".join(out) + "\n")
body = [b.split("\n", 1)[1] for b in out[1:]]
print(f"{len(out)} sections (title + {len(body)} chapters), {sum(len(b.split()) for b in body)} words")
