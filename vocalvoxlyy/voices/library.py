"""The local collection of voice profiles (``~/.vocalvoxlyy/voices``)."""

from pathlib import Path

from ..errors import ProfileError
from ..storage import voices_dir
from .profile import EXTENSION, VoiceProfile, validate_name


def path_for(name: str) -> Path:
    return voices_dir() / f"{validate_name(name)}{EXTENSION}"


def resolve(reference) -> Path:
    """Accept either a path to a .voxlyy file or the name of a stored voice."""
    path = Path(reference).expanduser()
    if path.is_file():
        return path
    text = str(reference)
    if "/" not in text and "\\" not in text:
        stored = path_for(text[: -len(EXTENSION)] if text.endswith(EXTENSION) else text)
        if stored.is_file():
            return stored
    raise ProfileError(f"Voice profile not found: {reference}")


def list_voices() -> list:
    voices = []
    for path in sorted(voices_dir().glob(f"*{EXTENSION}")):
        try:
            profile = VoiceProfile.load(path)
            voices.append({"id": path.stem, "name": profile.name, "model": profile.model,
                           "language": profile.language, "created_at": profile.created_at, "path": str(path)})
        except ProfileError as error:
            voices.append({"id": path.stem, "name": path.stem, "error": str(error), "path": str(path)})
    return voices


def add(profile: VoiceProfile, overwrite: bool = False) -> Path:
    path = path_for(profile.name)
    if path.exists() and not overwrite:
        raise ProfileError(f"A voice named '{profile.name}' already exists.")
    return profile.save(path)


def delete(name: str) -> None:
    path = path_for(name)
    if not path.is_file():
        raise ProfileError(f"No stored voice named '{name}'.")
    path.unlink()
