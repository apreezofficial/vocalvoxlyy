"""VocalVoxlyy: record once. speak anything."""

import importlib

__version__ = "0.1.0"
__all__ = ["Voice", "VoiceProfile", "Narrator", "SynthesisOptions", "VocalVoxlyyError", "__version__"]

_EXPORTS = {
    "Voice": "vocalvoxlyy.voices",
    "VoiceProfile": "vocalvoxlyy.voices",
    "Narrator": "vocalvoxlyy.synthesis",
    "SynthesisOptions": "vocalvoxlyy.synthesis",
    "VocalVoxlyyError": "vocalvoxlyy.errors",
}


def __getattr__(name):  # lazy, so the CLI starts quickly
    if name in _EXPORTS:
        return getattr(importlib.import_module(_EXPORTS[name]), name)
    raise AttributeError(f"module 'vocalvoxlyy' has no attribute '{name}'")
