import threading

import numpy as np
import pytest
import soundfile as sf

from conftest import SR, speech_like
from vocalvoxlyy import Narrator, Voice
from vocalvoxlyy.errors import AudioQualityError, ConsentError, GenerationCancelled, SynthesisError
from vocalvoxlyy.synthesis.text import chunk_text, normalize_text


@pytest.fixture
def voice(recording, backend):
    return Voice.create("tester", [recording], consent=True, backend=backend)


def test_consent_is_required(recording, backend):
    for consent in (False, None, "yes", 1):
        with pytest.raises(ConsentError):
            Voice.create("tester", [recording], consent=consent, backend=backend)


def test_short_audio_asks_for_more(tmp_path, backend):
    path = tmp_path / "short.wav"
    sf.write(path, speech_like(4.0), SR)
    with pytest.raises(AudioQualityError, match="Record more"):
        Voice.create("tester", [path], consent=True, backend=backend)


def test_different_speakers_are_rejected(tmp_path, backend):
    paths = []
    for index in range(2):
        paths.append(tmp_path / f"{index}.wav")
        sf.write(paths[-1], speech_like(8.0, seed=index), SR)
    embeddings = iter([np.array([1.0, 0.0]), np.array([0.0, 1.0])])
    backend.speaker_embedding = lambda *_: next(embeddings)
    with pytest.raises(AudioQualityError, match="same speaker"):
        Voice.create("tester", paths, consent=True, backend=backend)


def test_generate_writes_audio_and_caches(voice, backend, tmp_path):
    narrator = Narrator(voice, backend=backend)
    out = narrator.generate("This sentence was never recorded before.", tmp_path / "speech.wav")
    assert sf.info(out).samplerate == SR
    narrator.synthesize("This sentence was never recorded before.")
    assert len(backend.calls) == 1


def test_long_text_is_chunked_and_streamed(voice, backend):
    narrator = Narrator(voice, backend=backend, cache=False)
    parts = list(narrator.stream("This is a sentence. " * 30))
    assert len(parts) == len(backend.calls) > 1
    assert all(len(text) <= backend.max_chunk_chars for text in backend.calls)


def test_volume_and_speed(voice, backend):
    narrator = Narrator(voice, backend=backend, cache=False)
    base = narrator.synthesize("Hello.")
    assert narrator.synthesize("Hello.", volume=2.0).max() == pytest.approx(0.5)
    assert len(narrator.synthesize("Hello.", speed=2.0)) < len(base)
    with pytest.raises(SynthesisError):
        narrator.synthesize("Hello.", speed=9)
    with pytest.raises(SynthesisError):
        narrator.synthesize("Hello.", emotion="happy")


def test_cancellation(voice, backend):
    narrator = Narrator(voice, backend=backend, cache=False)
    cancel = threading.Event()
    with pytest.raises(GenerationCancelled):
        for _ in narrator.stream("A sentence here. " * 30, cancel=cancel):
            cancel.set()
    assert len(backend.calls) == 1


@pytest.mark.parametrize("raw,spoken", [
    ("$4.50", "four dollars and fifty cents"),
    ("₦2,500", "two thousand five hundred naira"),
    ("NGN 1.5m", "one point five million naira"),
    ("£1", "one pound"),
    ("2026-12-22", "December twenty-second, twenty twenty-six"),
    ("in 2026", "in twenty twenty-six"),
    ("3:05 PM", "three oh five P M"),
    ("45% done", "forty-five percent done"),
    ("the 21st", "the twenty-first"),
    ("Dr. Ada", "Doctor Ada"),
    ("it is -3.5", "it is minus three point five"),
])
def test_normalization(raw, spoken):
    assert normalize_text(raw) == spoken


def test_chunking_keeps_all_words():
    text = "First paragraph, with a clause. " * 10 + "\n\n" + "word " * 100
    chunks = chunk_text(text, 100)
    assert all(len(c) <= 100 for c, _ in chunks)
    assert " ".join(c for c, _ in chunks).split() == text.split()
    assert sum(ends for _, ends in chunks) == 2
