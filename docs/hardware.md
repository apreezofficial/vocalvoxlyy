# Hardware

| Device | Selection | Status |
| --- | --- | --- |
| Apple Silicon (MPS) | automatic | model code loads; real weights not yet run |
| CPU | `--device cpu` | full pipeline run with random weights only |
| NVIDIA CUDA | automatic | untested |

`VOCALVOXLYY_DEVICE` also selects the device. No speed or memory figures are
listed because none have been measured with real weights. Resemble AI states
Nano runs about 3x faster than real time on 8 CPU cores.

Measure your machine:

```bash
python benchmarks/run.py --audio my_recording.wav --consent
```
