#!/usr/bin/env python3
"""Web interface for this repo's text-to-speech tools.

    ./webui.py                  # then open http://127.0.0.1:8770
    ./webui.py --port 8800 --open

The page doesn't synthesise anything itself: every job is a list of the repo's own
commands (tts.py, coqui.py, tools/*.py, sox, ffmpeg), each run under the venv it needs,
one job at a time (memory: VoxCPM2 takes about 10 GB, Drama 3 about 29 GB). Each job gets
a folder out/webui/jobs/<id>/ with its text, settings and commands (job.json), its log
(log.txt) and its audio. The Live tab runs tools/rt_tts.py, which plays through this
Mac's speakers.

Listens on 127.0.0.1 only, and refuses requests from other sites; see docs/webui.md.
Standard library only.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if sys.version_info < (3, 11):                      # tomllib; any venv here will do
    _PY = ROOT / ".venv-mlx" / "bin" / "python"
    if _PY.exists():
        os.execv(str(_PY), [str(_PY), str(Path(__file__).resolve()), *sys.argv[1:]])
    sys.exit("webui.py needs Python 3.11 or newer")

import argparse, json, mimetypes, queue, re, shlex, shutil, signal, subprocess, threading, time, tomllib
import traceback, webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

OUT = ROOT / "out"
WEB = OUT / "webui"
JOBS = WEB / "jobs"
UPLOADS = WEB / "uploads"
VOICE_DIR = WEB / "voices"
SPEECH_CACHE = WEB / "speech_cache"       # speech_render.py's line cache, shared by all jobs
STATIC = ROOT / "webui"
REGISTRY = ROOT / "reference_voices.toml"
LIVE_VOICES = ROOT / "clone_voices.toml"
HF = Path(os.environ.get("HF_HUB_CACHE", Path.home() / ".cache/huggingface/hub"))
XTTS_DIR = Path.home() / "Library/Application Support/tts/tts_models--multilingual--multi-dataset--xtts_v2"
PY_BASE, PY_MLX, PY_COQUI = ".venv/bin/python", ".venv-mlx/bin/python", ".venv-coqui/bin/python"

# --- what the repo offers ------------------------------------------------------------

ENGINES = {
    "kokoro": dict(label="Kokoro 82M", group="Preset voices", voices="kokoro", repo="hexgrad/Kokoro-82M",
                   licence="Apache 2.0", publish="yes", speed=True, book=True,
                   note="Natural English (US/UK), 1-2x realtime. Read the 1 Clement am_onyx audiobook."),
    "piper": dict(label="Piper", group="Preset voices", voices="piper", licence="MIT code; each voice has its own licence",
                  publish="check the voice's model card", speed=True,
                  note="Very fast (about 8x realtime), a little robotic. Dutch and English voices in voices/."),
    "phonon": dict(label="Phonon 31M", group="Preset voices", voices="phonon", repo="gradium/phonon-31m-en",
                   licence="Apache 2.0", publish="yes", seed=True, book=True,
                   note="English only, about 15x realtime, 3.6 GB. Can't clone: preset voices."),
    "voxtral": dict(label="Voxtral TTS 4B", group="Preset voices", voices="voxtral",
                    repo="mlx-community/Voxtral-4B-TTS-2603-mlx-bf16", licence="CC BY-NC 4.0",
                    publish="non-commercial only; credit \"Voxtral TTS by Mistral AI, CC BY-NC 4.0\"", seed=True, book=True,
                    note="20 presets incl. Dutch (nl_male, nl_female); accurate; 2.3x realtime, 10 GB; 8 GB download."),
    "voxcpm2": dict(label="VoxCPM2", group="Cloned voices", voices="ref", repo="mlx-community/VoxCPM2-bf16",
                    licence="Apache 2.0", publish="yes, if the voice may be published", seed=True, voxmode=True,
                    tempo=True, book=True, speech=True,
                    note="The practical cloner: Dutch and English, about 2x realtime, 10 GB. No speed setting: "
                         "it copies the reference's pace, so slow the reference to slow it down."),
    "omnivoice": dict(label="OmniVoice", group="Cloned voices", voices="ref", repo="mlx-community/OmniVoice-bfloat16",
                      licence="CC BY-NC", publish="non-commercial only", seed=True, tempo=True, lang=True, book=True,
                      note="Fast cloner (2.3-2.7x realtime, 6 GB) with the closest clone, but skipped words "
                           "in the English test."),
    "audio8": dict(label="Audio8 Realistic Air", group="Cloned voices", voices="ref",
                   repo="mlx-community/Audio8-TTS-Realistic-0.6b-bf16", licence="Apache 2.0", publish="yes",
                   seed=True, tempo=True, book=True, note="23 languages, about 1.1x realtime, 12 GB."),
    "drama3": dict(label="Fish Audio Drama 3", group="Cloned voices", voices="ref",
                   repo="mlx-community/fish-audio-drama-3-4bit", licence="Fish Audio Community License",
                   publish="below USD 500k revenue a year; never a real person without consent", seed=True,
                   tempo=True, book=True,
                   note="The most accurate clone, but slow-paced and needs about 29 GB of memory (24 GB download)."),
    "xtts": dict(label="Coqui XTTS-v2", group="Cloned voices", voices="xtts", licence="Coqui Public Model License",
                 publish="non-commercial only", lang=True, tempo=True,
                 note="The oldest option: 17 languages, 58 built-in speakers or a reference recording."),
}
MLX_ENGINES = ("phonon", "voxtral", "voxcpm2", "omnivoice", "audio8", "drama3")
CHUNKED = ("voxcpm2", "voxtral", "audio8", "omnivoice")     # pilot_render.py cuts their text in chunks

KOKORO = {
    "af_heart": "US female, warm", "af_alloy": "US female", "af_aoede": "US female", "af_bella": "US female, expressive",
    "af_jessica": "US female", "af_kore": "US female", "af_nicole": "US female, soft", "af_nova": "US female",
    "af_river": "US female", "af_sarah": "US female", "af_sky": "US female", "am_adam": "US male",
    "am_echo": "US male", "am_eric": "US male", "am_fenrir": "US male, deeper", "am_liam": "US male",
    "am_michael": "US male", "am_onyx": "US male, deep: the 1 Clement audiobook", "am_puck": "US male",
    "am_santa": "US male", "bf_alice": "UK female", "bf_emma": "UK female", "bf_isabella": "UK female",
    "bf_lily": "UK female", "bm_daniel": "UK male", "bm_fable": "UK male", "bm_george": "UK male",
    "bm_lewis": "UK male",
}
PHONON = {"us_russell": "_6Aslh2DxfmnRLmP", "us_easton": "LMDIYE0Oa377Qh6Z", "us_micah": "40QrMVgAxFiUnP9f",
          "us_trevor": "0zLApsZfVLLNaEGl", "us_preston": "qIxlZ7Ei8KvWlyQH", "us_miles": "d9XCyhjo4JhkHF1d",
          "uk_alfie": "X6NceqF285Gr04gb", "uk_hugh": "YyKcxPG7iIgS3jsK", "uk_edwin": "zUCxzrOrugTSis03",
          "uk_spencer": "JOW0vchyswkQUMDS", "uk_toby": "dME3IWyZBvmh1n1q", "uk_teddy": "Zn7g6NxLqXlJb7Qi"}
VOXTRAL = ["neutral_male", "neutral_female", "casual_male", "casual_female", "cheerful_female", "nl_male",
           "nl_female", "fr_male", "fr_female", "es_male", "es_female", "de_male", "de_female", "it_male",
           "it_female", "pt_male", "pt_female", "ar_male", "hi_male", "hi_female"]
XTTS_LANGS = "en nl de fr es it pt pl tr ru cs ar zh-cn hu ko ja hi".split()
XTTS_SPEAKERS = [
    "Claribel Dervla", "Daisy Studious", "Gracie Wise", "Tammie Ema", "Alison Dietlinde", "Ana Florence",
    "Annmarie Nele", "Asya Anara", "Brenda Stern", "Gitta Nikolina", "Henriette Usha", "Sofia Hellen",
    "Tammy Grit", "Tanja Adelina", "Vjollca Johnnie", "Andrew Chipper", "Badr Odhiambo", "Dionisio Schuyler",
    "Royston Min", "Viktor Eka", "Abrahan Mack", "Adde Michal", "Baldur Sanjin", "Craig Gutsy", "Damien Black",
    "Gilberto Mathias", "Ilkin Urbano", "Kazuhiko Atallah", "Ludvig Milivoj", "Suad Qasim", "Torcull Diarmuid",
    "Viktor Menelaos", "Zacharie Aimilios", "Nova Hogarth", "Maja Ruoho", "Uta Obando", "Lidiya Szekeres",
    "Chandra MacFarland", "Szofi Granger", "Camilla Holmström", "Lilya Stainthorpe", "Zofija Kendrick",
    "Narelle Moon", "Barbora MacLean", "Alexandra Hisakawa", "Alma María", "Rosemary Okafor", "Ige Behringer",
    "Filip Traverse", "Damjan Chapman", "Wulf Carlevaro", "Aaron Dreschner", "Kumar Dahl", "Eugenio Mataracı",
    "Ferran Simen", "Xavier Hayasaka", "Luis Moray", "Marcos Rudaski"]
LIVE_PHONON = ["us_russell", "us_easton", "uk_hugh", "uk_spencer", "default"]    # rt_tts.py's presets
GAPS = {"heading": 0.9, "sentence": 0.7, "quote": 0.5, "clause": 0.35, "comma": 0.2, "word": 0.1, "end": 0.5}
SPEECH_CLASSES = tuple(GAPS)
DESIGN_TEXT = ("The heavens are moved by His direction and obey Him in peace. Day and night accomplish "
               "the course assigned to them by Him, without hindrance one to another.")
DESIGN_DESCRIPTION = ("An older British man with a gentle, resonant voice, measured and reverent, "
                      "like a narrator of classic literature")
AUDIO = {".wav", ".mp3", ".m4b", ".m4a", ".mp4", ".flac", ".ogg"}
CTYPES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4b": "audio/mp4", ".m4a": "audio/mp4",
          ".mp4": "video/mp4", ".flac": "audio/flac", ".ogg": "audio/ogg", ".txt": "text/plain; charset=utf-8",
          ".tsv": "text/plain; charset=utf-8", ".json": "application/json", ".log": "text/plain; charset=utf-8",
          ".jsonl": "text/plain; charset=utf-8", ".html": "text/html; charset=utf-8",
          ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
REGISTRY_LOCK = threading.Lock()


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


# --- small helpers ---------------------------------------------------------------------

def R(p):
    """A path as the commands show it: relative to the repo root."""
    return os.path.relpath(p, ROOT)


def under(base, p):
    """p resolved, if it lies inside base; else None."""
    try:
        q = Path(p).resolve()
        q.relative_to(base.resolve())
        return q
    except (ValueError, OSError):
        return None


def out_path(rel_path, must_exist=True):
    """A path the browser gave, which must be inside out/."""
    p = under(OUT, ROOT / str(rel_path))
    if p is None or (must_exist and not p.exists()):
        raise ApiError(f"not a file in out/: {rel_path}")
    return p


def slug(s, n=32):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:n].strip("_") or "x"


def num(p, key, default, lo, hi, cast=float):
    v = p.get(key, default)
    if v in (None, ""):
        v = default
    try:
        v = cast(v)
    except (TypeError, ValueError):
        raise ApiError(f"{key}: not a number: {v!r}")
    if not lo <= v <= hi:
        raise ApiError(f"{key}: {v} is outside {lo}-{hi}")
    return v


def wav_duration(path):
    """Duration of a WAV from its header (any sample format), or None."""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
                return None
            rate = None
            while True:
                hdr = f.read(8)
                if len(hdr) < 8:
                    return None
                cid, size = hdr[:4], int.from_bytes(hdr[4:], "little")
                if cid == b"fmt ":
                    fmt = f.read(size + size % 2)
                    rate = int.from_bytes(fmt[8:12], "little")        # bytes per second
                elif cid == b"data":
                    if not rate:
                        return None
                    if size in (0, 0xFFFFFFFF):
                        size = Path(path).stat().st_size - f.tell()
                    return round(size / rate, 2)
                else:
                    f.seek(size + size % 2, 1)
    except OSError:
        return None


def hf_cached(repo):
    snaps = HF / f"models--{repo.replace('/', '--')}" / "snapshots"
    return snaps.is_dir() and any(any(s.glob("*.safetensors")) or any(s.glob("*.pth")) for s in snaps.iterdir())


def kokoro_voice_cached(v):
    snaps = HF / "models--hexgrad--Kokoro-82M" / "snapshots"
    return snaps.is_dir() and any((s / "voices" / f"{v}.pt").exists() for s in snaps.iterdir())


def engine_cached(e):
    if e == "piper":
        return any((ROOT / "voices").glob("*.onnx"))
    if e == "xtts":
        return (XTTS_DIR / "model.pth").exists()
    return hf_cached(ENGINES[e]["repo"])


def is_speech_text(text):
    lines = [x for x in text.split("\n") if x.strip()]
    return bool(lines) and all(x.count("\t") == 1 and x.split("\t")[1] in SPEECH_CLASSES for x in lines)


def ffmeta(v):
    """A value for an FFMETADATA file (join.py writes the tags as given)."""
    return re.sub(r"([=;#\\\n])", r"\\\1", v.strip())


def step(label, *argv, env=None):
    return {"label": label, "argv": [str(a) for a in argv], "env": env or {}}


def show(st):
    env = " ".join(f"{k}={shlex.quote(v)}" for k, v in st["env"].items())
    return (env + " " if env else "") + shlex.join(st["argv"])


# --- voices ------------------------------------------------------------------------------

def read_registry():
    if not REGISTRY.exists():
        return {}
    with open(REGISTRY, "rb") as f:
        data = tomllib.load(f)
    out = {}
    for vid, v in data.items():
        wav, txt = ROOT / v.get("wav", ""), ROOT / v.get("txt", "")
        ok = wav.is_file() and txt.is_file()
        out[vid] = {"id": vid, "name": v.get("name", vid), "wav": v.get("wav"), "txt": v.get("txt"),
                    "lang": v.get("lang", ""), "about": v.get("about", ""), "private": bool(v.get("private")),
                    "engines": v.get("engines"), "ok": ok, "duration": wav_duration(wav) if ok else None,
                    "transcript": txt.read_text(encoding="utf-8").strip() if txt.is_file() else ""}
    return out


def add_to_registry(name, wav, txt, lang, about, private, engines=None):
    reg = read_registry()
    base = slug(name, 40)
    vid, n = base, 2
    while vid in reg:
        vid, n = f"{base}_{n}", n + 1
    q = lambda s: json.dumps(s, ensure_ascii=False)          # a JSON string is a TOML basic string
    lines = [f"\n[{vid}]", f"name = {q(name)}", f"wav = {q(wav)}", f"txt = {q(txt)}", f"lang = {q(lang)}",
             f"about = {q(about)}"]
    if private:
        lines.append("private = true")
        engines = engines or ["voxcpm2"]
    if engines:
        lines.append("engines = [" + ", ".join(q(e) for e in engines) + "]")
    with REGISTRY_LOCK, open(REGISTRY, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return vid


def private_tokens():
    """Words that mark a path as made with a private voice: each private voice's id and the
    first word of it ("dyer", "dillon"). Better to mark too much than too little."""
    return {w for vid, v in read_registry().items() if v["private"] for w in (vid, vid.split("_")[0])}


def path_is_private(rel, tokens):
    words = set(re.split(r"[^a-z0-9]+", rel.lower()))
    joined = "/" + re.sub(r"[^a-z0-9]+", "_", rel.lower()) + "/"
    return any(t in words or f"_{t}_" in joined for t in tokens)


def live_voices():
    with open(LIVE_VOICES, "rb") as f:
        data = tomllib.load(f)
    reg = read_registry()
    return [{"id": k, "about": v.get("about", ""),
             "private": "private" in v.get("about", "").lower() or reg.get(k, {}).get("private", False)}
            for k, v in data.items()]


def reference(p, engine, steps, job):
    """The reference voice p["ref"] for engine: (registry entry, wav to use, transcript).
    With p["tempo"] != 1 a sox step making a slower or faster copy is added to steps."""
    v = read_registry().get(p.get("ref") or "")
    if not v:
        raise ApiError("choose a reference voice")
    if not v["ok"]:
        raise ApiError(f"{v['name']}: its recording or transcript is missing ({v['wav']}, {v['txt']})")
    if v["engines"] and engine not in v["engines"]:
        names = ", ".join(ENGINES[e]["label"] for e in v["engines"] if e in ENGINES)
        raise ApiError(f"{v['name']} may only be used with {names}" +
                       (": a real person who hasn't consented (see reference_voices.toml)" if v["private"] else ""))
    wav = v["wav"]
    tempo = num(p, "tempo", 1.0, 0.5, 1.5)
    if abs(tempo - 1) > 0.004:
        slowed = job.dir / f"ref_tempo{round(tempo * 100):03d}.wav"
        steps.append(step(f"Reference at {tempo:.2f}x its pace (sox)", "sox", wav, R(slowed), "tempo", "-s",
                          f"{tempo:.2f}"))
        wav = R(slowed)
    return v, wav, v["txt"]


# --- jobs ----------------------------------------------------------------------------------

class Job:
    FIELDS = ("id", "kind", "title", "params", "steps", "outputs", "sections", "private", "status", "created",
              "started", "finished", "step", "error", "extra")

    def __init__(self, kind, title, params, jid=None):
        self.id = jid or f"{time.strftime('%Y%m%d-%H%M%S')}-{kind}-{slug(title, 24)}"
        self.kind, self.title, self.params = kind, title, params
        self.steps, self.outputs, self.sections, self.private = [], [], None, False
        self.status, self.created, self.started, self.finished = "new", time.time(), None, None
        self.step, self.error, self.extra = 0, None, {}

    @property
    def dir(self):
        return JOBS / self.id

    def save(self):
        tmp = self.dir / f"job.json.{threading.get_ident()}.tmp"
        tmp.write_text(json.dumps({k: getattr(self, k) for k in self.FIELDS}, indent=1, ensure_ascii=False))
        tmp.replace(self.dir / "job.json")

    @classmethod
    def load(cls, path):
        d = json.loads(path.read_text())
        job = cls(d["kind"], d["title"], d["params"], d["id"])
        for k in cls.FIELDS:
            if k in d:
                setattr(job, k, d[k])
        return job

    def summary(self):
        return {"id": self.id, "kind": self.kind, "title": self.title, "status": self.status,
                "private": self.private, "created": self.created, "started": self.started,
                "finished": self.finished, "step": self.step, "nsteps": len(self.steps),
                "step_label": self.steps[self.step]["label"] if self.steps and self.step < len(self.steps) else "",
                "error": self.error, "progress": progress(self) if self.status == "running" else None}

    def detail(self):
        d = self.summary()
        files = []
        for o in self.outputs:
            f = ROOT / o
            if f.exists():
                files.append({"path": o, "name": f.name, "size": f.stat().st_size,
                              "duration": wav_duration(f) if f.suffix == ".wav" else None})
        sections = []
        if self.sections and (ROOT / self.sections).is_dir():
            for f in sorted((ROOT / self.sections).glob("[0-9][0-9][0-9].wav")):
                sections.append({"path": R(f), "name": f.name, "duration": wav_duration(f)})
        d.update(params=self.params, extra=self.extra, outputs=files, sections=sections,
                 commands=[{"label": s["label"], "cmd": show(s)} for s in self.steps],
                 log=tail(self.dir / "log.txt"), dir=R(self.dir))
        return d


def tail(path, n=200):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 80000))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    return [line.rstrip("\r").split("\r")[-1] for line in data.split("\n")][-n:]


def progress(job):
    """[done, total] from the last "[a/b]" line the current step printed, if any."""
    lines = tail(job.dir / "log.txt", 400)
    for line in reversed(lines):
        if line.startswith("$ "):
            return None
        m = re.match(r"\[(\d+)/(\d+)\]", line)
        if m:
            return [int(m.group(1)), int(m.group(2))]
    return None


class Runner:
    """Runs queued jobs one at a time, each step a subprocess."""

    def __init__(self):
        self.jobs, self.q, self.proc, self.lock = {}, queue.Queue(), None, threading.Lock()
        JOBS.mkdir(parents=True, exist_ok=True)
        for f in JOBS.glob("*/job.json"):
            try:
                job = Job.load(f)
            except (ValueError, KeyError, OSError):
                continue
            if job.status in ("queued", "running", "new"):
                job.status, job.error = "interrupted", "the server stopped before this job finished"
                job.save()
            self.jobs[job.id] = job
        threading.Thread(target=self.work, daemon=True).start()

    def submit(self, job):
        job.status, job.error, job.step = "queued", None, 0
        job.save()
        self.jobs[job.id] = job
        self.q.put(job.id)

    def cancel(self, job):
        with self.lock:
            if job.status == "queued":
                job.status = "cancelled"
                job.save()
            elif job.status == "running":
                job.status = "cancelled"
                p = self.proc
                if p and p.poll() is None:
                    kill(p)

    def busy(self):
        return [j.summary() for j in self.jobs.values() if j.status in ("queued", "running")]

    def work(self):
        while True:
            job = self.jobs.get(self.q.get())
            if job is None or job.status != "queued":
                continue
            try:
                self.run(job)
            except Exception as e:                 # one broken job mustn't stop the queue
                traceback.print_exc()
                job.status, job.error, job.finished = "failed", f"{type(e).__name__}: {e}", time.time()
                job.save()

    def run(self, job):
        job.status, job.started, job.finished = "running", time.time(), None
        job.save()
        with open(job.dir / "log.txt", "a", encoding="utf-8") as log:
            log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} run started\n")
            for i, st in enumerate(job.steps):
                job.step = i
                job.save()
                log.write(f"\n# step {i + 1}/{len(job.steps)}: {st['label']}\n$ {show(st)}\n")
                log.flush()
                env = {**os.environ, "PYTHONUNBUFFERED": "1", **st["env"]}
                argv = list(st["argv"])
                argv[0] = str(ROOT / argv[0]) if "/" in argv[0] else (shutil.which(argv[0]) or argv[0])
                with self.lock:
                    if job.status == "cancelled":
                        break
                    try:
                        self.proc = subprocess.Popen(argv, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log,
                                                     stderr=subprocess.STDOUT, env=env, start_new_session=True)
                    except OSError as e:
                        job.status, job.error = "failed", f"step {i + 1} ({st['label']}): {e}"
                        break
                rc = self.proc.wait()
                self.proc = None
                if job.status == "cancelled":
                    break
                if rc != 0:
                    job.status, job.error = "failed", f"step {i + 1} ({st['label']}) exited with code {rc}"
                    break
            else:
                job.status = "done"
            job.finished = time.time()
            log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {job.status}"
                      + (f": {job.error}" if job.error else "") + "\n")
        job.save()


def kill(p):
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except ProcessLookupError:
        return

    def hard():
        time.sleep(5)
        if p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    threading.Thread(target=hard, daemon=True).start()


# --- building jobs ----------------------------------------------------------------------------

def engine_of(p, book=False):
    e = p.get("engine")
    if e not in ENGINES:
        raise ApiError(f"unknown engine {e!r}")
    if book and not ENGINES[e].get("book"):
        raise ApiError(f"{ENGINES[e]['label']} has no audiobook renderer in this repo; use the Speak tab")
    return e


def render_steps(p, e, job, text, secs, book=False):
    """Steps that render the reading text `text` into section WAVs in `secs` with engine e.
    Returns (steps, info) where info says what the checks need."""
    steps, info = [], {"ref": None, "private": False, "voice": ""}
    if e in ("piper", "kokoro"):
        voice = p.get("voice") or ""
        if e == "piper" and not (ROOT / "voices" / f"{voice}.onnx").exists():
            raise ApiError(f"no such Piper voice: {voice}")
        if e == "kokoro" and voice not in KOKORO:
            raise ApiError(f"no such Kokoro voice: {voice}")
        speed = num(p, "speed", 1.0, 0.5, 2.0)
        info["voice"] = voice
        if book:
            steps.append(step("Kokoro: render sections", PY_BASE, "tools/render.py", R(text), R(secs), voice,
                              f"{speed:g}"))
        else:
            secs.mkdir(parents=True, exist_ok=True)
            steps.append(step(f"{ENGINES[e]['label']}: render", PY_BASE, "tts.py", "-e", e, "-v", voice,
                              "-s", f"{speed:g}", "-i", R(text), "-o", R(secs / "000.wav"), "--no-play"))
        return steps, info
    if e == "xtts":
        if not p.get("xtts_ok"):
            raise ApiError("XTTS-v2's weights are under the Coqui Public Model License (non-commercial): "
                           "tick the box to accept it")
        lang = p.get("lang") or "en"
        if lang not in XTTS_LANGS:
            raise ApiError(f"XTTS-v2 doesn't speak {lang!r}")
        if p.get("voice_kind") == "speaker":
            if p.get("voice") not in XTTS_SPEAKERS:
                raise ApiError("choose a built-in speaker")
            who = ["-S", p["voice"]]
            info["voice"] = p["voice"]
        else:
            v, wav, _ = reference(p, e, steps, job)
            who = ["-r", wav]
            info.update(ref=v["wav"], private=v["private"], voice=v["name"])
        secs.mkdir(parents=True, exist_ok=True)
        steps.append(step("XTTS-v2: render", PY_COQUI, "coqui.py", *who, "-l", lang, "-i", R(text),
                          "-o", R(secs / "000.wav"), "--no-play", env={"COQUI_TOS_AGREED": "1"}))
        return steps, info
    # the MLX engines, through pilot_render.py
    opts = ["--seed", str(num(p, "seed", 0, 0, 2**31 - 1, int))]
    if e == "phonon":
        voice = p.get("voice") or "us_russell"
        if voice != "default" and voice not in PHONON:
            raise ApiError(f"no such Phonon voice: {voice}")
        opts += ["--voice", voice if voice == "default" else
                 f"hf://gradium/phonon-voices/voices/{PHONON[voice]}.safetensors"]
        wav = txt = "/dev/null"
        info["voice"] = voice
    elif e == "voxtral":
        voice = p.get("voice") or "neutral_male"
        if voice not in VOXTRAL:
            raise ApiError(f"no such Voxtral voice: {voice}")
        opts += ["--voice", voice]
        wav = txt = "/dev/null"
        info["voice"] = voice
    else:
        v, wav, txt = reference(p, e, steps, job)
        info.update(ref=v["wav"], private=v["private"], voice=v["name"])
        if e == "voxcpm2":
            mode = p.get("vox_mode") or "prompt"
            if mode not in ("ref", "prompt", "both"):
                raise ApiError(f"vox mode {mode!r}")
            opts += ["--vox-mode", mode]
        if e == "omnivoice":
            opts += ["--lang", re.sub(r"[^a-z-]", "", p.get("lang") or "en") or "en"]
    steps.append(step(f"{ENGINES[e]['label']}: render sections", PY_MLX, "tools/pilot_render.py", e, R(text), R(secs),
                      wav, txt, *opts))
    return steps, info


def stretch_step(p, secs):
    f = num(p, "stretch", 1.0, 1.0, 4.0)
    if f <= 1.001:
        return [], secs
    dst = secs.with_name(secs.name + "_stretched")
    return [step(f"Lengthen the pauses x{f:g}", PY_MLX, "tools/pause_stretch.py", R(secs), R(dst), f"{f:g}")], dst


def check_info(e, text, secs, ref, lang):
    return {"text": R(text), "dir": R(secs), "ref": ref, "chunk_starts": e in CHUNKED, "lang": lang or "en"}


def build_speak(p, job):
    text = (p.get("text") or "").strip()
    if not text:
        raise ApiError("type some text")
    e = engine_of(p)
    job.title = re.sub(r"\s+", " ", text)[:60]
    tf = job.dir / "text.txt"
    tf.write_text(text + "\n", encoding="utf-8")
    steps, info = render_steps(p, e, job, tf, job.dir / "sections")
    more, final = stretch_step(p, job.dir / "sections")
    out = job.dir / "speech.wav"
    steps += more + [step("Join into one WAV", PY_MLX, "-I", "tools/pilot_join.py", R(final), R(out))]
    job.steps, job.outputs, job.sections, job.private = steps, [R(out)], R(final), info["private"]
    checked = tf
    if e in ("piper", "kokoro", "xtts"):          # one WAV for the whole text: check it as one section
        checked = job.dir / "text_one_section.txt"
        checked.write_text(re.sub(r"\n\s*\n", "\n", text) + "\n", encoding="utf-8")
    job.extra = {"engine": e, "voice": info["voice"],
                 "check": check_info(e, checked, job.dir / "sections", info["ref"], p.get("lang"))}


def build_audiobook(p, job):
    if p.get("text_path"):
        src = out_path(p["text_path"])
        text = src.read_text(encoding="utf-8")
        name = src.name
    else:
        text, name = p.get("text") or "", "pasted text"
    blocks = [b.strip("\n") for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    if not blocks:
        raise ApiError("the text is empty")
    first = num(p, "first", 0, 0, 100000, int)
    if first:
        blocks = blocks[:first]
    speech_in = is_speech_text(text)
    e = engine_of(p, book=True)
    method = "speech" if speech_in else (p.get("method") or "chunked")
    if method == "speech" and e != "voxcpm2":
        raise ApiError("speech files (a line per model call) are rendered with VoxCPM2 only")
    title = (p.get("title") or "").strip() or Path(name).stem
    job.title = title
    book = job.dir / ("book.speech.txt" if speech_in else "book.txt")
    book.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    secs = job.dir / "sections"
    steps = []
    info = {"ref": None, "private": False, "voice": ""}
    if method == "speech":
        speech = job.dir / "book.speech.txt"
        if not speech_in:
            prep = ["--limit", str(num(p, "limit", 300, 80, 1000, int)), "--min", str(num(p, "min", 40, 5, 200, int)),
                    "--clause-colon", p.get("clause_colon") or "keep"]
            if p.get("clause_colon", "keep") not in ("keep", "semicolon", "stop"):
                raise ApiError("clause colon: keep, semicolon or stop")
            if p.get("rules"):
                rules = under(ROOT / "tools", ROOT / p["rules"])
                if not rules or not rules.is_file():
                    raise ApiError(f"no such rules file: {p['rules']}")
                prep += ["--rules", R(rules)]
            steps.append(step("Prepare the speech text (a line per model call)", PY_MLX, "-I", "tools/speech_prep.py",
                              R(book), R(speech), *prep))
            job.outputs.append(R(job.dir / "book.changes.tsv"))
        v, wav, txt = reference(p, e, steps, job)
        info.update(ref=v["wav"], private=v["private"], voice=v["name"])
        mode = p.get("vox_mode") or "prompt"
        seed = str(num(p, "seed", 0, 0, 2**31 - 1, int))
        gaps = ",".join(f"{k}={num(p.get('gaps') or {}, k, GAPS[k], 0, 5):g}" for k in GAPS)
        steps.append(step("VoxCPM2: render each line (cached)", PY_MLX, "tools/speech_render.py", R(speech),
                          R(SPEECH_CACHE), wav, txt, "--vox-mode", mode, "--seed", seed))
        asm = ["--vox-mode", mode, "--seed", seed, "--gaps", gaps]
        f = num(p, "stretch", 1.0, 1.0, 4.0)
        if f > 1.001:
            asm += ["--stretch", f"{f:g}"]
        steps.append(step("Assemble sections with exact silences", PY_MLX, "tools/speech_assemble.py", R(speech),
                          R(SPEECH_CACHE), wav, txt, R(secs), *asm))
        final, checked_text = secs, speech
        job.outputs.insert(0, R(speech))
    else:
        more, info = render_steps(p, e, job, book, secs, book=True)
        steps += more
        more, final = stretch_step(p, secs)
        steps += more
        checked_text = book
    # chapter names for join.py: from the reading text, or a stand-in for a speech file
    names = book
    if speech_in:
        names = job.dir / "chapter_names.txt"
        stub = []
        for b in blocks:
            t, c = b.split("\n")[0].split("\t")
            stub.append(f"{t}\n-" if c == "heading" else "-")
        names.write_text("\n\n".join(stub) + "\n", encoding="utf-8")
    tags = {"title": title, "artist": p.get("artist", ""), "album": p.get("album", ""),
            "genre": p.get("genre") or "Audiobook"}
    joined, chapters = job.dir / "joined.wav", job.dir / "chapters.txt"
    steps.append(step("Join sections, with chapter marks", PY_MLX, "-I", "tools/join.py", R(final), R(joined),
                      R(chapters), "--text", R(names),
                      *[a for k, v in tags.items() if v.strip() for a in ("--tag", f"{k}={ffmeta(v)}")]))
    job.outputs.append(R(joined))
    steps += encode_steps(p, job, joined, chapters, slug(title, 40))
    lang = p.get("lang") or "en"
    if p.get("check_words"):
        ref = info["ref"] or R(final / "000.wav")
        steps.append(step("Check words and voice (Parakeet, Whisper, ECAPA)", PY_MLX, "tools/pilot_check.py",
                          *(["--lang", lang] if lang != "en" else []),
                          *(["--chunk-starts"] if e in CHUNKED else []), R(checked_text), ref, R(final)))
    if p.get("check_pauses") and not speech_in:
        steps.append(step("Measure the pauses (Parakeet)", PY_MLX, "tools/pause_check.py", R(book),
                          R(checked_text), R(final)))
    job.steps, job.sections, job.private = steps, R(final), info["private"]
    job.extra = {"engine": e, "voice": info["voice"], "method": method,
                 "check": check_info(e, checked_text, final, info["ref"], lang)}


def encode_steps(p, job, wav, chapters, base, cover=None):
    """ffmpeg steps for the formats in p["formats"] (m4b, mp3, mp4), as in docs/1clement-audiobook.md
    and docs/audio-to-video.md."""
    formats = [f for f in (p.get("formats") or []) if f in ("m4b", "mp3", "mp4")]
    ff = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "warning"]
    meta = []
    if chapters:
        meta = ["-i", R(chapters), "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1"]
    tags = []
    for k in ("title", "artist", "album", "genre", "comment"):
        if (p.get(k) or "").strip() and (k == "comment" or not chapters):
            tags += ["-metadata", f"{k}={p[k].strip()}"]
    steps = []
    for f in formats:
        out = job.dir / f"{base}.{f}"
        if f == "mp4":
            cover = cover or p.get("cover")
            if not cover:
                raise ApiError("an MP4 needs a picture: upload one")
            pic = out_path(cover)
            steps.append(step("MP4: the picture plus the audio", *ff, "-loop", "1", "-framerate", "1", "-i", R(pic),
                              "-i", R(wav), "-map", "0:v", "-map", "1:a", "-vf",
                              "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,"
                              "format=yuv420p", "-c:v", "libx264", "-tune", "stillimage", "-crf", "28", *tags,
                              "-ac", "1", "-c:a", "aac_at", "-b:a", "96k", "-shortest", "-movflags", "+faststart",
                              R(out)))
        elif f == "m4b":
            steps.append(step("M4B audiobook (AAC 64k)", *ff, "-i", R(wav), *meta, *tags, "-ac", "1", "-c:a", "aac_at",
                              "-b:a", "64k", "-movflags", "+faststart", R(out)))
        else:
            steps.append(step("MP3 (64k)", *ff, "-i", R(wav), *meta, *tags, "-ac", "1", "-c:a", "libmp3lame",
                              "-b:a", "64k", "-id3v2_version", "3", R(out)))
        job.outputs.append(R(out))
    return steps


def build_export(p, job, runner):
    src = out_path(p.get("source") or "")
    if src.suffix.lower() not in AUDIO:
        raise ApiError("export needs an audio file")
    job.title = f"Export {src.name}"
    chapters = src.parent / "chapters.txt"
    chapters = chapters if src.name == "joined.wav" and chapters.exists() else None
    if not p.get("formats"):
        raise ApiError("choose at least one format")
    job.steps = encode_steps(p, job, src, chapters, slug(p.get("title") or src.stem, 40))
    job.private = bool(p.get("private")) or is_private_path(src, runner)
    job.extra = {"source": R(src)}


def build_design(p, job):
    desc = (p.get("description") or "").strip()
    text = (p.get("text") or "").strip()
    if not desc or not text:
        raise ApiError("a design needs a description and a text to read")
    seeds = [s for s in re.split(r"[,\s]+", str(p.get("seeds") or "0")) if s]
    if not all(s.isdigit() for s in seeds) or not 1 <= len(seeds) <= 8:
        raise ApiError("seeds: 1 to 8 whole numbers, e.g. 0,1,2")
    job.title = desc[:60]
    (job.dir / "ref.txt").write_text(text + "\n", encoding="utf-8")
    job.steps = [step("VoxCPM2: design the voice, one take per seed", PY_MLX, "tools/voice_design.py", desc,
                      R(job.dir / "ref.txt"), R(job.dir), "--seeds", ",".join(seeds))]
    job.outputs = [R(job.dir / f"take_seed{s}.wav") for s in seeds]
    job.extra = {"description": desc, "seeds": seeds, "transcript": R(job.dir / "ref.txt")}


def build_check(p, job, runner):
    target = runner.jobs.get(p.get("job") or "")
    if not target or "check" not in target.extra:
        raise ApiError("nothing to check in that job")
    c = target.extra["check"]
    if not (ROOT / c["dir"]).is_dir():
        raise ApiError("that job has no rendered sections yet")
    job.title = f"Check: {target.title}"
    ref = c["ref"] or R(ROOT / c["dir"] / "000.wav")
    opts = (["--lang", c["lang"]] if c["lang"] != "en" else []) + (["--chunk-starts"] if c["chunk_starts"] else [])
    job.steps = [step("Check words and voice (Parakeet, Whisper, ECAPA)", PY_MLX, "tools/pilot_check.py", *opts,
                      c["text"], ref, c["dir"])]
    job.private = target.private
    job.extra = {"target": target.id}


def is_private_path(path, runner):
    if path_is_private(R(path), private_tokens()):
        return True
    m = re.match(r"out/webui/jobs/([^/]+)/", R(path))
    return bool(m and m.group(1) in runner.jobs and runner.jobs[m.group(1)].private)


BUILDERS = {"speak": build_speak, "audiobook": build_audiobook, "design": build_design}


def title_hint(p):
    kind = p.get("kind")
    if kind == "speak":
        return p.get("text") or ""
    if kind == "audiobook":
        return p.get("title") or Path(p.get("text_path") or "book").stem
    if kind == "design":
        return p.get("description") or ""
    if kind == "export":
        return Path(p.get("source") or "audio").stem
    if kind == "check":
        return "of " + (p.get("job") or "")[16:]             # the target's id without its timestamp
    return kind


def new_job(kind, p):
    """A Job with its own new folder."""
    base = f"{time.strftime('%Y%m%d-%H%M%S')}-{kind}-{slug(title_hint(p), 24)}"
    jid, n = base, 2
    while (JOBS / jid).exists():
        jid, n = f"{base}-{n}", n + 1
    job = Job(kind, kind, {k: v for k, v in p.items() if k not in ("dry", "kind")}, jid)
    job.dir.mkdir(parents=True)
    return job


def create_job(p, runner):
    kind = p.get("kind")
    if kind not in ("speak", "audiobook", "design", "export", "check"):
        raise ApiError(f"unknown job kind {kind!r}")
    job = new_job(kind, p)
    try:
        if kind == "export":
            build_export(p, job, runner)
        elif kind == "check":
            build_check(p, job, runner)
        else:
            BUILDERS[kind](p, job)
    except Exception:
        shutil.rmtree(job.dir, ignore_errors=True)
        raise
    if p.get("dry"):
        shutil.rmtree(job.dir, ignore_errors=True)
        return {"dry": True, "commands": [{"label": s["label"], "cmd": show(s)} for s in job.steps]}
    runner.submit(job)
    return job.summary()


# --- voices: add, slow ---------------------------------------------------------------------

def add_voice(p):
    name = (p.get("name") or "").strip()
    transcript = (p.get("transcript") or "").strip()
    if not name or not transcript:
        raise ApiError("a voice needs a name and the exact transcript of its recording")
    src = out_path(p.get("source") or "")
    d = VOICE_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug(name, 30)}"
    d.mkdir(parents=True, exist_ok=True)
    wav = d / "ref.wav"
    r = subprocess.run(["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
                        "-ac", "1", "-c:a", "pcm_s16le", str(wav)], capture_output=True, text=True)
    if r.returncode != 0:
        shutil.rmtree(d, ignore_errors=True)
        raise ApiError(f"could not read the recording: {r.stderr.strip()[-300:]}")
    (d / "ref.txt").write_text(transcript + "\n", encoding="utf-8")
    dur = wav_duration(wav) or 0
    about = (p.get("about") or "").strip() or f"added in the web interface from {src.name}"
    vid = add_to_registry(name, R(wav), R(d / "ref.txt"), p.get("lang") or "en", about, bool(p.get("private")))
    return {"id": vid, "duration": dur}


def slow_voice(p):
    v = read_registry().get(p.get("voice") or "")
    if not v or not v["ok"]:
        raise ApiError("choose a voice whose files exist")
    tempo = num(p, "tempo", 0.8, 0.5, 1.5)
    d = VOICE_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug(v['id'], 30)}_t{round(tempo * 100):03d}"
    d.mkdir(parents=True, exist_ok=True)
    wav = d / "ref.wav"
    r = subprocess.run(["sox", str(ROOT / v["wav"]), str(wav), "tempo", "-s", f"{tempo:.2f}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        shutil.rmtree(d, ignore_errors=True)
        raise ApiError(f"sox failed: {r.stderr.strip()[-300:]}")
    shutil.copyfile(ROOT / v["txt"], d / "ref.txt")
    vid = add_to_registry(f"{v['name']}, at {tempo:.2f}", R(wav), R(d / "ref.txt"), v["lang"],
                          f"{v['name']} with sox tempo -s {tempo:.2f}; same transcript", v["private"], v["engines"])
    return {"id": vid}


# --- live (tools/rt_tts.py) -------------------------------------------------------------------

class Live:
    def __init__(self, runner):
        self.runner, self.proc, self.job, self.lines, self.lock = runner, None, None, deque(maxlen=400), threading.Lock()
        self.engine = self.voice = None

    def active(self):
        return self.proc is not None and self.proc.poll() is None

    def state(self):
        lines = list(self.lines)
        return {"active": self.active(), "engine": self.engine, "voice": self.voice,
                "job": self.job.id if self.job else None,
                "ready": any("model loaded and warm" in x for x in lines),
                "failed": any("could not load" in x for x in lines), "log": lines[-200:],
                "busy": self.runner.busy()}

    def start(self, p):
        with self.lock:
            if self.active():
                raise ApiError("a live session is already running")
            e = p.get("engine")
            if e not in ("phonon", "voxcpm2"):
                raise ApiError("live engines: phonon or voxcpm2")
            names = LIVE_PHONON if e == "phonon" else [v["id"] for v in live_voices()]
            voice = p.get("voice") or names[0]
            if voice not in names:
                raise ApiError(f"{voice}: not a live voice for {e}")
            job = new_job("live", {**p, "kind": "live"})
            job.title = f"Live: {e}, {voice}"
            argv = [PY_MLX, "tools/rt_tts.py", "--stdin", "--engine", e, "--voice", voice,
                    "--flush", f"{num(p, 'flush', 1.0, 0.2, 10):g}"]
            if p.get("pause") not in (None, ""):
                argv += ["--pause", f"{num(p, 'pause', 0.2, 0, 3):g}"]
            if p.get("save", True):
                argv += ["--save", R(job.dir / "live.wav")]
                job.outputs = [R(job.dir / "live.wav")]
            if not p.get("play", True):
                argv.append("--no-play")
            job.steps = [step("Live text to speech (rt_tts.py)", *argv)]
            job.private = e == "voxcpm2" and any(v["private"] for v in live_voices() if v["id"] == voice)
            job.status, job.started = "running", time.time()
            job.save()
            self.runner.jobs[job.id] = job
            self.lines.clear()
            self.job, self.engine, self.voice = job, e, voice
            self.proc = subprocess.Popen([str(ROOT / argv[0])] + argv[1:], cwd=ROOT, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         env={**os.environ, "PYTHONUNBUFFERED": "1"}, start_new_session=True)
            threading.Thread(target=self.read, args=(self.proc, job), daemon=True).start()
            return self.state()

    def read(self, proc, job):
        with open(job.dir / "log.txt", "a", encoding="utf-8") as log:
            log.write(f"$ {show(job.steps[0])}\n")
            for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").rstrip("\n").rstrip("\r").split("\r")[-1]
                self.lines.append(line)
                log.write(line + "\n")
                log.flush()
        rc = proc.wait()
        if job.status == "running":
            job.status = "done" if rc == 0 else "failed"
            job.error = None if rc == 0 else f"rt_tts.py exited with code {rc}"
        job.finished = time.time()
        job.save()

    def write(self, s):
        if not self.active():
            raise ApiError("no live session is running")
        try:
            self.proc.stdin.write(s.encode("utf-8"))
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError):
            raise ApiError("the live session has ended")

    def say(self, text):
        text = text.strip()
        if text:
            self.write("".join(line.strip() + "\n" for line in text.split("\n") if line.strip()))

    def command(self, p):
        what = p.get("command")
        if what == "stop":
            self.write("<stop>\n")
        elif what == "voice":
            names = LIVE_PHONON if self.engine == "phonon" else [v["id"] for v in live_voices()]
            if p.get("voice") not in names:
                raise ApiError("not a live voice for this engine")
            self.write(f"<voice {p['voice']}>\n")
            self.voice = p["voice"]
        elif what == "end":
            if self.active():
                self.proc.stdin.close()
        elif what == "kill":
            if self.active():
                if self.job:
                    self.job.status = "cancelled"
                kill(self.proc)
        else:
            raise ApiError(f"unknown command {what!r}")
        return self.state()


# --- catalogue and library ---------------------------------------------------------------

def catalog():
    engines = []
    for k, e in ENGINES.items():
        d = {x: y for x, y in e.items() if x != "repo"}
        d.update(id=k, cached=engine_cached(k), repo=e.get("repo"))
        engines.append(d)
    reg = read_registry()
    texts = []
    skip = {"jobs", "uploads", "voices", "speech_cache", "cache", "src"}
    for f in sorted(OUT.rglob("*.txt")):
        r = f.relative_to(OUT)
        if any(x in skip or x.startswith(("asr_", "sections")) for x in r.parts[:-1]):
            continue
        if re.match(r"(ref|check|chapters|pauses|nl_test)|.*_ref\.txt$", f.name) or f.stat().st_size < 1000:
            continue
        t = f.read_text(encoding="utf-8", errors="replace")
        blocks = [b for b in re.split(r"\n\s*\n", t.strip()) if b.strip()]
        texts.append({"path": R(f), "sections": len(blocks), "words": len(re.findall(r"[A-Za-z]+", t)),
                      "speech": is_speech_text(t), "marked": "«" in t})
    return {
        "engines": engines,
        "voices": {
            "piper": sorted(f.stem for f in (ROOT / "voices").glob("*.onnx")),
            "kokoro": [{"id": k, "about": v, "cached": kokoro_voice_cached(k)} for k, v in KOKORO.items()],
            "phonon": ["default"] + list(PHONON), "voxtral": VOXTRAL, "xtts": XTTS_SPEAKERS,
            "ref": list(reg.values()),
        },
        "xtts_langs": XTTS_LANGS,
        "live": {"phonon": LIVE_PHONON, "voxcpm2": live_voices()},
        "texts": texts,
        "rules": sorted(R(f) for f in (ROOT / "tools").glob("*rules*.tsv")),
        "gaps": GAPS,
        "design": {"text": DESIGN_TEXT, "description": DESIGN_DESCRIPTION},
        "nice": os.nice(0),
    }


def library(runner):
    items, tokens = [], private_tokens()
    skip = {"speech_cache", "uploads", "cache"}
    for f in OUT.rglob("*"):
        if f.suffix.lower() not in AUDIO or not f.is_file():
            continue
        parts = f.relative_to(OUT).parts[:-1]
        if any(x in skip or x.startswith(("asr_", "sections")) for x in parts):
            continue
        if f.name.startswith("ref_tempo") and "jobs" in parts:     # a job's slowed reference
            continue
        r = R(f)
        st = f.stat()
        jid = parts[2] if len(parts) > 2 and parts[:2] == ("webui", "jobs") else None
        job = runner.jobs.get(jid) if jid else None
        items.append({"path": r, "dir": R(f.parent), "name": f.name, "size": st.st_size, "mtime": st.st_mtime,
                      "duration": wav_duration(f) if f.suffix.lower() == ".wav" else None,
                      "private": path_is_private(r, tokens) or bool(job and job.private),
                      "job": job.title if job else None})
    items.sort(key=lambda x: -x["mtime"])
    return items


# --- HTTP -----------------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "tts-webui/1"
    runner = live = hosts = None

    def log_message(self, fmt, *args):
        pass

    def host_ok(self):
        return self.headers.get("Host", "") in self.hosts

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, f):
        if f is None or not f.is_file():
            return self.send_json({"error": "not found"}, 404)
        size = f.stat().st_size
        ctype = CTYPES.get(f.suffix.lower()) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        start, end, code = 0, size - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(f, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = fh.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if not self.host_ok():
            return self.send_json({"error": "forbidden host"}, 403)
        url = urlparse(self.path)
        path = unquote(url.path)
        try:
            if path in ("/", "/index.html"):
                return self.send_file(STATIC / "index.html")
            if path.startswith("/static/"):
                return self.send_file(under(STATIC, STATIC / path[len("/static/"):]))
            if path.startswith("/files/"):
                return self.send_file(under(OUT, ROOT / path[len("/files/"):]))
            if path == "/api/catalog":
                return self.send_json(catalog())
            if path == "/api/jobs":
                jobs = sorted(self.runner.jobs.values(), key=lambda j: -j.created)
                return self.send_json([j.summary() for j in jobs])
            m = re.fullmatch(r"/api/jobs/([\w.-]+)", path)
            if m:
                job = self.runner.jobs.get(m.group(1))
                return self.send_json(job.detail()) if job else self.send_json({"error": "no such job"}, 404)
            if path == "/api/library":
                return self.send_json(library(self.runner))
            if path == "/api/live":
                return self.send_json(self.live.state())
            if path == "/api/text":
                f = out_path(parse_qs(url.query).get("path", [""])[0])
                return self.send_json({"text": f.read_text(encoding="utf-8", errors="replace")[:200000]})
            return self.send_json({"error": "not found"}, 404)
        except ApiError as e:
            return self.send_json({"error": str(e)}, e.code)
        except Exception as e:
            traceback.print_exc()
            return self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)

    def do_POST(self):
        if not self.host_ok() or self.headers.get("X-TTS-UI") != "1":
            return self.send_json({"error": "forbidden"}, 403)
        url = urlparse(self.path)
        path = url.path
        n = int(self.headers.get("Content-Length") or 0)
        try:
            if path == "/api/upload":
                if n > 300 * 1024 * 1024:
                    raise ApiError("file too large (300 MB at most)")
                name = parse_qs(url.query).get("name", ["upload"])[0]
                stem, ext = os.path.splitext(os.path.basename(name))
                ext = re.sub(r"[^A-Za-z0-9.]", "", ext)[:8].lower()
                UPLOADS.mkdir(parents=True, exist_ok=True)
                f = UPLOADS / f"{time.strftime('%Y%m%d-%H%M%S')}-{slug(stem, 40)}{ext}"
                with open(f, "wb") as fh:
                    left = n
                    while left > 0:
                        chunk = self.rfile.read(min(1 << 16, left))
                        if not chunk:
                            break
                        fh.write(chunk)
                        left -= len(chunk)
                return self.send_json({"path": R(f), "size": f.stat().st_size})
            p = json.loads(self.rfile.read(n) or b"{}") if n else {}
            if path == "/api/jobs":
                return self.send_json(create_job(p, self.runner))
            m = re.fullmatch(r"/api/jobs/([\w.-]+)/(cancel|rerun)", path)
            if m:
                job = self.runner.jobs.get(m.group(1))
                if not job:
                    raise ApiError("no such job", 404)
                if m.group(2) == "cancel":
                    if job.kind == "live":
                        self.live.command({"command": "kill"})
                    else:
                        self.runner.cancel(job)
                else:
                    if job.kind == "live":
                        raise ApiError("start a new live session instead")
                    if job.status in ("queued", "running"):
                        raise ApiError("this job hasn't finished")
                    self.runner.submit(job)
                return self.send_json(job.summary())
            if path == "/api/voices":
                return self.send_json(add_voice(p))
            if path == "/api/voices/slow":
                return self.send_json(slow_voice(p))
            if path == "/api/live/start":
                return self.send_json(self.live.start(p))
            if path == "/api/live/say":
                self.live.say(p.get("text") or "")
                return self.send_json(self.live.state())
            if path == "/api/live/command":
                return self.send_json(self.live.command(p))
            return self.send_json({"error": "not found"}, 404)
        except ApiError as e:
            return self.send_json({"error": str(e)}, e.code)
        except json.JSONDecodeError:
            return self.send_json({"error": "bad JSON"}, 400)
        except Exception as e:
            traceback.print_exc()
            return self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--open", action="store_true", help="open the page in the browser")
    args = ap.parse_args()
    for d in (JOBS, UPLOADS, VOICE_DIR):
        d.mkdir(parents=True, exist_ok=True)
    runner = Runner()
    Handler.runner, Handler.live = runner, Live(runner)
    Handler.hosts = {f"127.0.0.1:{args.port}", f"localhost:{args.port}"}
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Text-to-speech web interface: {url}  (Ctrl-C stops it; a running job is stopped too)", flush=True)
    if os.nice(0) > 0:
        # Measured 2026-12-14: VoxCPM2 at 0.38x realtime with nice 5, 1.93x with nice 0.
        print(f"WARNING: running at lower priority (nice {os.nice(0)}), so jobs run several times slower. "
              "zsh does this to background jobs ('cmd &'); start it in the foreground, or `setopt no_bg_nice` first.",
              flush=True)
    if args.open:
        webbrowser.open(url)

    def stop(*_):                                  # jobs run in their own process group: stop them too
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if runner.proc and runner.proc.poll() is None:
            kill(runner.proc)
        if Handler.live.active():
            kill(Handler.live.proc)


if __name__ == "__main__":
    main()
