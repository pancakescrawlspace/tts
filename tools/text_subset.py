#!/usr/bin/env python3
"""Write the chosen sections of a chaptered text (reading text, marked text or
speech file), in their original order, for test renders.

SECTIONS is a comma-separated list of section names: "Title" for the first section
if it has no "Chapter N." heading, else "N" for chapter N.

usage: python3 -I tools/text_subset.py TEXT OUT 'Title,1,2,43'
"""
import re, sys

src, dst, names = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
blocks = open(src, encoding="utf-8").read().strip().split("\n\n")
keep = []
for i, b in enumerate(blocks):
    m = re.match(r"Chapter (\d+)\.", b)
    name = m.group(1) if m else ("Title" if i == 0 else None)
    if name in names:
        keep.append(b)
        names.remove(name)
if names:
    sys.exit(f"not found: {', '.join(names)}")
open(dst, "w", encoding="utf-8").write("\n\n".join(keep) + "\n")
print(f"{len(keep)} sections, {sum(len(re.findall(r'[A-Za-z]+', b)) for b in keep)} words")
