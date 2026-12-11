"""VoxCPM2 speaking in a fixed set of cloned voices, with the audio streamed.

mlx-audio's VoxCPM2 (0.6.7, and 0.6.10, the newest) makes a whole sentence before it
decodes any audio, so speech starts 2-3 s after the text. This wraps the installed model
without changing it:

- Every voice's reference recording is encoded once, at start: model._encode_wav gets a
  cache. Without it each sentence encodes the recording again (0.3-0.7 s).
- The audio is decoded while it is generated, as VoxCPM's own streaming mode does: a
  hook on the per-patch sampler (feat_decoder.sample) decodes each new patch together
  with the 3 before it, and hands over the new patch's 160 ms of audio. The model's own
  whole-sentence decode still runs at the end of each sentence; its result is not used.

Measured 2026-12-11, see docs/realtime-pipeline-2026-11.md: first audio 0.2-0.4 s after
the call, 1.6-1.9x faster than playback, and the streamed audio within 68-83 dB (SNR) of
the model's whole-sentence decode.

The voices come only from clone_voices.toml at the repo root. Each one is used in prompt
mode (the recording plus its transcript), the mode the pilot found closest to the voice.
"""
import tomllib
from pathlib import Path

import mlx.core as mx
import numpy as np

REPO = "mlx-community/VoxCPM2-bf16"
ROOT = Path(__file__).resolve().parent.parent
VOICES_FILE = ROOT / "clone_voices.toml"
CONTEXT = 4                    # patches decoded together: the new one and 3 before it


def read_voices(path=VOICES_FILE):
    """{name: {"wav": absolute path, "text": transcript, ...}} from clone_voices.toml."""
    with open(path, "rb") as f:
        voices = tomllib.load(f)
    for v in voices.values():
        v["wav"] = str(ROOT / v["wav"])
        v["text"] = (ROOT / v["txt"]).read_text().strip()
    return voices


class StreamingVoxCPM2:
    def __init__(self, voices):
        from mlx_audio.tts.utils import load
        self.voices = voices
        self.model = m = load(REPO)
        self.sample_rate = m.sample_rate                            # 48 kHz
        self.patch = m.patch_size * m.audio_vae.decode_chunk_size   # samples per patch: 7680
        self._encoded, self._run = {}, None
        self._encode, m._encode_wav = m._encode_wav, self._cached_encode
        self._sample, m.feat_decoder.sample = m.feat_decoder.sample, self._hooked_sample
        for v in voices.values():          # encode every voice now, not at its first sentence
            self._cached_encode(v["wav"], padding_mode="left")

    def _cached_encode(self, audio, padding_mode="right", trim_silence_vad=False):
        if not isinstance(audio, str):
            return self._encode(audio, padding_mode=padding_mode, trim_silence_vad=trim_silence_vad)
        key = (audio, padding_mode, trim_silence_vad)
        if key not in self._encoded:
            feat = self._encode(audio, padding_mode=padding_mode, trim_silence_vad=trim_silence_vad)
            mx.eval(feat)
            self._encoded[key] = feat
        return self._encoded[key]

    def _hooked_sample(self, *args, **kwargs):
        out = self._sample(*args, **kwargs)                         # one new patch: (1, D, P)
        run = self._run
        if run is not None:
            run["patches"] = run["patches"][-(CONTEXT - 1):] + [out.transpose(0, 2, 1)[:, None]]
            feats = mx.concatenate(run["patches"], axis=1)          # (1, CONTEXT, P, D)
            audio = self.model.audio_vae.decode(feats.reshape(1, -1, self.model.feat_dim)).flatten()
            end = feats.shape[1] * self.patch     # the decoder adds 8 samples past the last patch
            run["on_audio"](np.asarray(audio[end - self.patch:end], dtype=np.float32))
        return out

    def say(self, text, voice, on_audio):
        """Speak text in voice (a name from the list). on_audio(chunk) receives each 160 ms
        of audio as soon as it exists; an exception raised there stops the sentence."""
        v = self.voices[voice]
        prompt = self._cached_encode(v["wav"], padding_mode="left")     # (patches, P, D)
        # the context of the first new patch: the last 3 patches of the reference, as in
        # generate()'s own continuation decode
        self._run = {"on_audio": on_audio,
                     "patches": [prompt[None, i:i + 1] for i in range(prompt.shape[0] - (CONTEXT - 1),
                                                                     prompt.shape[0])]}
        try:
            for _ in self.model.generate(text=text, prompt_audio=v["wav"], prompt_text=v["text"]):
                pass
        finally:
            self._run = None
