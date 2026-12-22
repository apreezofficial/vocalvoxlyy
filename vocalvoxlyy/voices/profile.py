"""The ``.voxlyy`` portable voice profile format, version 1.

A profile is a ZIP archive with exactly two entries:

``manifest.json``
    Metadata plus the SHA-256 of the conditioning file and a checksum of the
    manifest itself.
``conditioning.safetensors``
    Model-specific speaker embeddings and prompt features.

Loading never executes code (JSON and safetensors only, no pickle), never
extracts to disk, and bounds every size before reading. The checksums detect
corruption; they are **not** a signature and do not prove who made a profile.
See docs/voice-profile-format.md.
"""

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from safetensors.numpy import load as load_tensors
from safetensors.numpy import save as save_tensors

from ..errors import ProfileError
from ..storage import write_private

FORMAT_NAME = "voxlyy"
FORMAT_VERSION = "1.0"
MANIFEST = "manifest.json"
CONDITIONING = "conditioning.safetensors"
EXTENSION = ".voxlyy"
MAX_FILE_BYTES = 32 * 1024 * 1024
MAX_MANIFEST_BYTES = 64 * 1024
MAX_CONDITIONING_BYTES = 30 * 1024 * 1024
ALLOWED_DTYPES = ("float32", "float16", "int64", "int32")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _canonical(manifest: dict) -> bytes:
    body = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def validate_name(name: str) -> str:
    name = (name or "").strip()
    if not 1 <= len(name) <= 64 or not all(c.isalnum() or c in " -_" for c in name):
        raise ProfileError("Voice names are 1-64 letters, digits, spaces, '-' or '_'.")
    return name


@dataclass
class VoiceProfile:
    name: str
    model: str
    model_version: str
    tensors: dict
    language: str = "en"
    created_at: str = field(default_factory=_now)
    consent: dict = field(default_factory=dict)
    enrollment: dict = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        """Stable hash of the voice data, used for cache keys."""
        digest = hashlib.sha256()
        for key in sorted(self.tensors):
            array = np.ascontiguousarray(self.tensors[key])
            digest.update(f"{key}:{array.dtype}:{array.shape}".encode())
            digest.update(array.tobytes())
        return digest.hexdigest()

    def manifest(self, conditioning: bytes) -> dict:
        manifest = {
            "format": FORMAT_NAME,
            "format_version": FORMAT_VERSION,
            "name": self.name,
            "language": self.language,
            "model": self.model,
            "model_version": self.model_version,
            "created_at": self.created_at,
            "consent": self.consent,
            "enrollment": self.enrollment,
            "conditioning_sha256": hashlib.sha256(conditioning).hexdigest(),
        }
        manifest["manifest_sha256"] = hashlib.sha256(_canonical(manifest)).hexdigest()
        return manifest

    def to_bytes(self) -> bytes:
        validate_name(self.name)
        if not self.tensors:
            raise ProfileError("Profile has no voice data.")
        conditioning = save_tensors({k: np.ascontiguousarray(v) for k, v in self.tensors.items()})
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(MANIFEST, json.dumps(self.manifest(conditioning), indent=2, ensure_ascii=False))
            archive.writestr(CONDITIONING, conditioning)
        return buffer.getvalue()

    def save(self, path) -> Path:
        path = Path(path).expanduser()
        write_private(path, self.to_bytes())
        return path

    @classmethod
    def from_bytes(cls, data: bytes) -> "VoiceProfile":
        if len(data) > MAX_FILE_BYTES:
            raise ProfileError("Voice profile is too large.")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries = archive.infolist()
                if sorted(e.filename for e in entries) != sorted([MANIFEST, CONDITIONING]):
                    raise ProfileError("Not a .voxlyy file: unexpected archive contents.")
                manifest_bytes = _read(archive, MANIFEST, MAX_MANIFEST_BYTES)
                conditioning = _read(archive, CONDITIONING, MAX_CONDITIONING_BYTES)
            manifest = json.loads(manifest_bytes.decode("utf-8"))
        except ProfileError:
            raise
        except Exception as error:
            raise ProfileError("Not a valid .voxlyy file.") from error

        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT_NAME:
            raise ProfileError("Not a .voxlyy manifest.")
        version = str(manifest.get("format_version", ""))
        if version.split(".")[0] != FORMAT_VERSION.split(".")[0]:
            raise ProfileError(f"Unsupported .voxlyy format version '{version}'. Upgrade VocalVoxlyy.")
        if manifest.get("manifest_sha256") != hashlib.sha256(_canonical(manifest)).hexdigest():
            raise ProfileError("Integrity check failed: the manifest was modified or corrupted.")
        if manifest.get("conditioning_sha256") != hashlib.sha256(conditioning).hexdigest():
            raise ProfileError("Integrity check failed: voice data was modified or corrupted.")
        for key in ("name", "model", "model_version", "language", "created_at"):
            if not isinstance(manifest.get(key), str):
                raise ProfileError(f"Manifest field '{key}' is missing or invalid.")
        try:
            tensors = load_tensors(conditioning)
        except Exception as error:
            raise ProfileError("Voice data could not be parsed.") from error
        for key, array in tensors.items():
            if str(array.dtype) not in ALLOWED_DTYPES:
                raise ProfileError(f"Tensor '{key}' has a disallowed type.")
            if array.dtype.kind == "f" and not np.isfinite(array).all():
                raise ProfileError(f"Tensor '{key}' contains invalid values.")

        return cls(
            name=validate_name(manifest["name"]),
            model=manifest["model"],
            model_version=manifest["model_version"],
            tensors=tensors,
            language=manifest["language"],
            created_at=manifest["created_at"],
            consent=dict(manifest.get("consent") or {}),
            enrollment=dict(manifest.get("enrollment") or {}),
        )

    @classmethod
    def load(cls, path) -> "VoiceProfile":
        path = Path(path).expanduser()
        if not path.is_file():
            raise ProfileError(f"Voice profile not found: {path}")
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ProfileError("Voice profile is too large.")
        return cls.from_bytes(path.read_bytes())

    def describe(self) -> dict:
        """Human-readable summary without the voice data."""
        return {
            "name": self.name,
            "language": self.language,
            "model": self.model,
            "model_version": self.model_version,
            "created_at": self.created_at,
            "format_version": FORMAT_VERSION,
            "consent": self.consent,
            "enrollment": self.enrollment,
            "tensors": {k: {"shape": list(v.shape), "dtype": str(v.dtype)} for k, v in sorted(self.tensors.items())},
            "fingerprint": self.fingerprint,
        }


def _read(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    with archive.open(name) as handle:
        data = handle.read(limit + 1)  # bounded even if the header lies
    if len(data) > limit:
        raise ProfileError(f"'{name}' inside the profile is too large.")
    return data
