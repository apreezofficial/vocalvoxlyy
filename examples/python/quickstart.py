"""Register a voice and narrate a new sentence.

    python examples/python/quickstart.py recording.wav --consent
"""

import sys

from vocalvoxlyy import Narrator, Voice

if len(sys.argv) < 2 or "--consent" not in sys.argv:
    sys.exit(__doc__ + "\n--consent confirms the voice is yours or that you are authorized to clone it.")

voice = Voice.create(name="quickstart", recordings=[sys.argv[1]], consent=True)
voice.save("quickstart.voxlyy")

narrator = Narrator.load("quickstart.voxlyy")
narrator.generate("This sentence was never recorded before.", output="speech.wav")
print("Wrote speech.wav (synthetic audio)")
