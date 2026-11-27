# 1 Clement at a slower pace: log

**Question (2026-11-27):** the 1 Clement audiobook reads a bit fast for Lightfoot's long,
complex sentences. Can an existing voice read it significantly slower, or is a new voice
needed?

## Where the pace comes from

| Audiobook | Engine | Words/min | Speed control |
|---|---|---|---|
| `am_onyx` ([log](1clement-audiobook.md)) | Kokoro | 204 | `speed` argument of `tools/render.py`. Scales the predicted durations, so it's native |
| Tim Dillon clone ([log](1clement-audiobook-dillon.md)) | VoxCPM2 | 183 | none |
| Jay Dyer clone ([log](1clement-audiobook-dyer.md)) | VoxCPM2 | 161 | none |
| British elder ([log](1clement-audiobook-british-elder.md)) | VoxCPM2 | 152 | none |

- **VoxCPM2 has no speed setting.** Its `generate()` takes `inference_timesteps`,
  `cfg_value`, `instruct`, `ref_audio`, `prompt_audio`/`prompt_text` and `max_tokens`
  (mlx-audio's `voxcpm2.py`), and nothing for tempo.
- **In prompt mode it follows the reference's pace.** The British elder reference is 28
  words in 11.7 s (144 wpm), and the book came out at 152 wpm. The pilot found the same
  ([pilot-2026-11.md](pilot-2026-11.md), step 7): a reference read at 97 wpm gave 144 wpm.

That leaves three levers that keep a voice:

1. **Kokoro voices:** a lower `speed`.
2. **VoxCPM2 voices:** a slowed-down reference. The same voice, made slower with a
   pitch-preserving time stretch, so the model continues at that pace.
3. **Any voice:** time-stretch the finished audio. No new render needed.

## Test

On the title, greeting and chapter 1 (sections 000–002), which already exist in every
version and contain some of the book's longest sentences. Outputs in `out/slow_test/`
(gitignored).

### Measuring pace

`wpm` alone doesn't say *why* a reading sounds fast, so chapter 1 (233 words) is also
split into speech and pauses. A pause is a run of 20 ms frames more than 40 dB below the
section's loudest frame, at least 0.2 s long, not counting the silence at either end.
"Speaking rate" is words per minute of speech, with the pauses taken out.

### The existing voices

| Version | Duration | wpm | Pauses | Pause time | Pause share | Speaking rate |
|---|---|---|---|---|---|---|
| Kokoro `am_onyx` | 68.6 s | 204 | 14 | 7.9 s | 12% | 238 |
| Tim Dillon clone | 69.5 s | 201 | 5 | 3.2 s | 5% | 215 |
| Jay Dyer clone | 86.5 s | 162 | 17 | 12.0 s | 14% | 192 |
| British elder | 91.3 s | 153 | 22 | 8.0 s | 9% | 170 |

- **The British elder speaks slowly but hardly pauses.** It has the slowest speaking
  rate, but only 9% of the chapter is silence. It does pause at nearly every
  punctuation mark (23 pauses; chapter 1 has 24 marks: 14 commas, 4 full stops, 4
  question marks, 1 semicolon, 1 colon), but the pauses are short, about 0.35 s on
  average. In a sentence of 90 words, that's what makes it sound rushed.
- (Chapter 1 of the Dillon clone reads at 201 wpm. The book as a whole reads at 183.)

### Kokoro `am_onyx` with a lower `speed`

```bash
.venv/bin/python tools/render.py out/pilot/1clement.txt out/slow_test/onyx_08/sections am_onyx 0.8 --only 3
.venv/bin/python tools/render.py out/pilot/1clement.txt out/slow_test/onyx_07/sections am_onyx 0.7 --only 3
```

| Speed | Duration | wpm | Pause share | Speaking rate |
|---|---|---|---|---|
| 1.0 | 68.6 s | 204 | 12% | 238 |
| 0.8 | 83.3 s | 168 | 12% | 196 |
| 0.7 | 97.0 s | 144 | 12% | 169 |

Kokoro slows its words and its own pauses together, so the pause share stays at 12%. The
fixed silences that `render.py` adds (0.25 s between chunks, 0.5 s after the heading)
don't scale, so the duration grows a little less than `1/speed`.

### British elder, finished audio post-processed

No new render: the existing sections 000–002 are processed with sox's WSOLA time
stretch (`tempo -s`, tuned for speech; it keeps the pitch) and with a script that
lengthens the pauses the voice already makes (`pause_stretch.py`: every internal pause of
0.15 s or more becomes twice as long, at most 1.5 s, by inserting silence at its
midpoint; 0.15 s is longer than a stop consonant's closure).

```bash
sox in.wav out.wav tempo -s 0.85                                        # time stretch
.venv-mlx/bin/python tools/pause_stretch.py IN_DIR OUT_DIR 2.0          # longer pauses
```

| Processing | Duration | wpm | Pause share | Speaking rate |
|---|---|---|---|---|
| none | 91.3 s | 153 | 9% | 170 |
| tempo 0.85 | 107.4 s | 130 | 9% | 146 |
| tempo 0.80 | 114.1 s | 123 | 9% | 137 |
| pauses ×2 | 99.1 s | 141 | 16% | 171 |
| pauses ×2, then tempo 0.90 | 110.2 s | 127 | 16% | 153 |

The pauses the script lengthens sit at about −62 dBFS (median; 90th percentile −54),
about 50 dB below the speech, so the inserted digital silence shouldn't be audible.
If a gap ever sounds like it "goes dead" on headphones, fill it with a copy of the
pause's own noise instead of zeros.

A first attempt at the sox commands built the factor in the shell and passed `0.08`,
which sox refused (`factor must be between 0.1 and 100`). Writing the factors out fixed it.

### British elder, re-rendered from a slowed reference

The reference (`out/1clement_british_elder/ref.wav`, 144 wpm) slowed with
`sox … tempo -s` to 0.80 (14.6 s, 115 wpm) and 0.70 (16.7 s, 103 wpm). The transcript
stays the same. Then the title, greeting and chapter 1 were rendered exactly as in the
book (prompt mode, seed 0):

```bash
T=out/slow_test; E=out/1clement_british_elder
sox $E/ref.wav $T/elder_ref080.wav tempo -s 0.80
.venv-mlx/bin/python tools/pilot_render.py voxcpm2 out/pilot/1clement.txt $T/elder_ref080/sections \
  $T/elder_ref080.wav $E/ref.txt --vox-mode prompt --only 3
```

| Reference | Chapter 1 | wpm | Pause share | Speaking rate |
|---|---|---|---|---|
| original (144 wpm) | 91.3 s | 153 | 9% | 170 |
| tempo 0.80 (115 wpm) | 109.7 s | 127 | 10% | 144 |
| tempo 0.70 (103 wpm) | 121.0 s | 115 | 10% | 130 |
| tempo 0.80, then pauses ×2 | 120.9 s | 116 | 19% | 145 |

- **The model follows the slowed reference almost one-for-one** (0.80 → 0.83× the
  rate, 0.70 → 0.75×). It slows the speech itself, not by stretching the audio.
- **It keeps its short pauses** (still 10%), so lengthening the pauses on top is
  what gives the long sentences room to breathe.
- Render speed unchanged: 1.9–2.1x realtime, peak 11.6 GB.

### Quality check

`pilot_check.py --chunk-starts` on all the British elder variants, with the
**original** reference, so "ref sim" says whether it's still the same voice:

| Variant | Audio | WER | 3+ word errors | Chunk openings misheard | Ref sim | Self sim (mean / p5 / min) | wpm (median) |
|---|---|---|---|---|---|---|---|
| original | 1.9 min | 0.00% | 0 | 0 of 2 | 0.834 | 0.930 / 0.896 / 0.874 | 148 |
| slowed reference 0.80 | 2.3 min | 0.00% | 0 | 0 of 2 | 0.820 | 0.917 / 0.864 / 0.860 | 127 |
| slowed reference 0.70 | 2.6 min | 0.34% | 0 | 0 of 2 | 0.813 | 0.917 / 0.889 / 0.880 | 115 |
| tempo 0.85 | 2.3 min | 0.00% | 0 | 0 of 2 | 0.815 | 0.918 / 0.884 / 0.873 | 126 |
| tempo 0.80 | 2.4 min | 0.00% | 0 | 0 of 2 | 0.812 | 0.921 / 0.887 / 0.876 | 118 |
| pauses ×2 | 2.1 min | 0.00% | 0 | 0 of 2 | 0.817 | 0.920 / 0.883 / 0.788 | 136 |
| pauses ×2, tempo 0.90 | 2.3 min | 0.00% | 0 | 0 of 2 | 0.812 | 0.920 / 0.883 / 0.880 | 122 |

- **All of them are still the same voice.** Ref sim drops from 0.834 to 0.81–0.82.
  For comparison, the two different takes of this description scored 0.549 against
  each other.
- **The one error at 0.70:** both recognisers hear "ye charge" for "ye charged". The
  final *-d* is swallowed. The other differences ("honour", "two") are the recognisers'
  spelling. So 0.70 is about as far as the reference can be slowed.
- **pauses ×2 alone (0.00% WER) can't have changed any words**, since the speech itself is
  untouched. Its lower self-sim minimum (0.788) is the same effect as chapter 32 in the
  book: a 6 s window that's now mostly silence.
- **The numbers can't tell whether it sounds natural.** That has to be judged by ear:
  WSOLA can sound slightly phasey, and pauses can sound too long.

## Listening

Chapter 1 (`002.wav`) of each variant, all in `out/slow_test/`:

| Variant | File | wpm |
|---|---|---|
| original | `elder_base/sections/002.wav` | 153 |
| pauses ×2 | `elder_pauses2x/sections/002.wav` | 141 |
| slowed reference 0.80 | `elder_ref080/sections/002.wav` | 127 |
| pauses ×2, tempo 0.90 | `elder_pauses2x_t090/sections/002.wav` | 127 |
| tempo 0.85 | `elder_post085/sections/002.wav` | 130 |
| slowed reference 0.80, pauses ×2 | `elder_ref080_pauses2x/sections/002.wav` | 116 |
| slowed reference 0.70 | `elder_ref070/sections/002.wav` | 115 |
| Kokoro `am_onyx` 0.8 / 0.7 | `onyx_08/…`, `onyx_07/sections/002.wav` | 168 / 144 |

## Conclusion so far

**No new voice is needed.** Every existing voice can be slowed down:

- **British elder (and the other VoxCPM2 voices):** re-render from a reference slowed
  to 0.80, then lengthen the pauses ×2: chapter 1 goes from 153 to 116 wpm, with the
  pause share up from 9% to 19%, no word errors, and the same voice. A full re-render
  takes about an hour (about 105 minutes of audio at about 1.9x realtime). The Dyer and
  Dillon clones work the same way (their reference sets their pace too), but that
  hasn't been tested.
- **Without re-rendering:** lengthen the pauses of the existing book (153 → 141 wpm,
  speech untouched), optionally with a 0.90 tempo on top (→ 127 wpm). That takes minutes.
- **Kokoro `am_onyx`:** `speed` 0.7 (144 wpm). The whole book renders in about 6
  minutes. Its pause share stays at 12%, so the pauses get slower but not relatively
  longer.

## Full book: Jay Dyer clone, slowed

The user chose to start with the Jay Dyer voice, slowed (2026-11-27). **Private listening
only**, like the original ([1clement-audiobook-dyer.md](1clement-audiobook-dyer.md)):
everything stays in the gitignored `out/`.

### Settings

- **Reference:** `out/pilot/dyer/dyer_ref.wav` (42 words in 16.7 s, 151 wpm, 24 kHz, a
  real recording) slowed with `sox … tempo -s 0.80` to `out/1clement_dyer_slow/ref080.wav`
  (20.9 s, 121 wpm). The transcript is unchanged.
- **Everything else as in the original Dyer book:** VoxCPM2 bf16, prompt mode, seed 0,
  300-character chunks. The capitalisation fix for chunk openings
  ([1clement-audiobook-dillon.md](1clement-audiobook-dillon.md), step 2a) is now in
  `pilot_render.py`, so it applies to this book, unlike the original.
- **No pause lengthening.** This voice already pauses a lot (14% of chapter 1; the original
  book has 131 pauses of 1.5 s or more, which the user chose to keep). It can still be done
  afterwards on the finished sections with `tools/pause_stretch.py`, without re-rendering.

```bash
B=out/1clement_dyer_slow; mkdir -p $B
sox out/pilot/dyer/dyer_ref.wav $B/ref080.wav tempo -s 0.80
cp out/pilot/dyer/dyer_ref.txt $B/ref.txt
.venv-mlx/bin/python tools/pilot_render.py voxcpm2 out/pilot/1clement.txt $B/sections \
  $B/ref080.wav $B/ref.txt --vox-mode prompt
```

### Test: the first 3 sections

Rendered first with `--only 3` into the book's own folder. The full run then skips them.
Chapter 1 took 65.9 s for 104.6 s of audio (1.59x realtime, peak 10.7 GB).

| Version | Chapter 1 | wpm | Pause share | Speaking rate | Pauses ≥ 1 s (sections 0–2) |
|---|---|---|---|---|---|
| original | 86.5 s | 162 | 14% | 192 | 1.54, 1.44, 1.42 s |
| slowed 0.80 | 104.6 s | 134 | 10% | 150 | 1.24, 1.22 s |

`pilot_check.py --chunk-starts` against the **original** reference (the old sections copied
to `out/slow_test/dyer_base/`):

| Version | Audio | WER | 3+ word errors | Chunk openings misheard | Ref sim | Self sim (mean / p5 / min) | wpm |
|---|---|---|---|---|---|---|---|
| original | 1.9 min | 0.34% | 0 | 0 of 2 | 0.779 | 0.887 / 0.851 / 0.841 | 162 |
| slowed 0.80 | 2.2 min | 0.68% | 0 | 0 of 2 | 0.718 | 0.880 / 0.841 / 0.820 | 134 |

- **Words:** the one new error is "ye enjoined modest" heard as "enjoin" by both
  recognisers (and "ye charged" as "charge" by Whisper alone). That's a swallowed *-ed*,
  as in the British elder at 0.70. "meet"→"meat" and the inserted "one" ("Chapter 1")
  are in the original too.
- **Voice similarity drops more than for the British elder** (0.779 → 0.718, against
  0.834 → 0.820). Most of that drop is already in the stretched clip itself: original
  reference vs slowed reference (ECAPA, whole clip) is **0.954** for Dyer, against 0.978
  for the British elder at 0.80 (0.954 at 0.70). A real recording loses more in the WSOLA
  stretch than a clean synthetic one, and slower speech also shifts the embedding a
  little. 0.718 is still clearly the same speaker (whole-book average of the original:
  0.763; two different British elder takes: 0.549), but whether the voice still sounds
  like him has to be judged by ear.

The full render was started right after this test.

**The user's listening verdict on chapter 1:** "he sounds a bit groggy now, but it's
okay." Accepted as it is. If that's ever unwanted, a milder slowdown (reference at 0.85)
should sound less groggy and still read noticeably slower.

### Render

The remaining 64 sections (chapters 2–65): all 67 together come to 102.6 minutes of audio
in 55.4 minutes (1.85x realtime), peak 11.2 GB. No section failed or needed re-rendering.

### Checks

`pilot_check.py --chunk-starts` on all 67 sections, against the original reference
(`out/1clement_dyer_slow/check.txt`):

| Version | Audio | WER | 3+ word errors | Chunk openings misheard | Ref sim | Self sim (mean / p5 / min) | Loudness spread | wpm (median) | Clipped |
|---|---|---|---|---|---|---|---|---|---|
| original (from its log) | 83.9 min | 0.82% | 0 | 3 of 38, then 2 after re-rendering ch. 35 | 0.763 | 0.864 / 0.800 / 0.471 | 0.53 dB | 161 | 0 |
| slowed 0.80 | 102.6 min | 0.88% | 0 | 2 of 38 | 0.706 | 0.861 / 0.787 / 0.449 | 0.55 dB | 132 | 0 |

- **Nothing skipped, repeated or invented.** WER is at the original's level.
- **Neither flagged chunk opening is a real error.** Section 11 (chapter 10): the voice says
  "to thy seed for ever. And I will make…", and both recognisers write "forever". That
  spelling difference sits right before the chunk opening, so the check counts it. The
  original book has the same words, with "for ever" written by Parakeet. Section 45 (chapter 44),
  "for long time" → "for a long": the recognisers modernising the archaic phrase, as in the
  original book.
- **The three lowest voice windows are measurement artifacts.** Each is a 6 s window that's
  only about a third speech: the last 3.2 s of chapter 20 (0.449, "…for ever and ever." and
  the trailing silence), and the heading plus its pause at the start of chapter 55 (0.549,
  also the lowest in the original book) and chapter 5 (0.583).
- **Voice similarity 0.706 vs 0.763:** the same drop the 3-section test showed (see above).

Pace and pauses across the whole book (`tools/pace.py`'s method, all 67 sections, 13,451
words):

| Version | Duration (sections) | wpm | Pause share | Speaking rate | Pauses ≥ 1.5 s | Longest |
|---|---|---|---|---|---|---|
| original | 83.8 min | 160 | 17% | 196 | 107 | 2.4 s |
| slowed 0.80 | 102.6 min | 131 | 15% | 157 | 131 | 2.5 s |

The original log counts 131 long pauses in the original book with a different method, so
only the two figures in this table can be compared with each other.

### Join, encode, verify

```bash
B=out/1clement_dyer_slow
.venv-mlx/bin/python -I tools/join.py $B/sections $B/joined.wav $B/chapters.txt   # 67 sections, 103.7 min
C="Synthetic voice (VoxCPM2 clone). Private copy, not for distribution."
ffmpeg -i $B/joined.wav -i $B/chapters.txt -map 0:a -map_metadata 1 -map_chapters 1 -metadata comment="$C" \
  -ac 1 -c:a aac_at -b:a 64k -movflags +faststart out/1clement_dyer_voxcpm2_slow.m4b
ffmpeg -i $B/joined.wav -i $B/chapters.txt -map 0:a -map_metadata 1 -map_chapters 1 -metadata comment="$C" \
  -ac 1 -c:a libmp3lame -b:a 64k -id3v2_version 3 out/1clement_dyer_voxcpm2_slow.mp3
```

| File | Codec | Duration | Bitrate | Size | Chapters |
|---|---|---|---|---|---|
| `out/1clement_dyer_voxcpm2_slow.m4b` | AAC, 48 kHz mono | 1:43:43 | 65.5 kbps | 51.0 MB | 67 |
| `out/1clement_dyer_voxcpm2_slow.mp3` | MP3, 48 kHz mono | 1:43:43 | 64.0 kbps | 49.8 MB | 67 |

- **Chapters:** both files report the same start times: Title 0:00, Greeting 0:10,
  Chapter 1 0:31, …, Chapter 64 1:42:00, Chapter 65 1:42:49.
- **Tags:** title, artist and the private-copy comment are present in both.
- **The original Dyer files are unchanged** (`out/1clement_dyer_voxcpm2.*`, 1:24:53).
- **Cleaned up:** the joined WAV (574 MB) was deleted after encoding.
- **Kept:** the 67 section WAVs, transcripts, `chapters.txt` and the slowed reference, in
  `out/1clement_dyer_slow/` (565 MB), so single sections can be re-rendered or the pauses
  adjusted without starting over. The test renders in `out/slow_test/` (122 MB) can be
  deleted once the other voices are decided.

## Full book: British elder, slowed, pauses doubled

The user asked for the British elder next (2026-11-27), with the suggested settings:
reference slowed to 0.80, then pauses ×2 (116 wpm in the test). This version **may be
published**, under the same reasoning as the original
([1clement-audiobook-british-elder.md](1clement-audiobook-british-elder.md)).

### Settings

- **Reference:** `out/1clement_british_elder/ref.wav` (144 wpm) slowed with
  `sox … tempo -s 0.80`. It's the same file the test used (`out/slow_test/elder_ref080.wav`),
  copied to `out/1clement_british_elder_slow/ref080.wav` (14.6 s, 115 wpm). The
  transcript is unchanged.
- **Render:** as the original British elder book: VoxCPM2 bf16, prompt mode, seed 0,
  300-character chunks, capitalised chunk openings. The output goes to `sections_raw/`.
- **Pauses:** `tools/pause_stretch.py sections_raw sections 2.0`. Every internal pause of
  0.15 s or more is doubled, up to 1.5 s at most. The speech itself is untouched.
- **3 sections reused** from the test (title, greeting, chapter 1): same reference file,
  mode, seed and settings. Their timings are marked `"reused_from"`.

```bash
B=out/1clement_british_elder_slow; mkdir -p $B/sections_raw
sox out/1clement_british_elder/ref.wav $B/ref080.wav tempo -s 0.80
cp out/1clement_british_elder/ref.txt $B/ref.txt
.venv-mlx/bin/python tools/pilot_render.py voxcpm2 out/pilot/1clement.txt $B/sections_raw \
  $B/ref080.wav $B/ref.txt --vox-mode prompt
.venv-mlx/bin/python tools/pause_stretch.py $B/sections_raw $B/sections 2.0
```

### Render

Started 22:10 for the remaining 64 sections (chapters 2–65): 101.9 minutes of audio in
51.4 minutes (1.98x realtime), peak 11.6 GB. No failures. `pause_stretch.py` then
lengthened 2,021 pauses in total, adding 11.97 minutes.

| Version | Duration (sections) | wpm | Pause share | Speaking rate | Pauses ≥ 1.5 s |
|---|---|---|---|---|---|
| original | 87.6 min | 153 | 10% | 173 | 0 |
| slowed render (`sections_raw/`) | 104.2 min | 129 | 12% | 148 | 0 |
| pauses ×2 (`sections/`, final) | 116.1 min | 116 | 21% | 149 | 152 (all at the 1.5 s cap) |

### Join, encode

As for the original British elder book, with the same comment tag ("Narrated by a
synthetic voice, designed with VoxCPM2 (Apache 2.0). Translation by J. B. Lightfoot (1891),
public domain."), written to `out/1clement_british_elder_voxcpm2_slow.m4b` and `.mp3`:
1:57:16, 67 chapters (Chapter 65 at 1:56:18), 57.6 / 56.3 MB. The joined WAV was deleted.

### Checks

`pilot_check.py --chunk-starts` on `sections_raw/` and `sections/` was started in the
background and writes to `out/1clement_british_elder_slow/check.txt`. The session ended at
the user's request before it finished, so **its results haven't been reviewed yet**.
