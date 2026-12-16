# Irenaeus, *Against Heresies*: audiobook log

**Request (2026-12-14):** "I would like to prepare for more public-domain patristic works.
Let's do Against Heresies of Irenaeus next." Done while the GPU renders the *Demonstration*
audiobooks ([irenaeus-audiobook.md](irenaeus-audiobook.md)), so text work first. The
tools are written for any text of the Ante-Nicene and Nicene Fathers series, not only this
one.

**The user's choices (asked 2026-12-14):**

| Question | Choice |
|---|---|
| Translation | **Ante-Nicene Fathers**, vol. 1: Alexander Roberts and W. H. Rambaut (Edinburgh 1868–69, American edition 1885), not John Keble's (1872), which exists only as a scan |
| ANF's chapter titles ("Absurd ideas of the disciples of Valentinus as to …") | **read aloud**, after "Chapter N." |
| Files | **one audiobook per book** (Books I to V) |
| Voice | **the British elder**, reference slowed to 0.80, as in the *Demonstration* (may be published) |

## Size

About 220,000 words in the main text (without the footnotes): Book I 37,000, II 48,000,
III 41,000, IV 56,000, V 38,000, plus about 4,700 words of chapter titles. At 130 wpm that is
about 28 hours of audio: 14 to 15 hours of VoxCPM2 at 2x realtime.

## 1. Sources

| Source | What it is | Use |
|---|---|---|
| Wikisource, `Ante-Nicene_Fathers/Volume_I/IRENAEUS/Against_Heresies:_Book_I` … `V` | a transcription of ANF vol. 1, one page per book (`action=raw` wikitext), checked against a Google Books scan. Chapter titles in bold; two kinds of footnotes (`<ref>` notes, 210 in Book I, and `<ref group=b>` Scripture references, 121 in Book I); paragraph numbers as `{{anchor+}}`; Greek as `{{Greek}}` | transcription A |
| New Advent, `newadvent.org/fathers/0103.htm` and 172 pages under it | the same translation, "revised and edited for New Advent by Kevin Knight": one page per preface or chapter | transcription B, for comparison only (the text used is the public-domain one) |
| archive.org `antenicenefather01robe` | ANF vol. 1, 1913 reprint (Wellesley College), 630 pages, OCR `_djvu.txt` (SHA-1 `abc76ac5bdc8…`) | tie-breaker |
| archive.org `antenicenefather0001unse_i8g9` | ANF vol. 1, 1926 reprint, 628 pages, OCR `_djvu.txt` (SHA-1 `b62b49b248b6…`) | second tie-breaker |
| archive.org `42ALibraryOfFathersOfTheHolyCatholicV42` | Keble's translation (1872), OCR | not used (kept for reference) |

Found but not used: archive.org `antenicenechrist05robe` (the 1868 Edinburgh printing,
Irenaeus vol. 1), `treatiseofirenae01iren` (F. R. M. Hitchcock's 1916 translation, selections
only), CCEL (`ccel.org/ccel/schaff/anf01`; refuses scripts, and its text has the same origin
as the others), biblehub.com and tertullian.org's `fathers2/ANF-01` (copies of the same
electronic text). Project Gutenberg #57119 is a *Life* of Irenaeus, not the text.

Downloads: `out/against_heresies/src/{wikisource,newadvent,scan}/` (gitignored). New Advent's
`robots.txt` allows `/fathers/`; the pages were fetched one per second.

```bash
W=out/against_heresies/src/wikisource; mkdir -p $W
for b in I II III IV V; do
  curl -sSL -A "Mozilla/5.0" -o $W/book_$b.wikitext \
    "https://en.wikisource.org/w/index.php?title=Ante-Nicene_Fathers/Volume_I/IRENAEUS/Against_Heresies:_Book_$b&action=raw"
  sleep 1
done
N=out/against_heresies/src/newadvent; mkdir -p $N
curl -sSL -A "Mozilla/5.0" -o $N/0103.htm https://www.newadvent.org/fathers/0103.htm
grep -o 'href="\.\./fathers/0103[0-9]*\.htm"' $N/0103.htm | grep -o '0103[0-9]*' | awk '!s[$0]++' > $N/pages.txt
while read p; do curl -sSL -A "Mozilla/5.0" -o $N/$p.htm "https://www.newadvent.org/fathers/$p.htm"; sleep 1; done < $N/pages.txt
O=out/against_heresies/src/scan; mkdir -p $O
for id in antenicenefather01robe antenicenefather0001unse_i8g9; do
  curl -sSL -A "Mozilla/5.0" -o $O/${id}_djvu.txt "https://archive.org/download/$id/${id}_djvu.txt"
done
```

