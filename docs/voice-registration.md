# Voice registration

You must own the voice or have the owner's explicit authorization. Creation
fails without `consent=True` (CLI: `--consent`, or type `yes`).

```bash
vocalvoxlyy record --name precious                       # guided
vocalvoxlyy create --audio a.wav b.m4a --name precious --consent
```

## Getting a good clone

- 10 seconds of speech is the minimum; 20 to 30 is better. Up to 90 is accepted.
- The model conditions on roughly the first 10 to 15 seconds, so put your most
  natural take first.
- Quiet room, no music or other voices, 15 to 30 cm from the microphone.
- Speak as you want the narration to sound.

## Checks

| Check | Rejects when |
| --- | --- |
| Speech detected | no speech |
| Level | speech is quieter than -45 dBFS |
| Clipping | more than 0.2% of samples are flat-topped at the peak |
| Noise | estimated signal-to-noise ratio is under 15 dB (warns under 25) |
| Duration | under 10 s of speech in total |
| Same speaker | embedding similarity between clips under 0.70 |

Silence is trimmed and level normalized. The noise estimate cannot detect other
talkers, music or echo. The same-speaker check is a sanity check, not speaker
verification; its threshold has not been calibrated on real recordings yet.
