"""The ``vocalvoxlyy`` command."""

import argparse
import importlib.util
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from .. import __version__
from ..errors import VocalVoxlyyError

SYNTHETIC_NOTICE = "Note: this audio is synthetic. Tell listeners when you share it."


def _progress(stage, index, total):
    label = {"analyze": "Checking recordings", "consistency": "Checking speaker consistency",
             "embed": "Building voice profile", "done": "Done"}.get(stage, stage)
    suffix = f" ({index}/{total})" if total > 1 else ""
    print(f"  {label}{suffix}", file=sys.stderr)


def _confirm_consent(args) -> bool:
    from ..voices.enrollment import CONSENT_STATEMENT

    if args.consent:
        return True
    if not sys.stdin.isatty():
        return False
    print(CONSENT_STATEMENT)
    return input("Type 'yes' to confirm: ").strip().lower() == "yes"


def _create_voice(args, recordings, name):
    from ..voices.voice import Voice

    consent = _confirm_consent(args)
    voice = Voice.create(name=name, recordings=recordings, consent=consent, model=args.model,
                         device=args.device, progress=_progress)
    for warning in voice.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    path = voice.save(args.output, overwrite=args.force) if args.output is None else _save_file(voice, args)
    print(f"Voice saved to {path}")


def _save_file(voice, args):
    if Path(args.output).exists() and not args.force:
        raise VocalVoxlyyError(f"{args.output} already exists. Use --force to replace it.")
    return voice.save(args.output)


def cmd_create(args):
    name = args.name or (Path(args.output).stem if args.output else None)
    if not name:
        raise VocalVoxlyyError("Give the voice a --name or an --output path.")
    _create_voice(args, args.audio, name)


def cmd_record(args):
    import tempfile

    from ..audio.io import save_audio
    from ..audio.quality import analyze
    from ..audio.record import record_until_enter
    from ..voices.enrollment import ENROLLMENT_SENTENCES, MIN_SPEECH_SECONDS, SAMPLE_RATE

    if not sys.stdin.isatty():
        raise VocalVoxlyyError("'record' is interactive; run it in a terminal.")
    if not _confirm_consent(args):
        raise VocalVoxlyyError("Consent is required to record a voice.")
    args.consent = True
    print("\nRead each sentence in your normal voice, somewhere quiet.\n")
    with tempfile.TemporaryDirectory() as folder:  # recordings are deleted afterwards
        clips, speech = [], 0.0
        for number, sentence in enumerate(ENROLLMENT_SENTENCES, 1):
            while True:
                print(f"[{number}/{len(ENROLLMENT_SENTENCES)}] {sentence}")
                input("Press Enter to start, then Enter again when done...")
                print("Recording...")
                samples = record_until_enter(SAMPLE_RATE)
                report = analyze(samples, SAMPLE_RATE)
                for message in report.errors + report.warnings:
                    print(f"  {message}")
                if report.ok:
                    break
            clips.append(save_audio(Path(folder) / f"{number}.wav", samples, SAMPLE_RATE))
            speech += report.speech_duration
            print(f"  {speech:.0f}s of speech collected\n")
        if speech < MIN_SPEECH_SECONDS:
            raise VocalVoxlyyError("Not enough speech was captured. Run 'record' again.")
        _create_voice(args, clips, args.name)


def _narrator(args):
    from ..synthesis import Narrator

    return Narrator.load(args.voice, device=args.device, cache=not args.no_cache)


def _text(args) -> str:
    if args.text is not None:
        return args.text
    if args.text_file == "-":
        return sys.stdin.read()
    return Path(args.text_file).expanduser().read_text(encoding="utf-8")


def _options(args) -> dict:
    return {"speed": args.speed, "volume": args.volume, "pitch": args.pitch, "seed": args.seed}


def _chunk_progress(done, total):
    if total > 1:
        print(f"  generated {done}/{total}", file=sys.stderr)


def cmd_speak(args):
    _narrator(args).speak(_text(args), progress=_chunk_progress, **_options(args))


