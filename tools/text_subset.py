#!/usr/bin/env python3
"""Write the chosen sections of a chaptered text (reading text, marked text or
speech file), in their original order, for test renders.

SECTIONS is a comma-separated list of section names: "Title" for the first section
if it has no heading, "N" for chapter N, else the heading without its full stop
("Preface"; see speechfile.HEADING).

usage: python3 -I tools/text_subset.py TEXT OUT 'Title,1,2,43'
"""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import speechfile

src, dst, names = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
blocks = open(src, encoding="utf-8").read().strip().split("\n\n")
keep = []
for i, b in enumerate(blocks):
    head = speechfile.heading(b.split("\n", 1)[0].split("\t")[0]) if "\n" in b else None
    name = (head[8:] if head.startswith("Chapter ") else head) if head else ("Title" if i == 0 else None)
    if name in names:
        keep.append(b)
        names.remove(name)
if names:
    sys.exit(f"not found: {', '.join(names)}")
open(dst, "w", encoding="utf-8").write("\n\n".join(keep) + "\n")
print(f"{len(keep)} sections, {sum(len(re.findall(r'[A-Za-z]+', b)) for b in keep)} words")
