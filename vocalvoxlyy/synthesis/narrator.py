"""Turn arbitrary text into speech in a registered voice."""

import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from ..audio.io import change_speed, encode_audio, save_audio
from ..engine import get_backend
from ..errors import GenerationCancelled, SynthesisError, VocalVoxlyyError
from ..voices.voice import Voice
from .cache import AudioCache
from .text import chunk_text, normalize_text

MAX_TEXT_CHARS = 200_000
SENTENCE_PAUSE = 0.15
PARAGRAPH_PAUSE = 0.55


@dataclass(frozen=True)
class SynthesisOptions:
    """``speed`` 0.5-2.0, ``volume`` 0-2.0, ``pitch`` in semitones (-6 to 6).

    Speed and pitch are applied to the generated audio; large values sound
    artificial. ``seed`` makes a generation repeatable on the same machine.
    """

    speed: float = 1.0
    volume: float = 1.0
    pitch: float = 0.0
    temperature: float = 0.8
    seed: int = 0

    def validate(self) -> "SynthesisOptions":
        for name, low, high in (("speed", 0.5, 2.0), ("volume", 0.0, 2.0),
                                ("pitch", -6.0, 6.0), ("temperature", 0.05, 1.5)):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not low <= value <= high:
                raise SynthesisError(f"{name} must be between {low} and {high}.")
        return self


class Narrator:
    def __init__(self, voice, backend=None, model=None, device=None, cache=True, **defaults):
        self.voice = voice if isinstance(voice, Voice) else Voice.load(voice)
        profile = self.voice.profile
        self.backend = backend or get_backend(model or profile.model, device)
        if self.backend.name != profile.model:
            raise SynthesisError(f"Voice '{profile.name}' was enrolled with '{profile.model}' "
                                 f"and cannot be used with '{self.backend.name}'.")
        self.cache = AudioCache() if cache is True else (cache or None)
        self.defaults = SynthesisOptions(**defaults).validate()
        self._cancel = threading.Event()

    @classmethod
    def load(cls, reference, **kwargs) -> "Narrator":
        return cls(Voice.load(reference), **kwargs)

    @property
    def sample_rate(self) -> int:
        return self.backend.sample_rate

    def cancel(self) -> None:
        """Stop the running generation before its next chunk."""
        self._cancel.set()

    def _options(self, overrides) -> SynthesisOptions:
        try:
            return replace(self.defaults, **overrides).validate()
        except TypeError as error:
            raise SynthesisError(f"Unknown synthesis option: {error}") from error

    def _chunks(self, text):
        if not isinstance(text, str) or not text.strip():
            raise SynthesisError("Text is empty.")
        if len(text) > MAX_TEXT_CHARS:
            raise SynthesisError(f"Text is longer than {MAX_TEXT_CHARS} characters; split it into parts.")
        chunks = chunk_text(normalize_text(text), self.backend.max_chunk_chars)
        if not chunks:
            raise SynthesisError("Text has nothing to read.")
        return chunks

    def _render(self, chunk, options):
        key = None
        if self.cache:
            key = self.cache.key(voice=self.voice.profile.fingerprint, model=self.backend.name,
                                 version=self.backend.version, text=chunk,
                                 temperature=options.temperature, seed=options.seed)
            cached = self.cache.get(key)
            if cached is not None:
                return cached
        with self.backend.lock:  # one model, one generation at a time
            samples = self.backend.synthesize(self.voice.profile.tensors, chunk,
                                              temperature=options.temperature, seed=options.seed)
        if key:
            self.cache.put(key, samples)
        return samples

    def _postprocess(self, samples, options):
        sr = self.sample_rate
        if options.pitch:
            try:
                import librosa
            except ImportError as error:
                raise SynthesisError("Pitch adjustment needs librosa: pip install librosa") from error

            samples = librosa.effects.pitch_shift(samples, sr=sr, n_steps=options.pitch)
        samples = change_speed(samples, sr, options.speed)
        return np.clip(samples * options.volume, -1.0, 1.0).astype(np.float32)

    def stream(self, text, cancel: threading.Event = None, progress=None, **options):
        """Yield audio chunk by chunk (sentence groups), as soon as each is ready."""
        options = self._options(options)
        chunks = self._chunks(text)
        self._cancel.clear()
        for index, (chunk, ends_paragraph) in enumerate(chunks):
            if self._cancel.is_set() or (cancel is not None and cancel.is_set()):
                raise GenerationCancelled("Generation cancelled.")
            samples = self._render(chunk, options)
            if index < len(chunks) - 1:
                pause = PARAGRAPH_PAUSE if ends_paragraph else SENTENCE_PAUSE
                samples = np.concatenate([samples, np.zeros(int(pause * self.sample_rate), np.float32)])
            if progress:
                progress(index + 1, len(chunks))
            yield self._postprocess(samples, options)

    def synthesize(self, text, cancel=None, progress=None, **options) -> np.ndarray:
        """Return the whole utterance as float32 samples at ``sample_rate``."""
        return np.concatenate(list(self.stream(text, cancel=cancel, progress=progress, **options)))

    def synthesize_bytes(self, text, format="wav", **kwargs) -> bytes:
        return encode_audio(self.synthesize(text, **kwargs), self.sample_rate, format)

    def generate(self, text, output, format=None, **kwargs) -> Path:
        """Write speech to ``output`` (``.wav`` or ``.mp3``)."""
        return save_audio(output, self.synthesize(text, **kwargs), self.sample_rate, format)

    def speak(self, text, **kwargs) -> None:
        """Play speech through the default audio device."""
        with tempfile.TemporaryDirectory() as folder:
            path = self.generate(text, Path(folder) / "speech.wav", **kwargs)
            play(path)


def play(path) -> None:
    if sys.platform == "win32":
        import winsound

        winsound.PlaySound(str(path), winsound.SND_FILENAME)
        return
    for command in (["afplay"], ["paplay"], ["aplay", "-q"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
        if shutil.which(command[0]):
            if subprocess.run([*command, str(path)]).returncode != 0:
                raise VocalVoxlyyError(f"Audio playback with {command[0]} failed.")
            return
    raise VocalVoxlyyError("No audio player found. Use generate() to write a file instead.")
