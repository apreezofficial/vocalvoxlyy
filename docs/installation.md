# Installation

Requirements: Python 3.10 to 3.13, FFmpeg, Git, and about 4 GB of free disk.

| System | FFmpeg | Microphone recording |
| --- | --- | --- |
| macOS | `brew install ffmpeg` | works with `[record]` |
| Ubuntu/Debian | `sudo apt install ffmpeg` | also `sudo apt install libportaudio2` |
| Windows | `winget install ffmpeg` | works with `[record]` (untested) |

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[chatterbox,record,server]"
vocalvoxlyy setup
```

Extras: `chatterbox` (model runtime), `record` (microphone), `server` (API and
Studio), `dev` (tests). The package is not published to PyPI yet.

`setup` does two things, both needing the internet once:

1. Installs `chatterbox-tts` from a pinned Git commit with `--no-deps`, because
   Nano support is not in a PyPI release and its demo dependencies are not needed.
2. Downloads the model weights (about 2 GB). It asks first; `--yes` skips that.

After this, generation works offline. Set `HF_HUB_OFFLINE=1` to guarantee that
the Hugging Face library makes no network requests.
