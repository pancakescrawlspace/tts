#!/usr/bin/env python3
"""Turn a marked reading text into a speech file (see speechfile.py): the text as the
TTS model is to read it, cut into one line per model call, each line tagged with the
pause that follows it.

MARKED is a reading text (title block, then blocks headed "Chapter N.", "Preface."...:
speechfile.HEADING) with "«" and "»" around quotations (irenaeus_quotes.py), or with
--curly-quotes a text that prints its quotations in “ ” (they become « »: they must
pair up in every line). A block's lines are paragraphs. With --titles, the line after
a "Chapter N." heading is the chapter's title, read after the heading with a heading's
pause (a preface has none).
The reading text itself stays as printed; every change made here is listed in
OUT.changes.tsv for review.

Text changes, in this order:
  rules     book-specific replacements from --rules (TSV: section heading, e.g.
            "Chapter 26" or "Title", old, new, reason). Each must occur exactly once
            in its section; rules for sections that aren't in MARKED are skipped.
            With --prefix "Book 2, " only rules for "Book 2, Chapter 26"... apply.
  greek     Greek alone in brackets is dropped ("the letter Eta (η)"); Greek left
            anywhere else stops the run: write a rule for it.
  letters   Æ æ Œ œ -> Ae ae Oe oe, and accents dropped ("Elōeim" -> "Eloeim").
  i.e.      "i. e." -> "that is"; "viz." -> "namely"; "St. " -> "Saint "; "etc." -> "et cetera".
  square    an editor's insertion keeps its words and loses its brackets:
            "under a pretence of [superior] knowledge".
  brackets  a translator's insertion keeps its words and loses its brackets:
            "the sun (is) thy name" -> "the sun is thy name". With --parens comma,
            an aside in parentheses is read between commas instead: "the
            inexperienced, ridiculous as the expression may seem, more true".
  dashes    a dash after a punctuation mark is dropped ("said:—Thou", "head;”—"); a pair of
            dashes within a sentence becomes a pair of commas; a single dash
            becomes a semicolon.
  colon     with --clause-colon semicolon|stop, a colon that doesn't introduce a
            quotation becomes a semicolon, or a full stop with a capital after it.
            (Default keep.)

Cuts, where a new line (model call) starts:
  - at every sentence end;
  - where a quotation ends in the middle of a sentence ("«...ungodly:» that is, ..."),
    if both sides are at least --min characters;
  - in a line still longer than --limit characters: at the strongest break that
    leaves both sides at least --min characters (a quotation's end, then ; or :,
    then a comma before a conjunction, then any comma, then a space), choosing the
    most even split, until every line fits.
A paragraph's last line ends with class "paragraph", a section's last line with "end".
A line that starts mid-sentence gets a capital first letter: without it, VoxCPM2
garbled such openings (docs/1clement-audiobook-dillon.md).

usage: python3 -I tools/speech_prep.py MARKED.txt OUT.speech.txt [--rules RULES.tsv]
           [--prefix "Book 2, "] [--limit 300] [--min 40] [--clause-colon keep|semicolon|stop]
           [--curly-quotes] [--titles] [--parens drop|comma]
"""
import argparse, re, sys, unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import speechfile

ap = argparse.ArgumentParser()
ap.add_argument("marked", type=Path)
ap.add_argument("out", type=Path)
ap.add_argument("--rules", type=Path)
ap.add_argument("--limit", type=int, default=300)
ap.add_argument("--min", type=int, default=40)
ap.add_argument("--clause-colon", choices=["keep", "semicolon", "stop"], default="keep")
ap.add_argument("--prefix", default="")
ap.add_argument("--curly-quotes", action="store_true")
ap.add_argument("--titles", action="store_true")
ap.add_argument("--parens", choices=["drop", "comma"], default="drop")
args = ap.parse_args()
GREEK = "[\u0370-\u03ff\u1f00-\u1fff]"

CONJ = set("""and but for or nor so yet that which who whom whose when where whereby wherefore
therefore because since as if though although while whereas lest until even namely saying
according""".split())
changes = []                                     # (section, rule, before, after)


def sub(sec, rule, pattern, repl, s):
    """re.sub that records every change it makes."""
    def f(m):
        new = m.expand(repl) if isinstance(repl, str) else repl(m)
        if new != m.group(0):
            ctx = s[max(0, m.start() - 35):m.start()] + "[" + m.group(0) + "]" + s[m.end():m.end() + 35]
            changes.append((sec, rule, ctx.replace("\t", " "), new))
        return new
    return re.sub(pattern, f, s)


