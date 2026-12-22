/** Node.js entry: everything in the core, plus files and speaker playback. */

import { execFile } from "node:child_process";
import { mkdtemp, readFile, rm, stat, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { promisify } from "node:util";

import { Narrator as BaseNarrator, VocalVoxlyyError } from "./index.ts";
import type { ClientOptions, SpeechOptions } from "./index.ts";

export * from "./index.ts";

const run = promisify(execFile);

export async function saveAudio(path: string, audio: { data: ArrayBuffer }): Promise<void> {
  await writeFile(path, new Uint8Array(audio.data));
}

export class Narrator extends BaseNarrator {
  /** Also accepts a path to a local `.voxlyy` file, which is imported into the server. */
  static async load(reference: string | Blob, options: ClientOptions = {}): Promise<Narrator> {
    let target = reference;
    if (typeof reference === "string" && (await stat(reference).then((s) => s.isFile(), () => false))) {
      target = new Blob([new Uint8Array(await readFile(reference))]);
    }
    const loaded = await BaseNarrator.load(target, options);
    return new Narrator(loaded.client, loaded.voice);
  }

  async speak(text: string, options: SpeechOptions = {}): Promise<void> {
    const audio = await this.generate(text, { ...options, format: "wav" });
    const folder = await mkdtemp(join(tmpdir(), "vocalvoxlyy-"));
    try {
      const file = join(folder, "speech.wav");
      await saveAudio(file, audio);
      const player = process.platform === "darwin" ? "afplay" : process.platform === "linux" ? "aplay" : null;
      if (!player) throw new VocalVoxlyyError("Playback is not supported here. Use generate() and saveAudio().");
      await run(player, [file], { signal: options.signal });
    } finally {
      await rm(folder, { recursive: true, force: true });
    }
  }
}
