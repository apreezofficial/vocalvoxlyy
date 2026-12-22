import io
import json
import pickle
import zipfile

import numpy as np
import pytest

from vocalvoxlyy.errors import ProfileError
from vocalvoxlyy.voices import library
from vocalvoxlyy.voices.profile import CONDITIONING, MANIFEST, VoiceProfile


def make(name="precious"):
    return VoiceProfile(name=name, model="test-tone", model_version="1",
                        tensors={"embedding": np.ones((1, 4), np.float32)})


def rewrite(data, **replacements):
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w") as target:
        entries = {n: source.read(n) for n in source.namelist()}
        entries.update(replacements)
        for name, content in entries.items():
            target.writestr(name, content)
    return out.getvalue()


def test_round_trip(tmp_path):
    path = make().save(tmp_path / "precious.voxlyy")
    loaded = VoiceProfile.load(path)
    assert loaded.name == "precious"
    assert loaded.fingerprint == make().fingerprint
    assert path.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("replacements", [
    {CONDITIONING: pickle.dumps({"a": 1})},
    {"extra.py": b"print('x')"},
    {"../escape": b"x"},
    {MANIFEST: b"{}"},
])
def test_rejects_tampering(replacements):
    with pytest.raises(ProfileError):
        VoiceProfile.from_bytes(rewrite(make().to_bytes(), **replacements))


def test_detects_edited_metadata():
    data = make().to_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = json.loads(archive.read(MANIFEST))
    manifest["name"] = "someone else"
    with pytest.raises(ProfileError, match="Integrity"):
        VoiceProfile.from_bytes(rewrite(data, **{MANIFEST: json.dumps(manifest)}))


def test_rejects_future_major_version():
    data = make().to_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        manifest = json.loads(archive.read(MANIFEST))
    manifest["format_version"] = "2.0"
    with pytest.raises(ProfileError, match="version"):
        VoiceProfile.from_bytes(rewrite(data, **{MANIFEST: json.dumps(manifest)}))


def test_rejects_garbage_and_oversized():
    for data in (b"", b"garbage", b"x" * (33 * 1024 * 1024)):
        with pytest.raises(ProfileError):
            VoiceProfile.from_bytes(data)


def test_library_lifecycle():
    library.add(make())
    assert [v["name"] for v in library.list_voices()] == ["precious"]
    with pytest.raises(ProfileError):
        library.add(make())
    library.delete("precious")
    assert library.list_voices() == []


@pytest.mark.parametrize("name", ["../evil", "a/b", "", "x" * 65, ".hidden"])
def test_names_cannot_escape_the_library(name):
    with pytest.raises(ProfileError):
        library.path_for(name)