## 2. Extract, compare, merge, correct (done 2026-12-14)

New, general tools (any ANF/NPNF text): `fathers_extract.py` (Wikisource wikitext or New Advent
pages → reading layout, one file per book), `text_compare.py` (two transcriptions, OCR of any
number of scans votes; New Advent's modernizations "thee → you", "knoweth → knows" recognized and
the printed form kept; a verdict resting on a phrase under 4 words needs a decision),
`ocr_check.py` (errors both transcriptions share: words no 4-word OCR phrase covers, flagged
when all scans read otherwise), `text_prepare.py` (corrections + spoken title), `punct_check.py`
(punctuation against the scans). Decisions: `tools/against_heresies_decisions.tsv` (14);
corrections: `tools/against_heresies_fixes.tsv` (27, e.g. "most dearly" → "clearly", "Meander"
→ "Menander", eight "thou shall" → "shalt", Book I c. 29's lost last sentence).

```bash
T=out/against_heresies/text; O=out/against_heresies/src/scan; S=out/against_heresies/src; mkdir -p $T
OCR="--ocr $O/antenicenefather01robe_djvu.txt:37037:73332 --ocr $O/antenicenefather0001unse_i8g9_djvu.txt:43330:84562"
for n in 1 2 3 4 5; do r=$(echo "I II III IV V" | cut -d' ' -f$n)
  python3 -I tools/fathers_extract.py wikisource $S/wikisource/book_$r.wikitext $T/ws_$n.txt
  python3 -I tools/fathers_extract.py newadvent $T/na_$n.txt $(grep "^0103$n" $S/newadvent/pages.txt | sed "s|^|$S/newadvent/|; s|$|.htm|")
  python3 -I tools/text_compare.py $T/ws_$n.txt $T/na_$n.txt $OCR --merge $T/merged_$n.txt \
    --decisions tools/against_heresies_decisions.tsv --prefix "Book $n, " > $T/compare_$n.md
  python3 -I tools/text_prepare.py $T/merged_$n.txt tools/against_heresies_fixes.tsv out/against_heresies/book$n.txt \
    --prefix "Book $n, " --title "Against Heresies, Book $n, by Saint Irenaeus of Lyons. Translated by Alexander Roberts and William Rambaut."
  python3 -I tools/ocr_check.py out/against_heresies/book$n.txt $OCR > $T/ocr_check_$n.md
  python3 -I tools/punct_check.py out/against_heresies/book$n.txt $OCR --other $T/na_$n.txt --snippets > $T/punct_$n.md
done
```

- Comparison: 1,325 modernizations by New Advent, about 360 Wikisource readings confirmed with
  full context, 9 New Advent readings ("founded", "Soter", "buffeting"…), the rest decided by hand.
- OCR check: 99.7% of the words are covered by a 4-word OCR phrase; what remains flagged is OCR
  noise ("Æons" as "yEons", footnote digits, Latin) and printer's errors in both reprints.
- Punctuation: about 131,000 boundaries checked; 116 differ in every scan that has them
  (after requiring 6 of 8 surrounding words to match: a 3-word key alone found other passages).

## 3. Punctuation corrected against the scans (2026-12-14)

`punct_check.py` lists the places where both scans agree on punctuation that differs from the
merged text (and how New Advent reads them). After dropping footnote marks the OCR reads as "?"
and printed ellipses, every difference left was checked in the scans' own words:

- 3 sentence-level corrections, written by hand: Book I c. 14 "said:—Thou" → "said, Thou"; Book III
  c. 12 "saved:” Thus" → "saved.” Thus"; Book V c. 16 "created, Wherefore" → "created. Wherefore".
  Three places on the earlier list need no change. "the goods of another?" (Book V) and
  "obey Him.” And" (Book V c. 34; the second scan's two columns run together there, but read
  "Him.”® And lest the promise") were false alarms of the first, looser punct_check, which
  matched other passages with the same three words ("to those who obey Him; and the God").
  "Iu, Iu! Pheu, Pheu!—" (Book I c. 15) is already as printed.
- 82 commas, semicolons and colons, generated from the report: where both scans have the place
  and agree, the text's three words around it occur once, and 6 of the 8 words around it match.
  Each was written as an exact replacement of five words (`tools/against_heresies_fixes.tsv`,
  "both scans: ∅ → ,"), so text_prepare.py fails if one no longer fits.
- Two text errors found on the way: Book V c. 28 "year. 4. And" (a paragraph number both
  transcriptions left in the text) and Book II c. 19 "man. and not" (both scans: "man, and").
- After the corrections, 31 differences are left in the five books (`punct_after_N.md`): the
  OCR's footnote marks, specks read as full stops ("down. from", "because. they"), and places
  where the print's punctuation is kept on purpose ("Why call ye me, Lord", "I said, Ye").

## 4. The speech text (2026-12-14)

The same method as the Demonstration's speech500 (`docs/irenaeus-speech500.md`), with what the
ANF text needs on top. The general tools learnt it as options, so the Demonstration's speech file
is still byte for byte the same (SHA-256 `ff3691d7…`, and its changes list too):

- `speechfile.py`: one rule for headings (`HEADING`: "Chapter N.", "Preface.", "Book N."...),
  used by speech_prep, join, text_subset and pause_check (they knew only "Chapter N."); a new
  pause class `paragraph` (speech_assemble: 1.2 s), as ANF sections have several paragraphs.
- `speech_prep.py`:
  - `--curly-quotes`: “ ” become the « » marks the cuts at quotation ends use (they pair up in
    every line of the five books);
  - `--titles`: the line after a "Chapter N." heading is read after it, with a heading's pause;
  - `--parens comma`: an aside in parentheses is read between commas ("to the inexperienced,
    ridiculous as the expression may seem, more true than the truth itself"); Robinson's
    parentheses are insertions and still just lose their brackets;
  - `--rules` with `--prefix "Book N, "`: one rules file for the five books;
  - always, but absent from Robinson's text: square-bracketed insertions lose their brackets;
    Greek alone in brackets is dropped ("the letter Eta (η)"), other Greek stops the run until a
    rule handles it; Æ æ œ → Ae ae oe and accents dropped; "viz." → "namely", "St." → "Saint",
    "etc." → "et cetera"; a dash after a punctuation mark is dropped ("said:—", "head;”—").
- `tools/against_heresies_speech.tsv` (21 rules): the ten Homer references of Book I c. 9 spoken
  in full ("Odyssey, book 10, line 76"); Greek transliterated where its letters are the point
  ("Jesus (Iesous)", "Son (Huios)"); the two Greek verses of Book II c. 21 and 22 dropped with the
  note that their English follows; the Greek vowels of "Teitan" named; three Bible references.
- `join.py --titles`: chapter marks "Chapter 3: Texts of Holy Scripture…".

The speech files, `out/against_heresies/speech/bookN.speech500.txt` (`tools/against_heresies_book.sh
N speech`):

| Book | Lines | Titles | Paragraph ends | Quotation cuts |
|---|---|---|---|---|
| I | 1,195 | 31 | 123 | 80 |
| II | 1,272 | 35 | 145 | 62 |
| III | 1,169 | 25 | 102 | 141 |
| IV | 1,596 | 41 | 141 | 159 |
| V | 1,149 | 36 | 73 | 109 |

A scan of the five files finds no doubled punctuation, brackets, dashes, quote marks or Greek
left, and no line starting in lower case. Digits left: headings, the spoken references, "Jesus,
888", "the 101st Psalm".

## 5. Test render: Book I, title, Preface, Chapters 1 to 3 (2026-12-14)

`tools/against_heresies_book.sh N STEP...` renders a book (one VoxCPM2 cache for all five books,
since the key is voice and text), finishes it into M4B and MP3 (tags: "Against Heresies, Book I",
track N/5, the voice and translation in the comment) and checks it. `test` is Book I's first five
sections, 131 lines, about 32 minutes: the Gnostic names are dense there (Bythus, Proarche,
Ennoea, Sige, Nous, Monogenes, Pleroma, Aeons, Ogdoad, Horos, Achamoth), and its lines are reused
by the book.

A dry run (`--dry-run`) first wrote noise into the new cache, which the real render then refused
(as designed); the noise was moved away and the render started 20:11, at 1.8x realtime.

Also checked meanwhile: the Demonstration's British elder book (`tools/irenaeus_book.sh
british_elder_slow check`): WER 0.38%, no run of 3+ wrong words, 130 wpm; 2 of 66 line openings
misheard ("for that he is", "that is glory for", both in Hebrew-name passages); 8 quotation ends
inside a line with no pause (the known limit: cut only when both sides have 40 characters).

**Result** (render 20:11 to 20:27, 2.04x realtime; finish and check by 20:29): 33.3 minutes,
`out/against_heresies/british_elder_slow/test/against_heresies_test.m4b` and `.mp3`, with chapter
marks "Preface", "Chapter 1: Absurd ideas of the disciples of Valentinus…".

| | Test (Book I start) | Demonstration |
|---|---|---|
| WER | 2.4% | 0.38% |
| runs of 3+ wrong words | 2 ("Proarche, Propator" as "proarch propeta"; "in so far" as "insofar") | 0 |
| line openings misheard | 1 of 13 | 2 of 66 |
| sentence/quotation ends without pause | 0 | 8 |
| self-similarity mean / min | 0.916 / 0.821 | 0.915 / 0.788 |
| wpm | 122 | 130 |

The WER is the names: the recognisers don't know how to spell them. `tools/name_check.py` (new)
lists what both recognisers wrote for each occurrence of chosen words, from pilot_check's cached
transcripts. Of 191 occurrences of 33 names, most come back as printed from both (Pleroma, Bythus,
Monogenes, Aletheia, Logos, Zoe, Anthropos, Ecclesia, Horos, Sophia, Valentinus, Lytrotes,
Carpistes, Horothetes, Metagoges, Paracletus, Duodecad...). Heard otherwise by both: "Nous" as
"noose" (the Greek pronunciation, not the British "nowse"), "Sige" as "segae" (see-gay, Greek),
"Ennoea" as "enoia", "Stauros" as "storos", "Theletos" as "thalytos", and "Proarche" (once) as
"proarch". None calls for a respelling before listening; a respelling in
`tools/against_heresies_speech.tsv` re-renders only the lines it changes (the cache key is the
text). Words per minute are lower than the Demonstration's (122 against 130) because of the
paragraph pauses and the spoken chapter titles.

## 6. The five books (started 2026-12-14 20:29)

One chain, `tools/against_heresies_book.sh N speech render finish check` for N = 1 to 5, each
with a time limit of about twice its estimate (5, 6.5, 5.5, 7.5 and 5 hours), log
`out/against_heresies/british_elder_slow/books.log`; a watcher writes CPU, memory and swap to
`health.log` every 5 minutes and stops at the chain's end, an error, a 15-minute stall or 1 GB
more swap. Estimate at 122 wpm and 2.04x realtime: about 30 hours of audio, 15 hours of GPU.
Book I reuses the test's 131 lines (1,064 to render). Output:
`out/against_heresies/against_heresies_bookN_british_elder_voxcpm2_slow.m4b` and `.mp3`.

**Book I done 22:41**: rendered 20:29 to 22:39 (1,064 lines, 259 minutes in 130 minutes, 1.99x
realtime), 300.5 minutes in all; `out/against_heresies/against_heresies_book1_british_elder_voxcpm2_slow.m4b`
(148 MB) and `.mp3` (144 MB).

**Moved to tmux at 22:49**, at the user's request: the chain ran as a background task of the Claude
session, which a restart of the session would have stopped. Its check of Book I was stopped (no
rendering lost: Books II to V hadn't started) and the rest restarted in the tmux session
`against-heresies`, from `out/against_heresies/british_elder_slow/chain_rest.sh`: Book I's check,
then Books II to V. Watch it with `tmux attach -t against-heresies` (leave with Ctrl-B d); stop
it with Ctrl-C there or `tmux kill-session -t against-heresies`. The script passes a stop on to
the step that `timeout` runs in its own process group (tested on a dummy job first: both ways
leave no process behind). Same log (`books.log`, via `tee -ai`); health lines go to `health.log`
every 5 minutes from the script itself. The rule is now in `~/.claude/CLAUDE.md` for every project.

**Book I's check** (22:49 to 22:56): WER 1.53%, 124 wpm, self-similarity 0.914 (lowest 0.756),
loudness SD 0.11 dB; 5 runs of 3+ wrong words, all names or the Marcosian invocations ("Iu, Iu,
Pheu, Pheu"; "Messia Uphareg Namempsoeman…") and "in so far"; 5 of 114 line openings misheard;
6 sentence or quotation ends under 0.15 s.

**Cut-off endings, 22:59.** The user found a line of the Demonstration whose last word VoxCPM2
had cut off (`docs/irenaeus-audiobook.md`, section 10). `speech_render.py` now renders a line again
with other seeds when its last 20 ms are still loud, cached lines included. The chain was stopped
during Book II's render (23 lines in, rendered without the check; they are checked on the next
pass) and restarted from `chain_ends.sh` in the same tmux session: the Demonstration (23 lines
retried) and Book I are rendered again where needed, finished and checked; then Books II to V.

Retries: the Demonstration's 23 loud-ending lines all came out with a quiet end (23:00 to 23:02);
Book I's 36 likewise, except `cb3f842b`, still loud after 2 more tries (23:03 to 23:08). New M4B and
MP3 of both were built.

**Stale checks, found 2026-12-15 00:10.** The two checks after the retries took 19 s and 50 s
instead of about 7 minutes, and gave the earlier numbers again. `pilot_check.py` and
`pause_check.py` cached their transcripts per section number (`asr_*/NNN.*`) and reused them while
the file existed, even when the section's audio had changed. So these two checks describe the old
audio, and `pause_check` aligned old word times with new audio, which is most likely why Book I now
showed 179 sentence ends with less than 0.15 s (6 in its first check) and 1,754 pauses without
punctuation (894), and the Demonstration 47 (8) and 764 (606); the rechecks will tell. Fixed:
each transcript is stored with a fingerprint of the audio it came from (`NNN.src`, sha1 of the
samples), and a section whose audio changed is transcribed again. The existing transcripts have no
fingerprint, so the next check of each book transcribes everything once.

**Reboot for a macOS update, 2026-12-15.** The user has to restart the Mac within the hour; the
tmux session does not survive it. Book II's render was at line 350 of 1,217 at 00:00. Rendered
lines stay in the cache, but `speech_render.py` wrote each WAV straight to its final name, and a
stop during the write leaves a cut-off WAV that reads without error (tested: a file never closed
reads back as the audio written so far), which the next run would count as done. Fixed:
- a WAV is written as `KEY.wav.part` and renamed when complete; leftover `.part` files are deleted
  at the start;
- `timings.jsonl` gets its line after the WAV, so a WAV newer than `timings.jsonl` was written after
  the last logged line: at the start it is moved to `CACHE/unfinished/` and the line rendered again.
  This also covers the render that is running now, with the old code. Before relying on the rule, all
  four render caches were checked: no WAV newer than its `timings.jsonl` (all 1,576 WAVs of this
  cache have a line in it). Tested with a dry run: a WAV touched after the log is moved and rendered
  again, a `.part` file deleted, the third run finds everything done.

After the reboot, one command starts the rest (tmux session `against-heresies` again):

    bash out/against_heresies/british_elder_slow/start.sh

It runs `chain_books.sh demo-check 1-check 2 3 4 5`: the checks of the Demonstration and Book I
again (with fresh transcripts, about 15 minutes), then Books II to V (Book II's render resumes at
the first line not in the cache).

**After the reboot (macOS 27.2 to 27.3), 2026-12-15 01:36.** The reboot had stopped the chain
cleanly at 01:13:56 ("chain stopped by signal" in the log), at Book II's line 857 of 1,217; no WAV
was newer than `timings.jsonl`, no `.part` file. Started with `start.sh` at 01:36:16 (nice 0, tmux
server's parent PID 1). The rechecks, with fresh transcripts (101 and 33 sections transcribed
again):

| | WER % | 3+ word runs | openings misheard | sentence ends < 0.15 s | pauses without punctuation | silences inside words |
|---|---|---|---|---|---|---|
| Demonstration, before the retries | 0.38 | 0 | 2 of 66 | 8 | 606 | 54 |
| Demonstration, stale check (23:03) | 0.38 | 0 | 2 of 66 | 47 | 764 | 54 |
| Demonstration, recheck (01:42) | 0.40 | 0 | 2 of 66 | 8 | 610 | 59 |
| Book I, before the retries | 1.53 | 5 | 5 of 114 | 6 | 894 | 417 |
| Book I, stale check (23:11) | 1.53 | 5 | 5 of 114 | 179 | 1,754 | 381 |
| Book I, recheck (01:54) | 1.51 | 5 | 5 of 114 | 5 | 901 | 424 |

So the jumps in the stale checks came from the old transcripts, as supposed, and the retried
lines (23 and 36) changed the checks' numbers only slightly. Book II then resumed at 01:54: 912 of
its 1,272 lines cached, 360 to render (2.06x realtime, as before the update; nothing moved to
`unfinished/`).

**Books II to IV (2026-12-15 01:54 to 10:22).** Rendered, finished and checked without errors
(exit 0 each). Lines retried for a loud end: Book II 9 (all fixed), Book III 54 (4 still loud),
Book IV 53 (1 still loud).

| Book | min | WER % | 3+ word runs | openings misheard | wpm | self sim min | sentence ends < 0.15 s | pauses without punctuation | silences inside words |
|---|---|---|---|---|---|---|---|---|---|
| II | 368.9 | 1.13 | 2 | 5 of 146 | 130 | 0.737 | 7 | 1,140 | 271 |
| III | 311.8 | 0.57 | 2 | 5 of 193 | 129 | 0.765 | 23 | 825 | 94 |
| IV | 428.4 | 0.56 | 2 | 5 of 248 | 131 | 0.734 | 20 | 1,183 | 161 |

The runs: Book II "for ever impassible" (spelling) and "if He foreknew", heard "or if for knew"
by both (Chapter 17, the line at 2:48:23 to 2:48:43: to listen to); Book III "forasmuch" (spelling)
and "the token of the Virgin" (Chapter 21, 4:11:35), where Parakeet heard "of the world, of the
virgin" and Whisper the text; Book IV two Latin phrases ("rationalem acciperent escam", "quaerebant
faciem ejus"). Book IV's check took 40 minutes instead of about 15 (09:42 to 10:22, while the Mac
was in use); the render after it ran at its usual speed.

Lines still loud at the end after 2 retries, located with a script in the scratchpad (chapter and
time in the joined book): five of the six end mid-sentence at the 500-character limit, where the
voice runs on into the next line, so a loud end is expected there: Book I Ch. 24 at 3:59:34 ("Do
thou"), Book III Ch. 6 at 0:41:41+ ("Lest when"), Ch. 7 at 0:43:19+ ("In whom God"), Ch. 14 at
2:39:34+ ("for, sitting down"), Ch. 15 at 2:55:15+ ("their redemption"). One ends a sentence:
Book IV Ch. 4, "…were with them until John.", 0:26:20 to 0:26:27: to listen to.

**Name check, Books I to IV (2026-12-15 12:50).** Names per book: capitalised words that occur at
least twice mid-sentence and are not in `/usr/share/dict/words` (script `names.py` in the
scratchpad), plus 44 by hand (the dictionary knows Pleroma, Logos, Sophia and the like; the
heresiarchs and the bishops of Rome); `tools/name_check.py` on each book's transcripts. Occurrences:
933 of 97 names in Book I, 811 of 74 in II, 208 of 66 in III, 123 of 60 in IV (the Gnostic system
is in Books I and II). Nearly all come back as printed, or as a near spelling, from both
recognisers. Heard otherwise by both, so for the ear to judge:
- **Nous** (67 times in Books I and II): "noose" (the Greek vowel), not the British "nowse";
- **Ennoea** (35): "enoia" (also the Greek, *ennoia*);
- **Sige**, **Stauros**, **Theletos**, **Proarche**, **Caulacau**, **Oreus**: as in the test render
  (Greek-like vowels; "Oreus" heard as "aureus");
- **Iesous** (Book I, 3 times): heard as "isis" by both, each time: to listen to (Ch. 3 ff.);
- Parakeet writes "Isaiah" for **Esaias**, "Noah" for **Noe**, "prophet" for **Propator** (Whisper
  gets them), and both "Ephraim" for **Effrem**: the reading is right, the spelling archaic.

**Book V and the end (2026-12-15 10:22 to 13:06).** Book V rendered 10:22 to 12:52 (1,108 lines,
1.97x realtime: the Mac was in use, swap went from 5 to 11 GB), finished and checked; `chain exit`
13:06:58, every step exit 0. Lines retried for a loud end: 55, 2 still loud, both at sentence ends
(to listen to): Preface, "…lead them away from the truth." (ends 0:02:35), and Ch. 35, "…no more
place for them." (ends 4:37:21). Check: 287.9 min, WER 0.49 %, 4 runs, 1 of 153 openings misheard,
132 wpm, self sim min 0.766; 14 sentence ends under 0.15 s, 906 pauses without punctuation, 97
silences inside words. Three runs are Latin ("inscii ejus quae est", "observabit", "congruentiam
iis consequentem"); in the fourth Parakeet heard "…but ye have been justified, and ye have been
done. In the name of…" where Whisper heard the text (Ch. 11, the quotation's second occurrence,
1:19:30 to 1:19:47): to listen to, an added phrase is possible. Name check: 45 occurrences of 55
names, all fine; "Teitan" (Ch. 30) said "tay-tan", which is how the passage spells it apart from
"Titan".

**All five books:**

| Book | min | WER % | 3+ word runs | sentence ends < 0.15 s | wpm | M4B MB |
|---|---|---|---|---|---|---|
| I | 300.6 | 1.51 | 5 | 5 | 125 | 148 |
| II | 368.9 | 1.13 | 2 | 7 | 130 | 182 |
| III | 311.8 | 0.57 | 2 | 23 | 129 | 153 |
| IV | 428.4 | 0.56 | 2 | 20 | 131 | 211 |
| V | 287.9 | 0.49 | 4 | 14 | 131 | 142 |

28.3 hours in all; files `out/against_heresies/against_heresies_bookN_british_elder_voxcpm2_slow.m4b`
and `.mp3`.

## 7. Misread lines rendered again (2026-12-15 16:20)

Four lines that both recognisers misheard, also when transcribed by themselves. Test versions in
`out/against_heresies/british_elder_slow/candidates/`, each transcribed by both:

- **Iesous** (Book I Ch. 3, 14, 15; heard as "Isis", "Isissis", "Thishius"). Five spellings, each in
  all three lines with the seeds the book would use: Yaysoos, Yay-soos, Ee-ay-soos ("E. A. Seuss"),
  Yesous, Iaysous ("Thesus", "Iasis"). **Yesous** is the only one Whisper hears as the same word
  ("Yesus") in all three, beside a distinct "Jesus", and all three lines end quietly. The rules in
  `tools/against_heresies_speech.tsv` now say Yesous (with commas around it in Ch. 15); the speech
  text of Book I differs in these three lines only.
- **"For if He foreknew"** (Book II Ch. 17; heard as "For Orifor knew"). Seeds +1 to +5 all read it
  right, so it was the line's own seed. Taken: +1.

New: `speech_render.py --seeds TSV`, a list of lines with a chosen seed offset
(`tools/against_heresies_seeds.tsv`), so that a render from scratch gives the corrected reading
too. A cached version made with another offset goes to `cache/replaced/`; `cache/KEY.seed` records
the offset. Tested with a dry run (one line replaced, nothing to do on the next run).

Books I and II rebuilt with `chain_books.sh 1 2` (tmux session `against-heresies`, 16:26:45 to 16:37:06,
every step exit 0).
In the finished sections both recognisers now write "For if he foreknew", and "Yesus" in all three
places (Parakeet "Jesus" in Ch. 15). Checks: Book I WER 1.52 %, 5 runs, 5 sentence ends under
0.15 s (as before); Book II WER 1.13 %, 1 run instead of 2, 7 sentence ends under 0.15 s.

## Still to do

1. Doubtful spots. Each line transcribed by itself with both recognisers (2026-12-15 15:45), since
   a recogniser can make words up in a long piece:
   - cleared: Book V Ch. 11 (1:19:30; "and ye have been done" was Parakeet's invention) and Book III
     Ch. 21 (4:11:35; "the token of the Virgin" is heard right);
   - confirmed and rendered again (section 7): Book II Ch. 17 "For if He foreknew"; Book I Ch. 3, 14,
     15 "Iesous";
   - to listen to (the recognisers can't tell a clipped last word): Book IV Ch. 4 "...until John."
     (0:26:27); Book V Preface (0:02:35) and Ch. 35 (4:37:21). On René's list: [TODO.md](TODO.md).
2. Listen: the names' pronunciation can't be judged by the recognisers alone.
