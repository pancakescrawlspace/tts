#!/usr/bin/env python3
"""Make a reading text: a merged transcription (text_compare.py --merge) with the
corrections in FIXES.tsv applied and a spoken title as the first section. The general
form of irenaeus_prepare.py (which stays as it was, for the Demonstration). Nothing is
changed for speech here: the words and punctuation stay those of the printed book.

FIXES.tsv, tab-separated: section heading without its full stop ("Chapter 12",
"Preface"), the exact text to replace, the replacement, the reason. Each text must
occur exactly once in its section. Lines starting with # are comments. --prefix
"Book 2, " lets one file serve several books, as in text_compare.py: only lines whose
section starts with the prefix are used, and every one of them must be used.

The result has the layout the other tools read: blocks separated by blank lines, the
title, then each section's heading line and its lines.

usage: python3 -I tools/text_prepare.py MERGED.txt FIXES.tsv OUT.txt --title "TITLE" [--prefix "Book 2, "]
Standard library only.
"""
import sys

args = sys.argv[1:]
opts = {}
for name in ("--title", "--prefix"):
    if name in args:
        k = args.index(name); opts[name] = args[k + 1]; del args[k:k + 2]
if len(args) != 3 or "--title" not in opts:
    sys.exit(__doc__)
merged, fixes_file, dst = args
prefix = opts.get("--prefix", "")
blocks = open(merged, encoding="utf-8").read().strip().split("\n\n")
sections = {b.split("\n", 1)[0].rstrip("."): b for b in blocks}
order = [b.split("\n", 1)[0].rstrip(".") for b in blocks]
n = 0
for line in open(fixes_file, encoding="utf-8"):
    if not line.strip() or line.startswith("#"):
        continue
    sec, old, new, _why = line.rstrip("\n").split("\t")
    if not sec.startswith(prefix):
        continue
    sec = sec[len(prefix):]
    if sec not in sections:
        sys.exit(f"{prefix}{sec}: no such section")
    text = sections[sec]
    if text.count(old) != 1:
        sys.exit(f"{prefix}{sec}: {old!r} occurs {text.count(old)} times")
    sections[sec] = text.replace(old, new)
    n += 1
out = [opts["--title"]] + [sections[s] for s in order]
open(dst, "w", encoding="utf-8").write("\n\n".join(out) + "\n")
words = sum(len(b.split("\n", 1)[1].split()) for b in out[1:])
print(f"{dst}: {len(out)} sections (title + {len(out) - 1}), {words} words, {n} fixes")
