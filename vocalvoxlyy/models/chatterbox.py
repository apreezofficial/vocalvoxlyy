"""Chatterbox Nano/Turbo backend (Resemble AI, MIT code and weights).

Weights are fetched once by ``vocalvoxlyy setup`` and then loaded from the local
Hugging Face cache, so generation works offline. Every output carries Resemble's
inaudible PerTh watermark, applied by the model.
"""

import importlib.util
import os

import numpy as np

from ..engine import Backend
from ..errors import ModelNotAvailableError, SynthesisError

INSTALL_HINT = "Run 'vocalvoxlyy setup' to install the model (see docs/installation.md)."
# Commit of resemble-ai/chatterbox that includes Nano support (not yet on PyPI).
CHATTERBOX_COMMIT = "ab55923c27757c90cfcc407baa57dc25a7d25217"

_T3_KEYS = ("speaker_emb", "cond_prompt_speech_tokens", "emotion_adv")
_GEN_KEYS = ("prompt_token", "prompt_token_len", "prompt_feat", "embedding")
_SHARED_FILES = ["ve.safetensors", "s3gen_meanflow.safetensors", "*.json", "*.txt"]


def resolve_device(device: str = None) -> str:
    """Pick cuda, mps or cpu. ``VOCALVOXLYY_DEVICE`` overrides the default."""
    import torch

    device = device or os.environ.get("VOCALVOXLYY_DEVICE")
    if not device:
        if torch.cuda.is_available():
            return "cuda"
        return "mps" if torch.backends.mps.is_available() else "cpu"
    base = device.split(":")[0]
    if base == "cuda" and not torch.cuda.is_available():
        raise ModelNotAvailableError("CUDA was requested but is not available.")
    if base == "mps" and not torch.backends.mps.is_available():
        raise ModelNotAvailableError("MPS was requested but is not available.")
    if base not in ("cpu", "cuda", "mps"):
        raise ModelNotAvailableError(f"Unsupported device '{device}'.")
    return device


class _ChatterboxBackend(Backend):
    repo_id: str
    revision: str
    t3_file: str
    nano: bool
    languages = ("en",)

    @classmethod
    def patterns(cls):
        return [cls.t3_file, *_SHARED_FILES]

    @classmethod
    def download(cls) -> str:
        from huggingface_hub import snapshot_download

        return snapshot_download(cls.repo_id, revision=cls.revision, allow_patterns=cls.patterns(), token=False)

    @classmethod
    def local_path(cls):
        """Path of the downloaded weights, or None. Never touches the network."""
        from pathlib import Path

        try:
            from huggingface_hub import snapshot_download

            path = Path(snapshot_download(cls.repo_id, revision=cls.revision,
                                          allow_patterns=cls.patterns(), local_files_only=True))
        except Exception:
            return None
        needed = (cls.t3_file, "ve.safetensors", "s3gen_meanflow.safetensors", "vocab.json")
        return str(path) if all((path / name).is_file() for name in needed) else None

    def __init__(self, device: str = None):
        if importlib.util.find_spec("chatterbox") is None:
            raise ModelNotAvailableError("The chatterbox package is not installed. " + INSTALL_HINT)
        os.environ.setdefault("TQDM_DISABLE", "1")
        path = self.local_path()
        if not path:
            raise ModelNotAvailableError(f"Weights for {self.name} are not downloaded. " + INSTALL_HINT)
        try:
            from chatterbox.tts_turbo import ChatterboxTurboTTS

            self.device = resolve_device(device)
            self._model = ChatterboxTurboTTS.from_local(path, self.device, nano=self.nano)
        except ModelNotAvailableError:
            raise
        except Exception as error:
            raise ModelNotAvailableError(f"Could not load {self.name}: {error}") from error
        self._model.conds = None  # never fall back to a built-in voice
        self.sample_rate = self._model.sr
        self.version = self.revision[:12]

    def speaker_embedding(self, samples, sample_rate):
        import librosa

        wav = librosa.resample(np.asarray(samples, dtype=np.float32), orig_sr=sample_rate, target_sr=16000)
        return np.asarray(self._model.ve.embeds_from_wavs([wav], sample_rate=16000)).mean(axis=0)

    def create_conditioning(self, samples, sample_rate):
        import tempfile

        import soundfile as sf

        with tempfile.TemporaryDirectory() as folder:  # removed with the audio in it
            path = os.path.join(folder, "reference.wav")
            sf.write(path, samples, sample_rate, subtype="FLOAT")
            self._model.prepare_conditionals(path, exaggeration=0.0, norm_loudness=True)
        conds, self._model.conds = self._model.conds, None

        tensors = {}
        for key in _T3_KEYS:
            value = getattr(conds.t3, key)
            tensors[f"t3.{key}"] = value.detach().cpu().contiguous().numpy()
        for key in _GEN_KEYS:
            value = conds.gen[key]
            tensors[f"gen.{key}"] = value.detach().cpu().contiguous().numpy()
        for key, value in tensors.items():
            if value.dtype == np.float64:
                tensors[key] = value.astype(np.float32)
        return tensors

    def _conditionals(self, tensors):
        import torch
        from chatterbox.models.t3.modules.cond_enc import T3Cond
        from chatterbox.tts_turbo import Conditionals

        expected = {f"t3.{k}" for k in _T3_KEYS} | {f"gen.{k}" for k in _GEN_KEYS}
        if set(tensors) != expected:
            raise SynthesisError(f"This voice profile does not match model '{self.name}'.")

        def tensor(key):
            return torch.from_numpy(np.array(tensors[key])).to(self.device)

        t3 = T3Cond(**{k: tensor(f"t3.{k}") for k in _T3_KEYS})
        gen = {k: tensor(f"gen.{k}") for k in _GEN_KEYS}
        gen["prompt_feat_len"] = None  # unused by the model, but a required argument
        return Conditionals(t3, gen)

    def synthesize(self, tensors, text, temperature=0.8, seed=None):
        import torch

        if seed is not None:
            torch.manual_seed(seed)
        self._model.conds = self._conditionals(tensors)
        try:
            with torch.inference_mode():
                wav = self._model.generate(text, temperature=temperature)
        except Exception as error:
            raise SynthesisError(f"Speech generation failed: {error}") from error
        finally:
            self._model.conds = None
        return wav.squeeze(0).cpu().numpy().astype(np.float32)


class ChatterboxNano(_ChatterboxBackend):
    name = "chatterbox-nano"
    repo_id = "ResembleAI/chatterbox-nano"
    revision = "71ccd1d0081b430592cea481f4307e764e07bc64"
    t3_file = "t3_nano_v1.safetensors"
    nano = True


class ChatterboxTurbo(_ChatterboxBackend):
    name = "chatterbox-turbo"
    repo_id = "ResembleAI/chatterbox-turbo"
    revision = "main"
    t3_file = "t3_turbo_v1.safetensors"
    nano = False
