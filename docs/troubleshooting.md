# Troubleshooting

Start with `vocalvoxlyy doctor`.

| Problem | Fix |
| --- | --- |
| "FFmpeg is required" | install FFmpeg and reopen the terminal |
| "Weights ... are not downloaded" | `vocalvoxlyy setup` |
| Recording is silent on macOS | System Settings > Privacy & Security > Microphone |
| "Too much background noise" | quieter room; move closer |
| "Only N s of speech detected" | read more sentences and pass all files together |
| Errors on MPS | try `--device cpu` |
| Out of memory | close other apps; use Nano, not Turbo |
| Perth watermarker is `None` | `pip install "setuptools<81"` |
| Server returns 403 from a web app | add its origin to `VOCALVOXLYY_CORS` |
