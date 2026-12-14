# Web interface: log

Built 2026-12-14. The user asked for a web interface that gives easy access to all the
options assembled in this repo: the engines, voices, audiobook pipelines, pace and pause
controls, checks and exports.

```bash
./webui.py --open            # http://127.0.0.1:8770 (--port to change it)
```

Ctrl-C stops the server and the job it is running. A stopped job can be resumed from the
page: renders skip the sections and lines that already exist.

## What's on the page

| Tab | What it does | Runs |
|---|---|---|
| **Speak** | A text, read by any engine, in any of its voices, with its options; one WAV | `tts.py` (Piper, Kokoro), `coqui.py` (XTTS-v2), `tools/pilot_render.py` (the MLX engines), then `pause_stretch.py` and `pilot_join.py` |
| **Audiobook** | A reading text from `out/` or pasted; the whole book or the first N sections; M4B/MP3 with chapters, MP4 with a picture; optional checks | `tools/render.py` (Kokoro) or `pilot_render.py`, or for VoxCPM2 the speech-text pipeline (`speech_prep.py`, `speech_render.py`, `speech_assemble.py`); `join.py`; `ffmpeg`; `pilot_check.py`, `pause_check.py` |
| **Voices** | The reference voices for the cloners: listen, read the transcript, make a slowed copy; add one by uploading, by recording in the browser, or by designing one with VoxCPM2 | `sox tempo -s`, `ffmpeg`, `tools/voice_design.py` |
| **Live** | Real-time speech from typed text, through the Mac's speakers; stop, switch voice | `tools/rt_tts.py --stdin` |
| **Library** | Every audio file in `out/` (minus section WAVs and caches), playable, with an export to MP3/M4B/MP4 for WAVs | `ffmpeg` |

The **Jobs** panel on the right shows the queue and history. Each job shows its audio
(with players), its sections, its commands, and its log. Buttons: cancel, resume or run
again, check words and voice, export, and for a designed voice, keep a take as a
reference voice.

Every option the tools have is in the page:

- **Engines:** Kokoro, Piper, Phonon, Voxtral (preset voices); VoxCPM2, OmniVoice, Audio8,
  Drama 3, XTTS-v2 (cloning; XTTS also has 58 built-in speakers). Each engine shows its
  licence, whether its output may be published, and whether it's on disk or will download.
- **Pace:** Kokoro and Piper have a speed. The cloners copy their reference's pace, so they
  get a **reference pace** slider: the reference is slowed with `sox tempo -s` before
  rendering (0.80 ≈ 130 wpm, as in [1clement-slower-pace.md](1clement-slower-pace.md)).
- **Pauses:** "Longer pauses" runs `pause_stretch.py` on the rendered sections (×2 for the
  slowed British elder book). In the speech-text method, the silence after each kind of
  line end (heading, sentence, quote, clause, comma, word, end) is set directly, and
  `--stretch` lengthens the pauses inside lines
  ([irenaeus-audiobook.md](irenaeus-audiobook.md), sections 7–8).
- **VoxCPM2:** cloning mode (prompt, ref, both) and seed. **Speech text:** line limit,
  shortest piece, clause colons (keep, semicolon, full stop) and book rules (TSV files in
  `tools/`). A `*.speech.txt` file is rendered as it is.
- **Output:** title, artist, album, comment tags; M4B and MP3 with chapter marks; MP4 from
  an uploaded picture ([audio-to-video.md](audio-to-video.md)).
- **Checks:** `pilot_check.py` (WER from Parakeet and Whisper, chunk openings, clone
  similarity, loudness) with the text's language, and `pause_check.py`.

"Show commands" on the Speak and Audiobook tabs prints the commands a job would run without
starting it.

## Design decisions

- **The page runs the repo's own tools; it doesn't reimplement them.** A job is a list of
  commands, each under the venv it needs (`.venv` for Piper and Kokoro, `.venv-coqui` for
  XTTS, `.venv-mlx` for the rest). The page shows the commands of every job, so anything
  made in the browser can be redone in a terminal, and fixes to the tools reach the web
  interface by themselves.
- **One job at a time.** Jobs wait in a queue, because memory is the limit on the M3 Max
  (48 GB): VoxCPM2 takes about 10 GB, Drama 3 about 29 GB. The Live tab is separate (it
  keeps its model loaded) and warns when a job is running at the same time.
- **Files.** Each job gets `out/webui/jobs/<id>/`: the text it read, `job.json` (settings,
  commands, status), `log.txt`, the sections and the results. The speech-text pipeline's
  line cache is shared by all jobs (`out/webui/speech_cache/`; its keys cover the voice and
  the exact text). Uploads go to `out/webui/uploads/`, added voices to `out/webui/voices/`.
  All of it is in the gitignored `out/`.
- **Reference voices** are listed in `reference_voices.toml` at the repo root (paths into
  `out/`), seeded with the voices the docs describe: me, the British elder (and its 0.80
  copy), Kokoro `am_onyx`, Jay Dyer (and slowed), Tim Dillon. Voices added in the page are
  appended to it. `clone_voices.toml` stays the separate allow-list for `rt_tts.py`.
- **Standard library only** for the server (`http.server`), so no new dependencies. Plain
  HTML, CSS and JavaScript for the page; no build step.
- **Local only.** The server listens on 127.0.0.1, and refuses requests whose `Host` isn't
  localhost (against DNS rebinding). Every POST needs an `X-TTS-UI` header, which a page on
  another site can't send without a CORS preflight that the server never approves. This
  matters because the page can speak in cloned voices.
