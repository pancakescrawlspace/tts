"""Speech files: a text exactly as a TTS model is to read it, one model call per line.

Written by speech_prep.py, rendered by speech_render.py, put together by
speech_assemble.py; pilot_check.py and pause_check.py read them too.

Layout: sections separated by blank lines, as in the reading texts. Each line is
TEXT<TAB>CLASS, where CLASS names the pause that follows the line:

  heading   after a chapter heading ("Chapter 12.")
  sentence  at the end of a sentence
  quote     where a quotation ends in the middle of a sentence
  clause    at a ; or : in the middle of a sentence
  comma     at a comma in the middle of a sentence
  word      between two words with no punctuation (only if nothing better was found)
  end       after the last line of a section

The renderer inserts a silence of a fixed length per class, so pauses can be
tuned without rendering again.
"""
import hashlib
from pathlib import Path

CLASSES = ("heading", "sentence", "quote", "clause", "comma", "word", "end")
MID = ("quote", "clause", "comma", "word")          # line ends inside a sentence


def is_speech(path):
    """True if every non-empty line of the file is TEXT<TAB>CLASS."""
    lines = [x for x in Path(path).read_text(encoding="utf-8").split("\n") if x.strip()]
    return bool(lines) and all(x.count("\t") == 1 and x.split("\t")[1] in CLASSES for x in lines)


def read(path):
    """[[(text, cls), ...] per section]."""
    out = []
    for block in Path(path).read_text(encoding="utf-8").strip().split("\n\n"):
        sec = []
        for line in block.strip().split("\n"):
            text, cls = line.split("\t")
            if cls not in CLASSES:
                raise ValueError(f"unknown class {cls!r} in {path}")
            sec.append((text, cls))
        out.append(sec)
    return out


def write(path, sections):
    Path(path).write_text("\n\n".join("\n".join(f"{t}\t{c}" for t, c in sec) for sec in sections) + "\n",
                          encoding="utf-8")


def voice_id(ref_wav, ref_txt, mode, seed):
    """Identifies a voice setup: the reference audio's bytes, its transcript, mode, seed."""
    h = hashlib.sha1(Path(ref_wav).read_bytes())
    h.update(f"|{Path(ref_txt).read_text(encoding='utf-8').strip()}|{mode}|{seed}".encode())
    return h.hexdigest()


def chunk_key(voice, text):
    """Cache key of one line's audio: the voice setup and the exact text."""
    return hashlib.sha1(f"{voice}|{text}".encode()).hexdigest()[:20]
