#!/usr/bin/env python3
"""Measure where a rendered reading pauses, compared with its text: at each kind of
punctuation, where quotations end, where the text was cut into model calls, and
where there is no punctuation at all (pauses that don't belong there).

MARKED is the marked reading text of the sections (irenaeus_quotes.py): it says
where quotations start and end, so every kind of text can be measured the same way.
Then one or more pairs TEXT DIR: TEXT is what DIR's section WAVs were rendered from,
a reading text (pilot_render.py layout: each line of a section read separately,
VoxCPM2 lines cut by textchunks.py) or a speech file (speech_render.py +
speech_assemble.py). With several pairs, a table at the end compares them.

How:
1. Word times: Parakeet (mlx-community/parakeet-tdt-0.6b-v3) transcribes each
   section in pieces of at most 30 s cut at pauses, with token timestamps; tokens
   are joined into words. Cached in DIR/asr_parakeet_words/NNN.json. The recognised
   words are aligned with the text's words (difflib); a boundary between two words
   is measured only when both were recognised.
2. Pauses: runs of 10 ms frames more than 40 dB below the section's loudest frame,
   at least 0.1 s long (shorter gaps are stop consonants and joins between words).
   Each run is given to the word boundary whose gap (from the word times, widened by
   0.25 s) contains its middle, the nearest if several do. Runs that fit no boundary
   are reported as silences inside words.
3. Each boundary gets one type, the first that applies: heading, sentence end
   (. ? !), quotation end (mid-sentence), semicolon, colon before a quotation,
   other colon, dash, comma, bracket, none. "cut" marks boundaries where the text
   was split into separate model calls.

Report per DIR: pauses per type (how many, share with a pause of 0.15 s or more,
median and 90th percentile length), the longest pauses where there's no
punctuation, sentence and quotation ends without a pause, and silences inside
words. Per-boundary data: DIR/pauses.json.

--cpu runs the recogniser on the CPU (when the GPU is busy; slower).

usage: .venv-mlx/bin/python tools/pause_check.py MARKED TEXT DIR [TEXT DIR ...] [--cpu] [--list 12]
"""
import difflib, json, re, sys, warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import numpy as np, soundfile as sf
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).parent))
import speechfile
from textchunks import chunks

argv = sys.argv[1:]
cpu = "--cpu" in argv
argv = [a for a in argv if a != "--cpu"]
n_list = 12
if "--list" in argv:
    k = argv.index("--list"); n_list = int(argv[k + 1]); del argv[k:k + 2]
marked_path, pairs = Path(argv[0]), argv[1:]
if not pairs or len(pairs) % 2:
    sys.exit("give MARKED, then pairs of TEXT DIR")
runs_in = [(Path(pairs[k]), Path(pairs[k + 1])) for k in range(0, len(pairs), 2)]
dirs = [d for _, d in runs_in]

WORD = re.compile(r"[A-Za-z0-9æÆ'’]+(?:-[A-Za-z0-9æÆ'’]+)*")
TYPES = ["heading", "sentence end", "quotation end", "semicolon", "colon before quotation",
         "colon", "dash", "comma", "bracket", "none"]


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower().replace("æ", "ae").replace("’", "'")).strip("'")


def line_words(line):
    """[(norm, shown, marks_after)] for one line of text; marks_after is the text
    between the word and the next word (or the line end)."""
    ms = list(WORD.finditer(line))
    return [(norm(m.group()), m.group(), line[m.end():ms[k + 1].start() if k + 1 < len(ms) else len(line)])
            for k, m in enumerate(ms) if norm(m.group())]


def layout(path):
    """Per section: [(norm, shown, marks_after, cut_after, heading_after)]."""
    out = []
    if speechfile.is_speech(path):
        for sec in speechfile.read(path):
            ws = []
            for text, cls in sec:
                lw = line_words(text)
                ws += [(n, s, m, k == len(lw) - 1, cls == "heading" and k == len(lw) - 1)
                       for k, (n, s, m) in enumerate(lw)]
            out.append(ws)
        return out
    text = re.sub(r"\s*\{[^}]*\}", "", Path(path).read_text(encoding="utf-8")).replace("[", "").replace("]", "")
    for block in [b.strip() for b in text.split("\n\n") if b.strip()]:
        ws = []
        for line in block.split("\n"):                 # as pilot_render.py: line by line,
            heading = re.fullmatch(r"Chapter \d+\.", line.strip()) is not None
            for c in chunks(line):                     # VoxCPM2 lines in chunks
                lw = line_words(c)
                ws += [(n, s, m, k == len(lw) - 1, heading and k == len(lw) - 1)
                       for k, (n, s, m) in enumerate(lw)]
        out.append(ws)
    return out


