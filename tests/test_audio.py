import numpy as np
import pytest
import soundfile as sf

from conftest import SR, speech_like
from vocalvoxlyy.audio.io import change_speed, encode_audio, load_audio
from vocalvoxlyy.audio.processing import normalize, trim_silence
from vocalvoxlyy.audio.quality import analyze
from vocalvoxlyy.errors import AudioError


def test_load_resamples_to_mono(tmp_path):
    path = tmp_path / "stereo.wav"
    sf.write(path, np.stack([speech_like(2.0)] * 2, axis=1), SR)
    assert len(load_audio(path, 16000)) == pytest.approx(32000, abs=50)


@pytest.mark.parametrize("content", [b"", b"not audio at all" * 10,
                                     b"#EXTM3U\n#EXTINF:1,\n/etc/hosts\n",
                                     b"ffconcat version 1.0\nfile /etc/hosts\n"])
def test_load_rejects_bad_and_reference_files(tmp_path, content):
    path = tmp_path / "bad.wav"
    path.write_bytes(content)
    with pytest.raises(AudioError):
        load_audio(path)


def test_trim_removes_surrounding_silence():
    padded = np.concatenate([np.zeros(SR * 2), speech_like(3.0), np.zeros(SR * 2)]).astype(np.float32)
    assert 2.5 < len(trim_silence(padded, SR)) / SR < 3.4
    assert len(trim_silence(np.zeros(SR, np.float32), SR)) == 0


def test_normalize_respects_peak():
    assert np.abs(normalize(speech_like(2.0, level=0.01))).max() <= 10 ** (-1 / 20) + 1e-6


def test_quality_accepts_clean_audio():
    report = analyze(speech_like(), SR)
    assert report.ok and report.speech_duration > 8


@pytest.mark.parametrize("samples,expected", [
    (np.zeros(SR * 3, np.float32), "No speech"),
    (np.clip(speech_like() * 20, -0.9, 0.9), "clipped"),
    (speech_like(noise=0.05), "noise"),
    (speech_like(level=0.003, noise=0.00001), "quiet"),
])
def test_quality_flags_problems(samples, expected):
    report = analyze(samples, SR)
    assert not report.ok
    assert expected.lower() in " ".join(report.errors).lower()


def test_speed_and_mp3_export():
    audio = speech_like(3.0)
    assert len(change_speed(audio, SR, 1.5)) == pytest.approx(len(audio) / 1.5, rel=0.05)
    assert encode_audio(audio, SR, "mp3")[:3] in (b"ID3", b"\xff\xf3\x84")
    assert encode_audio(audio, SR, "wav")[:4] == b"RIFF"
    with pytest.raises(AudioError):
        encode_audio(audio, SR, "exe")
