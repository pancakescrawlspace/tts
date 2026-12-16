#!/usr/bin/env python3
"""How the recognisers heard chosen words (names) in a rendered book: a check of the
TTS's pronunciation that needs no listening, though it doesn't replace listening.

For every occurrence of each NAME in the speech file, the two transcripts that
pilot_check.py cached (DIR/asr_parakeet/NNN.txt, DIR/asr_whisper/NNN.txt) are aligned
with the section's text, and what each recogniser wrote for the name is collected.
A name both recognisers write as printed, or as a near spelling ("eons" for "Aeons"),
was most likely said recognisably; one heard as unrelated words wants listening.
Per name: occurrences, how often each recogniser got it (exact or within a letter
or two), the commonest readings, and the section and time-free context of the worst.

usage: python3 -I tools/name_check.py SPEECH DIR NAME [NAME ...]
       (NAME as spoken in the speech file: "Aeons", not "Æons"; case and plural ignored)
"""
import difflib, re, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import speechfile

speech, d, names = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]


def norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower())


def words(s):
    return [n for n in (norm(w) for w in re.split(r"[\s\-—]+", s)) if n]


def stem(w):
    return w[:-1] if w.endswith("s") and len(w) > 3 else w


def close(a, b):
    return stem(a) == stem(b) or difflib.SequenceMatcher(None, stem(a), stem(b)).ratio() >= 0.75


want = {stem(norm(n)): n for n in names}
heard = {asr: defaultdict(list) for asr in ("parakeet", "whisper")}
count = Counter()
for i, sec in enumerate(speechfile.read(speech)):
    src = words(" ".join(t for t, _ in sec))
    hits = [k for k, w in enumerate(src) if stem(w) in want]
    if not hits:
        continue
    for asr in heard:
        f = d / f"asr_{asr}" / f"{i:03d}.txt"
        if not f.exists():
            sys.exit(f"{f} missing: run pilot_check.py on {d} first")
        hyp = words(f.read_text(encoding="utf-8"))
        sm = difflib.SequenceMatcher(None, src, hyp, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            for k in hits:
                if i1 <= k < i2:
                    if op == "equal":
                        got = hyp[j1 + k - i1]
                    elif op == "delete":
                        got = "–"
                    else:                                   # replace: the words opposite
                        got = " ".join(hyp[j1:j2]) if i2 - i1 == 1 else " ".join(hyp[j1:j2][:3]) + "…"
                    ctx = " ".join(src[max(0, k - 4):k + 4])
                    heard[asr][stem(src[k])].append((got, i, ctx))
    for k in hits:
        count[stem(src[k])] += 1

print(f"{speech}: {sum(count.values())} occurrences of {len(want)} names\n")
print("| name | n | Parakeet ok | Whisper ok | Parakeet heard (commonest) | Whisper heard |")
print("|---|---|---|---|---|---|")
worst = []
for key, name in want.items():
    n = count[key]
    if not n:
        print(f"| {name} | 0 | | | | |"); continue
    row = [name, str(n)]
    oks = []
    for asr in heard:
        ok = sum(close(g, key) for g, _, _ in heard[asr][key])
        oks.append(ok)
        row.append(f"{ok}/{n}")
    for asr in heard:
        row.append(", ".join(f"{g} ×{c}" for g, c in Counter(g for g, _, _ in heard[asr][key]).most_common(3)))
    print("| " + " | ".join(row) + " |")
    if min(oks) < n:
        for (gp, i, ctx), (gw, _, _) in zip(heard["parakeet"][key], heard["whisper"][key]):
            if not close(gp, key) and not close(gw, key):
                worst.append((name, i, ctx, gp, gw))
if worst:
    print("\nHeard otherwise by both recognisers (section, text, Parakeet / Whisper):")
    for name, i, ctx, gp, gw in worst:
        print(f"  {name:12s} s{i:02d}  …{ctx}…  ->  {gp} / {gw}")
