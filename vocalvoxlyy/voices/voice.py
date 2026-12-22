"""High-level handle on a registered voice."""

from ..engine import get_backend
from . import library
from .enrollment import enroll
from .profile import VoiceProfile


class Voice:
    def __init__(self, profile: VoiceProfile, warnings=None):
        self.profile = profile
        self.warnings = list(warnings or [])

    @property
    def name(self) -> str:
        return self.profile.name

    @classmethod
    def create(cls, name, recordings, consent=False, language="en", model=None,
               device=None, backend=None, progress=None) -> "Voice":
        """Register a voice from one or more recordings of the same person.

        ``consent=True`` is required. It records your declaration; it cannot
        verify identity or ownership.
        """
        if isinstance(recordings, (str, bytes)) or hasattr(recordings, "__fspath__"):
            recordings = [recordings]
        if consent is True:  # avoid loading the model just to refuse
            backend = backend or get_backend(model, device)
        profile, warnings = enroll(name, recordings, consent, backend, language, progress)
        return cls(profile, warnings)

    @classmethod
    def load(cls, reference) -> "Voice":
        """Load from a ``.voxlyy`` path or the name of a stored voice."""
        return cls(VoiceProfile.load(library.resolve(reference)))

    def save(self, path=None, overwrite=False):
        """Save to ``path``, or to the local voice library when omitted."""
        if path is None:
            return library.add(self.profile, overwrite=overwrite)
        return self.profile.save(path)
