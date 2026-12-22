# Contributing

```bash
pip install -e ".[dev,server]"
pytest
cd packages/javascript && npm install && npm run build && npm test
```

- Work on a branch and open a pull request against `main`.
- Never commit recordings, voice profiles, generated audio, weights or secrets.
- Do not document a capability that has not been run.
- Only use recordings you are licensed or authorized to use.
- A new model backend needs a licence note in `docs/models.md` for code and
  weights separately.
