#!/usr/bin/env python3
"""Real-time TTS pipeline: text in (websocket, HTTP polling or the terminal), speech out.

Three stages, connected by queues (see docs/realtime-pipeline-2026-11.md):

  input      websocket messages, HTTP polls or the terminal, cut into whole sentences
  synthesis  one thread owns the model, loaded once and warmed up; streams its audio
  playback   one sounddevice output stream at the model's rate, written to chunk by chunk

Two engines:

  phonon   Phonon 31M (default): preset voices (--voice us_russell, us_easton, uk_hugh,
           uk_spencer, 'default', or an hf:// voice file). English only.
  voxcpm2  VoxCPM2, cloning a voice from the fixed list in clone_voices.toml and nothing
           else (--voice NAME, default: the first). Streamed by tools/voxcpm2_stream.py.
           Text is taken only from this Mac: the terminal, or --ws/--poll on localhost.

Text may arrive in fragments and is spoken per sentence; a new line also ends one. A
fragment without a sentence end is spoken after --flush seconds without new text. Two
messages are commands: "<stop>" drops queued text and audio (and stops the sentence being
made), and "<voice NAME>" speaks what follows in another voice of the same engine.

For each sentence it logs when its text was complete, when the model had its first
audio ready, and when that audio went to the speakers, with a summary at the end.
--no-play skips the sound card (playback is then simulated at real speed); --save
writes everything that was played to a WAV file.

usage: .venv-mlx/bin/python tools/rt_tts.py (--ws URL | --poll URL | --stdin)
           [--engine phonon|voxcpm2] [--voice NAME] [--interval 0.5] [--flush 1.0]
           [--pause S] [--save OUT.wav] [--no-play]
"""
import argparse, asyncio, codecs, json, os, queue, re, select, sys, threading, time, urllib.request, warnings
from pathlib import Path
from urllib.parse import urlparse

warnings.filterwarnings("ignore")
import numpy as np

ap = argparse.ArgumentParser()
source = ap.add_mutually_exclusive_group(required=True)
source.add_argument("--ws", help="websocket URL to listen to")
source.add_argument("--poll", help="HTTP URL to poll (?offset=N is appended)")
source.add_argument("--stdin", action="store_true", help="read text from the terminal, or from a pipe")
ap.add_argument("--engine", choices=["phonon", "voxcpm2"], default="phonon")
ap.add_argument("--voice", help="phonon: a preset below, 'default' or an hf:// path (default us_russell); "
                                "voxcpm2: a name from clone_voices.toml (default: the first)")
ap.add_argument("--interval", type=float, default=0.5, help="seconds between polls")
ap.add_argument("--flush", type=float, default=1.0, help="speak an unfinished sentence after this many quiet seconds")
ap.add_argument("--pause", type=float, help="seconds of silence after each sentence (default: phonon 0, voxcpm2 0.2)")
ap.add_argument("--save")
ap.add_argument("--no-play", action="store_true")
args = ap.parse_args()

PRESETS = {"us_russell": "_6Aslh2DxfmnRLmP", "us_easton": "LMDIYE0Oa377Qh6Z", "uk_hugh": "YyKcxPG7iIgS3jsK",
           "uk_spencer": "JOW0vchyswkQUMDS"}
PHONON = "gradium/phonon-31m-en"
if args.engine == "voxcpm2":
    from voxcpm2_stream import REPO as VOXCPM2, StreamingVoxCPM2, read_voices
    CLONES = read_voices()
    args.voice = args.voice or next(iter(CLONES))
    if args.voice not in CLONES:
        ap.error(f"--voice {args.voice}: not in clone_voices.toml ({', '.join(CLONES)})")
    for url in (args.ws, args.poll):        # cloned voices: text only from this Mac
        if url and urlparse(url).hostname not in ("localhost", "127.0.0.1", "::1"):
            ap.error(f"{url}: with cloned voices, --ws and --poll must point to localhost")
else:
    args.voice = args.voice or "us_russell"
PAUSE = args.pause if args.pause is not None else (0.2 if args.engine == "voxcpm2" else 0.0)
voice = [args.voice]              # the voice for sentences from now on; <voice NAME> changes it
T0 = time.perf_counter()
text_q, audio_q = queue.Queue(), queue.Queue(maxsize=64)
epoch = [0]                       # bumped by <stop>; older text and audio are then dropped
ready, failed = threading.Event(), threading.Event()
SR = [0]                          # the model's sample rate, known once it is loaded
stats = {}                        # sentence id -> {"text": t, "ready": t, "play": t}


class Interrupted(Exception):
    """Raised while a sentence is being made, after a <stop>."""


def now():
    return time.perf_counter() - T0


def log(msg):
    print(f"[{now():6.2f} s] {msg}", flush=True)


