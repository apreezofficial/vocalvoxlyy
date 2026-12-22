"""Exception hierarchy. Every error raised on purpose derives from VocalVoxlyyError."""


class VocalVoxlyyError(Exception):
    """Base class for all library errors."""


class ConsentError(VocalVoxlyyError):
    """Enrollment was attempted without explicit voice-owner consent."""


class AudioError(VocalVoxlyyError):
    """An audio file could not be read, decoded or written."""


class AudioQualityError(VocalVoxlyyError):
    """Recordings were readable but not good enough for enrollment."""

    def __init__(self, message, issues=None, reports=None):
        super().__init__(message)
        self.issues = list(issues or [])
        self.reports = list(reports or [])


class ProfileError(VocalVoxlyyError):
    """A .voxlyy file is malformed, corrupted or incompatible."""


class ModelNotAvailableError(VocalVoxlyyError):
    """The speech model or its dependencies are not installed."""


class SynthesisError(VocalVoxlyyError):
    """Speech generation failed."""


class GenerationCancelled(VocalVoxlyyError):
    """Generation was cancelled by the caller."""
