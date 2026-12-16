#!/usr/bin/env python3
"""Check a reading text's punctuation against the OCR of one or more scans of the printed
book. For TTS, punctuation decides where the voice pauses and how a sentence ends (a
stray "?" makes a question of it), and the word checks (text_compare.py, ocr_check.py)
ignore it.

At every word boundary of TEXT, the punctuation between the two words (, ; : . ? ! and
dashes; quotation marks and brackets are ignored) is compared with the OCR's at the same
place. The place is found by the three words around it (the word before, the two words
of the boundary), and only where they occur exactly once in that OCR text and once in
TEXT; then at least 6 of the 8 words around it (3 before, 5 from the boundary on) must
match too, or the three words have found another passage ("in passion. For the torch"
against "in passion; for the greatness"). A boundary
is reported when every OCR text that has the place agrees on a punctuation that differs
from TEXT's. One OCR text alone misreads punctuation too often (a comma as a full stop,
a footnote mark as a comma), so with a single OCR text, read the list as candidates.

Words are normalized as in text_compare.py; hyphens inside words are dropped.

usage: python3 -I tools/punct_check.py TEXT.txt --ocr OCR.txt:START:END [--ocr ...]
           [--other B.txt] [--snippets]
--other shows another transcription's punctuation at each reported place (when its words
match there), to help decide. --snippets adds each OCR text's own words at the place.
Standard library only.
"""
import re, sys, unicodedata
from collections import defaultdict

args = sys.argv[1:]
specs = []
while "--ocr" in args:
    k = args.index("--ocr"); specs.append(args[k + 1]); del args[k:k + 2]
snippets = "--snippets" in args
args = [a for a in args if a != "--snippets"]
other = None
if "--other" in args:
    k = args.index("--other"); other = args[k + 1]; del args[k:k + 2]
if len(args) != 1 or not specs:
    sys.exit(__doc__)


def norm(w):
    w = w.lower().replace("æ", "ae").replace("œ", "oe").replace("’", "'").replace("‘", "'")
    w = "".join(c for c in unicodedata.normalize("NFKD", w) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9']", "", w).strip("'")


def stream(s):
    """[word, punctuation after it, offset in s] for each word of s (s already prepared)."""
    out = []
    for m in re.finditer(r"[^\W\d_](?:[\w'’-]*\w)?|[,;:.?!—–]", s):
        t = m.group()
        if t in ",;:.?!—–":
            if out:
                out[-1][1] += "—" if t == "–" else t
        elif n := norm(t.replace("-", "")):
            out.append([n, "", m.start()])
    return out


def prepare(s):
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)          # hyphenation at line ends
    return re.sub(r"\s+", " ", s.replace("--", "—").replace(" - ", " — "))


def places(st, raw=""):
    """(word before, word, next word) -> (punctuation between word and next word, raw
    text around it, the 8 words around it), for keys that occur once."""
    seen = defaultdict(list)
    for i in range(1, len(st) - 1):
        seen[(st[i - 1][0], st[i][0], st[i + 1][0])].append(
            (st[i][1], raw[max(0, st[i - 1][2] - 40):st[i + 1][2] + 30] if raw else "",
             [t[0] for t in st[max(0, i - 3):i + 5]]))
    return {k: v[0] for k, v in seen.items() if len(v) == 1}


def agree(a, b):
    """Words in the same position of two 8-word windows (aligned at the boundary)."""
    return sum(x == y for x, y in zip(a, b))


ocrs = []
for spec in specs:
    path, start, end = spec.rsplit(":", 2)
    lines = open(path, encoding="utf-8").read().split("\n")[int(start) - 1:int(end)]
    raw = prepare("\n".join(lines))
    ocrs.append(places(stream(raw), raw))
others = {}
if other:
    for block in open(other, encoding="utf-8").read().strip().split("\n\n"):
        if "\n" in block:
            h, b = block.split("\n", 1)
            others[h.rstrip(".")] = places(stream(prepare(b)))


def show(p):
    return p if p else "∅"


print("| Section | Place | Text | OCR | Other |")
print("|---|---|---|---|---|")
checked = n = 0
kinds = defaultdict(int)
text_keys = defaultdict(int)
for block in open(args[0], encoding="utf-8").read().strip().split("\n\n"):
    if "\n" in block:
        for line in block.split("\n")[1:]:
            st = stream(prepare(line))
            for i in range(1, len(st) - 1):
                text_keys[(st[i - 1][0], st[i][0], st[i + 1][0])] += 1
for block in open(args[0], encoding="utf-8").read().strip().split("\n\n"):
    if "\n" not in block:
        continue                                          # title section
    head, body = block.split("\n", 1)
    for line in body.split("\n"):                         # punctuation at a line end isn't compared
        st = stream(prepare(line))
        for i in range(1, len(st) - 1):
            key = (st[i - 1][0], st[i][0], st[i + 1][0])
            if text_keys[key] != 1:
                continue
            window = [t[0] for t in st[max(0, i - 3):i + 5]]
            if i < 3:
                continue                                  # too close to the line start to verify
            found = [o[key] for o in ocrs if key in o and agree(o[key][2], window) >= 6]
            readings = [r for r, _, _ in found]
            if not readings:
                continue
            checked += 1
            p = st[i][1]
            if all(r == readings[0] for r in readings) and readings[0] != p:
                n += 1
                kinds[(show(p), show(readings[0]))] += 1
                ob = others.get(head.rstrip("."), {}).get(key, (None,))[0]
                ctx = " ".join(t[0] for t in st[max(0, i - 3):i]) + f" {st[i][0]} | {st[i + 1][0]} " + \
                      " ".join(t[0] for t in st[i + 2:i + 4])
                print(f"| {head.rstrip('.')} | {ctx} | {show(p)} | {show(readings[0])} | "
                      f"{'' if ob is None else show(ob)} |"
                      + ("".join(f" `{snip}` |" for _, snip, _ in found) if snippets else ""))
print(f"\n{checked} boundaries compared with the OCR; {n} differ from it in every OCR text that has them")
print("most common (text → OCR):", ", ".join(f"{a} → {b} {c}" for (a, b), c in sorted(kinds.items(), key=lambda x: -x[1])[:12]))