- **The voice rules are enforced, not only shown.** Jay Dyer and Tim Dillon are marked
  `private` with `engines = ["voxcpm2"]` in `reference_voices.toml`
  ([1clement-audiobook-dyer.md](1clement-audiobook-dyer.md)): the server refuses any other
  engine for them (Drama 3's licence forbids cloning a person without consent). Jobs and
  library files made with a private voice carry a "private" badge, and their export form
  says the file is for your own listening only. A voice added in the page as "a real person
  who hasn't consented" gets the same treatment.
- **XTTS-v2** needs its non-commercial licence accepted: a checkbox, which sets
  `COQUI_TOS_AGREED=1` for that job only.

### Changes to existing tools

- `tools/render.py`: British Kokoro voices (`bf_`, `bm_`) now use the British G2P
  (`lang_code="b"`), as `tts.py` already did. Before, the audiobook renderer read them with
  American pronunciation. Voices starting `af_`/`am_` are unchanged.
- New `tools/voice_design.py`: the VoxCPM2 voice design from
  [1clement-audiobook-british-elder.md](1clement-audiobook-british-elder.md) (there an inline
  script), as a tool: a description, a text, one take per seed.

- `tools/rt_tts.py`, two fixes found by testing the Live tab:
  1. **Offline check.** Once the model and voice were on disk, it set `HF_HUB_OFFLINE=1`.
     But it looked for the voice file in *any* snapshot of `gradium/phonon-voices`, while
     offline mode reads only the snapshot `refs/main` names. `us_russell` was in an older
     snapshot, so `<voice us_russell>` failed with `LocalEntryNotFoundError`. It now checks
     the `refs/main` snapshot, and for Phonon requires every preset there, since
     `<voice NAME>` may switch to any of them.
  2. **One failed sentence no longer stops the pipeline.** That error killed the synthesis
     thread, and the session then hung on "end" (the player waited for audio that never
     came). A sentence that fails is now logged and skipped.

## Tests (2026-12-14)

Server on port 8771, driven through its API with `curl`, and the page in headless Chrome
over the DevTools protocol (the Chrome extension wasn't connected): screenshots of every
tab, opened job cards, and which form fields each engine shows. No JavaScript errors.

| Test | Result |
|---|---|
| Speak: Piper `en_US-lessac-medium`, Kokoro `bm_george` (speed 0.9, pauses ×1.5), Phonon `uk_hugh` | done, a few seconds each |
| Speak: VoxCPM2, my voice, reference pace 0.85, Dutch | done; check: WER 0.0%, clone similarity 0.67 |
| Speak: XTTS-v2, built-in "Ana Florence", Dutch | done in 47 s; the licence variable is set for that job only |
| Design: VoxCPM2, one seed | a 7.8 s take; "Keep as a voice" added it to the registry |
| Audiobook: Kokoro `am_onyx` 0.7, 1 Clement, first 2 sections, M4B + MP3 | done in 9 s; tags, comment and chapter marks in the M4B |
| Audiobook: VoxCPM2 speech text, British elder slowed 0.80, Irenaeus (marked), first 2 sections, book rules | 11 lines; M4B with "Title" and "Chapter 1"; check: WER 0.0%, clone similarity 0.86, 115 wpm |
| Audiobook: VoxCPM2 chunked, 3 sections, pauses ×2: **cancel after section 1, then resume** | cancel stopped the render at once; resume kept `000.wav` (same file), rendered the other two, stretched, joined, MP3 |
| Export: MP3 + MP4 with an uploaded 1280×720 picture | H.264 720p + AAC; title, artist, comment tags |
| Voices: add (from a design take), slowed copy (sox 0.80), add as "not consented" | all three in the registry; the last one private, VoxCPM2 only. (Test entries removed afterwards.) |
| Live: Phonon, not played aloud, `<voice>` switch, end | 4 sentences, first audio 153 ms after its text; recording saved. Hung before the `rt_tts.py` fix |
| Refusals | Jay Dyer with OmniVoice: refused. POST without the header: 403. `Host: evil.com`: 403 |

### Priority: why the first VoxCPM2 runs were slow

The first VoxCPM2 jobs ran at 0.38–0.6× realtime instead of about 2×. Cause: the test
server was started as a zsh background job (`cmd &`), and zsh's `BG_NICE` option runs those
at nice 5. Every job inherited that. Restarted at nice 0, the same text rendered at 1.93×,
and the resume test at 2.0–2.3×. The server now prints a warning at startup when it runs at
lower priority, and the page shows a banner. Started in the foreground from a terminal
(`./webui.py`), it runs at normal priority.

### Things to know

- **Progress bars** come from the tools' own `[a/b]` lines. `pilot_render.py` prints one
  per finished section, and `speech_render.py` one per 20 lines, so a one-section job shows
  a moving bar but no count.
- **Chapter names** come from `join.py --text`: "Chapter N" for sections headed
  "Chapter N.", "Title" for the first section without one, then "Section N". (1 Clement's
  greeting is therefore "Section 2", not "Greeting" as in the published book.)
- **The speech-text cache** (`out/webui/speech_cache/`) keeps every line ever rendered. It
  can be deleted at any time; lines are then rendered again.
- **The Live tab's VoxCPM2 voices** come from `clone_voices.toml` only (me, dyer), as
  before. To speak live in the British elder, add it there.
