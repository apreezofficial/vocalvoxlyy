# Privacy and security

## Acceptable use

Do not clone a voice without the owner's explicit permission. Do not use
generated speech to impersonate, defraud, harass, mislead voters or get past
voice authentication. Check the law where you live; many places protect voice
and likeness.

Consent in this library is a declaration by the operator. A checkbox cannot
prove identity or ownership. If you host this for others, you need your own
verification, abuse reporting and takedown process.

## Synthetic audio

Say so when you share it. The model embeds Resemble's PerTh watermark and MP3
exports carry a comment tag. Neither is a guarantee: tags are trivially removed
and no watermark survives everything.

## Data

Processing is local. VocalVoxlyy sends no telemetry and contacts the network only
in `setup`. (Third-party libraries have their own behaviour; set
`HF_HUB_OFFLINE=1` and `HF_HUB_DISABLE_TELEMETRY=1` to restrict Hugging Face.)

| Stored | Where | Remove with |
| --- | --- | --- |
| voice profiles | `~/.vocalvoxlyy/voices` | `vocalvoxlyy voices delete NAME` |
| cached speech | `~/.vocalvoxlyy/cache` | `vocalvoxlyy cache clear` |

Deleting a voice does not remove exported copies or audio already generated or
cached. Recordings made by `record` and uploads to the server go to temporary
files that are removed after use.
