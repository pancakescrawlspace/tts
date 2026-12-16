#!/usr/bin/env python3
"""Compare two transcriptions of the same text word by word, and let the OCR of one or
more scans of the printed book vote on each difference. The general form of
irenaeus_compare.py (which stays as it was, for the Demonstration).

A and B are reading texts in the usual layout (fathers_extract.py): sections separated
by blank lines, each starting with a heading line. The sections must have the same
headings in the same order. Within a section, line breaks count as spaces.

--ocr FILE:START:END (repeatable) is a plain OCR text of a scan (archive.org's
_djvu.txt), of which lines START to END hold the text. OCR still has running heads,
footnotes, margin references and OCR errors, so it can't be compared word by word.
Instead, for each difference, each side's reading is searched for in the OCR texts
together with the two words on either side of it (then one, then none, until exactly
one of the two readings is found). With two scans of the same printing, a reading the
OCR got wrong in one is usually right in the other.

Words are compared in lowercase, without punctuation, brackets or hyphens
("first-born" = "firstborn", which also undoes hyphenation at OCR line ends), with
"æ" as "ae", "œ" as "oe", and accents dropped ("Eloë" = "eloe"). Punctuation differences are therefore not reported.

Verdicts: "A" or "B" when only that reading is found in the OCR; "both" or "neither"
otherwise, to be settled by looking at the scan. The table adds how much context the
verdict rests on: "A 2" is the reading with two words on either side, "A 0" the bare
reading. A verdict is only applied when the phrase that was found has at least 4
words; a shorter one may occur anywhere in the book, so it is marked "weak" and needs
a decision like "both". (Without this, "as, for example (in English), The Lord" lost to
New Advent's "as, for example, The Lord": the OCR read "Enghsh^" and "English ?",
and "example the" occurs elsewhere.)
"spelling" when the readings differ only in British/American spelling (labour/labor),
which doesn't change the pronunciation. "modernized" when B is A with its archaic
forms modernized (thou, thee, thy, ye -> you, your; hath -> has; knoweth -> knows;
spake -> spoke; unto -> to; "thou" left out), as New Advent does throughout: A, the
printed form, is kept.

With --merge, also writes a merged text: A's text, with B's reading wherever the
verdict is "B". A difference judged "both" or "neither" must be settled in the
DECISIONS file (tab-separated: section heading without its full stop, e.g. "Chapter 12"
or "Preface", A's reading as in the table, "–" when A has none, then "A", "B" or the
literal text to use); a decision there also overrides the verdict. --prefix "Book 2, "
lets one file serve several books: only its lines whose section starts with the prefix
are used, and the prefix is taken off. The merge stops if any difference is left
unsettled, or if a decision matches nothing.

usage: python3 -I tools/text_compare.py A.txt B.txt --ocr OCR.txt:START:END [--ocr ...]
           [--merge OUT.txt --decisions DECISIONS.tsv [--prefix "Book 2, "]]
Standard library only.
"""
import difflib, re, sys, unicodedata

args = sys.argv[1:]
merge_out = decisions_file = None
ocr_specs = []
while "--ocr" in args:
    k = args.index("--ocr"); ocr_specs.append(args[k + 1]); del args[k:k + 2]
if "--merge" in args:
    k = args.index("--merge"); merge_out = args[k + 1]; del args[k:k + 2]
if "--decisions" in args:
    k = args.index("--decisions"); decisions_file = args[k + 1]; del args[k:k + 2]
prefix = ""
if "--prefix" in args:
    k = args.index("--prefix"); prefix = args[k + 1]; del args[k:k + 2]
if len(args) != 2 or not ocr_specs:
    sys.exit(__doc__)
a_file, b_file = args
decisions = {}
if decisions_file:
    for line in open(decisions_file, encoding="utf-8"):
        if line.strip() and not line.startswith("#"):
            sec, reading, choice = line.rstrip("\n").split("\t")
            if sec.startswith(prefix):
                decisions[(sec[len(prefix):], "" if reading == "–" else reading)] = choice
used = set()


def norm(w):
    w = w.lower().replace("æ", "ae").replace("œ", "oe").replace("’", "'").replace("‘", "'")
    w = "".join(c for c in unicodedata.normalize("NFKD", w) if not unicodedata.combining(c))   # ë -> e
    return re.sub(r"[^a-z0-9']", "", w).strip("'")


def tokens(s):
    """(word, start, end) for each word of s: split at spaces and dashes."""
    return [(n, m.start(), m.end()) for m in re.finditer(r"[^\s—–]+", s)
            if (n := norm(m.group().replace("-", "")))]


def words(s):
    return [w for w, _, _ in tokens(s)]


def sections(f):
    blocks = open(f, encoding="utf-8").read().strip().split("\n\n")
    return [(b.split("\n", 1)[0].rstrip("."), b.split("\n", 1)[1]) for b in blocks]


OCR = ""
for spec in ocr_specs:
    path, start, end = spec.rsplit(":", 2)
    lines = open(path, encoding="utf-8").read().split("\n")[int(start) - 1:int(end)]
    text = re.sub(r"-\s*\n\s*", "", "\n".join(lines))         # rejoin hyphenated words
    OCR += " | " + " ".join(words(text)) + " | "               # | : no match across scans


