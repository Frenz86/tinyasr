import base64
import time
from pathlib import Path

import streamlit as st

from engine import LANGUAGES, MODEL_NAME, SAMPLE_RATE, TinyASR, join_words, read_wav

HERE = Path(__file__).parent

st.set_page_config(page_title="Speech to text", page_icon="🎙️")


@st.cache_resource(show_spinner="Carico il modello (al primo avvio scarico circa 36 MB)…")
def load_engine() -> TinyASR:
    return TinyASR()


def record_again() -> None:
    # Una key nuova sostituisce il registratore con uno vuoto.
    st.session_state.take = st.session_state.get("take", 0) + 1


def show_result(mode: str, lang: str) -> None:
    """Trascrive, se serve, l'ultima registrazione della modalità e mostra il testo."""
    result = st.session_state.get(mode)
    if result is None:
        return
    # Streamlit riesegue lo script a ogni interazione: trascrivi solo le registrazioni nuove
    # e, se cambia la lingua, di nuovo quella già fatta.
    if result.get("lang") != lang:
        try:
            with st.spinner("Trascrivo…"):
                samples = read_wav(result["wav"])
                start = time.perf_counter()
                text = join_words(load_engine().transcribe(samples, lang))
        except Exception as e:
            load_engine.clear()  # dopo un errore l'istanza wasm può essere inutilizzabile
            del st.session_state[mode]
            st.error(f"Trascrizione non riuscita: {e}")
            return
        result |= {
            "lang": lang,
            "text": text,
            "audio_s": len(samples) / SAMPLE_RATE,
            "took_s": time.perf_counter() - start,
        }

    if mode == "hold":
        st.audio(result["wav"])  # st.audio_input ha già il suo lettore
    if result["text"]:
        text = st.text_area(
            "Trascrizione (modificabile)",
            result["text"],
            height=250,
            key=f"{result['id']}_{lang}",
        )
    else:
        st.warning(
            f"Non ho riconosciuto parole in questa lingua: {LANGUAGES[lang]}. "
            "Controlla la lingua scelta e il microfono."
        )
    with st.container(horizontal=True):
        if mode == "normal":
            st.button("Registra di nuovo", icon=":material/refresh:", on_click=record_again)
        if result["text"]:
            st.download_button(
                "Scarica .txt",
                text,
                file_name="trascrizione.txt",
                mime="text/plain",
                icon=":material/download:",
                type="primary",
                key=f"download_{mode}",
            )
    if result["text"]:
        st.caption(
            f"{result['audio_s']:.1f} s di audio trascritti in {result['took_s']:.1f} s "
            f"con {MODEL_NAME}"
        )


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
  <div class="rec-main">
    <span class="rec-status" role="status"></span>
    <canvas class="rec-wave" aria-hidden="true" hidden></canvas>
  </div>
  <span class="rec-clock" aria-hidden="true"></span>
</div>
""",
    js=(HERE / "recorder.js").read_text(encoding="utf-8"),
    isolate_styles=False,  # lo stile è in style.css
)

st.html(HERE / "style.css")
st.html(f"""
<div class="hero">
  <h1>Speech to text</h1>
  <p>Scegli la lingua, parla e ottieni il testo. L'audio viene trascritto dall'app, senza servizi esterni.</p>
  <p><a href="https://github.com/dkaraush/tinyasr">TinyASR</a> è una libreria leggera di riconoscimento vocale: trasforma il parlato in testo e aggiunge da sola punteggiatura, maiuscole e paragrafi. Il modello usato qui pesa circa 32 MB, riconosce quattro lingue e non ha bisogno di una scheda grafica.</p>
  <span class="model"><span>Modello</span> <b>{MODEL_NAME}</b></span>
</div>
""")

try:
    load_engine()
except Exception as e:
    st.error(f"Impossibile caricare il modello: {e}")
    st.stop()

lang = st.selectbox("Lingua parlata", LANGUAGES, format_func=LANGUAGES.get, width=240)

normal_tab, hold_tab = st.tabs(["Modalità normale", "Tasto premuto"])

# Prima entrambi i registratori, poi le trascrizioni: una trascrizione lenta o interrotta
# in un tab non deve far perdere la registrazione dell'altro.
with normal_tab:
    audio = st.audio_input(
        "Premi il microfono, parla, poi premi stop",
        sample_rate=SAMPLE_RATE,
        key=f"audio_{st.session_state.get('take', 0)}",
    )
if audio is None:
    st.session_state.pop("normal", None)
elif st.session_state.get("normal", {}).get("id") != audio.file_id:
    st.session_state.normal = {"id": audio.file_id, "wav": audio.getvalue()}

with hold_tab:
    wav = hold_to_talk(
        key="recorder", data={"sampleRate": SAMPLE_RATE}, on_wav_change=lambda: None
    ).wav
if wav:  # arriva in una sola esecuzione dello script, quindi va salvato
    st.session_state.hold = {"id": time.time_ns(), "wav": base64.b64decode(wav)}

with normal_tab:
    show_result("normal", lang)
with hold_tab:
    show_result("hold", lang)
