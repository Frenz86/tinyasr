import base64
import time
from pathlib import Path

import streamlit as st

from engine import MODEL_NAME, SAMPLE_RATE, TinyASR, join_words, read_wav

HERE = Path(__file__).parent

st.set_page_config(page_title="Voce → testo", page_icon="🎙️")


@st.cache_resource(show_spinner="Carico il modello (al primo avvio scarico circa 36 MB)…")
def load_engine() -> TinyASR:
    return TinyASR()


# st.audio_input si avvia e si ferma con due clic: questo registra solo mentre è premuto.
hold_to_talk = st.components.v2.component(
    "hold_to_talk",
    html="""
<div class="recorder">
  <button type="button" class="rec-button" aria-label="Tieni premuto per registrare">
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-3.1a7 7 0 0 0 6-6.9Z"/>
    </svg>
  </button>
  <span class="rec-status" role="status"></span>
  <span class="rec-clock" aria-hidden="true"></span>
</div>
""",
    js=(HERE / "recorder.js").read_text(encoding="utf-8"),
    isolate_styles=False,  # lo stile è in style.css
)

st.html(HERE / "style.css")
st.html(f"""
<div class="hero">
  <h1>Voce → testo</h1>
  <p>Parla in italiano e ottieni il testo. L'audio viene trascritto su questo computer.</p>
  <span class="model"><span>Modello</span> <b>{MODEL_NAME}</b></span>
</div>
""")

try:
    engine = load_engine()
except Exception as e:
    st.error(f"Impossibile caricare il modello: {e}")
    st.stop()

wav = hold_to_talk(
    key="recorder", data={"sampleRate": SAMPLE_RATE}, on_wav_change=lambda: None
).wav
if wav:
    # Il valore arriva in una sola esecuzione dello script: salvalo prima di trascrivere.
    st.session_state.result = {"id": time.time_ns(), "wav": base64.b64decode(wav)}

if "result" not in st.session_state:
    st.stop()

result = st.session_state.result
# Streamlit riesegue lo script a ogni interazione: trascrivi solo le registrazioni nuove.
if "text" not in result:
    try:
        with st.spinner("Trascrivo…"):
            samples = read_wav(result["wav"])
            start = time.perf_counter()
            text = join_words(engine.transcribe(samples))
    except Exception as e:
        load_engine.clear()  # dopo un errore l'istanza wasm può essere inutilizzabile
        del st.session_state.result
        st.error(f"Trascrizione non riuscita: {e}")
        st.stop()
    result |= {
        "text": text,
        "audio_s": len(samples) / SAMPLE_RATE,
        "took_s": time.perf_counter() - start,
    }

st.audio(result["wav"])
if not result["text"]:
    st.warning("Non ho sentito parlato nella registrazione. Controlla il microfono e riprova.")
    st.stop()

text = st.text_area("Trascrizione (modificabile)", result["text"], height=250, key=result["id"])
st.download_button(
    "Scarica .txt",
    text,
    file_name="trascrizione.txt",
    mime="text/plain",
    icon=":material/download:",
    type="primary",
)
st.caption(
    f"{result['audio_s']:.1f} s di audio trascritti in {result['took_s']:.1f} s con {MODEL_NAME}"
)
