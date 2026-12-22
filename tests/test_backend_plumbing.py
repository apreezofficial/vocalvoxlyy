"""Runs the real Chatterbox code with random weights: no download, no speech.

Catches wiring mistakes between this library and the model package. It says
nothing about audio quality; see test_model.py for that.
"""

import pytest

from conftest import SR, speech_like

pytest.importorskip("chatterbox")


@pytest.fixture(scope="module")
def backend():
    import torch
    from chatterbox.models.s3gen import S3Gen
    from chatterbox.models.t3 import T3
    from chatterbox.models.t3.modules.t3_config import T3Config
    from chatterbox.models.voice_encoder import VoiceEncoder
    from chatterbox.tts_turbo import ChatterboxTurboTTS

    from vocalvoxlyy.models.chatterbox import ChatterboxNano

    torch.manual_seed(0)
    hp = T3Config(text_tokens_dict_size=50276)
    hp.llama_config_name = "GPT2_small"
    hp.speech_tokens_dict_size = 6563
    hp.input_pos_emb = None
    hp.speech_cond_prompt_len = 375
    hp.use_perceiver_resampler = False
    hp.emotion_adv = False
    t3 = T3(hp)
    del t3.tfmr.wte

    class Tokenizer:
        def __call__(self, text, **_):
            return type("Tokens", (), {"input_ids": torch.arange(1, 9).unsqueeze(0)})()

    model = ChatterboxTurboTTS(t3.eval(), S3Gen(meanflow=True).eval(), VoiceEncoder().eval(), Tokenizer(), "cpu")
    # Stop after a few tokens: untrained weights would not emit a stop token.
    original = t3.inference_turbo
    t3.inference_turbo = lambda **kwargs: original(**kwargs, max_gen_len=20)

    backend = ChatterboxNano.__new__(ChatterboxNano)
    backend._model, backend.device, backend.sample_rate, backend.version = model, "cpu", model.sr, "random"
    return backend


def test_conditioning_survives_a_profile_and_generates(backend):
    from vocalvoxlyy.voices.profile import VoiceProfile

    tensors = backend.create_conditioning(speech_like(12.0), SR)
    profile = VoiceProfile(name="x", model=backend.name, model_version="random", tensors=tensors)
    restored = VoiceProfile.from_bytes(profile.to_bytes())
    audio = backend.synthesize(restored.tensors, "Hello there.", seed=1)
    assert audio.ndim == 1 and audio.size > 0


def test_foreign_profile_is_rejected(backend):
    import numpy as np

    from vocalvoxlyy.errors import SynthesisError

    with pytest.raises(SynthesisError):
        backend.synthesize({"embedding": np.ones(4, np.float32)}, "Hello.")