def cmd_generate(args):
    path = _narrator(args).generate(_text(args), args.output, progress=_chunk_progress, **_options(args))
    print(f"Wrote {path}\n{SYNTHETIC_NOTICE}")


def cmd_voices(args):
    from ..voices import library
    from ..voices.voice import Voice

    if args.action == "list":
        voices = library.list_voices()
        if not voices:
            print("No stored voices. Create one with 'vocalvoxlyy record --name <name>'.")
        for voice in voices:
            print(f"{voice['name']:<20} {voice.get('error') or voice['model'] + '  ' + voice['created_at']}")
    elif args.action == "delete":
        if not args.yes and input(f"Delete voice '{args.value}'? This cannot be undone. [y/N] ").lower() != "y":
            print("Kept.")
            return
        library.delete(args.value)
        print(f"Deleted '{args.value}'.")
    elif args.action == "import":
        print(f"Imported to {Voice.load(args.value).save(overwrite=args.force)}")
    elif args.action == "export":
        if not args.output:
            raise VocalVoxlyyError("Give the destination with --output.")
        if Path(args.output).exists() and not args.force:
            raise VocalVoxlyyError(f"{args.output} already exists. Use --force to replace it.")
        print(f"Exported to {Voice.load(args.value).save(args.output)}")


def cmd_inspect(args):
    from ..voices.voice import Voice

    print(json.dumps(Voice.load(args.profile).profile.describe(), indent=2, ensure_ascii=False))


def cmd_cache(_args):
    from ..synthesis.cache import AudioCache

    print(f"Removed {AudioCache().clear()} cached clips.")


def cmd_setup(args):
    from ..models.chatterbox import CHATTERBOX_COMMIT, ChatterboxNano, ChatterboxTurbo

    if importlib.util.find_spec("chatterbox") is None:
        missing = [m for m in ("torch", "transformers", "librosa") if importlib.util.find_spec(m) is None]
        if missing:
            raise VocalVoxlyyError("Install the model dependencies first: pip install 'vocalvoxlyy[chatterbox]'")
        print("Installing the Chatterbox package...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--no-deps",
                               f"git+https://github.com/resemble-ai/chatterbox.git@{CHATTERBOX_COMMIT}"])
        importlib.invalidate_caches()
    model = ChatterboxTurbo if args.model == "chatterbox-turbo" else ChatterboxNano
    if model.local_path():
        print(f"Ready: {model.local_path()}")
        return
    size = "about 3 GB" if model is ChatterboxTurbo else "about 2 GB"
    print(f"{model.name} weights ({size}) will be downloaded from huggingface.co/{model.repo_id}.")
    if not args.yes:
        if not sys.stdin.isatty() or input("Download now? Check you are not on a metered connection. [y/N] ").lower() != "y":
            raise VocalVoxlyyError("Nothing downloaded. Run 'vocalvoxlyy setup --yes' when ready.")
    print(f"Ready: {model.download()}")


def _check(label, ok, detail=""):
    print(f"[{'ok' if ok else '--'}] {label}{': ' + detail if detail else ''}")
    return ok


def cmd_doctor(_args):
    print(f"VocalVoxlyy {__version__}\n")
    good = _check("Python", sys.version_info >= (3, 10), platform.python_version())
    _check("Platform", True, f"{platform.system()} {platform.machine()}")
    good &= _check("FFmpeg", bool(shutil.which("ffmpeg")), shutil.which("ffmpeg") or "not found on PATH")
    for module in ("numpy", "soundfile", "safetensors", "num2words"):
        good &= _check(module, importlib.util.find_spec(module) is not None)
    have_torch = importlib.util.find_spec("torch") is not None
    good &= _check("torch", have_torch, "" if have_torch else "pip install 'vocalvoxlyy[chatterbox]'")
    good &= _check("chatterbox", importlib.util.find_spec("chatterbox") is not None, "installed by 'vocalvoxlyy setup'")
    if have_torch:
        import torch

        devices = ["cpu"] + (["mps"] if torch.backends.mps.is_available() else []) \
            + (["cuda"] if torch.cuda.is_available() else [])
        _check("Inference devices", True, ", ".join(devices))
        from ..models.chatterbox import ChatterboxNano, ChatterboxTurbo

        path = ChatterboxNano.local_path()
        good &= _check("chatterbox-nano weights", bool(path), path or "run 'vocalvoxlyy setup'")
        turbo = ChatterboxTurbo.local_path()
        _check("chatterbox-turbo weights (optional)", bool(turbo))
    _check("Microphone support (optional)", importlib.util.find_spec("sounddevice") is not None)
    _check("Server support (optional)", importlib.util.find_spec("fastapi") is not None)
    print("\nReady." if good else "\nSome requirements are missing.")
    return 0 if good else 1


