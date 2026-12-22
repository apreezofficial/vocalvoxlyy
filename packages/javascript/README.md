# vocalvoxlyy (JavaScript / TypeScript)

Client for a local or self-hosted VocalVoxlyy server. The model runs in Python;
nothing is synthesized in the browser. See `docs/javascript-sdk.md`.

```ts
import { Narrator } from "vocalvoxlyy";

const narrator = await Narrator.load("precious.voxlyy");
await narrator.speak("Welcome to my application.");
const audio = await narrator.generate("This is an audiobook.", { format: "mp3", speed: 1.0 });
```
