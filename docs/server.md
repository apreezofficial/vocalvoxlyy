# Local inference server

`vocalvoxlyy serve` listens on 127.0.0.1:8020. Interactive API docs: `/docs`
(that page loads its assets from a CDN, so it needs the internet).

| Method and path | Purpose |
| --- | --- |
| `GET /health` | status (no key needed) |
| `GET /v1/enrollment` | sentences and consent statement |
| `POST /v1/analyze` | quality report for one recording |
| `GET, POST /v1/voices` | list; create (`name`, `consent=true`, `recordings`) |
| `POST /v1/voices/import` | upload a `.voxlyy` |
| `GET /v1/voices/{id}`, `/export`, `DELETE` | inspect, download, delete |
| `POST /v1/speech` | returns WAV or MP3 |
| `POST /v1/speech/stream` | NDJSON lines: `index`, `total`, `sample_rate`, base64 PCM16 `audio` |

## Access control

- `VOCALVOXLYY_API_KEY`: require `Authorization: Bearer <key>`. Mandatory for any
  non-loopback `--host`.
- `VOCALVOXLYY_CORS`: extra browser origins. Only localhost origins are allowed
  by default.
- `VOCALVOXLYY_RATE_LIMIT`: requests per minute per client (default 120, 0 off).

One key grants access to every voice; there are no per-user accounts. The server
has no TLS, so put a reverse proxy in front of it for anything beyond your own
machine. The rate limit is per process and sees the proxy's address if proxied.
