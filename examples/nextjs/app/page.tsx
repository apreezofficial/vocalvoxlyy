"use client";

export default function Page() {
  async function play(form: FormData) {
    const response = await fetch("/api/speak", { method: "POST", body: JSON.stringify({ text: form.get("text") }) });
    if (!response.ok) return alert(await response.text());
    await new Audio(URL.createObjectURL(await response.blob())).play();
  }
  return (
    <form action={play}>
      <textarea name="text" defaultValue="Welcome to my application." />
      <button>Speak (synthetic voice)</button>
    </form>
  );
}
