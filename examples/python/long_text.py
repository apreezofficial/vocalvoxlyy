"""Narrate a text file to MP3 with progress.

    python examples/python/long_text.py precious.voxlyy article.txt
"""

import sys
from pathlib import Path

from vocalvoxlyy import Narrator

voice, source = sys.argv[1], Path(sys.argv[2])
narrator = Narrator.load(voice)
narrator.generate(
    source.read_text(encoding="utf-8"),
    output=source.with_suffix(".mp3"),
    progress=lambda done, total: print(f"{done}/{total}"),
)
