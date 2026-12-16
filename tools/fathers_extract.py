#!/usr/bin/env python3
"""Extract one book of a work in the Ante-Nicene or Nicene Fathers series from a
transcription, in the reading-text layout the other tools read: sections separated by
blank lines, each starting with a heading line ("Preface." or "Chapter 12."), then one
line per paragraph. A chapter title printed under the heading becomes the section's
first line. Footnotes, margin references and paragraph numbers are left out; the words
and punctuation are kept as printed.

Sources (KIND):
  wikisource  the raw wikitext of a Wikisource page holding the whole book
              (index.php?title=...&action=raw). Headings ==Preface== and ==Chapter IV==;
              the title is the bold line after a chapter heading. Dropped: <ref> notes
              (both the notes and the group=b Scripture references), {{anchor+}}
              paragraph numbers, everything from the first {{smallrefs}} on (the note
              lists and the notes for Wikisource readers). {{Greek}}, {{Hebrew}},
              {{small-caps}}: their text. {{ppoem}}: the verse lines joined into one
              paragraph. An unknown template stops the extraction.
  newadvent   New Advent pages (newadvent.org/fathers/), one per preface or chapter,
              given in order. Heading from <h1> ("Against Heresies (Book I, Chapter 1)"),
              title from <span class="h1a">, paragraphs from <p>. Dropped: the
              Scripture references (<span class="stiki">), the advert, links (their
              text is kept). <q> quotations get curly quotation marks.

usage: python3 -I tools/fathers_extract.py wikisource BOOK.wikitext OUT.txt
       python3 -I tools/fathers_extract.py newadvent OUT.txt PAGE.htm [PAGE.htm ...]
Standard library only.
"""
import html, re, sys

ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def roman(s):
    n = 0
    for a, b in zip(s, s[1:] + " "):
        n += -ROMAN[a] if ROMAN.get(b, 0) > ROMAN[a] else ROMAN[a]
    return n


def heading(name):
    """'Preface' -> 'Preface.'; 'Chapter IV' or 'Chapter 4' -> 'Chapter 4.'"""
    m = re.fullmatch(r"(Chapter|Book|Part) ([IVXLC]+|\d+)", name.strip())
    if m:
        num = m.group(2)
        return f"{m.group(1)} {int(num) if num.isdigit() else roman(num)}."
    if name.strip() in ("Preface", "Conclusion", "Introduction", "Prologue", "Epilogue"):
        return name.strip() + "."
    sys.exit(f"unknown heading: {name!r}")


def tidy(s):
    s = html.unescape(s).replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- wikisource
def template(m):
    name, _, rest = m.group(1).partition("|")
    name = name.strip()
    args = rest.split("|") if rest else []
    if name in ("anchor+", "header", "smallrefs", "fine", "plainlist"):
        return ""
    if name in ("Greek", "Hebrew", "small-caps", "sc", "lang"):
        return args[-1]
    if name == "tooltip":
        return args[0]
    if name == "ppoem":
        return " ".join(line.strip() for line in rest.split("\n") if line.strip())
    sys.exit(f"unknown template {{{{{name}}}}}: {m.group(0)[:120]!r}")


def wikisource(src):
    s = open(src, encoding="utf-8").read()
    s = s[:s.index("{{smallrefs")] if "{{smallrefs" in s else s
    s = re.sub(r"<ref[^>]*/>", "", s)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    if "<ref" in s:
        sys.exit("a <ref> was left over")
    s = re.sub(r"\{\{anchor\+\|[^{}]*\}\}\.\s*", "", s)         # paragraph number "1. "
    while True:                                                 # innermost templates first
        s2 = re.sub(r"\{\{([^{}]*)\}\}", template, s)
        if s2 == s:
            break
        s = s2
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)      # [[target|text]]
    s = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", s)            # [url text]
    s = s.replace("'''", "").replace("''", "")
    if re.search(r"<(?!/?(?:br|span|sup|sub|poem)\b)[a-z]", s):
        sys.exit("unexpected HTML tag: " + re.search(r"<[a-z][^>]*>", s).group(0))
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"</?(?:span|sup|sub|poem)[^>]*>", "", s)
    parts = re.split(r"^==([^=].*?)==\s*$", s, flags=re.M)
    if tidy(parts[0]):
        sys.exit(f"text before the first heading: {tidy(parts[0])[:120]!r}")
    out = []
    for name, body in zip(parts[1::2], parts[2::2]):
        paras = [re.sub(r"^\d+\.\s+", "", tidy(p)) for p in re.split(r"\n\s*\n", body)]   # "1. " in prefaces
        out.append([heading(name)] + [p for p in paras if p])
    return out


# ---------------------------------------------------------------- newadvent
def newadvent(pages):
    out = []
    for page in pages:
        s = open(page, encoding="utf-8").read()
        h1 = re.search(r"<h1>(.*?)</h1>", s).group(1)
        name = re.search(r"\((?:Book [IVXLC]+, )?([^)]*)\)", h1).group(1)
        body = s[s.index("</h1>"):s.index('<div class="pub">')]
        body = re.sub(r'<p><em><a href="https://gumroad.com[^"]*">.*?</a></em></p>', "", body, flags=re.S)
        body = re.sub(r'<span class="stiki"[^>]*>.*?</span>', "", body, flags=re.S)
        body = body.replace("<q>", "“").replace("</q>", "”")
        sec = [heading(name)]
        t = re.search(r'<span class="h1a">(.*?)</span>', body, re.S)
        if t:
            sec.append(tidy(re.sub(r"<[^>]+>", "", t.group(1))))
        for p in re.findall(r"<p>(.*?)</p>", body, re.S):
            p = tidy(re.sub(r"<[^>]+>", "", p))
            p = re.sub(r"^\d+\.\s+", "", p)                     # paragraph number
            if p:
                sec.append(p)
        out.append(sec)
    return out


kind, args = sys.argv[1], sys.argv[2:]
if kind == "wikisource":
    sections, dst = wikisource(args[0]), args[1]
elif kind == "newadvent":
    dst, sections = args[0], newadvent(args[1:])
else:
    sys.exit(__doc__)
open(dst, "w", encoding="utf-8").write("\n\n".join("\n".join(sec) for sec in sections) + "\n")
words = sum(len(" ".join(sec[1:]).split()) for sec in sections)
print(f"{dst}: {len(sections)} sections ({', '.join(sec[0].rstrip('.') for sec in sections[:2])}, …), "
      f"{sum(len(sec) - 1 for sec in sections)} lines, {words} words")
