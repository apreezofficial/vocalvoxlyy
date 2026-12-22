"""Microphone capture (needs the optional ``sounddevice`` package)."""

import numpy as np

from ..errors import AudioError
from .io import DEFAULT_SR


def record_until_enter(sr: int = DEFAULT_SR, max_seconds: float = 30.0) -> np.ndarray:
    """Record mono audio from the default microphone until Enter is pressed."""
    try:
        import sounddevice as sd
    except (ImportError, OSError) as error:
        raise AudioError(
            "Microphone recording needs sounddevice and PortAudio: pip install 'vocalvoxlyy[record]'. "
            "You can also record with any app and pass the file with --audio."
        ) from error

    blocks, frames = [], 0
    limit = int(sr * max_seconds)

    def collect(indata, count, _time, _status):
        nonlocal frames
        blocks.append(indata[:, 0].copy())
        frames += count
        if frames >= limit:
            raise sd.CallbackStop

    try:
        with sd.InputStream(samplerate=sr, channels=1, dtype="float32", callback=collect):
            input()
    except sd.PortAudioError as error:
        raise AudioError(f"Could not open the microphone: {error}") from error
    if not blocks:
        raise AudioError("Nothing was recorded. Check microphone permissions for your terminal.")
    return np.concatenate(blocks)[:limit]
