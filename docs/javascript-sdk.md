# JavaScript and TypeScript SDK

A client for `vocalvoxlyy serve`. No inference happens in JavaScript or the
browser. Not yet published to npm; build it locally:

```bash
cd packages/javascript && npm install && npm run build
```

```ts
import { Narrator } from "vocalvoxlyy";

const narrator = await Narrator.load("precious.voxlyy", { baseUrl: "http://127.0.0.1:8020" });
await narrator.speak(`Hello, ${user.name}`);
const audio = await narrator.generate("This is an audiobook.", { format: "mp3", speed: 1.0 });
for await (const chunk of narrator.stream(text, { signal })) { /* Int16 PCM */ }
```

`load` accepts a stored voice name (`.voxlyy` suffix ignored), a Blob/File to
import, or in Node a path to a local file. In Node, `saveAudio(path, audio)`
writes a file and `speak` uses `afplay`/`aplay`. In browsers call `speak` from a
click handler. `Client` offers `listVoices`, `createVoice`, `importVoice`,
`exportVoice` and `deleteVoice`.

React: `useNarrator` from `vocalvoxlyy/react`. Next.js: proxy through a route
handler so the API key stays on the server (see `examples/`). The React and
Next.js examples have not been run yet.
