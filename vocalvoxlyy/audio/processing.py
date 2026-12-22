"""Silence trimming and level normalization on mono float32 audio."""

import numpy as np

FRAME_SECONDS = 0.02


def frame_levels(samples: np.ndarray, sr: int) -> np.ndarray:
    """RMS level in dBFS of consecutive 20 ms frames."""
    size = max(1, int(sr * FRAME_SECONDS))
    count = len(samples) // size
    if count == 0:
        return np.empty(0, dtype=np.float64)
    frames = np.asarray(samples[: count * size], dtype=np.float64).reshape(count, size)
    rms = np.sqrt(np.mean(frames ** 2, axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-7))


def speech_mask(samples: np.ndarray, sr: int) -> np.ndarray:
    """Boolean per-frame mask of likely speech, relative to the noise floor."""
    levels = frame_levels(samples, sr)
    if levels.size == 0:
        return np.empty(0, dtype=bool)
    loud = np.percentile(levels, 95)
    floor = np.percentile(levels, 10)
    # Halfway between floor and peak, but never more than 35 dB under the peak,
    # so quiet consonants are kept in clean recordings.
    threshold = max(loud - 35.0, min(floor + 0.35 * (loud - floor), loud - 12.0))
    return (levels > threshold) & (levels > -60.0)


def trim_silence(samples: np.ndarray, sr: int, pad: float = 0.15, max_gap: float = 0.6) -> np.ndarray:
    """Remove leading/trailing silence and shorten long pauses to ``max_gap``."""
    mask = speech_mask(samples, sr)
    if not mask.any():
        return samples[:0]
    size = int(sr * FRAME_SECONDS)
    pad_frames = int(pad / FRAME_SECONDS)
    voiced = np.flatnonzero(mask)
    start = max(0, voiced[0] - pad_frames)
    stop = min(len(mask), voiced[-1] + pad_frames + 1)

    keep = []
    quiet_run = 0
    for index in range(start, stop):
        quiet_run = 0 if mask[index] else quiet_run + 1
        if quiet_run <= int(max_gap / FRAME_SECONDS):
            keep.append(samples[index * size : (index + 1) * size])
    return np.concatenate(keep) if keep else samples[:0]


def normalize(samples: np.ndarray, target_rms_db: float = -23.0, peak_db: float = -1.0) -> np.ndarray:
    """Scale to a target RMS level without letting the peak exceed ``peak_db``."""
    if samples.size == 0:
        return samples
    rms = float(np.sqrt(np.mean(np.asarray(samples, dtype=np.float64) ** 2)))
    peak = float(np.max(np.abs(samples)))
    if rms < 1e-6 or peak < 1e-6:
        return samples
    gain = min(10 ** (target_rms_db / 20) / rms, 10 ** (peak_db / 20) / peak)
    return (samples * gain).astype(np.float32)
