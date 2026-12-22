# `.voxlyy` format, version 1.0

A ZIP archive with exactly two entries.

`manifest.json`: `format` ("voxlyy"), `format_version`, `name`, `language`,
`model`, `model_version`, `created_at`, `consent`, `enrollment` (clip count,
speech seconds, noise and similarity figures), `conditioning_sha256`,
`manifest_sha256`.

`manifest_sha256` is SHA-256 of the manifest without that key, serialized as
UTF-8 JSON with sorted keys and no spaces.

`conditioning.safetensors`: for Chatterbox, `t3.speaker_emb`,
`t3.cond_prompt_speech_tokens`, `t3.emotion_adv`, `gen.prompt_token`,
`gen.prompt_token_len`, `gen.prompt_feat`, `gen.embedding`.

## Rules for readers

- Reject any other entry, oversized content, checksum mismatch or unknown major
  version. Ignore unknown manifest keys (minor versions may add them).
- Never unpickle and never extract to disk.

## What to know

- No raw recording is stored. However `gen.prompt_feat` is a spectrogram of up to
  10 seconds of your speech and can be turned back into audible audio.
- Anyone holding the file can generate speech in that voice. Treat it like a
  password. It is **not encrypted**; files are written owner-readable only.
- Checksums detect corruption, not forgery. Profiles are not signed.
