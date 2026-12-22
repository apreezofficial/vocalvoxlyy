"""On-disk cache of generated chunks, so repeated text is instant.

Cached files contain speech in the cloned voice. Disable with
``Narrator(..., cache=False)`` and empty with ``vocalvoxlyy cache clear``.
"""

import hashlib
import io
import json

import numpy as np

from ..storage import cache_dir, write_private

MAX_CACHE_BYTES = 500 * 1024 * 1024


class AudioCache:
    def __init__(self, directory=None, max_bytes: int = MAX_CACHE_BYTES):
        self._directory = directory
        self.max_bytes = max_bytes

    @property
    def directory(self):
        return self._directory or cache_dir()

    def key(self, **parts) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()

    def get(self, key: str):
        path = self.directory / f"{key}.npy"
        try:
            samples = np.load(path, allow_pickle=False)
            path.touch()
            return samples
        except (OSError, ValueError):
            return None

    def put(self, key: str, samples: np.ndarray) -> None:
        buffer = io.BytesIO()
        np.save(buffer, np.asarray(samples, dtype=np.float32), allow_pickle=False)
        write_private(self.directory / f"{key}.npy", buffer.getvalue())
        self._prune()

    def _prune(self) -> None:
        files = sorted(self.directory.glob("*.npy"), key=lambda p: p.stat().st_mtime, reverse=True)
        total = 0
        for path in files:
            total += path.stat().st_size
            if total > self.max_bytes:
                path.unlink(missing_ok=True)

    def clear(self) -> int:
        removed = 0
        for path in self.directory.glob("*.npy"):
            path.unlink(missing_ok=True)
            removed += 1
        return removed
