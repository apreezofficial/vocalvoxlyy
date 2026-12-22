/**
 * Client for a VocalVoxlyy server. The speech model runs in the Python server,
 * not in JavaScript: start it with `vocalvoxlyy serve`.
 */

export type AudioFormat = "wav" | "mp3";

export interface SpeechOptions {
  /** 0.5 to 2.0 */
  speed?: number;
  /** 0 to 2.0 */
  volume?: number;
  /** Semitones, -6 to 6 */
  pitch?: number;
  temperature?: number;
  seed?: number;
  signal?: AbortSignal;
}

export interface GenerateOptions extends SpeechOptions {
  format?: AudioFormat;
}

export interface ClientOptions {
  /** Server address. Default `http://127.0.0.1:8020`. */
  baseUrl?: string;
  /** Needed only when the server sets VOCALVOXLYY_API_KEY. Never ship it to browsers. */
  apiKey?: string;
  fetch?: typeof fetch;
}

export interface VoiceInfo {
  id: string;
  name: string;
  model: string;
  language: string;
  created_at: string;
}

export interface SpeechChunk {
  index: number;
  total: number;
  sampleRate: number;
  /** Mono 16-bit samples */
  pcm: Int16Array;
}

export class VocalVoxlyyError extends Error {
  status: number;
  issues: string[];

  constructor(message: string, status = 0, issues: string[] = []) {
    super(message);
    this.name = "VocalVoxlyyError";
    this.status = status;
    this.issues = issues;
  }
}

export class GeneratedAudio {
  data: ArrayBuffer;
  format: AudioFormat;

  constructor(data: ArrayBuffer, format: AudioFormat) {
    this.data = data;
    this.format = format;
  }

  blob(): Blob {
    return new Blob([this.data], { type: this.format === "mp3" ? "audio/mpeg" : "audio/wav" });
  }
}

export class Client {
  readonly baseUrl: string;
  #apiKey?: string;
  #fetch: typeof fetch;

  constructor(options: ClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? "http://127.0.0.1:8020").replace(/\/+$/, "");
    this.#apiKey = options.apiKey;
    this.#fetch = options.fetch ?? ((input, init) => globalThis.fetch(input, init));
  }

  async request(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers);
    if (this.#apiKey) headers.set("Authorization", `Bearer ${this.#apiKey}`);
    let response: Response;
    try {
      response = await this.#fetch(this.baseUrl + path, { ...init, headers });
    } catch (error) {
      if ((error as Error).name === "AbortError") throw error;
      throw new VocalVoxlyyError(
        `Cannot reach the VocalVoxlyy server at ${this.baseUrl}. Is 'vocalvoxlyy serve' running?`,
      );
    }
    if (!response.ok) {
      const body = (await response.json().catch(() => ({}))) as { error?: string; issues?: string[] };
      throw new VocalVoxlyyError(body.error ?? `Request failed (${response.status})`, response.status, body.issues);
    }
    return response;
  }

  async listVoices(): Promise<VoiceInfo[]> {
    return ((await (await this.request("/v1/voices")).json()) as { voices: VoiceInfo[] }).voices;
  }

  async getVoice(id: string): Promise<VoiceInfo> {
    return (await this.request(`/v1/voices/${encodeURIComponent(id)}`)).json() as Promise<VoiceInfo>;
  }

  /** Register a voice. `consent` must be true: the speaker is you, or authorized you. */
  async createVoice(name: string, recordings: Blob[], consent: boolean): Promise<VoiceInfo> {
    if (consent !== true) throw new VocalVoxlyyError("Voice creation requires consent: true.", 403);
    const form = new FormData();
    form.set("name", name);
    form.set("consent", "true");
    recordings.forEach((blob, i) => form.append("recordings", blob, `recording-${i}`));
    return (await this.request("/v1/voices", { method: "POST", body: form })).json() as Promise<VoiceInfo>;
  }

  async importVoice(profile: Blob): Promise<VoiceInfo> {
    const form = new FormData();
    form.set("profile", profile, "voice.voxlyy");
    return (await this.request("/v1/voices/import", { method: "POST", body: form })).json() as Promise<VoiceInfo>;
  }

  async exportVoice(id: string): Promise<Blob> {
    return (await this.request(`/v1/voices/${encodeURIComponent(id)}/export`)).blob();
  }

  async deleteVoice(id: string): Promise<void> {
    await this.request(`/v1/voices/${encodeURIComponent(id)}`, { method: "DELETE" });
  }
}

