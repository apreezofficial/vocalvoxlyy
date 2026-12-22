// Start `vocalvoxlyy serve`, then: node examples/javascript/node.mjs precious
import { Narrator, saveAudio } from "vocalvoxlyy";

const narrator = await Narrator.load(process.argv[2] ?? "precious");
const audio = await narrator.generate("This is an audiobook.", { format: "mp3" });
await saveAudio("audiobook.mp3", audio);
