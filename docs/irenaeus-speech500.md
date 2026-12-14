# How the speech500 text was made (Irenaeus audiobook)

*Written 2026-12-14. The full log, with every measurement, is
[irenaeus-audiobook.md](irenaeus-audiobook.md) (sections 7 to 9).*

**speech500** is the version of *The Demonstration of the Apostolic Preaching* (tr. J. Armitage
Robinson, 1920) that the audiobooks are rendered from. It is the text exactly as the voice
model is to read it, cut into one line per model call, with each line tagged with the pause
that should follow it. The name comes from its longest allowed line, 500 characters. It won
an A/B test against the old chunked pipeline and three other variants ([below](#the-ab-test)).

## Why

The old pipeline (`pilot_render.py`) cut the text into chunks of up to 300 characters and let
the model make its own pauses. That had three problems a listener can hear:

- **Quotation ends got no pause.** Irenaeus keeps switching between Scripture and his own
  comment, often in mid-sentence. In print the italics show where a quotation stops; read
  aloud, the switch got 0.37 s, the same as a comma.
- **Sentence ends got whatever the voice made:** 0.54 s inside a chunk, 0.67 s where a chunk
  ended, and in some places almost nothing.
- **Cuts in mid-sentence** restarted the voice's intonation, and two chunk openings in the test
  chapters were misheard.

The speech text fixes this by making every pause deliberate: the model reads one line at a
time, and the silences between lines are added afterwards, with a set length for each kind
of break.

## The pipeline

```
irenaeus.txt          reading text, as printed
  ↓ irenaeus_quotes.py
irenaeus.marked.txt   + « » around the quotations
  ↓ speech_prep.py --limit 500
irenaeus.speech500.txt   one line per model call, each tagged with its pause
  ↓ speech_render.py      one VoxCPM2 call per line, cached
  ↓ speech_assemble.py    lines + a fixed silence per tag → one WAV per chapter
  ↓ join.py, ffmpeg       chapters joined, chapter marks, M4B and MP3
```

Each step only adds to the one before: the reading text is never changed.

```bash
python3 -I tools/irenaeus_quotes.py out/irenaeus/irenaeus.txt out/irenaeus/src/pearse.html \
  out/irenaeus/src/ccel.html out/irenaeus/irenaeus.marked.txt
python3 -I tools/speech_prep.py out/irenaeus/irenaeus.marked.txt out/irenaeus/irenaeus.speech500.txt \
  --rules tools/irenaeus_speech_rules.tsv --limit 500
tools/irenaeus_book.sh british_elder_slow render finish check     # steps 4 and 5, then the checks
```

| File | SHA-256 |
|---|---|
| `out/irenaeus/irenaeus.txt` | `d57d9c308c58a2b7272ba813d84d215c8058b9be479dbac770e3fe6fe90616f2` |
| `out/irenaeus/irenaeus.marked.txt` | `8f1dcbfe88043f98358d9bd1d4b48b55cf0d488043b50116abaf49d4ad144bd4` |
| `out/irenaeus/irenaeus.speech500.txt` | `ff3691d7b0693d7ed6f55d0cd2734377b67a72941ba323f2f058bb02091f8629` |

### 1. The reading text: `irenaeus.txt`

Robinson's translation as printed: a title section and chapters 1 to 100, 19,145 words. It
was merged from two transcriptions (Roger Pearse's on tertullian.org, and CCEL's), with the
OCR of the archive.org scan breaking ties, and the punctuation checked against the scan
(log, sections 1 to 4).

### 2. Marking the quotations: `irenaeus_quotes.py` → `irenaeus.marked.txt`

Robinson prints the Scripture he quotes in italics, and both transcriptions keep them. The
script aligns each transcription's words with the reading text and carries the italics
over; a word counts as italic if either transcription has it in italics (they agree on
99.86% of the words). Then:

- a run of italic words is a **quotation** if it is at least 4 words long. Runs separated by up
  to 2 plain words ("For I desire mercy, *He saith*, and not sacrifice") or by a bracketed
  insertion count as one;
- shorter runs are single words cited from a passage ("for the star appeared"), and get no
  marks;
- « and » go around whole words with their punctuation: `«Blessed is ... ungodly:» that is, ...`

The result has 180 marked quotations. Removing the marks gives back the reading text exactly.

### 3. The speech text: `speech_prep.py --limit 500` → `irenaeus.speech500.txt`

This step decides what the model reads and where each model call starts. Every change to the
words or punctuation is listed in `out/irenaeus/irenaeus.speech500.txt.changes.tsv`.

**Text changes** (101 in all):

| Change | Count | Example |
|---|---|---|
| Book rules (`tools/irenaeus_speech_rules.tsv`) | 3 | c. 26: a real aside in brackets is set off with commas; c. 97: "her (i. e. wisdom):" → "her, that is, wisdom:"; c. 95: "any more—I mean," → "any more, I mean," |
| Translator's insertions in brackets | 84 | "before the sun (is) thy name" → "before the sun is thy name"; "power(s)" → "powers" |
| Dashes | 14 | a pair becomes a pair of commas; a single dash becomes a semicolon |

Left as printed: the archaic forms (hath, saith, shew, stablish) and the Hebrew of Genesis
1:1 in c. 43, which Robinson notes "has been corrupted in transmission".

**Cuts**, where a new model call starts:

1. **At every sentence end.**
2. **Where a quotation ends in the middle of a sentence,** if both sides have at least 40
   characters. That gives 55 cuts; the other quotations end with their sentence, or too close
   to one end of it.
3. **In a line still longer than 500 characters,** at its strongest break: a quotation's end,
   then `;` or `:`, then a comma before a conjunction, then any comma. Among breaks of that
   strength, the most even split wins. Only 11 cuts of this kind were needed; at a 300
   character limit there were 72, which is why 500 was chosen.

A line that starts in mid-sentence gets a capital first letter: without one, VoxCPM2 garbled
such openings in earlier books ([1clement-audiobook-dillon.md](1clement-audiobook-dillon.md)).
The « » marks themselves are removed; the model never sees them.

**The format** ([`tools/speechfile.py`](../tools/speechfile.py)): one line per model call,
`TEXT<TAB>TAG`, chapters separated by blank lines. The tag names the pause after the line:

| Tag | Where | Lines |
|---|---|---|
| `heading` | after "Chapter N." | 100 |
| `sentence` | at a sentence end | 441 |
| `quote` | where a quotation ends mid-sentence | 55 |
| `clause` | at a `;` or `:` mid-sentence | 11 |
| `end` | after a chapter's last line | 101 |

708 lines in all; median length 142 characters, longest 500.

**Example, chapter 2.** Irenaeus quotes Psalm 1 and explains it phrase by phrase; each switch
back to his own words now has a cut and a pause:

```
Wherefore the Holy Spirit says by David: Blessed is the man who hath not walked in the counsel of the ungodly:	quote
That is, the counsel of the nations which know not God: for those are ungodly who worship not the God that truly is.	sentence
And therefore the Word says to Moses: I am He that is:	quote
But they that worship not the God that is, these are the ungodly.	sentence
```

### 4. Rendering: `speech_render.py`

One VoxCPM2 call per line (`mlx-community/VoxCPM2-bf16`, in prompt mode: the reference audio
and its exact transcript are given as the start of the speech, and the model continues in
that voice and at that pace).

- **Voice:** the British elder, a voice designed with VoxCPM2 (not cloned from a person), with
  its reference slowed to 0.80 using `sox tempo -s 0.80` (`out/1clement_british_elder_slow/ref080.wav`).
  The private Jay Dyer copy uses his own reference at normal tempo.
- **Cache:** each line's audio is saved under a key made from the voice (the reference audio's
  bytes, its transcript, the mode and the seed) and the line's exact text. A line is never
  rendered twice, and lines shared between test variants sound identical in each, which made
  the A/B listening fair.
- **Seed:** taken from the same key, so rendering a line again gives the same audio.
- **Progress:** one printed line per model call, so a stuck call shows at once.

### 5. Assembling: `speech_assemble.py`, then `join.py`

Each line is trimmed to its speech (10 ms frames within 50 dB of the line's loudest frame),
plus 0.05 s on either side, and followed by the silence for its tag:

| Tag | Silence | Measured pause (test) |
|---|---|---|
| `heading` | 0.9 s | 1.05 s |
| `sentence` | 0.7 s | 0.85 s |
| `quote` | 0.5 s | 0.63 s |
| `clause` | 0.35 s | 0.47 to 0.58 s (4 cuts) |
| `end` | 0.5 s | + 1 s from `join.py` |

The measured pause is the silence plus the two margins plus the voice's own breath at the end
of a line. `join.py` then adds 1 s between chapters, writes the chapter marks ("Title",
"Chapter 1" to "Chapter 100") and the tags; `ffmpeg` encodes the M4B (AAC 64k) and MP3.

Because the silences are added here, not by the model, **the pauses can be changed in seconds,
without the GPU:**

```bash
GAPS=sentence=0.9,quote=0.7 tools/irenaeus_book.sh british_elder_slow finish
```

## The A/B test

`tools/irenaeus_speech_test.sh` rendered seven test chapters (the title and cc. 2, 8, 27, 34,
43, 96, about 15 minutes) with the old pipeline and four speech-text variants, all in the
slowed British elder. Then `pilot_check.py` transcribed them, and `pause_check.py` measured
the pause at every word boundary by type of break.

| | Old pipeline | speech500 |
|---|---|---|
| Word error rate | 0.89% | **0.59%** |
| Misheard openings after a cut | 2 of 15 | **0** |
| Pause at sentence ends | 0.54 s inside a chunk, 0.67 s at a chunk end | **0.85 s, every one** |
| Pause where a quotation ends mid-sentence | 0.37 s | **0.63 s** |
| Sentence or quotation ends with under 0.15 s | 1 | 0 |
| Pace, pauses included | 132 wpm | 133 wpm |

The other variants (cut at 300 characters; colons that don't introduce a quotation turned
into semicolons or full stops) did no better and cut long sentences more often. At 133 wpm
the pace is on the 130 wpm target for dense texts, so the pauses weren't stretched.

## What it doesn't do

- **The voice's own phrasing pauses stay.** Inside a line, the model still pauses where it
  likes: 60 pauses of 0.25 s or more with no punctuation in the test chapters, at natural
  phrase breaks ("twelve who were sent | cast the whole"). The old pipeline had as many.
- **Commas are left to the voice** (median 0.30 s). No line was cut at a comma.
- **Pronunciation isn't changed:** no respellings for names or archaic words. The word error
  rate suggests none was needed, but only listening can tell for words like "shew".

## Another book

The tools aren't tied to Irenaeus except for the quotation marking:

- the reading text needs the same layout (a title block, then "Chapter N." blocks);
- the « » marks can come from the book's own italics, as here, or be added by hand. Without
  them, the speech text still gets exact sentence pauses but no quotation pauses;
- book rules are optional (`--rules`, a TSV of section, old, new, reason);
- the web interface does the same in its Audiobook tab, with "Method: Speech text"
  ([webui.md](webui.md)).
