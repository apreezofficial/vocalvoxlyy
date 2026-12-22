// Server-side proxy: the API key and server address never reach the browser.
// Add your own authentication and limits before exposing this publicly.
import { Narrator } from "vocalvoxlyy";

export async function POST(request: Request) {
  const { text } = await request.json();
  if (typeof text !== "string" || !text || text.length > 2000) {
    return new Response("Send 1 to 2000 characters of text.", { status: 400 });
  }
  const narrator = await Narrator.load("precious", {
    baseUrl: process.env.VOCALVOXLYY_URL,
    apiKey: process.env.VOCALVOXLYY_API_KEY,
  });
  const audio = await narrator.generate(text, { format: "mp3" });
  return new Response(audio.data, { headers: { "Content-Type": "audio/mpeg" } });
}