def clean(s):
    """The text as spoken: without quotation marks « »."""
    return re.sub(r"\s+", " ", s.replace("«", "").replace("»", "")).strip()


def capital(s):
    """Capitalise the first letter, skipping opening quotes and brackets."""
    return re.sub(r"^([\"'(“‘]*)([a-z])", lambda m: m.group(1) + m.group(2).upper(), s)


# --- read and apply the rules ------------------------------------------------
blocks = args.marked.read_text(encoding="utf-8").strip().split("\n\n")
sections = []
for i, b in enumerate(blocks):
    first, _, rest = b.partition("\n")
    head, body = (first, rest) if speechfile.heading(first) and rest else (None, b)
    sections.append([speechfile.heading(head) if head else "Title", head, body])
names = {s[0] for s in sections}
if args.rules:
    for line in args.rules.read_text(encoding="utf-8").split("\n"):
        if not line.strip() or line.startswith("#"):
            continue
        name, old, new, _why = line.split("\t")
        if args.prefix:
            if not name.startswith(args.prefix):
                continue
            name = name[len(args.prefix):]
        if name not in names:
            continue
        sec = next(s for s in sections if s[0] == name)
        if sec[2].count(old) != 1:
            sys.exit(f"{name}: rule {old!r} occurs {sec[2].count(old)} times")
        i = sec[2].index(old)
        changes.append((name, "rules", sec[2][max(0, i - 35):i] + "[" + old + "]" + sec[2][i + len(old):i + len(old) + 35], new))
        sec[2] = sec[2].replace(old, new)

def plain(m):
    """Æ -> Ae, and a Latin letter without its accent."""
    c = {"Æ": "Ae", "æ": "ae", "Œ": "Oe", "œ": "oe"}.get(m.group(), m.group())
    return "".join(x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x))


def paragraph(name, s):
    """The general text changes, on one paragraph."""
    if args.curly_quotes:
        if s.count("“") != s.count("”"):
            sys.exit(f"{name}: “ and ” don't pair up in {s[:80]!r}...")
        s = s.replace("“", "«").replace("”", "»")
    s = sub(name, "greek", rf"\s*[(\[]\s*{GREEK}[^()\[\]a-zA-Z]*[)\]]", "", s)
    if re.search(GREEK, s):
        m = re.search(GREEK, s)
        sys.exit(f"{name}: Greek left in {s[max(0, m.start() - 40):m.end() + 40]!r}: write a rule for it")
    s = sub(name, "letters", r"[ÆæŒœ]|[À-ÖØ-öø-ž]", plain, s)
    s = sub(name, "i.e.", r"\bi\. ?e\.", "that is", s)
    s = sub(name, "viz.", r"\bviz\.", "namely", s)
    s = sub(name, "St.", r"\bSt\. (?=[A-Z])", "Saint ", s)
    s = sub(name, "etc.", r"\betc\.", "et cetera", s)
    s = sub(name, "square", r"\[([^\[\]]*)\]", r"\1", s)
    while re.search(r"\([^()]*\)", s):                    # innermost first
        if args.parens == "drop":
            s = sub(name, "brackets", r"\(([^()]*)\)", r"\1", s)
        else:
            s = sub(name, "brackets", r"\s*\(([^()]*)\)", r", \1,", s)
    if args.parens == "comma":                             # commas next to other marks
        s = sub(name, "brackets", r",(\s*[,;:.?!»])", r"\1", s)
        s = sub(name, "brackets", r"([,;:.?!«]\s*), *", r"\1", s)
        s = sub(name, "brackets", r"^\s*,\s*", "", s)
    s = sub(name, "dashes", r"([,;:!?.][»’]*)\s*—\s*", r"\1 ", s)
    s = sub(name, "dashes", r"\s*—\s*([^—.?!]{1,200}?)\s*—\s*", r", \1, ", s)
    s = sub(name, "dashes", r"\s*—\s*", "; ", s)
    if args.clause_colon == "semicolon":
        s = sub(name, "colon", r":(?!»)(?!\s*«)", ";", s)
    elif args.clause_colon == "stop":
        s = sub(name, "colon", r":(?!»)(?!\s*«)(\s*[\"'(“‘]*)([a-z]?)",
                lambda m: "." + m.group(1) + m.group(2).upper(), s)
    return re.sub(r"\s+", " ", s).strip()


