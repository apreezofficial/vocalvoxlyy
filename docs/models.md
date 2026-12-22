# Models and licensing

Checked on 2026-12-22 against Hugging Face and PyPI metadata. Licences change:
verify before shipping. A code licence does not cover the weights.

| Model | Weights licence | Download gate | Notes |
| --- | --- | --- | --- |
| **Chatterbox-Nano** (default) | MIT | none | 110M, English, built for CPU |
| Chatterbox-Turbo (optional) | MIT | none | 350M, English, heavier |
| Pocket TTS | CC-BY-4.0 | yes, for cloning | small, CPU real-time, 6 languages |
| Qwen3-TTS 0.6B Base | Apache-2.0 | none | 10 languages; no official Apple Silicon path |
| CosyVoice 3 | Apache-2.0 | none | larger stack |
| VoxCPM2 | Apache-2.0 | none | larger |
| OpenVoice V2 | MIT | none | converts tone colour; accent comes from a base voice |
| F5-TTS | CC-BY-NC-4.0 | none | non-commercial |
| XTTS v2 | Coqui Public Model License | none | non-commercial |

The comparison of quality and speed across these models is from their own
documentation; none was benchmarked here.

**Why Nano:** permissive code and weights, no account needed, small enough for an
8 GB Apple Silicon Mac, and zero-shot from a short clip.

**Limits:** English only. How well it keeps Nigerian and other African accents is
untested. Turbo and multilingual Chatterbox are candidates if Nano falls short.

The wheel does not contain weights; users download them from the publisher. To
add a model, implement `vocalvoxlyy.engine.Backend` and register it. A profile
works only with the model that created it.
