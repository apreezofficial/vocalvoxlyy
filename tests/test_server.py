import base64
import json

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from vocalvoxlyy.errors import VocalVoxlyyError
from vocalvoxlyy.security import RateLimiter
from vocalvoxlyy.server.app import create_app, serve


def client_for(backend, **options):
    options.setdefault("rate_limit", 0)
    options.setdefault("api_key", "")
    return TestClient(create_app(backend_factory=lambda model: backend, **options))


@pytest.fixture
def client(backend):
    return client_for(backend)


def enroll(client, recording, name="precious", consent="true", headers=None):
    with open(recording, "rb") as handle:
        return client.post("/v1/voices", data={"name": name, "consent": consent},
                           files=[("recordings", ("a.wav", handle, "audio/wav"))], headers=headers)


def test_voice_lifecycle_and_speech(client, recording):
    assert enroll(client, recording).status_code == 201
    assert enroll(client, recording).status_code == 409
    assert [v["id"] for v in client.get("/v1/voices").json()["voices"]] == ["precious"]

    speech = client.post("/v1/speech", json={"voice": "precious", "text": "Hello there."})
    assert speech.status_code == 200 and speech.content[:4] == b"RIFF"
    assert speech.headers["x-synthetic-speech"] == "true"

    exported = client.get("/v1/voices/precious/export").content
    assert client.delete("/v1/voices/precious").status_code == 200
    assert client.get("/v1/voices/precious").status_code == 404
    imported = client.post("/v1/voices/import", files={"profile": ("p.voxlyy", exported)})
    assert imported.status_code == 201 and imported.json()["id"] == "precious"


def test_streaming(client, recording):
    enroll(client, recording)
    response = client.post("/v1/speech/stream", json={"voice": "precious", "text": "A full sentence here. " * 20})
    lines = [json.loads(line) for line in response.text.splitlines()]
    assert len(lines) > 1 and lines[-1]["index"] == lines[-1]["total"] == len(lines)
    assert base64.b64decode(lines[0]["audio"])


def test_errors(client, recording, tmp_path):
    assert enroll(client, recording, consent="false").status_code == 403
    assert client.post("/v1/speech", json={"voice": "nobody", "text": "hi"}).status_code == 404
    assert client.post("/v1/speech", json={"voice": "../x", "text": "hi"}).status_code == 400
    assert client.post("/v1/speech", json={"voice": "x", "text": "hi", "speed": 9}).status_code == 422
    assert client.post("/v1/voices/import", files={"profile": ("p", b"junk")}).status_code == 400
    assert client.post("/v1/analyze", files={"recording": ("a.wav", b"junk")}).status_code == 400


def test_analyze(client, recording):
    with open(recording, "rb") as handle:
        report = client.post("/v1/analyze", files={"recording": ("a.wav", handle)}).json()
    assert report["ok"] and report["speech_duration"] > 10


def test_api_key(backend):
    client = client_for(backend, api_key="secret")
    assert client.get("/health").status_code == 200
    assert client.get("/v1/voices").status_code == 401
    assert client.get("/v1/voices", headers={"Authorization": "Bearer secret"}).status_code == 200


def test_foreign_websites_are_refused(client, recording):
    evil = {"Origin": "https://evil.example"}
    assert enroll(client, recording, headers=evil).status_code == 403
    assert client.get("/v1/voices", headers={"Origin": "http://localhost:3000"}).status_code == 200
    guarded = TestClient(create_app(allowed_hosts=("localhost",), api_key="", rate_limit=0),
                         base_url="http://attacker.example")
    assert guarded.get("/health").status_code == 421


def test_rate_limit(backend):
    client = client_for(backend, rate_limit=2)
    assert [client.get("/v1/voices").status_code for _ in range(3)] == [200, 200, 429]


def test_rate_limit_window_slides():
    now = [0.0]
    limiter = RateLimiter(1, clock=lambda: now[0])
    assert limiter.allow("a") and not limiter.allow("a") and limiter.allow("b")
    now[0] = 61
    assert limiter.allow("a")


def test_public_address_requires_a_key(monkeypatch):
    monkeypatch.delenv("VOCALVOXLYY_API_KEY", raising=False)
    with pytest.raises(VocalVoxlyyError):
        serve(host="0.0.0.0")


def test_studio_is_served_with_a_strict_policy(client):
    page = client.get("/studio/")
    assert page.status_code == 200 and "Studio" in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/studio/studio.js").status_code == 200
