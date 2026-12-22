# VocalVoxlyy

record once. speak anything.

Open-source voice cloning and narration that runs on your own computer. Read a
few sentences, get a portable `.voxlyy` voice profile, and narrate text you
never recorded.

> **Status: early (0.1.0).** The pipeline, server, SDK and Studio are tested with
> a stand-in model and with the real model code using random weights. Speech from
> the real weights has **not yet been verified**: voice quality, accent
> preservation and speed are unmeasured.

## Install

Needs Python 3.10 to 3.13, FFmpeg and Git. Setup downloads PyTorch and about
2 GB of model weights.

```bash
git clone https://github.com/apreezofficial/vocalvoxlyy.git && cd vocalvoxlyy
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e ".[chatterbox,record,server]"
vocalvoxlyy setup
vocalvoxlyy doctor
```

## Use

```bash
vocalvoxlyy record --name precious
vocalvoxlyy generate --voice precious --text "Welcome" --output welcome.wav
vocalvoxlyy serve   # Studio at http://localhost:8020/studio/
```

```python
from vocalvoxlyy import Voice, Narrator

voice = Voice.create(name="precious", recordings=["recording.wav"], consent=True)
voice.save("precious.voxlyy")

narrator = Narrator.load("precious.voxlyy")
narrator.generate(text="This sentence was never recorded before.", output="speech.wav")
```

## Model

The default is [Chatterbox-Nano](https://huggingface.co/ResembleAI/chatterbox-nano)
by Resemble AI (MIT code and weights, 110M parameters, English only). Output
carries Resemble's inaudible PerTh watermark. See [models](docs/models.md).

## Responsible use

Clone only your own voice, or one whose owner has explicitly authorized you. The
consent flag records your declaration; it does not verify identity. Tell
listeners that generated audio is synthetic. See
[privacy and security](docs/privacy-and-security.md).

## Documentation

[Installation](docs/installation.md) · [Quick start](docs/quick-start.md) ·
[Voice registration](docs/voice-registration.md) ·
[Speech generation](docs/speech-generation.md) · [Python](docs/python-sdk.md) ·
[JavaScript](docs/javascript-sdk.md) · [CLI](docs/cli.md) ·
[Server](docs/server.md) · [Models and licensing](docs/models.md) ·
[Hardware](docs/hardware.md) · [Profile format](docs/voice-profile-format.md) ·
[Privacy and security](docs/privacy-and-security.md) ·
[Troubleshooting](docs/troubleshooting.md) · [Contributing](CONTRIBUTING.md)

MIT licensed. Model weights have their own licences.