for sec in sections:
    sec[2] = "\n".join(paragraph(sec[0], p) for p in sec[2].split("\n") if p.strip())


# --- cut into lines -------------------------------------------------------------
def sentences(s):
    """Split at . ? ! followed by a space and a capital; not after an initial ("J.")."""
    out, start = [], 0
    for m in re.finditer(r"[.?!][»\"')’”]*(?=\s+[«\"'(“‘]*[A-Z])", s):
        if re.search(r"(?:^|\s)[A-Z]\.$", s[start:m.end()]):
            continue
        out.append(s[start:m.end()].strip()); start = m.end()
    return out + [s[start:].strip()] if s[start:].strip() else out


def cut_points(s):
    """(position, priority, class) for every space in s where a line could start."""
    out = []
    for m in re.finditer(r"\s+", s):
        left = s[:m.start()]
        right = s[m.end():]
        if re.search(r"»[,;:]?$", left) and right:
            out.append((m.start(), 1, "quote"))
        elif re.search(r"[;:]$", left):
            out.append((m.start(), 2, "clause"))
        elif left.endswith(","):
            w = re.match(r"[«\"'(“‘]*([A-Za-z]+)", right)
            out.append((m.start(), 3 if w and w.group(1).lower() in CONJ else 4, "comma"))
        else:
            out.append((m.start(), 9, "word"))
    return out


def split_long(s, cls_end):
    """Pieces of s (with the class that follows each), all within --limit if possible."""
    if len(clean(s)) <= args.limit:
        return [(s, cls_end)]
    best = None
    for prio in sorted({p for _, p, _ in cut_points(s)}):
        options = [(pos, c) for pos, p, c in cut_points(s) if p == prio
                   and len(clean(s[:pos])) >= args.min and len(clean(s[pos:])) >= args.min]
        if options:
            best = min(options, key=lambda o: max(len(clean(s[:o[0]])), len(clean(s[o[0]:]))))
            break
    if not best:
        return [(s, cls_end)]
    pos, c = best
    return split_long(s[:pos], c) + split_long(s[pos:].strip(), cls_end)


out_sections, stats = [], Counter()
for name, head, body in sections:
    lines = [(head, "heading")] if head else []
    paras = body.split("\n")
    if head and head.startswith("Chapter ") and args.titles and len(paras) > 1:
        lines += split_long(paras.pop(0), "heading")
        stats["titles"] += 1
    for para in paras:
        for sent in sentences(para):
            pieces, rest = [], sent                  # cut at quotation ends first
            for pos, p, c in cut_points(sent):
                if c != "quote":
                    continue
                done = len(sent) - len(rest)
                if pos > done and len(clean(sent[done:pos])) >= args.min and len(clean(sent[pos:])) >= args.min:
                    pieces.append((sent[done:pos], "quote"))
                    rest = sent[pos:].strip()
            pieces.append((rest, "sentence"))
            for piece, cls in pieces:
                lines += split_long(piece.strip(), cls)
        lines[-1] = (lines[-1][0], "paragraph")
    lines[-1] = (lines[-1][0], "end")
    final, prev = [], None
    for text, cls in lines:
        t = clean(text)
        if prev in speechfile.MID:
            t = capital(t)
            stats["starts mid-sentence"] += 1
        final.append((t, cls))
        stats[cls] += 1
        prev = cls
    out_sections.append(final)

speechfile.write(args.out, out_sections)
chg = args.out.with_name(args.out.name.replace(".speech.txt", "") + ".changes.tsv")
chg.write_text("section\trule\tbefore (changed part in brackets)\tafter\n" +
               "".join("\t".join(c) + "\n" for c in changes), encoding="utf-8")
lens = sorted(len(t) for sec in out_sections for t, c in sec if c != "heading")
print(f"{len(out_sections)} sections, {sum(len(s) for s in out_sections)} lines; "
      f"line length median {lens[len(lens) // 2]}, max {lens[-1]} characters")
print("line ends:", ", ".join(f"{c} {stats[c]}" for c in speechfile.CLASSES if stats[c]),
      f"| starting mid-sentence: {stats['starts mid-sentence']}" + (f" | titles: {stats['titles']}" if args.titles else ""))
print("text changes:", ", ".join(f"{k} {v}" for k, v in Counter(c[1] for c in changes).items()) or "none",
      f"(listed in {chg})")
long = [t for sec in out_sections for t, c in sec if len(t) > args.limit]
if long:
    print(f"{len(long)} lines still over {args.limit} characters (no break found)")
