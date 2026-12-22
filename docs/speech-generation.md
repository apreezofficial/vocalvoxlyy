# Speech generation

Any English text works, including words that were never recorded.

| Option | Range | Notes |
| --- | --- | --- |
| `speed` | 0.5 to 2.0 | applied after generation, pitch preserved |
| `volume` | 0 to 2.0 | clips above full scale |
| `pitch` | -6 to 6 semitones | applied after generation; large values sound artificial |
| `temperature` | 0.05 to 1.5 | sampling variety |
| `seed` | integer | repeatable on the same machine and versions |

**Text.** Numbers, dates (`2026-12-22`), times, percentages and currencies
($, £, €, ₦, ₵, ₹) are spelled out in English before synthesis. Ambiguous forms
such as `01/02/2026` are not interpreted. Bare numbers from 1900 to 2099 are
read as years.

**Long text** (up to 200,000 characters) is split at sentences into chunks of at
most 250 characters, with longer pauses between paragraphs.

**Streaming** is per chunk: the first audio arrives when the first sentence group
is finished. **Cancellation** takes effect between chunks.

**Expression.** Chatterbox Nano accepts tags such as `[laugh]`, `[chuckle]` and
`[cough]`. It has no emotion or intensity control, so none is offered.

**Cache.** Generated chunks are cached in `~/.vocalvoxlyy/cache` (500 MB limit).
Use `--no-cache` / `cache=False`, or `vocalvoxlyy cache clear`.

**Formats.** WAV (16-bit) and MP3.