def phonon_voice(name):
    return f"hf://gradium/phonon-voices/voices/{PRESETS[name]}.safetensors" if name in PRESETS else name


def valid_voice(name):
    """For <voice NAME>: the cloned voices from the list, or Phonon's presets."""
    return name in CLONES if args.engine == "voxcpm2" else name in PRESETS or name == "default"


def cached():
    """True when the model (and Phonon's voices) are already on disk, in the snapshot that
    offline mode reads: the one refs/main names. (A file in an older snapshot isn't found
    offline: us_russell was in one, and switching to it failed.) For Phonon every preset
    must be there, since <voice NAME> may switch to any of them."""
    hub = Path(os.environ.get("HF_HUB_CACHE", Path.home() / ".cache/huggingface/hub"))

    def main(repo):
        d = hub / f"models--{repo.replace('/', '--')}"
        try:
            return d / "snapshots" / (d / "refs" / "main").read_text().strip()
        except OSError:
            return None
    if args.engine == "voxcpm2":
        s = main(VOXCPM2)
        return bool(s and list(s.glob("*.safetensors")))
    s, v = main(PHONON), main("gradium/phonon-voices")
    files = [re.match(r"hf://gradium/phonon-voices/([^@]+)", phonon_voice(n)) for n in [args.voice, *PRESETS]]
    return bool(s and (s / "model.safetensors").exists()) and \
        all(not m or (v and (v / m.group(1)).exists()) for m in files)


# Like tts.py: once everything is cached, stay off the network. Otherwise the Hub
# is asked about every file on each start ("Fetching 10 files", the HF_TOKEN
# warning). Must be set before mlx_audio, and with it huggingface_hub, is imported.
if cached():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
else:
    log("not everything is on disk yet: the Hub is asked for the model and voices")


class Sentences:
    """Collects fragments and hands whole sentences to the synthesis queue."""

    def __init__(self):
        self.buf, self.n, self.last = "", 0, time.perf_counter()

    def feed(self, text):
        self.buf += text
        self.last = time.perf_counter()
        *done, self.buf = re.split(r"(?<=[.!?;])\s+|\s*\n\s*", self.buf)
        for s in done:
            self.emit(s)

    def emit(self, s):
        if s.strip():
            self.n += 1
            stats[self.n] = {"text": now()}
            text_q.put((self.n, epoch[0], s.strip(), voice[0]))
            log(f"text  #{self.n} ({voice[0]}): {s.strip()[:70]!r}")

    def flush_if_quiet(self):
        if self.buf.strip() and time.perf_counter() - self.last > args.flush:
            self.flush("(flushed after a pause)")

    def flush(self, why=""):
        s, self.buf = self.buf, ""
        if s.strip() and why:
            log(why)
        self.emit(s)


sentences = Sentences()


def handle(msg):
    cmd = msg.strip()
    if cmd == "<stop>":
        epoch[0] += 1
        sentences.buf = ""
        for q in (text_q, audio_q):
            while not q.empty():
                q.get_nowait()
        log("<stop>: queued text and audio dropped")
    elif m := re.fullmatch(r"<voice\s+(\S+)>", cmd):
        if valid_voice(m.group(1)):
            sentences.flush()     # what came before is still said in the old voice
            voice[0] = m.group(1)
            log(f"voice: {voice[0]}")
        else:
            log(f"<voice {m.group(1)}>: not an allowed voice, kept {voice[0]}")
    else:
        sentences.feed(msg)


def load_engine():
    """Returns say(text, voice, on_audio): on_audio gets each piece of audio as it is made."""
    if args.engine == "voxcpm2":
        from textchunks import chunks
        engine = StreamingVoxCPM2(CLONES)
        SR[0] = engine.sample_rate

        def say(text, name, on_audio):
            for p in chunks(text):            # at most 300 characters per call, as for the audiobooks
                engine.say(p[:1].upper() + p[1:], name, on_audio)   # lowercase starts get garbled
    else:
        from mlx_audio.tts.utils import load
        model = load(PHONON)
        SR[0] = getattr(model, "sample_rate", 24000)

        def say(text, name, on_audio):
            for r in model.generate(text=text, voice=phonon_voice(name), stream=True, streaming_interval=0.3):
                on_audio(np.asarray(r.audio, dtype=np.float32))
    say("Ready.", args.voice, lambda a: None)  # warm-up: the first call is slow
    return say


