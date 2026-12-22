"""Shared fixtures.

Unit tests use ``ToneBackend``, a stand-in that lets the pipeline be tested
without the model. It is not speech and is never part of the library; real
generation is covered by ``test_model.py``.
"""

import numpy as np
import pytest
import soundfile as sf

from vocalvoxlyy.engine import Backend

SR = 24000


def speech_like(seconds=12.0, noise=0.0005, level=0.2, seed=0):
    """Bursts of harmonics separated by pauses, enough to exercise the checks."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    tone = sum(np.sin(2 * np.pi * f * t) / i for i, f in enumerate((140, 280, 420, 900), 1))
    gate = (t % 1.0) < 0.8
    return (level * tone / 2 * gate + noise * rng.standard_normal(t.size)).astype(np.float32)


class ToneBackend(Backend):
    name = "test-tone"
    version = "1"
    sample_rate = SR
    max_chunk_chars = 80

    def __init__(self):
        self.calls = []

    def create_conditioning(self, samples, sample_rate):
        return {"embedding": np.array([[samples.mean(), samples.std()]], dtype=np.float32)}

    def speaker_embedding(self, samples, sample_rate):
        return np.array([1.0, 0.0], dtype=np.float32)

    def synthesize(self, tensors, text, temperature=0.8, seed=None):
        self.calls.append(text)
        return np.full(SR // 10, 0.25, dtype=np.float32)


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("VOCALVOXLYY_HOME", str(tmp_path / "home"))


@pytest.fixture
def backend():
    return ToneBackend()


@pytest.fixture
def recording(tmp_path):
    path = tmp_path / "recording.wav"
    sf.write(path, speech_like(16.0), SR)
    return path
