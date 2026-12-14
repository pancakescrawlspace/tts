#!/usr/bin/env python3
"""Compare two transcriptions of the same chaptered text word by word, and let the
OCR text of a scan of the printed book vote on each difference.

A and B are files from irenaeus_extract.py ("Chapter N." blocks). OCR is a plain
OCR text of the book (archive.org's _djvu.txt); only the lines from START_LINE to
END_LINE are used, which should hold the main text. The OCR text still has its
running heads, footnotes and margin references, and plenty of OCR errors, so it
can't be compared word by word. Instead, for each difference, each side's reading
is searched for in the OCR text together with the two words on either side of it
(then one, then none, until exactly one of the two readings is found).

Words are compared in lowercase, without punctuation or hyphens ("first-born" =
"firstborn", which also undoes hyphenation at OCR line ends), with "æ" as "ae".
Punctuation differences are therefore not reported.

Verdicts: "A" or "B" when only that reading is found in the OCR text; "both" or
"neither" otherwise, to be settled by looking at the scan. "spelling" when the two
readings differ only in British/American spelling (labour/labor), which doesn't
change the pronunciation.

With --merge, also writes a merged text: A's text, with B's reading wherever the
verdict is "B". A difference judged "both" or "neither" must be settled in the
DECISIONS file (tab-separated: chapter, A's reading as in the table, then "A", "B"
or the literal text to use); a decision there also overrides the verdict. The
merge stops if any difference is left unsettled, or if a decision matches nothing.

usage: python3 -I tools/irenaeus_compare.py A.txt B.txt OCR.txt START_LINE END_LINE
           [--merge OUT.txt --decisions DECISIONS.tsv]
"""
import difflib, re, sys

args = sys.argv[1:]
merge_out = decisions_file = None
if "--merge" in args:
    k = args.index("--merge"); merge_out = args[k + 1]; del args[k:k + 2]
if "--decisions" in args:
    k = args.index("--decisions"); decisions_file = args[k + 1]; del args[k:k + 2]
a_file, b_file, ocr_file = args[0:3]
start, end = int(args[3]), int(args[4])
decisions = {}
if decisions_file:
    for line in open(decisions_file, encoding="utf-8"):
        if line.strip() and not line.startswith("#"):
            ch, reading, choice = line.rstrip("\n").split("\t")
            decisions[(int(ch), reading)] = choice
used = set()


def norm(w):
    w = w.lower().replace("æ", "ae").replace("’", "'").replace("‘", "'")
    return re.sub(r"[^a-z0-9']", "", w).strip("'")


def tokens(s):
    """(word, start, end) for each word of s: split at spaces and dashes."""
    return [(n, m.start(), m.end()) for m in re.finditer(r"[^\s—]+", s)
            if (n := norm(m.group().replace("-", "")))]


def words(s):
    return [w for w, _, _ in tokens(s)]


def chapters(f):
    blocks = open(f).read().strip().split("\n\n")
    return [b.split("\n", 1)[1] for b in blocks]


ocr_lines = open(ocr_file, encoding="utf-8").read().split("\n")[start - 1:end]
ocr = re.sub(r"-\s*\n\s*", "", "\n".join(ocr_lines))      # rejoin hyphenated words
OCR = " " + " ".join(words(ocr)) + " "


def found(ws):
    return f" {' '.join(ws)} " in OCR


def spelling(x, y):
    """True when x and y differ only by British/American spelling."""
    def us(ws):
        return [re.sub(r"our(s|ed|able)?$", r"or\1", w).replace("instalment", "installment")
                for w in ws]
    return x != y and us(x) == us(y)


def verdict(L, x, y, R):
    if spelling(x, y):
        return "spelling"
    for k in (2, 1, 0):
        l, r = L[len(L) - k:] if k else [], R[:k]
        fx, fy = found(l + x + r), found(l + y + r)
        if fx != fy:
            return "A" if fx else "B"
    return "both" if fx else "neither"


A, B = chapters(a_file), chapters(b_file)
counts, merged, unsettled = {}, [], []
print("| Ch. | Context | A | B | OCR verdict |")
print("|---|---|---|---|---|")
for n, (ta, tb) in enumerate(zip(A, B), 1):
    ka, kb = tokens(ta), tokens(tb)
    wa, wb = [w for w, _, _ in ka], [w for w, _, _ in kb]
    out, pos = [], 0                               # merged text of this chapter
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        x, y = wa[i1:i2], wb[j1:j2]
        L, R = wa[max(0, i1 - 2):i1], wa[i2:i2 + 2]
        v = verdict(L, x, y, R)
        counts[v] = counts.get(v, 0) + 1
        print(f"| {n} | {' '.join(L)} … {' '.join(R)} | {' '.join(x) or '–'} | {' '.join(y) or '–'} | {v} |")
        choice = decisions.get((n, " ".join(x)))
        if choice is not None:
            used.add((n, " ".join(x)))
        elif v in ("B",):
            choice = "B"
        elif v in ("A", "spelling"):
            choice = "A"
        else:
            unsettled.append(f"{n}\t{' '.join(x)}\t({v}: B has '{' '.join(y)}')")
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
    merged.append(f"Chapter {n}.\n" + re.sub(r" +", " ", "".join(out) + ta[pos:]).strip())
print()
print("totals:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
if merge_out:
    if unused := set(decisions) - used:
        sys.exit(f"decisions that match no difference: {sorted(unused)}")
    if unsettled:
        sys.exit("unsettled differences, add them to the decisions file:\n" + "\n".join(unsettled))
    open(merge_out, "w").write("\n\n".join(merged) + "\n")
    print(f"merged text written to {merge_out}", file=sys.stderr)