def synthesise():
    try:
        say = load_engine()
    except Exception as e:        # e.g. an unknown voice: say so instead of leaving main waiting
        log(f"could not load the model or voice: {e}")
        failed.set()
        ready.set()
        audio_q.put(None)         # lets the player thread finish
        return
    log(f"model loaded and warm ({args.engine}, voice {args.voice})")
    ready.set()
    while True:
        item = text_q.get()
        if item is None:
            audio_q.put(None)
            return
        sid, ep, text, name = item
        if ep != epoch[0]:
            continue

        def on_audio(chunk):
            if ep != epoch[0]:
                raise Interrupted
            stats[sid].setdefault("ready", now())
            audio_q.put((sid, ep, chunk.reshape(-1, 1)))

        try:
            say(text, name, on_audio)
        except Interrupted:
            continue
        except Exception as e:    # e.g. a voice that can't be loaded: skip the sentence, keep going
            log(f"could not speak #{sid} ({name}): {type(e).__name__}: {e}")
            continue
        if PAUSE:
            audio_q.put((sid, ep, np.zeros((int(SR[0] * PAUSE), 1), dtype=np.float32)))


def play():
    ready.wait()
    if failed.is_set():
        return
    out = None
    if not args.no_play:
        import sounddevice as sd
        out = sd.OutputStream(samplerate=SR[0], channels=1, dtype="float32")
        out.start()
    played = []
    while True:
        item = audio_q.get()
        if item is None:
            break
        sid, ep, chunk = item
        if ep != epoch[0]:
            continue
        if "play" not in stats[sid]:
            stats[sid]["play"] = now()
            s = stats[sid]
            log(f"audio #{sid}: model ready +{(s['ready'] - s['text']) * 1000:.0f} ms, "
                f"playing +{(s['play'] - s['text']) * 1000:.0f} ms after its text was complete")
        if out:
            out.write(chunk)
        else:
            time.sleep(len(chunk) / SR[0])
        played.append(chunk)
    if out:
        out.stop()                # returns once the last buffers have been played
        out.close()
    if args.save and played:
        import soundfile as sf
        sf.write(args.save, np.concatenate(played), SR[0])
        log(f"saved {sum(len(c) for c in played) / SR[0]:.1f} s of audio to {args.save}")


async def listen_ws():
    from websockets.asyncio.client import connect
    from websockets.exceptions import ConnectionClosed
    async with connect(args.ws) as ws:
        log(f"connected to {args.ws}")
        while True:
            try:
                handle(await asyncio.wait_for(ws.recv(), timeout=0.2))
            except asyncio.TimeoutError:
                sentences.flush_if_quiet()
            except ConnectionClosed:
                break


def listen_poll():
    offset = 0
    log(f"polling {args.poll} every {args.interval} s")
    while True:
        with urllib.request.urlopen(f"{args.poll}?offset={offset}") as r:
            d = json.load(r)
        if d["text"]:
            handle(d["text"])
        offset = d["offset"]
        sentences.flush_if_quiet()
        if d.get("done"):
            break
        time.sleep(args.interval)


def listen_stdin():
    """Typed lines (each ends a sentence) or a pipe (fragments, as an LLM streams them).
    A line that is only <stop> or <voice NAME> is a command."""
    fd, utf8, pending = sys.stdin.fileno(), codecs.getincrementaldecoder("utf-8")(), ""
    if sys.stdin.isatty():
        log("type text and press Enter; <voice NAME> or <stop> on a line of their own; Ctrl-D ends")
    while True:
        if not select.select([fd], [], [], 0.2)[0]:
            sentences.flush_if_quiet()
            continue
        data = os.read(fd, 4096)
        if not data:
            break
        *lines, pending = (pending + utf8.decode(data)).split("\n")
        for line in lines:
            if re.fullmatch(r"\s*<(stop|voice\s+\S+)>\s*", line):
                handle(line)
            else:
                handle(line + "\n")
        if pending and not pending.lstrip().startswith("<"):   # a fragment without a newline yet
            handle(pending)
            pending = ""
    if pending:
        handle(pending)


synth = threading.Thread(target=synthesise, daemon=True)
player = threading.Thread(target=play)
synth.start()
player.start()
ready.wait()
if failed.is_set():
    player.join()
    raise SystemExit(1)
if args.ws:
    asyncio.run(listen_ws())
elif args.poll:
    listen_poll()
else:
    listen_stdin()
sentences.flush("(source ended)")
text_q.put(None)
player.join()

done = [s for s in stats.values() if "play" in s]
if done:
    r = sorted(s["ready"] - s["text"] for s in done)
    p = sorted(s["play"] - s["text"] for s in done)
    log(f"{len(done)} sentences spoken, {len(stats) - len(done)} dropped. Text complete -> model ready: "
        f"median {r[len(r) // 2] * 1000:.0f} ms, max {r[-1] * 1000:.0f} ms. "
        f"Text complete -> playing: median {p[len(p) // 2] * 1000:.0f} ms, max {p[-1] * 1000:.0f} ms")
