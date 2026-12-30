# tinyasr: Speech to text

[![Apri in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://tinyasr.streamlit.app/)

Parla dal browser in italiano, inglese, spagnolo o portoghese e ottieni il testo, da correggere e scaricare in `.txt`.

**▶ Provala online: [tinyasr.streamlit.app](https://tinyasr.streamlit.app/)**

Non c'è nulla da installare: basta consentire l'uso del microfono quando il browser lo chiede.

## Come si usa

Scegli la lingua dal menù a tendina, poi registra in uno dei due modi:

- **Modalità normale**: premi il microfono, parla, poi premi stop.
- **Tasto premuto**: tieni premuto il microfono mentre parli e rilascialo per trascrivere.

Se cambi lingua dopo aver registrato, la stessa registrazione viene trascritta di nuovo nella lingua scelta.

## Avvio in locale

Servono Python 3.13 o successivo e [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Frenz86/tinyasr.git
cd tinyasr
uv sync
uv run streamlit run app.py
```

L'app si apre su <http://localhost:8501>.

## Privacy

La trascrizione avviene dove gira l'app, senza servizi di riconoscimento vocale esterni. In locale l'audio resta sul tuo computer; nella versione online viene inviato al server di Streamlit che ospita l'app.

## Crediti

Il riconoscimento vocale usa [TinyASR](https://github.com/dkaraush/tinyasr) con il modello `en-es-it-pt`, eseguito in WebAssembly tramite [wasmtime](https://wasmtime.dev/).
