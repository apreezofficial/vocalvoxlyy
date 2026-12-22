"""Measure enrollment, load time, speed, memory and voice similarity.

    python benchmarks/run.py --audio my_recording.wav --consent

Uses the real model. Only use recordings you are authorized to use. Results are
printed as JSON; generated audio goes to outputs/ for listening.

"similarity" is the cosine similarity between speaker embeddings of the
recording and of the generated speech, from the model's own voice encoder. It is
useful for comparing settings, but biased, and no substitute for listening.
Intelligibility is not measured automatically.
"""

import argparse
import json
import os
import platform
import resource
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from vocalvoxlyy import Narrator, Voice
from vocalvoxlyy.audio.io import load_audio
from vocalvoxlyy.engine import get_backend

TEXTS = {
    "short": "This sentence was never recorded before.",
    "medium": "The meeting moved to 3:30 PM on 2027-01-15, and the ticket now costs ₦12,500. Please bring your card.",
    "long": " ".join(["Narration of longer documents is split into sentences and joined again with natural pauses."] * 8),
}


def timed(function):
    start = time.perf_counter()
    result = function()
    return result, round(time.perf_counter() - start, 2)


def peak_memory_gb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024**3 if sys.platform == "darwin" else 1024**2), 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--audio", required=True, nargs="+")
    parser.add_argument("--consent", action="store_true", required=True)
    parser.add_argument("--device", help="cpu, mps or cuda")
    parser.add_argument("--model", default="chatterbox-nano")
    args = parser.parse_args()
    out = Path("outputs")

    backend, load_seconds = timed(lambda: get_backend(args.model, args.device))
    voice, enroll_seconds = timed(lambda: Voice.create("benchmark", args.audio, consent=True, backend=backend))
    reference = backend.speaker_embedding(load_audio(args.audio[0], 24000), 24000)

    results = {
        "model": backend.name, "model_version": backend.version, "device": backend.device,
        "machine": f"{platform.system()} {platform.machine()}", "cpu_count": os.cpu_count(),
        "load_seconds": load_seconds, "enroll_seconds": enroll_seconds, "generation": {},
    }
    narrator = Narrator(voice, backend=backend, cache=False)
    narrator.synthesize("Warm up.")
    for name, text in TEXTS.items():
        start, first = time.perf_counter(), None
        parts = []
        for part in narrator.stream(text):
            first = first or round(time.perf_counter() - start, 2)
            parts.append(part)
        seconds = time.perf_counter() - start
        audio = np.concatenate(parts)
        narrator.generate(text, out / f"{name}.wav")
        duration = len(audio) / narrator.sample_rate
        embedding = backend.speaker_embedding(audio, narrator.sample_rate)
        similarity = np.dot(reference, embedding) / (np.linalg.norm(reference) * np.linalg.norm(embedding))
        results["generation"][name] = {
            "seconds": round(seconds, 2), "first_chunk_seconds": first, "audio_seconds": round(duration, 2),
            "real_time_factor": round(seconds / duration, 2), "similarity": round(float(similarity), 3),
        }

    with tempfile.TemporaryDirectory() as folder:
        path = voice.save(Path(folder) / "benchmark.voxlyy")
        results["profile_kb"] = round(path.stat().st_size / 1024)
        results["profile_round_trip_identical"] = Voice.load(path).profile.fingerprint == voice.profile.fingerprint
    results["peak_memory_gb"] = peak_memory_gb()
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
