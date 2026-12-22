"""Where VocalVoxlyy keeps data on disk.

Everything lives under ``~/.vocalvoxlyy`` (override with ``VOCALVOXLYY_HOME``).
Directories holding voice data are created readable by the current user only.
"""

import os
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("VOCALVOXLYY_HOME") or Path.home() / ".vocalvoxlyy").expanduser()


def private_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:  # not supported on every filesystem
        pass
    return path


def voices_dir() -> Path:
    return private_dir(private_dir(home()) / "voices")


def cache_dir() -> Path:
    return private_dir(private_dir(home()) / "cache")


def write_private(path: Path, data: bytes) -> None:
    """Atomically write ``data`` to ``path`` with owner-only permissions."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
