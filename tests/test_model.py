"""Real speech generation. Skipped unless the model and a recording are present.

    VOCALVOXLYY_TEST_RECORDING=my_recording.wav pytest -m model

Use a recording you are authorized to clone. Passing means audible audio of a
plausible length was produced; listen to it to judge quality.
"""

import os

import numpy as np
import pytest

from vocalvoxlyy import Narrator, Voice

RECORDING = os.environ.get("VOCALVOXLYY_TEST_RECORDING")


@pytest.mark.model
@pytest.mark.skipif(not RECORDING, reason="set VOCALVOXLYY_TEST_RECORDING to a consented recording")
def test_real_generation(tmp_path):
    voice = Voice.create("real", [RECORDING], consent=True)
    path = voice.save(tmp_path / "real.voxlyy")
    narrator = Narrator.load(path, cache=False)
    audio = narrator.synthesize("This sentence was never recorded before.")
    assert 1.0 < len(audio) / narrator.sample_rate < 10.0
    assert np.sqrt(np.mean(audio**2)) > 0.01