export class Narrator {
  readonly client: Client;
  readonly voice: VoiceInfo;

  constructor(client: Client, voice: VoiceInfo) {
    this.client = client;
    this.voice = voice;
  }

  /**
   * `reference` is the name of a voice stored on the server (a trailing
   * ".voxlyy" is ignored) or a `.voxlyy` Blob/File to import.
   */
  static async load(reference: string | Blob, options: ClientOptions = {}): Promise<Narrator> {
    const client = new Client(options);
    const voice =
      typeof reference === "string"
        ? await client.getVoice(reference.replace(/\.voxlyy$/, ""))
        : await client.importVoice(reference);
    return new Narrator(client, voice);
  }

  #post(path: string, text: string, options: GenerateOptions): Promise<Response> {
    const { signal, ...settings } = options;
    return this.client.request(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...settings, voice: this.voice.id, text }),
      signal,
    });
  }

  async generate(text: string, options: GenerateOptions = {}): Promise<GeneratedAudio> {
    const format = options.format ?? "wav";
    const response = await this.#post("/v1/speech", text, { ...options, format });
    return new GeneratedAudio(await response.arrayBuffer(), format);
  }

  /** Audio chunk by chunk, as each sentence group is ready. Abort to cancel. */
  async *stream(text: string, options: SpeechOptions = {}): AsyncGenerator<SpeechChunk> {
    const response = await this.#post("/v1/speech/stream", text, options);
    const reader = response.body!.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let last = { index: 0, total: 1 };
    try {
      for (;;) {
        const { done, value } = await reader.read();
        buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
        let end: number;
        while ((end = buffer.indexOf("\n")) >= 0) {
          const line = JSON.parse(buffer.slice(0, end));
          buffer = buffer.slice(end + 1);
          if (line.error) throw new VocalVoxlyyError(line.error);
          const bytes = Uint8Array.from(atob(line.audio), (c) => c.charCodeAt(0));
          last = line;
          yield { index: line.index, total: line.total, sampleRate: line.sample_rate, pcm: new Int16Array(bytes.buffer) };
        }
        if (done) break;
      }
      if (last.index !== last.total) throw new VocalVoxlyyError("The audio stream ended early.");
    } finally {
      await reader.cancel().catch(() => {});
    }
  }

  /**
   * Play through the speakers, starting as soon as the first chunk arrives.
   * In browsers, call it from a click handler or autoplay rules may block it.
   */
  async speak(text: string, options: SpeechOptions = {}): Promise<void> {
    if (typeof AudioContext === "undefined") {
      throw new VocalVoxlyyError("No audio output here. Use generate() instead.");
    }
    const context = new AudioContext();
    const stop = () => void context.close().catch(() => {});
    options.signal?.addEventListener("abort", stop, { once: true });
    try {
      let playAt = 0;
      let finished: Promise<unknown> = Promise.resolve();
      for await (const chunk of this.stream(text, options)) {
        const buffer = context.createBuffer(1, chunk.pcm.length, chunk.sampleRate);
        buffer.getChannelData(0).set(Float32Array.from(chunk.pcm, (s) => s / 32768));
        const source = context.createBufferSource();
        source.buffer = buffer;
        source.connect(context.destination);
        playAt = Math.max(playAt, context.currentTime);
        finished = new Promise((resolve) => (source.onended = resolve));
        source.start(playAt);
        playAt += buffer.duration;
      }
      await finished;
    } finally {
      options.signal?.removeEventListener("abort", stop);
      stop();
    }
  }
}
