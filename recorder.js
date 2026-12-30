// Pulsante "tieni premuto per parlare": al rilascio manda a Python un WAV mono 16 bit in base64.
const IDLE = "Tieni premuto il microfono e parla";
const TOO_SHORT = "Troppo breve: tieni premuto mentre parli";
const MIN_SECONDS = 0.3;

export default function ({ data, parentElement, setTriggerValue }) {
  const button = parentElement.querySelector(".rec-button");
  // Streamlit richiama questa funzione a ogni rerun, anche mentre si sta registrando.
  if (button.onpointerdown) return;

  const status = parentElement.querySelector(".rec-status");
  const clock = parentElement.querySelector(".rec-clock");
  let press = null; // la pressione in corso; null quando il pulsante è rilasciato
  let recorder = null;
  let ticking;

  async function start() {
    if (press) return;
    const thisPress = (press = {});
    status.textContent = "Attivo il microfono…";
    let stream;
    try {
      if (!navigator.mediaDevices) throw new Error("serve HTTPS oppure localhost");
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
    } catch (e) {
      if (press === thisPress) press = null;
      status.textContent =
        e.name === "NotAllowedError"
          ? "Microfono bloccato: autorizzalo nelle impostazioni del browser"
          : `Microfono non disponibile: ${e.message}`;
      return;
    }
    const release = () => stream.getTracks().forEach((track) => track.stop());
    if (press !== thisPress) {
      // Rilasciato prima che il microfono fosse pronto (es. durante la richiesta del permesso).
      release();
      if (!press) status.textContent = IDLE;
      return;
    }

    const chunks = [];
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onstop = () => {
      release();
      send(new Blob(chunks));
    };
    recorder.start();

    const startedAt = performance.now();
    const tick = () => {
      const s = Math.floor((performance.now() - startedAt) / 1000);
      clock.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    };
    tick();
    ticking = setInterval(tick, 250);
    button.classList.add("recording");
    status.textContent = "Ti ascolto… lascia per fermare";
  }

  function stop() {
    press = null;
    if (!recorder) return;
    recorder.stop();
    recorder = null;
    clearInterval(ticking);
    clock.textContent = "";
    button.classList.remove("recording");
    status.textContent = IDLE;
  }

  async function send(blob) {
    let audio;
    try {
      // decodeAudioData converte anche alla frequenza del contesto.
      const context = new OfflineAudioContext(1, 1, data.sampleRate);
      audio = await context.decodeAudioData(await blob.arrayBuffer());
    } catch {
      audio = null; // registrazione vuota
    }
    if (!audio || audio.duration < MIN_SECONDS) {
      if (!press) status.textContent = TOO_SHORT;
      return;
    }
    const reader = new FileReader();
    reader.onload = () => setTriggerValue("wav", reader.result.split(",")[1]);
    reader.readAsDataURL(toWav(audio.getChannelData(0), data.sampleRate));
  }

  button.onpointerdown = (e) => {
    if (e.button !== 0) return;
    // Il rilascio arriva al pulsante anche se il puntatore ne è uscito.
    button.setPointerCapture(e.pointerId);
    start();
  };
  button.onlostpointercapture = stop;
  button.oncontextmenu = (e) => e.preventDefault(); // pressione lunga sui touchscreen

  // Da tastiera: tieni premuto spazio o invio.
  const isKey = (e) => e.key === " " || e.key === "Enter";
  button.onkeydown = (e) => {
    if (!isKey(e)) return;
    e.preventDefault();
    if (!e.repeat) start();
  };
  button.onkeyup = (e) => {
    if (isKey(e)) stop();
  };
  button.onblur = stop;

  status.textContent = IDLE;
}

function toWav(samples, rate) {
  const pcm = Int16Array.from(samples, (s) => Math.max(-1, Math.min(1, s)) * 32767);
  // Intestazione WAV di 44 byte: "RIFF", "WAVE", "fmt " (PCM, mono, 16 bit), "data".
  const header = new Uint32Array([
    0x46464952, 36 + pcm.byteLength, 0x45564157,
    0x20746d66, 16, 0x00010001, rate, rate * 2, 0x00100002,
    0x61746164, pcm.byteLength,
  ]);
  return new Blob([header, pcm]);
}
