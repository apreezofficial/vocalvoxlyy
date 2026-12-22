import { useNarrator } from "vocalvoxlyy/react";

export function NarrationButton({ text }: { text: string }) {
  const { speak, stop, speaking, error } = useNarrator("precious");
  return (
    <>
      <button onClick={() => (speaking ? stop() : speak(text))}>{speaking ? "Stop" : "Listen"}</button>
      {error && <p role="alert">{error.message}</p>}
      <small>Synthetic voice</small>
    </>
  );
}
