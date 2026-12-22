"""Optional local inference server (FastAPI).

Safe defaults: listens on 127.0.0.1, accepts browser requests only from local
origins, and refuses to listen on other addresses without an API key.

Environment variables:
    VOCALVOXLYY_API_KEY     require ``Authorization: Bearer <key>``
    VOCALVOXLYY_CORS        extra allowed origins, comma separated
    VOCALVOXLYY_RATE_LIMIT  requests per minute per client (default 120, 0 off)
    VOCALVOXLYY_MODEL       model used for enrollment
"""

import asyncio
import base64
import json
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlsplit

import numpy as np
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from .. import __version__
from ..audio.io import MAX_INPUT_BYTES, encode_audio, load_audio
from ..audio.quality import analyze
from ..engine import DEFAULT_MODEL, get_backend
from ..errors import (AudioError, AudioQualityError, ConsentError, GenerationCancelled,
                      ModelNotAvailableError, ProfileError, SynthesisError, VocalVoxlyyError)
from ..security import LOOPBACK_HOSTS, RateLimiter, key_matches
from ..synthesis.narrator import MAX_TEXT_CHARS, Narrator
from ..voices import library
from ..voices.enrollment import CONSENT_STATEMENT, ENROLLMENT_SENTENCES, MIN_SPEECH_SECONDS, SAMPLE_RATE
from ..voices.profile import MAX_FILE_BYTES, VoiceProfile
from ..voices.voice import Voice

STATIC = Path(__file__).parent / "static"
MAX_RECORDINGS = 12
MAX_BODY_BYTES = 120 * 1024 * 1024
MEDIA_TYPES = {"wav": "audio/wav", "mp3": "audio/mpeg"}
_STATUS = ((ConsentError, 403), (AudioQualityError, 422), (ModelNotAvailableError, 503),
           (GenerationCancelled, 499), (AudioError, 400), (SynthesisError, 400), (ProfileError, 400))


class SpeechRequest(BaseModel):
    voice: str = Field(max_length=80)
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    format: str = Field(default="wav", pattern="^(wav|mp3)$")
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    volume: float = Field(default=1.0, ge=0.0, le=2.0)
    pitch: float = Field(default=0.0, ge=-6.0, le=6.0)
    temperature: float = Field(default=0.8, ge=0.05, le=1.5)
    seed: int = Field(default=0, ge=0, le=2**31 - 1)

    def options(self) -> dict:
        return {k: getattr(self, k) for k in ("speed", "volume", "pitch", "temperature", "seed")}


class NotFound(ProfileError):
    pass


def _stored(voice_id: str) -> Path:
    """Only voices in the library are reachable; never arbitrary paths."""
    path = library.path_for(voice_id)
    if not path.is_file():
        raise NotFound(f"No voice named '{voice_id}'.")
    return path


def _info(voice_id: str, profile: VoiceProfile) -> dict:
    return {"id": voice_id, "name": profile.name, "model": profile.model, "language": profile.language,
            "created_at": profile.created_at, "enrollment": profile.enrollment}


async def _read_limited(upload: UploadFile, limit: int) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise AudioError("Uploaded file is too large.")
    return data


async def _save_upload(upload: UploadFile, folder: str, index: int) -> Path:
    suffix = Path(upload.filename or "").suffix.lower()
    suffix = suffix if re.fullmatch(r"\.[a-z0-9]{1,5}", suffix) else ".bin"
    path = Path(folder) / f"{index}{suffix}"  # the client's file name is never used
    path.write_bytes(await _read_limited(upload, MAX_INPUT_BYTES))
    return path


