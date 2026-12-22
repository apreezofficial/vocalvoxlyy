import assert from "node:assert/strict";
import { test } from "node:test";

import { Narrator, VocalVoxlyyError } from "../src/index.ts";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const voice = { id: "precious", name: "precious", model: "m", language: "en", created_at: "" };

function fake(speech: () => Response) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetch = async (url: any, init: any) => {
    calls.push({ url: String(url), init });
    return String(url).includes("/v1/voices/") ? json(voice) : speech();
  };
  return { calls, fetch: fetch as typeof globalThis.fetch };
}

test("generate sends the voice, text and options", async () => {
  const server = fake(() => new Response(new Uint8Array([1, 2, 3])));
  const narrator = await Narrator.load("precious.voxlyy", { fetch: server.fetch, apiKey: "k" });
  const audio = await narrator.generate("This is an audiobook.", { format: "mp3", speed: 1.2 });
  assert.equal(audio.data.byteLength, 3);
  assert.equal(audio.blob().type, "audio/mpeg");
  assert.ok(server.calls[0].url.endsWith("/v1/voices/precious"));
  assert.deepEqual(JSON.parse(server.calls[1].init.body as string), {
    format: "mp3", speed: 1.2, voice: "precious", text: "This is an audiobook.",
  });
  assert.equal(new Headers(server.calls[1].init.headers).get("authorization"), "Bearer k");
});

test("stream reassembles lines split across reads", async () => {
  const pcm = Buffer.from(new Int16Array([1, -1]).buffer).toString("base64");
  const text = [1, 2].map((index) => JSON.stringify({ index, total: 2, sample_rate: 24000, audio: pcm }) + "\n").join("");
  const body = new ReadableStream({
    start(controller) {
      for (const part of [text.slice(0, 7), text.slice(7)]) controller.enqueue(new TextEncoder().encode(part));
      controller.close();
    },
  });
  const narrator = await Narrator.load("precious", { fetch: fake(() => new Response(body)).fetch });
  const chunks = await Array.fromAsync(narrator.stream("hi"));
  assert.deepEqual(chunks.map((c) => [c.index, [...c.pcm]]), [[1, [1, -1]], [2, [1, -1]]]);
});

test("server errors become VocalVoxlyyError", async () => {
  const narrator = await Narrator.load("precious", { fetch: fake(() => json({ error: "nope" }, 503)).fetch });
  await assert.rejects(narrator.generate("hi"), (e: VocalVoxlyyError) => e.status === 503 && e.message === "nope");
});

test("an unreachable server is explained", async () => {
  const fetch = (async () => { throw new TypeError("fetch failed"); }) as typeof globalThis.fetch;
  await assert.rejects(Narrator.load("precious", { fetch }), /vocalvoxlyy serve/);
});