def cmd_serve(args):
    try:
        from ..server.app import serve
    except ImportError as error:
        raise VocalVoxlyyError("Install server support: pip install 'vocalvoxlyy[server]'") from error
    serve(host=args.host, port=args.port, device=args.device)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vocalvoxlyy", description="record once. speak anything.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, handler, help_text):
        sub = commands.add_parser(name, help=help_text, description=help_text)
        sub.set_defaults(handler=handler)
        return sub

    def enrolling(sub):
        sub.add_argument("--model", default=None, help="speech model (default: chatterbox-nano)")
        sub.add_argument("--device", default=None, help="cpu, mps or cuda (default: auto)")
        sub.add_argument("--consent", action="store_true", help="confirm you are authorized to clone this voice")
        sub.add_argument("--force", action="store_true", help="replace an existing voice")

    def speaking(sub):
        sub.add_argument("--voice", required=True, help="path to a .voxlyy file or a stored voice name")
        source = sub.add_mutually_exclusive_group(required=True)
        source.add_argument("--text")
        source.add_argument("--text-file", help="UTF-8 text file, or - for stdin")
        sub.add_argument("--speed", type=float, default=1.0)
        sub.add_argument("--volume", type=float, default=1.0)
        sub.add_argument("--pitch", type=float, default=0.0, help="semitones")
        sub.add_argument("--seed", type=int, default=0)
        sub.add_argument("--no-cache", action="store_true")
        sub.add_argument("--device", default=None)

    sub = add("setup", cmd_setup, "install the model package and download weights")
    sub.add_argument("--model", default="chatterbox-nano", choices=["chatterbox-nano", "chatterbox-turbo"])
    sub.add_argument("--yes", action="store_true", help="download without asking")

    sub = add("record", cmd_record, "record the enrollment sentences and create a voice")
    sub.add_argument("--name", required=True)
    sub.add_argument("--output", help="write a .voxlyy file here instead of the voice library")
    enrolling(sub)

    sub = add("create", cmd_create, "create a voice from existing recordings")
    sub.add_argument("--audio", required=True, nargs="+")
    sub.add_argument("--name")
    sub.add_argument("--output", help="write a .voxlyy file here instead of the voice library")
    enrolling(sub)

    speaking(add("speak", cmd_speak, "speak text aloud"))
    sub = add("generate", cmd_generate, "write speech to a WAV or MP3 file")
    speaking(sub)
    sub.add_argument("--output", required=True)

    sub = add("voices", cmd_voices, "manage stored voices")
    sub.add_argument("action", choices=["list", "delete", "import", "export"])
    sub.add_argument("value", nargs="?", help="voice name, or file to import")
    sub.add_argument("--output")
    sub.add_argument("--force", action="store_true")
    sub.add_argument("--yes", action="store_true", help="do not ask before deleting")

    add("inspect", cmd_inspect, "show a profile's metadata").add_argument("profile")
    add("cache", cmd_cache, "clear cached audio").add_argument("action", choices=["clear"])

    sub = add("serve", cmd_serve, "run the local inference server and Studio")
    sub.add_argument("--host", default="127.0.0.1")
    sub.add_argument("--port", type=int, default=8020)
    sub.add_argument("--device", default=None)

    add("doctor", cmd_doctor, "check this system")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "voices" and args.action != "list" and not args.value:
        print("error: this action needs a voice name or file", file=sys.stderr)
        return 2
    try:
        return args.handler(args) or 0
    except VocalVoxlyyError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.", file=sys.stderr)
        return 130
