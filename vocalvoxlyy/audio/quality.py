"""Recording quality checks used during enrollment.

The signal-to-noise figure is an estimate from frame energy percentiles. It is
good at catching fans, traffic and hum, and cannot detect other people talking,
music or heavy reverb.
"""

from dataclasses import asdict, dataclass, field

import numpy as np

from .processing import FRAME_SECONDS, frame_levels, speech_mask

MIN_SNR_DB = 15.0
WARN_SNR_DB = 25.0
MAX_CLIPPED_RATIO = 0.002
MIN_SPEECH_LEVEL_DB = -45.0


@dataclass
class QualityReport:
    duration: float
    speech_duration: float
    speech_level_db: float
    noise_floor_db: float
    snr_db: float
    clipped_ratio: float
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {**asdict(self), "ok": self.ok}


def clipped_ratio(samples: np.ndarray) -> float:
    """Fraction of samples in flat-topped runs at the recording's peak."""
    if samples.size < 3:
        return 0.0
    magnitude = np.abs(samples)
    peak = float(magnitude.max())
    if peak < 0.5:
        return 0.0
    at_peak = magnitude >= peak * 0.999
    runs = at_peak[:-2] & at_peak[1:-1] & at_peak[2:]
    return float(np.count_nonzero(runs)) / samples.size


def analyze(samples: np.ndarray, sr: int) -> QualityReport:
    duration = len(samples) / sr
    levels = frame_levels(samples, sr)
    mask = speech_mask(samples, sr)
    speech_duration = float(mask.sum()) * FRAME_SECONDS
    speech_level = float(np.median(levels[mask])) if mask.any() else -140.0
    quiet = levels[~mask]
    noise_floor = float(np.percentile(quiet, 50)) if quiet.size else float(np.percentile(levels, 5)) if levels.size else -140.0
    report = QualityReport(
        duration=round(duration, 2),
        speech_duration=round(speech_duration, 2),
        speech_level_db=round(speech_level, 1),
        noise_floor_db=round(noise_floor, 1),
        snr_db=round(min(speech_level - noise_floor, 90.0), 1),
        clipped_ratio=round(clipped_ratio(samples), 5),
    )
    if not mask.any() or speech_duration < 0.5:
        report.errors.append("No speech detected. Check the microphone and record again.")
        return report
    if report.speech_level_db < MIN_SPEECH_LEVEL_DB:
        report.errors.append("Recording is too quiet. Move closer to the microphone or raise the input level.")
    if report.clipped_ratio > MAX_CLIPPED_RATIO:
        report.errors.append("Recording is clipped (distorted). Lower the input level or move back.")
    if report.snr_db < MIN_SNR_DB:
        report.errors.append("Too much background noise. Record somewhere quieter.")
    elif report.snr_db < WARN_SNR_DB:
        report.warnings.append("Some background noise detected; a quieter room will improve the clone.")
    return report