def create_app(backend_factory=None, device=None, api_key=None, rate_limit=None,
               origins=None, allowed_hosts=None) -> FastAPI:
    api_key = api_key if api_key is not None else os.environ.get("VOCALVOXLYY_API_KEY", "")
    rate_limit = rate_limit if rate_limit is not None else int(os.environ.get("VOCALVOXLYY_RATE_LIMIT", "120"))
    origins = origins if origins is not None else [
        o.strip() for o in os.environ.get("VOCALVOXLYY_CORS", "").split(",") if o.strip()]
    default_model = os.environ.get("VOCALVOXLYY_MODEL", DEFAULT_MODEL)
    factory = backend_factory or (lambda model: get_backend(model, device))
    limiter = RateLimiter(rate_limit)
    local_origin = r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?"

    app = FastAPI(title="VocalVoxlyy", version=__version__)

    def origin_allowed(origin: str, host: str) -> bool:
        return (origin in origins or re.fullmatch(local_origin, origin) is not None
                or urlsplit(origin).netloc == host)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        def refuse(status, message):
            return JSONResponse({"error": message}, status_code=status)

        host = request.headers.get("host", "")
        if allowed_hosts is not None and (urlsplit(f"//{host}").hostname or "") not in allowed_hosts:
            return refuse(421, "Unrecognized Host header.")  # blocks DNS rebinding
        origin = request.headers.get("origin")
        # Browsers send some cross-site POSTs without a preflight, so CORS alone
        # does not stop another website from using a local server.
        if origin and not origin_allowed(origin, host):
            return refuse(403, "This origin is not allowed. Set VOCALVOXLYY_CORS to allow it.")
        length = request.headers.get("content-length")
        if length and (not length.isdigit() or int(length) > MAX_BODY_BYTES):
            return refuse(413, "Request body is too large.")
        if request.url.path.startswith("/v1/") and request.method != "OPTIONS":
            if not limiter.allow(request.client.host if request.client else "unknown"):
                return refuse(429, "Rate limit exceeded. Try again in a minute.")
            if api_key:
                header = request.headers.get("authorization", "")
                if not key_matches(api_key, header[7:] if header.startswith("Bearer ") else ""):
                    return refuse(401, "Missing or wrong API key.")
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/studio"):
            response.headers["Content-Security-Policy"] = "default-src 'self'; media-src 'self' blob:"
        return response

    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_origin_regex=local_origin,
                       allow_methods=["GET", "POST", "DELETE"], allow_headers=["authorization", "content-type"])

    @app.exception_handler(VocalVoxlyyError)
    async def handle(_request, error):
        status = 404 if isinstance(error, NotFound) else next(
            (code for kind, code in _STATUS if isinstance(error, kind)), 500)
        body = {"error": str(error), "type": type(error).__name__}
        if isinstance(error, AudioQualityError):
            body["issues"] = error.issues
            body["reports"] = [r.to_dict() for r in error.reports]
        return JSONResponse(body, status_code=status)

    @app.get("/health")
    def health():
        return {"status": "ok", "version": __version__, "model": default_model}

    @app.get("/v1/enrollment")
    def enrollment():
        return {"consent_statement": CONSENT_STATEMENT, "sentences": list(ENROLLMENT_SENTENCES),
                "min_speech_seconds": MIN_SPEECH_SECONDS}

    @app.post("/v1/analyze")
    async def analyze_recording(recording: UploadFile = File(...)):
        with tempfile.TemporaryDirectory() as folder:
            path = await _save_upload(recording, folder, 0)
            report = await run_in_threadpool(lambda: analyze(load_audio(path, SAMPLE_RATE), SAMPLE_RATE))
        return report.to_dict()

    @app.get("/v1/voices")
    def voices():
        return {"voices": [{k: v for k, v in voice.items() if k != "path"} for voice in library.list_voices()]}

    @app.post("/v1/voices", status_code=201)
    async def create_voice(name: str = Form(...), consent: str = Form(""),
                           recordings: List[UploadFile] = File(...)):
        if consent.lower() != "true":
            raise ConsentError("Set consent=true to confirm: " + CONSENT_STATEMENT)
        if len(recordings) > MAX_RECORDINGS:
            raise AudioError(f"Send at most {MAX_RECORDINGS} recordings.")
        if library.path_for(name).exists():
            return JSONResponse({"error": f"A voice named '{name}' already exists."}, status_code=409)
        with tempfile.TemporaryDirectory() as folder:  # uploads are deleted afterwards
            paths = [await _save_upload(u, folder, i) for i, u in enumerate(recordings)]
            voice = await run_in_threadpool(
                lambda: Voice.create(name, paths, consent=True, backend=factory(default_model)))
        path = voice.save()
        return {**_info(path.stem, voice.profile), "warnings": voice.warnings}

    @app.post("/v1/voices/import", status_code=201)
    async def import_voice(profile: UploadFile = File(...)):
        data = await profile.read(MAX_FILE_BYTES + 1)
        loaded = VoiceProfile.from_bytes(data)
        path = library.path_for(loaded.name)
        if path.exists():
            if VoiceProfile.load(path).fingerprint == loaded.fingerprint:
                return _info(path.stem, loaded)
            return JSONResponse({"error": f"A different voice named '{loaded.name}' already exists."},
                                status_code=409)
        return _info(library.add(loaded).stem, loaded)

    @app.get("/v1/voices/{voice_id}")
    def voice_info(voice_id: str):
        return _info(voice_id, VoiceProfile.load(_stored(voice_id)))

    @app.get("/v1/voices/{voice_id}/export")
    def export_voice(voice_id: str):
        return FileResponse(_stored(voice_id), media_type="application/octet-stream",
                            filename=f"{voice_id}.voxlyy")

    @app.delete("/v1/voices/{voice_id}")
    def delete_voice(voice_id: str):
        _stored(voice_id)
        library.delete(voice_id)
        return {"deleted": voice_id}

    async def load_narrator(voice_id: str) -> Narrator:
        profile = VoiceProfile.load(_stored(voice_id))
        backend = await run_in_threadpool(factory, profile.model)
        return Narrator(Voice(profile), backend=backend)

    @app.post("/v1/speech")
    async def speech(body: SpeechRequest, request: Request):
        narrator = await load_narrator(body.voice)
        cancel = threading.Event()
        task = asyncio.ensure_future(run_in_threadpool(
            lambda: encode_audio(narrator.synthesize(body.text, cancel=cancel, **body.options()),
                                 narrator.sample_rate, body.format)))
        while not task.done():
            await asyncio.wait({task}, timeout=0.5)
            if not task.done() and await request.is_disconnected():
                cancel.set()
        return Response(task.result(), media_type=MEDIA_TYPES[body.format],
                        headers={"X-Synthetic-Speech": "true"})

    @app.post("/v1/speech/stream")
    async def speech_stream(body: SpeechRequest):
        """One JSON object per line: progress plus base64 16-bit PCM."""
        narrator = await load_narrator(body.voice)
        cancel = threading.Event()
        progress = {}
        chunks = narrator.stream(body.text, cancel=cancel,
                                 progress=lambda i, n: progress.update(index=i, total=n), **body.options())
        # Produce the first chunk now so that errors still get an HTTP status.
        first = await run_in_threadpool(next, chunks, None)

        def line(samples):
            pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
            return json.dumps({**progress, "sample_rate": narrator.sample_rate,
                               "audio": base64.b64encode(pcm).decode()}) + "\n"

        async def lines():
            samples = first
            try:
                while samples is not None:
                    yield line(samples)
                    samples = await run_in_threadpool(next, chunks, None)
            except VocalVoxlyyError as error:
                yield json.dumps({"error": str(error)}) + "\n"
            finally:
                cancel.set()  # also reached when the client disconnects

        return StreamingResponse(lines(), media_type="application/x-ndjson",
                                 headers={"X-Synthetic-Speech": "true"})

    if STATIC.is_dir():
        app.mount("/studio", StaticFiles(directory=STATIC, html=True), name="studio")

        @app.get("/", include_in_schema=False)
        def index():
            return RedirectResponse("/studio/")

    return app


def serve(host="127.0.0.1", port=8020, device=None) -> None:
    import uvicorn

    loopback = host in LOOPBACK_HOSTS
    if not loopback and not os.environ.get("VOCALVOXLYY_API_KEY"):
        raise VocalVoxlyyError(f"Refusing to listen on {host} without VOCALVOXLYY_API_KEY set.")
    app = create_app(device=device, allowed_hosts=LOOPBACK_HOSTS if loopback else None)
    print(f"Studio: http://{'localhost' if loopback else host}:{port}/studio/")
    uvicorn.run(app, host=host, port=port, log_level="info")
