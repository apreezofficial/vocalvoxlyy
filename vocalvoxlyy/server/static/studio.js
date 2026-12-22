const $ = (id) => document.getElementById(id);
const clips = []; // { blob, name, report }
let recorder, abort, lastRequest, lastWav;

function status(message, isError = false) {
  $("status").textContent = message;
  $("status").classList.toggle("error", isError);
}

async function api(path, init = {}) {
  const headers = new Headers(init.headers);
  if ($("api-key").value) headers.set("Authorization", `Bearer ${$("api-key").value}`);
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || `Request failed (${response.status}). Check the values you entered.`);
  }
  return response;
}

function guard(action) {
  return async (event) => {
    try {
      await action(event);
    } catch (error) {
      if (error.name !== "AbortError") status(error.message, true);
    }
  };
}

function button(label, onClick) {
  const element = document.createElement("button");
  element.textContent = label;
  element.onclick = guard(onClick);
  return element;
}

function download(blob, filename) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

// --- enrollment -----------------------------------------------------------

async function addClip(blob, name) {
  const clip = { blob, name };
  clips.push(clip);
  renderClips();
  const form = new FormData();
  form.set("recording", blob, name);
  clip.report = await (await api("/v1/analyze", { method: "POST", body: form })).json();
  renderClips();
}

function renderClips() {
  $("clips").replaceChildren(...clips.map((clip) => {
    const item = document.createElement("li");
    const text = document.createElement("span");
    const report = clip.report;
    const notes = report ? [...report.errors, ...report.warnings].join(" ") : "Checking…";
    text.textContent = `${clip.name}: ${report ? report.speech_duration + "s speech. " : ""}${notes || "Sounds good."}`;
    text.classList.toggle("bad", Boolean(report && !report.ok));
    item.append(text, button("Remove", () => { clips.splice(clips.indexOf(clip), 1); renderClips(); }));
    return item;
  }));
}

function drawWaveform(stream) {
  const context = new AudioContext();
  const analyser = context.createAnalyser();
  context.createMediaStreamSource(stream).connect(analyser);
  const data = new Uint8Array(analyser.fftSize);
  const canvas = $("waveform");
  const pen = canvas.getContext("2d");
  let x = 0;
  pen.clearRect(0, 0, canvas.width, canvas.height);
  (function frame() {
    if (recorder?.state !== "recording") return void context.close();
    analyser.getByteTimeDomainData(data);
    const peak = data.reduce((max, v) => Math.max(max, Math.abs(v - 128)), 0) / 128;
    const height = Math.max(1, peak * canvas.height);
    if (x >= canvas.width) { x = 0; pen.clearRect(0, 0, canvas.width, canvas.height); }
    pen.fillStyle = peak > 0.98 ? "#d33" : "#3b6cf6";
    pen.fillRect(x, (canvas.height - height) / 2, 2, height);
    x += 3;
    requestAnimationFrame(frame);
  })();
}

$("record").onclick = guard(async () => {
  if (recorder?.state === "recording") return recorder.stop();
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
  });
  const parts = [];
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (event) => parts.push(event.data);
  recorder.onstop = guard(async () => {
    stream.getTracks().forEach((track) => track.stop());
    $("record").textContent = "Record";
    const extension = recorder.mimeType.includes("mp4") ? "m4a" : "webm";
    await addClip(new Blob(parts, { type: recorder.mimeType }), `take-${clips.length + 1}.${extension}`);
  });
  recorder.start();
  $("record").textContent = "Stop";
  drawWaveform(stream);
});

$("files").onchange = guard(async (event) => {
  for (const file of event.target.files) await addClip(file, file.name);
  event.target.value = "";
});

$("create").onclick = guard(async () => {
  if (!$("consent").checked) throw new Error("Confirm consent before creating a voice.");
  if (!clips.length) throw new Error("Record or add some audio first.");
  const form = new FormData();
  form.set("name", $("name").value.trim());
  form.set("consent", "true");
  clips.forEach((clip) => form.append("recordings", clip.blob, clip.name));
  $("create").disabled = true;
  status("Creating voice… the first run loads the model, which takes a while.");
  try {
    const voice = await (await api("/v1/voices", { method: "POST", body: form })).json();
    status([`Voice "${voice.name}" created.`, ...voice.warnings].join("\n"));
    clips.length = 0;
    renderClips();
    await refreshVoices(voice.id);
  } finally {
    $("create").disabled = false;
  }
});

