# Python SDK

```python
from vocalvoxlyy import Voice, Narrator, VocalVoxlyyError

voice = Voice.create(name="precious", recordings=["recording.wav"], consent=True)
print(voice.warnings)
voice.save("precious.voxlyy")   # voice.save() stores it in your voice library

narrator = Narrator.load("precious.voxlyy", speed=1.1)   # defaults for every call
narrator.speak("Hello, welcome to my application.")
narrator.generate("Chapter one.", output="chapter.mp3")
samples = narrator.synthesize("Raw float32 audio.")       # at narrator.sample_rate

for chunk in narrator.stream(long_text, progress=lambda i, n: print(i, n)):
    ...
narrator.cancel()   # from another thread; or pass cancel=threading.Event()
```

`Narrator.load` takes a path or the name of a stored voice, plus `model`,
`device` (`cpu`, `mps`, `cuda`) and `cache`.

All deliberate errors subclass `VocalVoxlyyError`: `ConsentError`,
`AudioError`, `AudioQualityError` (has `.issues` and `.reports`),
`ProfileError`, `ModelNotAvailableError`, `SynthesisError`,
`GenerationCancelled`.
