"""Turn consented recordings into a voice profile."""

from dataclasses import dataclass, field

import numpy as np

from ..audio.io import load_audio
from ..audio.processing import normalize, trim_silence
from ..audio.quality import analyze
from ..errors import AudioQualityError, ConsentError
from .profile import VoiceProfile, validate_name

CONSENT_STATEMENT = (
    "I confirm that this is my own voice, or that the voice owner has explicitly "
    "authorized me to clone it, and that I will not use it to impersonate or deceive."
)

# Short sentences covering English vowels, diphthongs, consonant clusters and a
# mix of statement, question and exclamation intonation.
ENROLLMENT_SENTENCES = (
    "The quick brown fox jumps over the lazy dog near the riverbank.",
    "Could you please bring five large bottles of fresh orange juice?",
    "She thought the weather in March was rather unusual this year.",
    "What a beautiful morning! The children are already out playing.",
    "Our measurements show a huge change in the average temperature.",
    "I usually enjoy a quiet evening with good music and a warm drink.",
)

MIN_SPEECH_SECONDS = 10.0
RECOMMENDED_SPEECH_SECONDS = 20.0
MAX_SPEECH_SECONDS = 90.0
SAMPLE_RATE = 24000
# Cosine similarity of speaker embeddings below which clips are treated as
# different speakers. A heuristic sanity check, not speaker verification.
MIN_SPEAKER_SIMILARITY = 0.70


@dataclass
class PreparedAudio:
    samples: np.ndarray
    sample_rate: int
    clips: list = field(default_factory=list)
    reports: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def speech_seconds(self) -> float:
        return float(sum(r.speech_duration for r in self.reports))


def prepare_recordings(recordings, progress=None) -> PreparedAudio:
    """Load, check, trim and join recordings. Raises if they are not usable."""
    paths = list(recordings or [])
    if not paths:
        raise AudioQualityError("No recordings were provided.", issues=["Provide at least one recording."])
    clips, reports, errors, warnings = [], [], [], []
    for index, path in enumerate(paths, 1):
        if progress:
            progress("analyze", index, len(paths))
        samples = load_audio(path, SAMPLE_RATE)
        report = analyze(samples, SAMPLE_RATE)
        reports.append(report)
        label = f"recording {index}"
        errors += [f"{label}: {message}" for message in report.errors]
        warnings += [f"{label}: {message}" for message in report.warnings]
        if report.ok:
            clips.append(normalize(trim_silence(samples, SAMPLE_RATE)))
    if errors:
        raise AudioQualityError("Some recordings need to be redone.\n" + "\n".join(errors), errors, reports)

    speech = sum(r.speech_duration for r in reports)
    if speech < MIN_SPEECH_SECONDS:
        message = (f"Only {speech:.1f}s of speech detected; at least {MIN_SPEECH_SECONDS:.0f}s is needed. "
                   "Record more of the enrollment sentences and submit them together.")
        raise AudioQualityError(message, [message], reports)
    if speech > MAX_SPEECH_SECONDS:
        warnings.append(f"Only the first {MAX_SPEECH_SECONDS:.0f}s of audio is used.")
    elif speech < RECOMMENDED_SPEECH_SECONDS:
        warnings.append(f"{speech:.0f}s of speech is enough; {RECOMMENDED_SPEECH_SECONDS:.0f}s or more is better.")

    gap = np.zeros(int(0.25 * SAMPLE_RATE), dtype=np.float32)
    joined = np.concatenate([part for clip in clips for part in (clip, gap)][:-1])
    joined = joined[: int(MAX_SPEECH_SECONDS * SAMPLE_RATE)]
    return PreparedAudio(joined, SAMPLE_RATE, clips, reports, warnings)


def speaker_consistency(clips, sample_rate, backend) -> float:
    """Lowest similarity between any clip and the average of the others.

    With a single clip, its two halves are compared. Returns None when there is
    not enough audio to judge.
    """
    usable = [c for c in clips if len(c) >= 2 * sample_rate]
    if len(usable) == 1 and len(usable[0]) >= 6 * sample_rate:
        half = len(usable[0]) // 2
        usable = [usable[0][:half], usable[0][half:]]
    if len(usable) < 2:
        return None
    embeddings = [backend.speaker_embedding(c, sample_rate) for c in usable]
    embeddings = [e / (np.linalg.norm(e) + 1e-9) for e in embeddings]
    total = np.sum(embeddings, axis=0)
    scores = []
    for embedding in embeddings:
        others = total - embedding
        scores.append(float(np.dot(embedding, others / (np.linalg.norm(others) + 1e-9))))
    return min(scores)


def enroll(name, recordings, consent, backend, language="en", progress=None):
    """Create a :class:`VoiceProfile`. Returns ``(profile, warnings)``."""
    if consent is not True:
        raise ConsentError("Voice creation requires consent=True. " + CONSENT_STATEMENT)
    name = validate_name(name)
    if language not in backend.languages:
        raise AudioQualityError(f"Model '{backend.name}' does not support language '{language}'.")
    prepared = prepare_recordings(recordings, progress)
    warnings = list(prepared.warnings)

    if progress:
        progress("consistency", 1, 1)
    with backend.lock:
        similarity = speaker_consistency(prepared.clips, prepared.sample_rate, backend)
    if similarity is not None and similarity < MIN_SPEAKER_SIMILARITY:
        message = ("The recordings do not sound like the same speaker "
                   f"(similarity {similarity:.2f}). Use recordings of one person only.")
        raise AudioQualityError(message, [message], prepared.reports)

    if progress:
        progress("embed", 1, 1)
    with backend.lock:
        tensors = backend.create_conditioning(prepared.samples, prepared.sample_rate)
    profile = VoiceProfile(
        name=name,
        model=backend.name,
        model_version=backend.version,
        tensors=tensors,
        language=language,
        consent={"confirmed": True, "statement": CONSENT_STATEMENT},
        enrollment={
            "recordings": len(prepared.reports),
            "speech_seconds": round(prepared.speech_seconds, 1),
            "min_snr_db": min(r.snr_db for r in prepared.reports),
            "speaker_similarity": None if similarity is None else round(similarity, 3),
        },
    )
    if progress:
        progress("done", 1, 1)
    return profile, warnings
