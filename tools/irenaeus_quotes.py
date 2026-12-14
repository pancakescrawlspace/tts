#!/usr/bin/env python3
"""Mark the quotations in the reading text of the Demonstration: "«" where a
quotation starts and "»" where it ends. speech_prep.py uses the marks to put a
pause where a quotation ends, which a listener can't otherwise hear.

Robinson prints the Scripture he quotes in italics, and both transcriptions keep
them (Pearse <I>, CCEL <i>). Each transcription's italics are carried over to the
words of the reading text by aligning the words (difflib); a word is italic if
either transcription has it in italics. (They agree on 99.86% of the words; where
they don't, one of them has dropped the italics of a quotation.)

A quotation is a run of italic words, where runs separated by at most GAP roman
words ("For I desire mercy, He saith, and not sacrifice") or by a translator's
insertion in brackets count as one, and which is at least MIN_WORDS words long.
Shorter runs are single words cited from a quotation ("for the star appeared"),
not passages, and get no marks. The marks go around whole words with their
punctuation: «Blessed is ... ungodly:» that is, ...

Standard library only. Removing « and » gives back the reading text exactly.

usage: python3 -I tools/irenaeus_quotes.py READING.txt PEARSE.html CCEL.html OUT.marked.txt
"""
import difflib, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from irenaeus_extract import extract

GAP, MIN_WORDS = 2, 4
reading, pearse_html, ccel_html, dst = sys.argv[1:5]


def norm(w):
    w = w.lower().replace("æ", "ae").replace("’", "'").replace("‘", "'")
    return re.sub(r"[^a-z0-9']", "", w.replace("-", "")).strip("'")


def tokens(s):
    """(word, start, end) per word of s, split at spaces and dashes."""
    return [(n, m.start(), m.end()) for m in re.finditer(r"[^\s—]+", s) if (n := norm(m.group()))]


def italic_tokens(s):
    """(word, italic) per word of a text with \\x01/\\x02 around italic passages."""
    chars, flags, on = [], [], False
    for ch in s:
        if ch in "\x01\x02":
            on = ch == "\x01"
            continue
        chars.append(ch); flags.append(on)
    clean = "".join(chars)
    out = []
    for w, a, b in tokens(clean):
        k = next((i for i in range(a, b) if clean[i].isalpha()), a)
        out.append((w, flags[k]))
    return out


blocks = open(reading, encoding="utf-8").read().strip().split("\n\n")
sources = [extract(k, open(f, encoding="utf-8").read(), italics=True)
           for k, f in (("pearse", pearse_html), ("ccel", ccel_html))]
out, n_quotes, n_words, n_mid = [blocks[0]], 0, 0, 0
for c, block in enumerate(blocks[1:]):
    head, body = block.split("\n", 1)
    toks = tokens(body)
    words = [w for w, _, _ in toks]
    italic = [False] * len(toks)
    for src in sources:
        st = italic_tokens(src[c][1])
        sm = difflib.SequenceMatcher(None, [w for w, _ in st], words, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                for d in range(i2 - i1):
                    italic[j1 + d] |= st[i1 + d][1]
    # runs of italic words, joined across short roman gaps and bracketed insertions
    runs, j = [], 0
    while j < len(toks):
        if not italic[j]:
            j += 1
            continue
        k = j
        while k < len(toks) and italic[k]:
            k += 1
        if runs:
            gap = body[toks[runs[-1][1] - 1][2]:toks[j][1]]
            gap_words = j - runs[-1][1]
            if gap_words <= GAP or re.fullmatch(r"[\s,;:]*\([^()]*\)[\s,;:]*", gap):
                runs[-1][1] = k
                j = k
                continue
        runs.append([j, k])
        j = k
    runs = [r for r in runs if r[1] - r[0] >= MIN_WORDS]
    s, pos = [], 0
    for a, b in runs:
        s += [body[pos:toks[a][1]], "«", body[toks[a][1]:toks[b - 1][2]], "»"]
        pos = toks[b - 1][2]
        n_quotes += 1
        n_words += b - a
        if b < len(toks) and not re.search(r"[.?!][\"')]*$", body[toks[b - 1][1]:toks[b - 1][2]]):
            n_mid += 1
    out.append(head + "\n" + "".join(s) + body[pos:])
Path(dst).write_text("\n\n".join(out) + "\n", encoding="utf-8")
if Path(dst).read_text(encoding="utf-8").replace("«", "").replace("»", "") != Path(reading).read_text(encoding="utf-8"):
    sys.exit("marked text doesn't strip back to the reading text")
print(f"{n_quotes} quotations, {n_words} words; {n_mid} end in the middle of a sentence")
