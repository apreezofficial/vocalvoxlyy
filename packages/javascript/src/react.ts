import { useCallback, useEffect, useRef, useState } from "react";

import { Narrator } from "./index.ts";
import type { ClientOptions, SpeechOptions } from "./index.ts";

/** `const { speak, stop, speaking, error } = useNarrator("precious")` */
export function useNarrator(voice: string, options: ClientOptions = {}) {
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const controller = useRef<AbortController | null>(null);
  const { baseUrl, apiKey } = options;

  const stop = useCallback(() => controller.current?.abort(), []);
  useEffect(() => stop, [stop]);

  const speak = useCallback(
    async (text: string, settings: SpeechOptions = {}) => {
      stop();
      const current = (controller.current = new AbortController());
      setSpeaking(true);
      setError(null);
      try {
        const narrator = await Narrator.load(voice, { baseUrl, apiKey });
        await narrator.speak(text, { ...settings, signal: current.signal });
      } catch (caught) {
        if (!current.signal.aborted) setError(caught as Error);
      } finally {
        if (controller.current === current) setSpeaking(false);
      }
    },
    [voice, baseUrl, apiKey, stop],
  );

  return { speak, stop, speaking, error };
}