def found(ws):
    return f" {' '.join(ws)} " in OCR


def spelling(x, y):
    """True when x and y differ only by British/American spelling."""
    def us(ws):
        return [re.sub(r"our(s|ed|able|ing)?$", r"or\1", w).replace("instalment", "installment")
                for w in ws]
    return x != y and us(x) == us(y)


ARCHAIC = {"thou": "you", "thee": "you", "ye": "you", "thy": "your", "thine": "your",
           "hath": "has", "doth": "does", "hast": "have", "art": "are", "wilt": "will",
           "shalt": "shall", "didst": "did", "dost": "do", "spake": "spoke", "unto": "to",
           "saith": "says", "wast": "were", "canst": "can", "couldst": "could", "wouldst": "would",
           "shouldst": "should", "mayest": "may", "knewest": "knew", "hadst": "had"}


def verb(a, b):
    """True when a is an archaic -eth/-est form of b: knoweth knows, sitteth sits,
    justifieth justifies, seest see, persecutest persecute."""
    if not a.endswith(("eth", "est")):
        return False
    base = a[:-3]
    return b in {base, base + "e", base + "s", base + "es", base[:-1] + "s"}


def modernized(x, y):
    """True when y is x with its archaic forms modernized (and "thou" perhaps dropped)."""
    old = [w for w in x if not (w == "thou" and len(x) > len(y))]
    if len(old) != len(y) or not any(w in ARCHAIC or re.search(r"(eth|est)$", w) for w in x):
        return False
    return all(ARCHAIC.get(a) == b or a == b or verb(a, b) for a, b in zip(old, y))


def verdict(L, x, y, R):
    if spelling(x, y):
        return "spelling"
    if modernized(x, y):
        return "modernized"
    for k in (2, 1, 0):
        l, r = L[len(L) - k:] if k else [], R[:k]
        fx, fy = found(l + x + r), found(l + y + r)
        if fx != fy:
            n = len(l) + len(x if fx else y) + len(r)          # words in the phrase found
            return f"{'A' if fx else 'B'} {k}" + ("" if n >= 4 else " weak")
    return "both" if fx else "neither"


A, B = sections(a_file), sections(b_file)
if [h for h, _ in A] != [h for h, _ in B]:
    sys.exit(f"the sections differ: {[h for h, _ in A][:5]}… against {[h for h, _ in B][:5]}…")
counts, merged, unsettled = {}, [], []
print("| Section | Context | A | B | OCR verdict |")
print("|---|---|---|---|---|")
for (sec, ta), (_, tb) in zip(A, B):
    ka, kb = tokens(ta), tokens(tb)
    wa, wb = [w for w, _, _ in ka], [w for w, _, _ in kb]
    out, pos = [], 0                               # merged text of this section
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        x, y = wa[i1:i2], wb[j1:j2]
        L, R = wa[max(0, i1 - 2):i1], wa[i2:i2 + 2]
        v = verdict(L, x, y, R)
        counts[v] = counts.get(v, 0) + 1
        print(f"| {sec} | {' '.join(L)} … {' '.join(R)} | {' '.join(x) or '–'} | {' '.join(y) or '–'} | {v} |")
        choice = decisions.get((sec, " ".join(x)))
        if choice is not None:
            used.add((sec, " ".join(x)))
        elif v.startswith("B") and not v.endswith("weak"):
            choice = "B"
        elif v.startswith("A") and not v.endswith("weak") or v in ("spelling", "modernized"):
            choice = "A"
        else:
            unsettled.append(f"{sec}\t{' '.join(x)}\t({v}: B has '{' '.join(y)}')")
            continue
        if choice == "A":
            continue
        new = tb[kb[j1][1]:kb[j2 - 1][2]] if choice == "B" and j2 > j1 else ("" if choice == "B" else choice)
        if i2 > i1:                                # replace A's words i1..i2 (with their punctuation)
            a0, a1 = ka[i1][1], ka[i2 - 1][2]
            if not new:                            # deletion: take the following space too
                a1 = ka[i2][1] if i2 < len(ka) else len(ta)
        else:                                      # insertion before A's word i1
            a0 = a1 = ka[i1][1] if i1 < len(ka) else len(ta)
            new = new + " " if i1 < len(ka) else " " + new
        out += [ta[pos:a0], new]
        pos = a1
    merged.append(f"{sec}.\n" + re.sub(r" +", " ", "".join(out) + ta[pos:]).strip())
print()
print("totals:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
if merge_out:
    if unused := set(decisions) - used:
        sys.exit(f"decisions that match no difference: {sorted(unused)}")
    if unsettled:
        sys.exit(f"{len(unsettled)} unsettled differences, add them to the decisions file:\n" + "\n".join(unsettled))
    open(merge_out, "w", encoding="utf-8").write("\n\n".join(merged) + "\n")
    print(f"merged text written to {merge_out}", file=sys.stderr)
