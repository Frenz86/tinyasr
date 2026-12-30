import time
from pathlib import Path

import streamlit as st

from engine import MODEL_NAME, SAMPLE_RATE, TinyASR, join_words, read_wav

st.set_page_config(page_title="Voce → testo", page_icon="🎙️")


@st.cache_resource(show_spinner="Carico il modello (al primo avvio scarico circa 36 MB)…")
def load_engine() -> TinyASR:
    return TinyASR()


def record_again() -> None:
    # Una key nuova sostituisce il registratore con uno vuoto.
    st.session_state.take = st.session_state.get("take", 0) + 1


st.html(Path(__file__).with_name("style.css"))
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

audio = st.audio_input(
    "Premi il microfono, parla, poi premi stop",
    sample_rate=SAMPLE_RATE,
    key=f"audio_{st.session_state.get('take', 0)}",
)

if audio is None:
    st.session_state.pop("result", None)
    st.stop()

# Streamlit riesegue lo script a ogni interazione: trascrivi solo le registrazioni nuove.
if st.session_state.get("result", {}).get("id") != audio.file_id:
    try:
        with st.spinner("Trascrivo…"):
            samples = read_wav(audio.getvalue())
            start = time.perf_counter()
            text = join_words(engine.transcribe(samples))
    except Exception as e:
        load_engine.clear()  # dopo un errore l'istanza wasm può essere inutilizzabile
        st.error(f"Trascrizione non riuscita: {e}")
        st.stop()
    st.session_state.result = {
        "id": audio.file_id,
        "text": text,
        "audio_s": len(samples) / SAMPLE_RATE,
        "took_s": time.perf_counter() - start,
    }

result = st.session_state.result
if not result["text"]:
    st.warning("Non ho sentito parlato nella registrazione. Controlla il microfono e riprova.")
    st.button("Registra di nuovo", icon=":material/refresh:", on_click=record_again)
    st.stop()

text = st.text_area("Trascrizione (modificabile)", result["text"], height=250, key=result["id"])
with st.container(horizontal=True):
    st.button("Registra di nuovo", icon=":material/refresh:", on_click=record_again)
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