// --- profiles -------------------------------------------------------------

async function refreshVoices(selected) {
  const { voices } = await (await api("/v1/voices")).json();
  $("voice").replaceChildren(...voices.filter((v) => !v.error).map((v) => new Option(v.name, v.id)));
  if (selected) $("voice").value = selected;
  $("voices").replaceChildren(...voices.map((voice) => {
    const item = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = voice.error ? `${voice.name} (unreadable)` : `${voice.name} · ${voice.model}`;
    const actions = document.createElement("span");
    const path = `/v1/voices/${encodeURIComponent(voice.id)}`;
    actions.append(
      button("Export", async () => download(await (await api(`${path}/export`)).blob(), `${voice.id}.voxlyy`)),
      button("Delete", async () => {
        if (!confirm(`Delete voice "${voice.name}"? This cannot be undone.`)) return;
        await api(path, { method: "DELETE" });
        await refreshVoices();
      }),
    );
    item.append(label, actions);
    return item;
  }));
  if (!voices.length) $("voices").textContent = "No voices yet.";
}

$("import").onchange = guard(async (event) => {
  const form = new FormData();
  form.set("profile", event.target.files[0]);
  event.target.value = "";
  const voice = await (await api("/v1/voices/import", { method: "POST", body: form })).json();
  status(`Imported "${voice.name}".`);
  await refreshVoices(voice.id);
});

// --- narration ------------------------------------------------------------

for (const name of ["speed", "volume", "pitch"]) {
  $(name).oninput = () => ($(`${name}-value`).textContent = $(name).value);
}

function wavBlob(chunks, sampleRate) {
  const size = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const view = new DataView(new ArrayBuffer(44));
  const text = (at, value) => [...value].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + size, true); text(8, "WAVE"); text(12, "fmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true); view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, "data"); view.setUint32(40, size, true);
  return new Blob([view, ...chunks], { type: "audio/wav" });
}

const json = (body) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

$("generate").onclick = guard(async () => {
  if (!$("voice").value) throw new Error("Create or import a voice first.");
  const request = {
    voice: $("voice").value,
    text: $("text").value,
    speed: Number($("speed").value),
    volume: Number($("volume").value),
    pitch: Number($("pitch").value),
  };
  abort = new AbortController();
  $("generate").disabled = true;
  $("cancel").disabled = false;
  $("progress").removeAttribute("value");
  status("Generating…");
  try {
    const response = await api("/v1/speech/stream", { ...json(request), signal: abort.signal });
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    const chunks = [];
    let buffer = "", sampleRate = 24000, done = 0, total = 1;
    for (;;) {
      const read = await reader.read();
      if (read.done) break;
      const lines = (buffer + read.value).split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        const message = JSON.parse(line);
        if (message.error) throw new Error(message.error);
        chunks.push(Uint8Array.from(atob(message.audio), (c) => c.charCodeAt(0)));
        ({ sample_rate: sampleRate, index: done, total } = message);
        $("progress").value = done / total;
        status(`Generated ${done} of ${total}.`);
      }
    }
    if (done !== total) throw new Error("The audio stream ended early.");
    lastRequest = request;
    lastWav = wavBlob(chunks, sampleRate);
    URL.revokeObjectURL($("player").src);
    $("player").src = URL.createObjectURL(lastWav);
    $("save-wav").disabled = $("save-mp3").disabled = false;
    status("Done. This audio is synthetic.");
  } catch (error) {
    if (error.name !== "AbortError") throw error;
    status("Cancelled.");
  } finally {
    $("generate").disabled = false;
    $("cancel").disabled = true;
    if (!$("progress").hasAttribute("value")) $("progress").value = 0;
  }
});

$("cancel").onclick = () => abort?.abort();
$("save-wav").onclick = () => download(lastWav, `${lastRequest.voice}.wav`);
$("save-mp3").onclick = guard(async () => {
  const response = await api("/v1/speech", json({ ...lastRequest, format: "mp3" }));
  download(await response.blob(), `${lastRequest.voice}.mp3`);
});

// --- start ----------------------------------------------------------------

const load = guard(async () => {
  const info = await (await api("/v1/enrollment")).json();
  $("consent-text").textContent = info.consent_statement;
  $("sentences").replaceChildren(...info.sentences.map((sentence) => {
    const item = document.createElement("li");
    item.textContent = sentence;
    return item;
  }));
  await refreshVoices();
  status("");
});
$("api-key").onchange = load;
load();
