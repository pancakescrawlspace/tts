#!/usr/bin/env python3
"""Extract Irenaeus, The Demonstration of the Apostolic Preaching (tr. J. Armitage
Robinson, 1920), chapters 1-100, from two independent web transcriptions:

  pearse  tertullian.org/fathers/irenaeus_02_proof.htm (Roger Pearse, 2003).
          Each chapter is a <P> starting "N. ", except that chapter 25 starts
          inside chapter 24's paragraph. Footnote links <A HREF="#n"><SUP>n</SUP></A>
          and page markers <A NAME="pNN"><SPAN CLASS=pb>|NN</SPAN></A> are dropped, and
          so are a few unlinked markers <SUP>n</SUP>.
  ccel    ccel.org/ccel/irenaeus/demonstr/demonstr, saved from a browser (the site
          refuses scripted downloads). 100 <p> in the book content, one per chapter,
          but only chapters 1, 62 and 100 carry their number. Footnote texts sit
          inline in <span class="mnote"> (with nested spans), page numbers in
          <span class="pb">: both dropped, with the footnote markers <sup class="Note">.
          Some margin references were moved inline as "(Acts vii. 3)", a scripRef
          link in parentheses: also dropped.

Writes plain text: blocks separated by blank lines, each "Chapter N." on one line
and the chapter's text on the next. No title block and no other clean-up: that
is done by irenaeus_prepare.py.

Standard library only.

usage: python3 -I tools/irenaeus_extract.py pearse|ccel PAGE.html OUT.txt
       (or import it and call extract(kind, html, italics=True))
"""
import html, re, sys


def plain(s):
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


def drop_spans(s, opener):
    """Remove every <span> that starts with opener, nested spans included."""
    while (i := s.find(opener)) >= 0:
        depth, j = 0, i
        for m in re.finditer(r"<span\b|</span>", s[i:]):
            depth += 1 if m.group(0) == "<span" else -1
            if depth == 0:
                j = i + m.end()
                break
        s = s[:i] + s[j:]
    return s


def extract(kind, raw, italics=False):
    """[(n, text)] for chapters 1-100. With italics, the text keeps "\x01" where an
    italic passage starts and "\x02" where it ends (Robinson prints Scripture in
    italics); irenaeus_quotes.py uses them."""
    if kind == "pearse":
        main = raw[raw.index("THE DEMONSTRATION OF THE APOSTOLIC PREACHING<BR>"):
                   raw.index("[Selected footnotes moved")]
        main = re.sub(r"<A NAME=\"p\d+\"><SPAN CLASS=pb>\|\d+</SPAN></A>", " ", main, flags=re.I)
        main = re.sub(r"<A HREF=\"#\d+\"><SUP>\d+</SUP></A>", "", main, flags=re.I)
        main = re.sub(r"<SUP>[^<]*</SUP>", "", main, flags=re.I)  # unlinked markers, empty ones
        if italics:
            main = re.sub(r"<I>", "\x01", main, flags=re.I)
            main = re.sub(r"</I>", "\x02", main, flags=re.I)
        paras = [plain(p) for p in re.findall(r"<P>(.*?)</P>", main, re.S | re.I)]
        text = "\n".join(p for p in paras if p)
        # Cut at "N. " for N = 1, 2, ... in turn: at a paragraph start, or after a
        # sentence end (chapter 25).
        starts = []
        for n in range(1, 101):
            m = re.compile(rf"(?:^|(?<=[.:;!?\x02] ))({n})\.\s+", re.M).search(text, starts[-1][1] if starts else 0)
            if not m:
                sys.exit(f"chapter {n} not found")
            starts.append((n, m.end(), m.start()))
        chapters = []
        for k, (n, body, _) in enumerate(starts):
            end = starts[k + 1][2] if k + 1 < len(starts) else len(text)
            chapters.append((n, re.sub(r"\s+", " ", text[body:end]).strip()))
    elif kind == "ccel":
        main = raw[raw.index('class="book-content"'):raw.index('class="footnotes"')]
        main = drop_spans(main, '<span class="mnote"')
        main = re.sub(r'<a class="scripRef"[^>]*>(.*?)</a>', "\u27e6\\1\u27e7", main, flags=re.S)
        main = re.sub(r"\s*\([^()]*\u27e6[^()]*\)", "", main)      # "(Acts vii. 3)": margin refs
        main = main.replace("\u27e6", "").replace("\u27e7", "")
        main = re.sub(r'<sup class="Note".*?</sup>', "", main, flags=re.S)
        main = re.sub(r'<span class="pb".*?</span>', " ", main, flags=re.S)
        if italics:
            main = main.replace("<i>", "\x01").replace("</i>", "\x02")
        paras = [plain(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", main, re.S)]
        paras = [p for p in paras if p.strip("\x01\x02 ")][:100]   # then 2 additional notes
        chapters = []
        for n, p in enumerate(paras, 1):
            m = re.match(r"(\d+)\.\s*", p)
            if m and int(m.group(1)) != n:
                sys.exit(f"paragraph {n} is numbered {m.group(1)}")
            chapters.append((n, p[m.end():] if m else p))
    else:
        sys.exit("kind must be pearse or ccel")
    if [n for n, _ in chapters] != list(range(1, 101)):
        sys.exit("chapters are not 1-100")
    return chapters


if __name__ == "__main__":
    kind, src, dst = sys.argv[1], sys.argv[2], sys.argv[3]
    chapters = extract(kind, open(src, encoding="utf-8").read())
    open(dst, "w").write("\n\n".join(f"Chapter {n}.\n{t}" for n, t in chapters) + "\n")
    words = sum(len(t.split()) for _, t in chapters)
    print(f"{kind}: {len(chapters)} chapters, {words} words")