def quote_flags(path):
    """Per section: [(norm, starts_quotation, ends_quotation)] from the « » marks."""
    out = []
    for block in Path(path).read_text(encoding="utf-8").strip().split("\n\n"):
        ms = [m for m in WORD.finditer(block) if norm(m.group())]
        out.append([(norm(m.group()), "«" in block[ms[k - 1].end() if k else 0:m.start()],
                     "»" in block[m.end():ms[k + 1].start() if k + 1 < len(ms) else len(block)])
                    for k, m in enumerate(ms)])
    return out


def align(a, b):
    """{index in a: index in b} for words that difflib matches."""
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return {i1 + d: j1 + d for op, i1, i2, j1, j2 in sm.get_opcodes() if op == "equal" for d in range(i2 - i1)}


def pieces16(a, max_s=30):
    """(offset in s, piece) of 16 kHz audio cut at pauses into pieces under max_s."""
    hop = 320
    rms = np.sqrt((a[: len(a) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1))
    quiet = rms < rms.max() * 0.02
    cuts, run = [], 0
    for k, q in enumerate(quiet):
        run = run + 1 if q else 0
        if run == 8:
            cuts.append((k - 4) * hop)
    out, start = [], 0
    while len(a) - start > max_s * 16000:
        ok = [c for c in cuts if start + 5 * 16000 < c <= start + max_s * 16000]
        end = ok[-1] if ok else start + max_s * 16000
        out.append((start / 16000, a[start:end])); start = end
    return out + [(start / 16000, a[start:])]


asr_model = None


def asr_words(a, sr):
    """[(word, start, end)] from Parakeet's token timestamps."""
    global asr_model
    import mlx.core as mx
    if asr_model is None:
        if cpu:
            mx.set_default_device(mx.cpu)
        from mlx_audio.stt.utils import load as load_stt
        asr_model = load_stt("mlx-community/parakeet-tdt-0.6b-v3")
    a16 = resample_poly(a, 16000, sr).astype(np.float32) if sr != 16000 else a
    words = []
    for off, p in pieces16(a16):
        if np.abs(p).max() < 0.1 * np.abs(a16).max():
            continue                                    # near-silence
        for s in asr_model.generate(mx.array(p)).sentences:
            for t in s.tokens:
                if t.text.startswith(" ") or not words or words[-1][3]:
                    words.append([t.text.strip(), off + t.start, off + t.end, False])
                else:
                    words[-1][0] += t.text; words[-1][2] = off + t.end
            if words:
                words[-1][3] = True                     # a sentence ends a word
    return [(w, round(s, 3), round(e, 3)) for w, s, e, _ in words]


def silences(a, sr):
    """[(start, end)] of runs of 10 ms frames 40 dB below the loudest, >= 0.1 s,
    not counting the silence before the first and after the last sound."""
    hop = int(sr * 0.01)
    n = len(a) // hop
    db = 10 * np.log10(np.mean(a[:n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    quiet = db < db.max() - 40
    loud = np.flatnonzero(~quiet)
    runs, k = [], loud[0]
    while k < loud[-1]:
        if quiet[k]:
            j = k
            while quiet[j]:
                j += 1
            if j - k >= 10:
                runs.append((k * 0.01, j * 0.01))
            k = j
        else:
            k += 1
    return runs, (loud[-1] - loud[0]) * 0.01


def btype(w, nxt, q_end, q_start_next):
    if w[4]:
        return "heading"
    m = w[2]
    if re.search(r"[.?!]", m) and not re.fullmatch(r"[A-Z]", w[1]):   # not after an initial ("J.")
        return "sentence end"
    if q_end:
        return "quotation end"
    if ";" in m:
        return "semicolon"
    if ":" in m:
        return "colon before quotation" if q_start_next else "colon"
    if "—" in m:
        return "dash"
    if "," in m:
        return "comma"
    if "(" in m or ")" in m:
        return "bracket"
    return "none"


quotes = quote_flags(marked_path)
summary = {}
for text_path, d in runs_in:
    sections = layout(text_path)
    if len(sections) != len(quotes):
        sys.exit(f"{text_path} has {len(sections)} sections, {marked_path} {len(quotes)}")
    files = sorted(d.glob("[0-9][0-9][0-9].wav"))
    if len(files) != len(sections):
        print(f"WARNING {d}: {len(sections)} sections in {text_path}, {len(files)} WAVs")
    records, inside, dur, words_total, pause_total, span_total = [], [], 0.0, 0, 0.0, 0.0
    for i, (ws, qs, f) in enumerate(zip(sections, quotes, files)):
        a, sr = sf.read(f, dtype="float32")
        if a.ndim > 1:
            a = a.mean(axis=1)
        dur += len(a) / sr
        words_total += len(ws)
        cache = d / "asr_parakeet_words" / f"{i:03d}.json"
        if not cache.exists():
            cache.parent.mkdir(exist_ok=True)
            cache.write_text(json.dumps(asr_words(a, sr)))
        heard = json.loads(cache.read_text())
        t_of = align([w[0] for w in ws], [norm(h[0]) for h in heard])
        q_of = align([w[0] for w in ws], [q[0] for q in qs])
        runs, span = silences(a, sr)
        span_total += span
        pause_total += sum(e - s for s, e in runs if e - s >= 0.2)
        bounds = []
        for k in range(len(ws) - 1):
            q_end = q_of.get(k) is not None and qs[q_of[k]][2]
            q_start_next = q_of.get(k + 1) is not None and qs[q_of[k + 1]][1]
            rec = {"section": i, "type": btype(ws[k], ws[k + 1], q_end, q_start_next), "cut": ws[k][3],
                   "context": " ".join(w[1] for w in ws[max(0, k - 3):k + 1]) + " | " +
                              " ".join(w[1] for w in ws[k + 1:k + 4]), "pause": None}
            if k in t_of and k + 1 in t_of:
                rec["time"] = round(heard[t_of[k]][2], 2)
                rec["pause"] = 0.0
                bounds.append((heard[t_of[k]][2], heard[t_of[k + 1]][1], rec))
            records.append(rec)
        for s, e in runs:
            mid = (s + e) / 2
            fits = [b for b in bounds if b[0] - 0.25 <= mid <= b[1] + 0.25]
            if fits:
                b = min(fits, key=lambda b: abs((b[0] + b[1]) / 2 - mid))
                b[2]["pause"] = round(b[2]["pause"] + e - s, 2)
            else:
                inside.append((i, round(s, 2), round(e - s, 2)))
    (d / "pauses.json").write_text(json.dumps(records, indent=0) + "\n")
    measured = [r for r in records if r["pause"] is not None]
    print(f"\n== {d} (text: {text_path})")
    print(f"{len(files)} sections, {dur / 60:.1f} min, {words_total} words, {words_total / dur * 60:.0f} wpm; "
          f"pauses of 0.2 s or more take {pause_total / span_total:.0%} of the time; "
          f"{len(measured)} of {len(records)} word boundaries measured")
    print("\n| Boundary | Cut | Count | Measured | Pause ≥ 0.15 s | Median s | 90th pct s |")
    print("|---|---|---|---|---|---|---|")
    rows = {}
    for t in TYPES:
        for cut in (False, True):
            rs = [r for r in records if r["type"] == t and r["cut"] == cut]
            if not rs:
                continue
            ps = [r["pause"] for r in rs if r["pause"] is not None]
            share = sum(p >= 0.15 for p in ps) / len(ps) if ps else float("nan")
            med = float(np.median(ps)) if ps else float("nan")
            p90 = float(np.percentile(ps, 90)) if ps else float("nan")
            rows[(t, cut)] = (len(rs), med)
            print(f"| {t} | {'cut' if cut else ''} | {len(rs)} | {len(ps)} | {share:.0%} | {med:.2f} | {p90:.2f} |")
    summary[d] = rows
    bad = sorted([r for r in measured if r["type"] == "none" and r["pause"] >= 0.25], key=lambda r: -r["pause"])
    print(f"\nPauses of 0.25 s or more where there's no punctuation: {len(bad)}")
    for r in bad[:n_list]:
        print(f"  s{r['section']:02d} {r['time']:7.2f}s  {r['pause']:.2f}s  {r['context']}")
    gone = [r for r in measured if r["type"] in ("sentence end", "quotation end") and r["pause"] < 0.15]
    print(f"Sentence and quotation ends with less than 0.15 s: {len(gone)}")
    for r in gone[:n_list]:
        print(f"  s{r['section']:02d} {r['time']:7.2f}s  {r['pause']:.2f}s  [{r['type']}] {r['context']}")
    long_inside = sorted([x for x in inside if x[2] >= 0.25], key=lambda x: -x[2])
    print(f"Silences of 0.25 s or more inside words (or where the recogniser lost the words): {len(long_inside)}")
    for i, s, l in long_inside[:n_list]:
        print(f"  s{i:02d} {s:7.2f}s  {l:.2f}s")

if len(dirs) > 1:
    print("\nMedian pause (s) by boundary, all runs:")
    keys = [k for k in [(t, c) for t in TYPES for c in (False, True)] if any(k in summary[d] for d in dirs)]
    print("| Boundary | " + " | ".join(d.name if d.name != "sections" else d.parent.name for d in dirs) + " |")
    print("|---|" + "---|" * len(dirs))
    for t, c in keys:
        cells = [f"{summary[d][(t, c)][1]:.2f} ({summary[d][(t, c)][0]})" if (t, c) in summary[d] else "–" for d in dirs]
        print(f"| {t}{' (cut)' if c else ''} | " + " | ".join(cells) + " |")
