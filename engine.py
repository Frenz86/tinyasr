"""tinyasr (https://github.com/dkaraush/tinyasr) da Python, tramite il suo WebAssembly ufficiale.

Non serve compilare la libreria Rust: wasmtime esegue lo stesso file .wasm della demo web.
L'API usata qui è quella documentata in include/tinyasr.h del repository.
"""

import array
import gzip
import hashlib
import io
import json
import os
import threading
import time
import urllib.request
import wave
from pathlib import Path

import wasmtime

SAMPLE_RATE = 16_000
# Le lingue del modello ASR; ogni trascrizione ne usa una sola.
LANGUAGES = {"it": "Italiano", "en": "English", "es": "Español", "pt": "Português"}
BEAM = 4  # 4 = più accurato (default della libreria), 1 = più veloce
CHUNK = 5 * SAMPLE_RATE

# Versione fissata: i modelli e il wasm devono essere compatibili tra loro.
COMMIT = "c2e03f26442ab2e4b9e14c3919a85eede2f86d84"
BASE_URL = f"https://raw.githubusercontent.com/dkaraush/tinyasr/{COMMIT}/"
ASSETS_DIR = Path(__file__).parent / "assets"
WASM = "web/tinyasr-relaxed.wasm"
ASR = "models/en-es-it-pt.tzf.gz"
VAD = "models/silero_vad.onnx.gz"
PARAGRAPHS = "models/tinypar.tpar.gz"
MODEL_NAME = "TinyASR " + Path(ASR).name.removesuffix(".tzf.gz")
SHA256 = {
    WASM: "02f5b68c069a71596817992adfdfeb1657e979b39fdb9463c48ecbef7acf1e1d",
    ASR: "7f2dcfcf16abd076769291aff538afa48ae08697c1ec69b90c7b9896f28b2e20",
    VAD: "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
    PARAGRAPHS: "e8b35212b43fd673de7fd86ced813fe44a2b126132a52b1c394d227e04917f4c",
}


def asset(name: str) -> bytes:
    """Il contenuto di un file del repository, scaricato solo la prima volta."""
    path = ASSETS_DIR / Path(name).name
    if path.exists():
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == SHA256[name]:
            return data
    with urllib.request.urlopen(BASE_URL + name, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != SHA256[name]:
        raise RuntimeError(f"Download di {name} corrotto: riprova.")
    ASSETS_DIR.mkdir(exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return data


def read_wav(data: bytes) -> array.array:
    """WAV PCM 16 bit, mono, 16 kHz (il formato di recorder.js) -> campioni float in [-1, 1]."""
    with wave.open(io.BytesIO(data)) as w:
        fmt = (w.getnchannels(), w.getsampwidth(), w.getframerate())
        if fmt != (1, 2, SAMPLE_RATE):
            raise ValueError(f"Atteso WAV mono 16 bit a 16 kHz, ricevuto {fmt}.")
        pcm = array.array("h", w.readframes(w.getnframes()))
    return array.array("f", (s / 32768 for s in pcm))


def join_words(words: list[dict]) -> str:
    text = ""
    for word in words:
        glued = word.get("join") or not text or text.endswith("\n")
        text += word["text"] if glued else " " + word["text"]
    return text.strip()


class TinyASR:
    def __init__(self) -> None:
        config = wasmtime.Config()
        config.cache = True  # la compilazione del wasm avviene solo al primo avvio
        engine = wasmtime.Engine(config)
        self._store = wasmtime.Store(engine)
        linker = wasmtime.Linker(engine)
        linker.define_func(
            "env", "now", wasmtime.FuncType([], [wasmtime.ValType.f64()]), time.perf_counter
        )
        module = wasmtime.Module(engine, asset(WASM))
        self._exports = linker.instantiate(self._store, module).exports(self._store)
        self._memory = self._exports["memory"]
        self._lock = threading.Lock()  # un'istanza wasm non è thread-safe

        asr, vad = gzip.decompress(asset(ASR)), gzip.decompress(asset(VAD))
        self._models = self._create("tinyasr_load", asr, vad)
        self._create("tinyasr_set_para", self._models, gzip.decompress(asset(PARAGRAPHS)))

    def transcribe(self, samples: array.array, lang: str) -> list[dict]:
        """Le parole riconosciute: {"text", "start", "end"}, con "join" se attaccate alla precedente."""
        with self._lock:
            file = self._create("tinyasr_file_new", self._models, lang, BEAM)
            try:
                words = []
                for i in range(0, len(samples), CHUNK):
                    chunk = samples[i : i + CHUNK]
                    ptr, size = self._put(chunk.tobytes())
                    self._call("tinyasr_file_push", file, ptr, len(chunk))
                    self._call("tinyasr_dealloc", ptr, size)
                    words += self._drain(file)
                self._call("tinyasr_file_finish", file)
                return words + self._drain(file)
            finally:
                self._call("tinyasr_file_free", file)

    def _drain(self, file: int) -> list[dict]:
        words = []
        while ptr := self._call("tinyasr_file_next", file):
            words += json.loads(self._string(ptr))
        return words

    def _call(self, name: str, *args: int) -> int:
        return self._exports[name](self._store, *args)

    def _create(self, name: str, *args: int | str | bytes) -> int:
        """Chiama una funzione che termina con (err, err_len) e restituisce 0 in caso di errore."""
        buffers, flat = [], []
        for arg in args:
            if isinstance(arg, int):
                flat.append(arg)
                continue
            buffers.append(self._put(arg.encode() + b"\0" if isinstance(arg, str) else arg))
            flat += buffers[-1] if isinstance(arg, bytes) else buffers[-1][:1]
        buffers.append(self._put(bytes(512)))
        result = self._call(name, *flat, *buffers[-1])
        error = self._string(buffers[-1][0])
        for buffer in buffers:
            self._call("tinyasr_dealloc", *buffer)
        if not result:
            raise RuntimeError(f"{name}: {error or 'errore sconosciuto'}")
        return result

    def _put(self, data: bytes) -> tuple[int, int]:
        ptr = self._call("tinyasr_alloc", len(data)) & 0xFFFFFFFF
        self._memory.write(self._store, data, ptr)
        return ptr, len(data)

    def _string(self, ptr: int) -> str:
        ptr &= 0xFFFFFFFF
        out = b""
        while b"\0" not in out:
            start = ptr + len(out)
            out += self._memory.read(self._store, start, start + 4096)
        return out[: out.index(b"\0")].decode()
