# Irenaeus, *The Demonstration of the Apostolic Preaching*: audiobook log

**Request (2026-12-14):** download "On the Apostolic Preaching" by St Irenaeus and get it ready
to become an audiobook. The GPU is busy with text-to-video work, so only steps without a
heavy GPU load were done. Rendering, checking and encoding are still to do
([below](#still-to-do-needs-the-gpu)).

## Which translation

- **"On the Apostolic Preaching" is the title of John Behr's translation** (St Vladimir's
  Seminary Press, Popular Patristics 17, 1997). It's under copyright. archive.org has it only
  in its lending library (`onapostolicpreac0000iren`), so it wasn't used.
- **Used instead: J. Armitage Robinson, *St Irenaeus: The Demonstration of the Apostolic
  Preaching*** (SPCK, London, 1920), translated from the Armenian. It's in the public domain
  (published 1920; Robinson died in 1933). It's the same work: the *Epideixis*, which survives
  only in Armenian and was found in 1904. Robinson's chapters 1–100 are the ones every later
  translation uses.
- Joseph P. Smith's *Proof of the Apostolic Preaching* (Ancient Christian Writers 16, 1952)
  is still under copyright too.
- **Already on this Mac** (found while searching): `~/Documents/Irenaeus-Apostolic-Preaching.pdf`
  (a Google Books scan of the 1920 Robinson edition, 187 pages; the same file is also in
  `~/Downloads`) and `~/Documents/irenaeus-proof-of-apostolic-preaching.pdf` (a SermonIndex
  PDF of Roger Pearse's transcription, 59 pages). They aren't used: the sources below are the
  same texts in forms that are easier to extract.
- **What the audiobook contains:** Irenaeus's text, chapters 1–100, with a spoken title.
  It doesn't include Robinson's introduction (68 pages, with a lot of Greek and Latin) or his
  footnotes, just as the 1 Clement books left out Lightfoot's notes.
- archive.org also lists a human-read LibriVox recording of this translation
  (`demonstration_apostolic_preaching_2110_librivox`, 2021).

## Reproduce (the text)

Run from the repo root. Everything goes to the gitignored `out/irenaeus/`.

```bash
mkdir -p out/irenaeus/src out/irenaeus/text
cd out/irenaeus/src
curl -sSL -A "Mozilla/5.0" -o pearse.html https://www.tertullian.org/fathers/irenaeus_02_proof.htm
B=https://archive.org/download/stirenusdemons00irenuoft
curl -sSL -A "Mozilla/5.0" -o toronto_djvu.txt $B/stirenusdemons00irenuoft_djvu.txt
curl -sSL -A "Mozilla/5.0" -o toronto.pdf $B/stirenusdemons00irenuoft.pdf
# ccel.html: save https://ccel.org/ccel/irenaeus/demonstr/demonstr from a browser (see step 1)
cd ../../..
T=out/irenaeus/text
python3 -I tools/irenaeus_extract.py pearse out/irenaeus/src/pearse.html $T/pearse.txt
python3 -I tools/irenaeus_extract.py ccel out/irenaeus/src/ccel.html $T/ccel.txt
python3 -I tools/irenaeus_compare.py $T/pearse.txt $T/ccel.txt out/irenaeus/src/toronto_djvu.txt 3313 7519 \
  --merge $T/merged.txt --decisions tools/irenaeus_decisions.tsv > $T/compare.md
python3 -I tools/irenaeus_prepare.py $T/merged.txt tools/irenaeus_fixes.tsv out/irenaeus/irenaeus.txt
```

Output: `out/irenaeus/irenaeus.txt`, 101 sections (the title and chapters 1–100), 19,145
words, SHA-256 `d57d9c308c58a2b7272ba813d84d215c8058b9be479dbac770e3fe6fe90616f2`.
Its layout is the one `pilot_render.py` and `render.py` read.

---

## 1. Sources

There are three independent witnesses to the same 1920 printing:

| File | From | What |
|---|---|---|
| `pearse.html` (166,682 bytes) | <https://www.tertullian.org/fathers/irenaeus_02_proof.htm> | Roger Pearse's transcription (2003), public domain, "copy freely" |
| `ccel.html` (458,003 bytes) | <https://ccel.org/ccel/irenaeus/demonstr/demonstr>, saved by the user from their browser | CCEL's transcription |
| `toronto_djvu.txt` (297,902 bytes) | archive.org `stirenusdemons00irenuoft` (University of Toronto scan, "NOT_IN_COPYRIGHT") | OCR text of the scan |
| `toronto.pdf` (12.8 MB, 172 pages) | same item | the scan itself, for looking up pages |

SHA-256:

```
ca96c38508225ec890619fbc9b54dc76edea2c041d4cf44aaf53df51762892ab  pearse.html
152b8dfc9ef4be7a6229fae9fbad1a7759f81bfdfa3e2b53667bd176e64cd532  ccel.html
a2358febd1122b142766798e24557ef787ad83abb725e9eb2c07f65fa5dde489  toronto_djvu.txt
22928cf067234da01f749d602c357888cd5c0de607e24bf5690876a34bad60a2  toronto.pdf
```

Both archive.org files also match the SHA-1s in the item's metadata.

Problems:

- **ccel.org refuses scripted downloads.** `curl` gets HTTP 403 and a "Hold tight… establishing
  a secure connection" page (Bunny Shield bot challenge). That wasn't worked around. The user
  saved the page from their browser instead; only the `.html` was copied into `src/`, not the
  `_files/` folder of scripts and styles.
- **earlychristianwritings.com doesn't have this text** (404 for the obvious URL).

## 2. Extract: `tools/irenaeus_extract.py`

Standard-library Python. It writes each transcription as 100 blocks of the form
`Chapter N.` + text:

- **Pearse:** one `<P>` per chapter, starting "N. ", except that **chapter 25 starts inside
  chapter 24's paragraph** ("…from whom the twelve tribes of Israel were named. 25. And when
  famine…"). The script therefore looks for each number in turn, at a paragraph start or after
  a sentence end. It drops footnote links, page markers (`|70`) and 5 unlinked footnote
  markers (`God.<SUP>4</SUP>`).
- **CCEL:** 100 `<p>`, one per chapter, but **only chapters 1, 62 and 100 carry their
  number**. So Pearse sets the chapter boundaries and CCEL serves as a check on the words.
  CCEL puts every footnote's text inline in a `<span class="mnote">`, with nested spans
  inside. The first attempt removed these with a non-greedy regex, which stopped at the first
  inner `</span>` and left the long footnotes of chapters 9 and 12 in the text (+206 and +226
  words). They're now removed with nesting counted. CCEL also turns 17 of Robinson's margin
  references into inline links in parentheses ("…show thee, (Acts vii. 3) and there dwell").
  Those are dropped too.

```
pearse: 100 chapters, 19136 words
ccel: 100 chapters, 19150 words
```

## 3. Compare and merge: `tools/irenaeus_compare.py`

The script compares the words of the two transcriptions (lowercase, no punctuation or
hyphens). For each difference, it looks up both readings in the scan's OCR text, together with
the two words on either side, then one, then none, until exactly one reading is found. That
OCR text still has running heads, footnotes, margin references and OCR errors ("belteved",
"tt"), so it votes but can't be compared word for word. Lines 3313–7519 hold the main text.

**113 differences:** 48 voted for Pearse, 49 for CCEL, 8 spelling only, and 8 the vote
couldn't settle ("both" or "neither").

- **Pearse's errors** are mostly words run together ("wordwho", "handstaking", "Evefor",
  "God;calling", "flesh.His") and OCR slips ("aivay", "knoiveth", "becdme", "excellenpy",
  "h e", "a nd"). They'd be audible, so these matter most. There are also a few wrong words:
  "requite" for "require" (c. 22), "riders" for "rulers" (c. 56), "his name is called" for
  "shall be called" (c. 54).
- **CCEL's errors:** "any" for "my" (6 times), "tithe" for "time", "path" for "hath", "seen"
  for "men", "me" for "mist", "fromh", "sungt", "corneth", "penitent" for "impenitent", and 7
  missing words. It also uses American spelling (labor, honor, counselor), where the print and
  Pearse have British.
- **Merge:** Pearse's text (British spelling as printed), with CCEL's reading wherever the vote
  went to CCEL. The 13 cases in `tools/irenaeus_decisions.tsv` were settled by hand: the 8
  undecided ones, plus "Judaea" kept as printed (3 times), plus the chapter 96/97 boundary.
  The two undecided "both" cases were looked up in the OCR text: "the affliction of **my**
  people" (c. 46, Exodus 3:7) and "thou gavest **(it)** him" (c. 72). CCEL is right in both.
- **Check:** after merging, a new comparison with CCEL shows only the deliberate differences.

### Chapters 96/97: Robinson's own correction

Pearse's chapter 97 reads "He is separated and withdrawn from among men, and (yet) there is a
separation and division among mankind; and wheresoever…". The 1920 printing (and CCEL) has
"97. By the invocation of the name of Jesus Christ, crucified under Pontius Pilate, there is a
separation and division among mankind; and wheresoever…".

The cause is an **Additional Note on p. 151** that Robinson added after the book had been set.
Following Barthoulout's French translation, it says the opening words of c. 97 belong to c. 96.
The next sentence "would then appear to mean: 'He is separated and withdrawn from among men,
and (yet) wheresoever,' etc." Pearse moved the words to c. 96 and added Robinson's sentence,
but **kept the old sentence as well**, so the same Armenian phrase now appears twice, in two
renderings.

**Used here:** Robinson's correction as he gives it. Chapter 96 ends "…all apostate energies,
by the invocation of the name of Jesus Christ, crucified under Pontius Pilate.", and chapter 97
begins "He is separated and withdrawn from among men, and (yet) wheresoever any of those who
believe on Him…". To read the printed version instead, change the two chapter 96/97 lines in
`tools/irenaeus_decisions.tsv` to `B` and drop the last line of `tools/irenaeus_fixes.tsv`.

## 4. Punctuation check and fixes: `tools/irenaeus_fixes.tsv`, `tools/irenaeus_prepare.py`

The word comparison ignores punctuation, but for TTS punctuation decides the pauses and the
intonation. So the punctuation of the merged text was compared with CCEL's as well: **47
differences**. Each was looked up in the OCR text (which keeps punctuation), and the two
spots where the OCR text was unreadable were checked on the page images (`pdftoppm -r 110 -f
136 -l 136`; printed pp. 122 and 136).

- **The print sides with Pearse in most cases.** It sides with CCEL in 9: "bare Abel, Now"
  (scan "Abel. Now"), "John the Baptist) who" ("Baptist, who"), "became man: Because"
  ("man. Because"), "the Word was God, The same" ("God. The"), "on the earth? He shall"
  ("earth. He"), "shall fill him? Not according" ("him. Not", p. 122), "over him, Thou" ("him.
  Thou"), "the cross, And yet" ("cross. And", p. 136), and "in its. beauty" ("its beauty").
  The two question marks would have made the voice read those lines as questions.
- **Pearse slips found by pattern search:** "the Lord .passed by", "beasts:he", and the
  mismatched brackets "(his]" and "(he offered]".
- `irenaeus_prepare.py` applies the 13 fixes (each must match exactly once) plus Robinson's
  c. 97 correction, and puts the spoken title first: "The Demonstration of the Apostolic
  Preaching, by Saint Irenaeus of Lyons. Translated from the Armenian by J. Armitage Robinson."

**Nothing has been changed for speech yet.** The words and punctuation are Robinson's, so
`irenaeus.txt` stays a faithful text that a speech version can be derived from.

## 5. The text as TTS input

Measured on `irenaeus.txt`:

| | |
|---|---|
| Sentences | 539; median 31 words, 90th percentile 62, longest 195 |
| Sentences over 300 characters | 74 (14%), 5 over 600 |
| Punctuation | 1,333 commas, 302 colons, 254 semicolons, 527 full stops, 19 question marks, 19 dashes, 86 parentheses |
| Colons | 136 before a capital (mostly Scripture quotations: "David says thus: Blessed is…"), 164 as a strong clause break ("…: but…") |
| Translator's insertions | 86 parentheses, mostly 1–3 words: "(is)", "(as)", "(saying)", "(yet)", "(He said)"; one long one in c. 26 |
| Quotations | 269 italic passages of 2+ words in Pearse, about 4,500 words (a quarter of the book) |
| Archaic forms | hath 21, saith 11, wherefore 11, bare 4, shew 2, stedfastly 1, stablish |

**VoxCPM2 chunks** (`textchunks.py`, cut at sentence ends, then `;`/`:`, then commas):

| Chunk limit | Chunks | Chunks starting mid-sentence |
|---|---|---|
| 300 (as used so far) | 465 | 93 |
| 400 | 343 | 34 |
| 500 | 282 | 13 |
| 600 | 239 | 6 |

At 300 characters the 93 mid-sentence cuts end at `;` (45), `:` (36) and `,` (12). Each adds
0.25 s of silence, and the voice starts the next chunk with fresh intonation.

**Words to try first** (not in `/usr/share/dict/words`): the Hebrew of Genesis 1:1 in c. 43,
"Baresith bara Elowin basan benuam samenthares" (garbled in the Armenian; Robinson's note says
the Hebrew "has been corrupted in transmission"), and Marcianus, Irenaeus, Melchisedec,
Jephunneh, Oshea, Gergasites, Peresites, Shinar, Mamre, Amalek, Barabbas, Judaea, Phoenicia,
plus "shew" (= show) and "stablish".

## 6. `tools/join.py` for books other than 1 Clement

`join.py` used to hard-code the chapter names ("Title", "Greeting", "Chapter 1"…) and the
1 Clement tags. Two optional arguments were added: `--text TEXT` takes the names from the
section headings, and `--tag K=V` (repeatable) replaces the tags. Without them, the output is
the same as before. Tested on dummy WAVs: 101 chapters "Title", "Chapter 1"–"Chapter 100", the
right tags, and 101 chapters after encoding to M4B. The 1 Clement default gave "Title",
"Greeting", "Chapter 1"–"Chapter 65" with the old tags.

## 7. Speech preprocessing: the plan

The user asked (2026-12-14) for a plan to change the punctuation, so that pauses come where
they belong and not where they don't. They approved steps 1–4 and the pause measurement the
same day; section 8 describes what was built.

The plan as proposed:

- **Two levers.** VoxCPM2 has no pause or SSML control. Pauses come from the punctuation the
  model sees, and from the silence the renderer inserts between `generate()` calls. The second
  lever is exact, so it's the one to rely on for the pauses that matter.
- **Keep the faithful text.** A new step derives `irenaeus_speech.txt` from `irenaeus.txt`,
  with a diff that can be reviewed by reading. Every change has a rule or a listed exception.
1. **Better cuts.** Find the largest chunk limit VoxCPM2 still reads cleanly (300 / 450 / 600;
   at 500 only 13 cuts fall mid-sentence instead of 93). Cut long sentences only at a real
   clause break (`;`, a clause colon), never at a comma. Make the silence depend on the cut:
   short inside a sentence, longer at a sentence end, longer still at the end of a quotation.
2. **Remove marks that cause unwanted pauses.** Drop the brackets of the translator's 1–3-word
   insertions ("(is)" → "is"). Turn the long parenthesis in c. 26 and the 19 dashes into
   commas where that reads naturally. Expand "i. e." (c. 97) to "that is".
3. **Mark the quotations.** The italics in both transcriptions show where each of the ~270
   Scripture quotations starts and ends. A listener can't hear where a quotation ends and
   Irenaeus's comment begins ("…the counsel of the ungodly: that is, the counsel of the
   nations…"), so put a deliberate pause there, by a cut with silence or a stronger
   punctuation mark.
4. **Colons.** Robinson's colon does two jobs: it introduces a quotation (136 times) and it
   separates clauses (164 times). Test whether the model pauses well enough at both, or whether
   clause colons read better as semicolons or full stops.
5. **Pronunciation** (related): render the hard words above first. Respell only what comes
   out wrong ("shew" → "show"; c. 43's Hebrew, if needed).
6. **Measure before committing.** Render about 5 test chapters (long sentences, many
   quotations, c. 43) with the current pipeline and with the preprocessed text. Measure the
   pauses at each kind of punctuation and the pauses where there's no punctuation, from the
   ASR word timestamps. Check WER with `pilot_check.py`, then listen.

Steps 1–4 (as code and a diff) and the measuring script can be written without the GPU. The
test renders in step 6 need it.

## 8. Speech preprocessing: what was built (2026-12-14, without the GPU)

### Reproduce

```bash
python3 -I tools/irenaeus_quotes.py out/irenaeus/irenaeus.txt out/irenaeus/src/pearse.html \
  out/irenaeus/src/ccel.html out/irenaeus/irenaeus.marked.txt
python3 -I tools/speech_prep.py out/irenaeus/irenaeus.marked.txt out/irenaeus/irenaeus.speech.txt \
  --rules tools/irenaeus_speech_rules.tsv
tools/irenaeus_speech_test.sh        # the A/B test: needs the GPU (DRY=1 tests the script without it)
```

| File | SHA-256 |
|---|---|
| `out/irenaeus/irenaeus.marked.txt` | `8f1dcbfe88043f98358d9bd1d4b48b55cf0d488043b50116abaf49d4ad144bd4` |
| `out/irenaeus/irenaeus.speech.txt` | `ebc9bd62ed7955fddc03329a232790d5f02d1269f43bc7248d8781cc992e876b` |

The reading text `irenaeus.txt` is unchanged. Everything for speech is derived from it.

### The pieces

| Tool | What it does |
|---|---|
| `irenaeus_extract.py` | now also a function, `extract(kind, html, italics=True)`, that keeps the italics. Its command-line output is byte-for-byte as before |
| `irenaeus_quotes.py` | puts « » around the quotations in the reading text (`irenaeus.marked.txt`) |
| `speechfile.py` | the speech file format: one model call per line, `TEXT<TAB>CLASS`, the class naming the pause after the line |
| `speech_prep.py` | marked text → speech file, plus `*.changes.tsv` listing every change to the words or punctuation |
| `irenaeus_speech_rules.tsv` | 3 book-specific changes, applied before the general rules |
| `speech_render.py` | renders a speech file with VoxCPM2, one call per line, into a cache keyed by voice and text |
| `speech_assemble.py` | lines → section WAVs, with a silence per class; `--stretch` doubles the pauses inside lines |
| `pause_check.py` | measures the pauses at every word boundary, by type of boundary |
| `text_subset.py` | picks sections out of a text, for test renders |
| `irenaeus_speech_test.sh` | the A/B test |
| `pilot_check.py` | now also reads speech files (WER, and the openings of lines that start mid-sentence) |
| `pause_stretch.py` | its loop is now a function, `stretch()`, for `speech_assemble.py`. Its output is byte-for-byte as before (checked on 7 sections) |

### Quotations (step 3): `irenaeus_quotes.py`

- **Italics from both transcriptions.** Each transcription's italics are carried over to the
  words of the reading text by aligning the words. The two agree on **99.86%** of the words
  (26 words in 10 places differ). Where they differ, one of them has dropped the italics of
  a quotation (e.g. Psalm 24's "The Lord strong and mighty…" in c. 84, roman in CCEL). So a
  word counts as italic if either transcription has it in italics.
- **A quotation:** a run of italic words, with runs joined across at most 2 roman words ("For
  I desire mercy, *He saith*, and not sacrifice") or a translator's bracket, and at least 4
  words long. Shorter runs are single words cited from a quotation ("for the *star*
  appeared"), which need no pause.
- **Result:** 180 quotations, 4,470 words. **80 end in the middle of a sentence:** those are
  the places where a listener can't hear where Scripture stops and Irenaeus goes on.
- Removing the marks gives back `irenaeus.txt` exactly (the tool checks this).

### The speech text (steps 1, 2, 4): `speech_prep.py`

**Text changes** (all listed in `out/irenaeus/irenaeus.changes.tsv`):

| Rule | Count | Example |
|---|---|---|
| brackets | 84 | "before the sun (is) thy name" → "before the sun is thy name"; "power(s)" → "powers" |
| dashes | 14 | pairs become commas: "And Adam and Eve—for that is the name of the woman— were naked" → "Eve, for that is the name of the woman, were naked"; a single dash becomes a semicolon: "disposed—in it is crucified" → "disposed; in it is crucified" |
| book rules | 3 | c. 26: the real aside "(now the finger of God is …)" gets commas; c. 97: "her (i. e. wisdom):" → "her, that is, wisdom:" (Robinson prints "i. e." in italics, so the quotation mark first sat before it); c. 95: "any more—I mean," → "any more, I mean," |
| colon (variants only) | 0 by default | `--clause-colon semicolon` or `stop` changes the colons that don't introduce a quotation (18 in the test chapters) |

**Cuts** (`--limit 300`, `--min 40`): a line per sentence; a cut where a quotation ends
mid-sentence, if both sides have at least 40 characters; a line still over 300 characters
is cut at its strongest break, choosing the most even split. Lines after a mid-sentence cut
get a capital first letter, as `pilot_render.py` already did.

| | Current (`pilot_render.py`) | Speech text, limit 300 | Speech text, limit 500 |
|---|---|---|---|
| Model calls (excluding headings) | 465 chunks + title | 676 lines | 608 lines |
| Cuts inside a sentence | 93 (at `;` 45, `:` 36, `,` 12), each 0.25 s | 134: 55 quotation ends, 72 at `;`/`:`, 7 at commas | 66: 55 quotation ends, 11 at `;`/`:` |
| Pauses at sentence ends | the model's own, except at chunk ends | all set by the assembler | all set by the assembler |

Every sentence end is now a cut, so its pause is exact rather than whatever the voice makes
(the British elder: about 0.35 s). The extra cuts inside sentences are almost all the
quotation ends, which is the point of step 3.

Chapter 2, for example, now alternates between Psalm 1 and Irenaeus's comments, with a cut
at each change:

```
Wherefore the Holy Spirit says by David: Blessed is the man who hath not walked in the counsel of the ungodly:	quote
That is, the counsel of the nations which know not God: for those are ungodly who worship not the God that truly is.	sentence
And therefore the Word says to Moses: I am He that is:	quote
But they that worship not the God that is, these are the ungodly.	sentence
```

### Rendering and assembling: `speech_render.py`, `speech_assemble.py`

- **One model call per line, cached** in `CACHE/<key>.wav`. The key covers the voice (the
  reference audio's bytes, transcript, mode, seed) and the line's exact text. A line that
  occurs in several variants of the text is therefore rendered once, and sounds the same in
  each, which makes A/B listening fair. The seed comes from the key, so re-rendering a line
  gives the same audio.
- **Assembling:** each line is trimmed to its speech plus 0.05 s (10 ms frames more than
  50 dB below the line's loudest frame), then followed by the silence for its class. Starting
  values: heading 0.9 s, sentence 0.7, quotation end 0.5, clause 0.35, comma 0.2, section end
  0.5 (plus `join.py`'s 1 s). They're to be tuned by ear and with `pause_check.py`;
  re-assembling takes seconds and needs no GPU.
- **`--dry-run`** writes noise instead of speech, to test without a model. Dry-run caches
  are marked, and the two kinds of render refuse each other's caches, so noise can't end up
  in a book. (Both refusals were tested.)

### Measuring pauses: `pause_check.py`

- **Word times** come from Parakeet's token timestamps (already used by `pilot_check.py`;
  `mlx_audio` returns them as `AlignedResult` → sentences → tokens with start and duration).
  Tokens that start with a space start a new word. The words are aligned with the text, and
  cached per section.
- **Pauses** are runs of 10 ms frames more than 40 dB below the section's loudest frame,
  0.1 s or longer. Each goes to the boundary after the last word that starts before the
  run's middle. (Changed after the first real run: see section 9. The first version gave
  each run to the gap between one word's end and the next one's start, widened by 0.25 s.)
- **Boundary types:** heading, sentence end, quotation end (mid-sentence), semicolon, colon
  before a quotation, other colon, dash, comma, bracket, none. Each is reported with or
  without a cut. The tool reads quotations from the marked text, so the current pipeline and
  the speech texts are measured the same way.
- **Reported:** per type, the count, the share with a pause of 0.15 s or more, and the median
  and 90th percentile length. Also listed: pauses of 0.25 s or more with no punctuation
  (misplaced), sentence and quotation ends under 0.15 s (missing), and silences inside words.
  With several runs, a comparison table follows.
- **Not yet run on real speech** when this was written: the GPU was busy with a text-to-video
  benchmark (`/usr/bin/time -l` on Wan 2.2 generations), so no recogniser was run, not even
  on the CPU (`--cpu`). The ASR step was written against `mlx_audio`'s source code. It worked
  on the first real run, but the pause assignment didn't (section 9).

### Tests without a model

All on the test chapters, with `--dry-run` renders. The recogniser's word times were faked
from the known word times of the dry-run audio.

- **The pause measurement returns what was built in.** New pipeline: sentence cuts 0.80 s
  (0.7 s gap plus two 0.05 s margins), quotation ends 0.60, clause cuts 0.45, comma cuts 0.30,
  headings 1.00. A synthetic render in the current layout: chunk cuts 0.67 s (the model's own
  0.34 s plus 0.25 s plus the lead-in), sentence ends inside a chunk 0.34 s. It already shows
  what the real test is for: in the current layout, the 4 quotations of c. 96 that end
  mid-sentence ("Do not commit adultery, | to him who…") get no real pause.
- **Bugs found and fixed:** the initial "J." in the title counted as a sentence end, and the
  first version of `pause_check.py` measured every run against one text, so a baseline
  rendered from the reading text was measured against the speech file's cuts. Each run now
  has its own text (`MARKED TEXT DIR [TEXT DIR ...]`). `pilot_check.py` divided by a render
  time of 0 (a dry run). It now guards against that.
- **`pilot_check.py` on a speech file:** the transcripts were pre-filled (no recogniser ran;
  the 20M-parameter speaker model ran on the CPU), with a garbled opening planted in c. 2
  ("Dot is, the counsel of the nations"). It checked 26 line openings (11 quotation ends +
  13 clause + 2 comma cuts) and flagged the planted one.
- **`irenaeus_speech_test.sh` with `DRY=1`** runs through to the end. The 4 speech variants
  need 138 model calls between them, not 320, because of the shared cache.

### The A/B test (to run when the GPU is free): `tools/irenaeus_speech_test.sh`

- **Test chapters:** the title and cc. 2, 8, 27, 34, 43, 96, 2,023 words, about 15 minutes per
  variant. They cover the Psalm 1 alternation (c. 2), the 195-word sentence (c. 8), dash
  pairs (cc. 27, 34), the Hebrew line and quotations (c. 43), and many mid-sentence
  quotation ends plus brackets (c. 96).
- **Voice:** the British elder, reference slowed to 0.80 (as in the slowed 1 Clement book).
- **Variants:** `current`, `current_x2` (pauses doubled, as that book), `speech300`,
  `speech300_x2`, `speech500`, `semicolon`, `stop`. See the script's header.
- **GPU time:** about 22 minutes of VoxCPM2 (the current pipeline plus 138 cached lines), then
  Parakeet and Whisper for `pilot_check.py` and `pause_check.py`.
- **Output:** `out/irenaeus/test/check_*.txt` (words, line openings) and `pauses.txt` (pause
  tables). Then listen, starting with c. 2 and c. 96 (`*/sections/001.wav`, `006.wav`).

## Still to do (needs the GPU)

**Length:** 19,145 words. That's about 2 h 27 min at 130 wpm (the target for dense texts),
or about 2 h 45 min at the slowed British elder's 116 wpm. The render takes about 75 minutes
on the M3 Max (VoxCPM2 at about 2x realtime, peak about 11.6 GB).

First the A/B test of the speech preprocessing (section 8), which decides between rendering
with the current pipeline, as below, or from the speech text (`speech_render.py`, then
`speech_assemble.py`). The voice is still open too. With the current pipeline, e.g. the British
elder at the slowed pace:

```bash
B=out/irenaeus/british_elder_slow; mkdir -p $B
cp out/1clement_british_elder_slow/ref080.wav out/1clement_british_elder/ref.txt $B/
.venv-mlx/bin/python tools/pilot_render.py voxcpm2 out/irenaeus/irenaeus.txt $B/sections_raw \
  $B/ref080.wav $B/ref.txt --vox-mode prompt
.venv-mlx/bin/python tools/pause_stretch.py $B/sections_raw $B/sections 2.0
.venv-mlx/bin/python tools/pilot_check.py --chunk-starts out/irenaeus/irenaeus.txt \
  out/1clement_british_elder/ref.wav $B/sections_raw
.venv-mlx/bin/python -I tools/join.py $B/sections $B/joined.wav $B/chapters.txt --text out/irenaeus/irenaeus.txt \
  --tag "title=The Demonstration of the Apostolic Preaching" --tag "artist=Irenaeus of Lyons" \
  --tag "album=The Demonstration of the Apostolic Preaching (tr. J. Armitage Robinson)" --tag "genre=Audiobook"
C="Narrated by a synthetic voice, designed with VoxCPM2 (Apache 2.0). Translation by J. Armitage Robinson (1920), public domain."
ffmpeg -i $B/joined.wav -i $B/chapters.txt -map 0:a -map_metadata 1 -map_chapters 1 -metadata comment="$C" \
  -ac 1 -c:a aac_at -b:a 64k -movflags +faststart out/irenaeus_british_elder_voxcpm2_slow.m4b
```

## 9. The audiobook (2026-12-14, GPU free)

**Voices, the user's choice:** the British elder with its reference slowed to 0.80 (may be
published), and Jay Dyer at his normal pace (reference `out/pilot/dyer/dyer_ref.wav`,
unslowed). **The Dyer book is for private listening only**: it stays in `out/`, and is never
shared or published ([1clement-audiobook-dyer.md](1clement-audiobook-dyer.md)).

**First the A/B test** (section 8): `tools/irenaeus_speech_test.sh`, 17:09 to 17:35 (26 minutes),
at normal priority (nice 0; see [webui.md](webui.md) on zsh's `BG_NICE`). Log:
`out/irenaeus/test/run.log`. VoxCPM2 ran at 1.7 to 2.1x realtime, peak 11.7 to 12.0 GB.

### Words (`pilot_check.py`, `out/irenaeus/test/check_*.txt`)

| Variant | Minutes | WER | Misheard line openings | Similarity to the voice | wpm (median) |
|---|---|---|---|---|---|
| current (`pilot_render.py`, chunks of 300) | 15.3 | 0.89% | 2 of 15 | 0.832 | 131 |
| speech300 | 15.5 | 0.64% | 0 of 26 | 0.838 | 128 |
| **speech500** | 15.3 | **0.59%** | 0 of 15 | 0.833 | 128 |
| semicolon (300, clause colons → ;) | 15.5 | 0.59% | 0 of 26 | 0.837 | 128 |
| stop (300, clause colons → .) | 15.8 | 0.64% | 0 of 19 | 0.837 | 126 |

The current pipeline's two misheard chunk openings: "when man forgat God" (heard as "man forgot
God") and "and those who were" in c. 27 (heard as "of Jephunneh and"). No run had repeated
words (runs3 0) or clipping.

### Pauses (`pause_check.py`, `out/irenaeus/test/pauses.txt`)

**The first run's pause table was wrong** (kept as `pauses_v1_wrong.txt`): sentence ends in
the speech texts measured 0.00 s, where the assembler had put 0.7 s of silence plus the
margins. The cause was Parakeet's word end times. They run on through the silence after
a word ("therefrom." 32.76 to 34.36 s, over a silence from 33.37 to 34.55 s), so the gap
between one word's end and the next one's start, which the tool used, was empty, and the
pause counted as "inside a word". Start times are right to within about 0.2 s ("For" at
34.36 s for a silence ending at 34.55 s): on these renders, 99 to 100% of the silences end
within 0.35 s of a recognised word start, median 0.01 s. `pause_check.py` now gives each
silence to the boundary after the last word that starts before the silence's middle. The
word times are cached, so the rerun needed no recogniser. Now each speech-text run returns
the pauses the assembler built in (sentence end 0.84 s = 0.7 s + 2 × 0.05 s margins plus the
voice's own tail; quotation end 0.63 s; heading 1.04 s).

Median pause in seconds (count) per boundary, corrected:

| Boundary | current | current_x2 | speech300 | speech300_x2 | **speech500** | semicolon | stop |
|---|---|---|---|---|---|---|---|
| heading | 0.95 (6) | 1.52 (6) | 1.04 (6) | 1.05 (6) | 1.05 (6) | 1.04 (6) | 1.04 (6) |
| sentence end, inside a chunk | 0.54 (18) | 1.09 (18) | – | – | – | – | – |
| sentence end, cut | 0.67 (23) | 1.33 (23) | 0.84 (41) | 0.84 (41) | 0.85 (41) | 0.85 (41) | 0.85 (59) |
| quotation end, not cut | 0.37 (11) | 0.71 (11) | – | – | – | – | 0.36 (1) |
| quotation end, cut | – | – | 0.63 (11) | 0.63 (11) | 0.63 (11) | 0.63 (11) | 0.64 (10) |
| semicolon | 0.23 (18) | 0.44 (18) | 0.36 (18) | 0.69 (18) | 0.38 (24) | 0.38 (32) | 0.38 (19) |
| semicolon, cut | 0.71 (6) | 1.37 (6) | 0.50 (8) | 0.50 (8) | 0.55 (2) | 0.51 (12) | 0.52 (7) |
| colon before a quotation | 0.39 (7) | 0.79 (7) | 0.43 (7) | 0.80 (7) | 0.40 (7) | 0.43 (7) | 0.48 (8) |
| other colon | 0.34 (11) | 0.57 (11) | 0.40 (14) | 0.77 (14) | 0.36 (17) | – | – |
| comma | 0.29 (130) | 0.50 (130) | 0.34 (133) | 0.60 (133) | 0.30 (135) | 0.33 (133) | 0.35 (133) |
| bracket | 0.14 (11) | 0.28 (11) | – | – | – | – | – |
| no punctuation | 0.00 (1761) | 0.00 (1761) | 0.00 (1772) | 0.00 (1772) | 0.00 (1772) | 0.00 (1772) | 0.00 (1772) |

| | current | current_x2 | speech300 | speech300_x2 | speech500 | semicolon | stop |
|---|---|---|---|---|---|---|---|
| Overall pace (wpm) | 132 | 119 | 131 | 121 | 133 | 131 | 128 |
| Pauses of 0.25 s+ with no punctuation | 58 | 87 | 68 | 99 | 60 | 64 | 76 |
| Sentence or quotation ends under 0.15 s | 1 | 1 | 0 | 0 | 0 | 0 | 1 |

- **The speech text does what it was built for.** Every sentence end gets 0.85 s, and every
  quotation that ends mid-sentence gets 0.63 s. In the current pipeline, sentence ends inside
  a chunk get the voice's own 0.54 s, and the 11 mid-sentence quotation ends get 0.37 s, the
  same as a comma.
- **The pauses with no punctuation are the voice's own phrasing**, 0.3 to 0.4 s, at phrase
  breaks: "twelve who were sent | cast the whole", "And hath not sat | in the seat". There
  are about as many in every variant (58 to 76), and more after `--stretch 2.0`, which
  doubles them too.
- **Silences "inside words"** (3 to 13 per run) are where the recogniser's words don't match
  the text: the heading numbers ("Chapter 27" heard as "twenty seven") and the Hebrew line in
  c. 43, heard as "Barasith Bara Elohin Basan Benwam Samentharis", read word by word as
  printed.
- **The colon variants aren't needed:** clause colons already get 0.36 s in speech500, a
  little less than a semicolon (0.38 s).

### Decision: speech500

How the speech500 text is made, step by step: [irenaeus-speech500.md](irenaeus-speech500.md).

Lowest word error rate (0.59%, with semicolon), no misheard line openings, all sentence and
quotation ends with their exact pause, the fewest unpunctuated pauses of the speech variants,
and the fewest model calls (608 lines plus 100 headings for the book). At 500 characters only
11 of the 66 cuts inside sentences fall at `;` or `:` (at 300: 72 of 134), so long sentences
keep their intonation. The pace, 133 wpm overall with the slowed British elder, is on the
130 wpm target, so the pauses aren't stretched. The gaps can still be changed by ear: that is
a re-assembly in seconds, without the GPU.

### The books: `tools/irenaeus_book.sh`

```bash
python3 -I tools/speech_prep.py out/irenaeus/irenaeus.marked.txt out/irenaeus/irenaeus.speech500.txt \
  --rules tools/irenaeus_speech_rules.tsv --limit 500
tools/irenaeus_book.sh british_elder_slow render finish check
tools/irenaeus_book.sh dyer render finish check
```

`irenaeus.speech500.txt`: 101 sections, 708 lines (100 headings, 441 sentence ends, 55
quotation ends, 11 clause cuts, 101 section ends), line length median 142, max 500
characters; SHA-256 `ff3691d7b0693d7ed6f55d0cd2734377b67a72941ba323f2f058bb02091f8629`.
`speech_render.py` now prints one line per model call (it printed every 20th), so a stuck
call shows. The British elder's cache starts with the test's lines (hard links): 69 of the
708 were already rendered.

Started 17:40, all six steps chained (log `out/irenaeus/book.log`), each render limited to 3
hours.

**Results so far:** the British elder book is done (render 17:40 to 18:45, 1.97x realtime):
`out/irenaeus_british_elder_voxcpm2_slow.m4b` and `.mp3`, 2:29:40, 101 chapter marks, tags
and comment as planned. **The Dyer render was put on hold at 18:49 at the user's request**
(Against Heresies first): stopped after 28 of 708 lines, which stay cached; `tools/irenaeus_book.sh
dyer render finish check` resumes it. The checks of the British elder book (`check`) haven't run yet.

**Checks of the British elder book** (`tools/irenaeus_book.sh british_elder_slow check`, 20:01 to
20:07): WER 0.38%, no run of 3+ wrong words, 130 wpm, similarity to the unslowed voice 0.834,
self-similarity 0.915 (lowest 0.788), loudness SD 0.29 dB, nothing clipped. 2 of 66 line openings
misheard (s40 "for that he is", s61 "that is glory for"). Pauses: 8 sentence or quotation ends
under 0.15 s, all but one quotation ends inside a line (not cut: one side under 40 characters);
606 pauses of 0.25 s or more with no punctuation, 54 silences inside words. Reports:
`out/irenaeus/british_elder_slow/check.txt` and `pauses.txt`.

## 10. Cut-off line endings (found by the user, 2026-12-14)

The user heard a glitch at 6:07 of the British elder book: "a true comprehension of the things
that (inaudible syllable)". It is Chapter 3, line `1ae4ce08…`, rendered whole by VoxCPM2: its
last word "are" runs about 0.3 s at full loudness and then breaks off within 100 ms, with 0.11 s
of digital zeros after it. Nothing in the assembly cut it: VoxCPM2 ends a line when its stop
predictor says so (`mlx_audio` voxcpm2.py, `stop_head`; the 2,000-step limit is far away), and
here it said so in the middle of the word. The checks missed it: both recognisers still wrote
"are" (Whisper "are holy"), and one clipped word is below the 3-word run that pilot_check reports.

What gives it away is the level at the very end: the loudest 5 ms frame of the last 20 ms of
sound. In most lines a word that ends has faded to below -35 dB of the line's loudest frame by
then; this line was at -25 dB. 30 of the Demonstration's 777 cached lines and 36 of the 1,199
Against Heresies lines rendered by then were above -30 dB.

`speech_render.py` now measures every line, new or cached: above `--end-db` (-30) it renders the
line again with the next seeds (+1, +2; `--retries 2`; the seed is otherwise fixed by the key, so a
plain re-render would repeat the cut) and keeps the version that ends most quietly. A replaced
version goes to `CACHE/replaced/`, and `CACHE/KEY.end.json` records the tries. The reported line:
-25 dB (original), -23 dB (seed +1: cut again), -33 dB (seed +2: "are" fades over 0.4 s); kept
seed +2. The other 22 of the book's 23 loud lines mostly ended at -40 to -66 dB at the first
retry. The book is finished and checked again from 22:59 (chain in tmux, `docs/against-heresies.md`).

The new M4B and MP3 were built at 23:03. The check that followed reused the transcripts of the old
audio (the check tools cached them per section number; fixed 2026-12-15, see
`docs/against-heresies.md`), so its numbers are those of the earlier check: it runs again after
the reboot of 2026-12-15, as the first step of `chain_books.sh`.
The recheck (2026-12-15 01:42, fresh transcripts): WER 0.40%, no runs of 3+ wrong words, 2 of
66 line openings misheard, 8 sentence or quotation ends under 0.15 s, 610 pauses without
punctuation, 59 silences inside words: about as before the 23 lines were rendered again.

## 11. An unslowed version (2026-12-15)

**Request:** "Can you create another version of the Apostolic Preaching book, but with a less
slowed-down voice?" Offered (estimates from the 1 Clement tempo tests, `docs/1clement-slower-pace.md`,
where the model followed the reference's tempo almost one-for-one): reference at 0.90 (~142 wpm),
0.85 (~136 wpm), unslowed (~155 wpm), or samples first. **Chosen: unslowed.**

- `tools/irenaeus_book.sh` has a third voice, `british_elder`: the same British elder, with the
  reference not slowed (`out/1clement_british_elder/ref.wav`, 144 wpm, and its transcript, the same
  as the slowed one's). Same speech text (`irenaeus.speech500.txt`) and the same pauses between
  lines; the loud-end retries are now part of every render. All 708 lines are new (the cache key
  covers the reference). Output: `out/irenaeus_british_elder_voxcpm2.m4b` and `.mp3`, beside the
  slowed `out/irenaeus_british_elder_voxcpm2_slow.*`.
- Job: `out/irenaeus/british_elder/job.sh` (render 2.5 h limit, finish 30 min, check 45 min; stops
  at the first failed step, so no book is built from a partial render), in tmux session
  `irenaeus-unslowed`, log `out/irenaeus/british_elder/job.log`, health every 5 minutes in
  `health.log`. Started 14:24:56 at nice 0 (tmux server's parent PID 1); first line rendered at
  once, 1.6x realtime while warming up.

**Results (finished 15:37, every step exit 0).** Render 14:24 to 15:30 (1.91x realtime), 19 lines
retried for a loud end; one still loud, `4828780e`, which ends mid-sentence at the 500-character
limit ("...with his span the heaven", Ch. 45, 1:00:52), where a loud end is expected.

| | slowed (recheck) | unslowed |
|---|---|---|
| length, min | 148.1 | 124.7 |
| words per minute | 130 | 155 |
| WER | 0.40 % | 0.40 % |
| runs of 3+ wrong words | 0 | 2 (neither real, below) |
| line openings misheard | 2 of 66 | 2 of 66 (the same two) |
| similarity to the reference, mean | 0.834 | 0.838 |
| sentence/quotation ends < 0.15 s | 8 | 10 |
| pauses >= 0.25 s without punctuation | 610 | 183 |

The pace is the predicted 155 wpm. The fall in pauses without punctuation is at least partly the
fixed 0.25 s threshold: a slowed voice stretches its short pauses past it. The two runs: "forasmuch"
written "for as much"; and in Ch. 2 Parakeet wrote "Or what profit is the word of the beach? can
purity of the flesh bring". Transcribed by itself, that line comes out word for word, at a normal
length (6.1 s, 158 wpm): the extra words are Parakeet's, made up in the longer piece, not the voice's.
