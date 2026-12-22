"""Speech backend interface and registry.

A backend turns reference audio into conditioning tensors, and conditioning plus
text into audio. Add a model by implementing :class:`Backend` and registering it.
"""

import importlib
import threading

import numpy as np

from ..errors import ModelNotAvailableError


class Backend:
    name: str = ""
    version: str = ""
    sample_rate: int = 24000
    languages: tuple = ("en",)
    device: str = "cpu"
    #: Longest text passed to :meth:`synthesize` in one call.
    max_chunk_chars: int = 250
    #: Held around every model call: backends are shared and not thread-safe.
    lock = threading.RLock()

    def create_conditioning(self, samples: np.ndarray, sample_rate: int) -> dict:
        raise NotImplementedError

    def speaker_embedding(self, samples: np.ndarray, sample_rate: int) -> np.ndarray:
        raise NotImplementedError

    def synthesize(self, tensors: dict, text: str, temperature: float = 0.8, seed: int = None) -> np.ndarray:
        raise NotImplementedError


_REGISTRY = {
    "chatterbox-nano": ("vocalvoxlyy.models.chatterbox", "ChatterboxNano"),
    "chatterbox-turbo": ("vocalvoxlyy.models.chatterbox", "ChatterboxTurbo"),
}
DEFAULT_MODEL = "chatterbox-nano"
_instances = {}
_lock = threading.Lock()


def available_models() -> list:
    return list(_REGISTRY)


def register_backend(name: str, module: str, attribute: str) -> None:
    _REGISTRY[name] = (module, attribute)


def get_backend(model: str = None, device: str = None) -> Backend:
    """Return a loaded backend, reusing one already in memory."""
    model = model or DEFAULT_MODEL
    if model not in _REGISTRY:
        raise ModelNotAvailableError(f"Unknown model '{model}'. Available: {', '.join(_REGISTRY)}")
    with _lock:
        key = (model, device)
        if key not in _instances:
            module, attribute = _REGISTRY[model]
            _instances[key] = getattr(importlib.import_module(module), attribute)(device=device)
        return _instances[key]
