"""Transcripción local con faster-whisper: frases con marcas de tiempo por palabra."""
from __future__ import annotations

import threading
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

# Frases recién transcritas, para enseñarlas mientras el usuario espera. Es por hilo: cada trabajo ve las suyas.
_live = threading.local()


def set_live(callback: Optional[Callable[[str], None]]) -> None:
    _live.callback = callback


def _announce(text: str) -> None:
    cb = getattr(_live, "callback", None)
    if cb and text:
        try:
            cb(text)
        except Exception:  # noqa: BLE001 - la vista previa nunca debe romper la transcripción
            pass


@dataclass
class Word:
    text: str
    start: float
    end: float
    prob: float = 1.0


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


@dataclass
class Transcript:
    language: str
    duration: float
    segments: list[Segment]


def read_wav(path: str | Path):
    """Lee un WAV PCM de 16 bits, mono y a 16 kHz (lo prepara media.to_16k_mono) y lo devuelve como floats en [-1, 1]."""
    import numpy as np

    with wave.open(str(path), "rb") as wf:
        if wf.getframerate() != 16000 or wf.getnchannels() != 1 or wf.getsampwidth() != 2:
            raise ValueError("Se espera audio mono de 16 bits a 16 kHz|Expected 16-bit mono audio at 16 kHz")
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _load_model(name: str, model_dir: Optional[str]):
    from faster_whisper import WhisperModel

    kwargs = dict(device="cpu", compute_type="int8", download_root=model_dir)
    try:
        return WhisperModel(name, local_files_only=True, **kwargs)   # ya descargado: no hace falta internet
    except Exception:  # noqa: BLE001 - todavía no está descargado
        try:
            return WhisperModel(name, **kwargs)
        except Exception as e:  # noqa: BLE001
            text = str(e).lower()
            if any(k in text for k in ("connect", "resolve", "forbidden", "network", "offline")):
                raise RuntimeError("Hace falta internet la primera vez para descargar el modelo de transcripción "
                                   "(unos 500 MB).|You need internet once to download the transcription model "
                                   "(about 500 MB).") from e
            raise


def transcribe(
    audio_path: str | Path,
    model: str = "small",
    language: Optional[str] = None,
    progress: Optional[Callable[[float], None]] = None,
    model_dir: Optional[str] = None,
    **_ignored,
) -> Transcript:
    """Transcribe un WAV mono a 16 kHz. `model` es un nombre de Whisper (small, medium…) o una ruta local."""
    whisper = _load_model(model, model_dir)
    stream, info = whisper.transcribe(
        read_wav(audio_path), language=language, word_timestamps=True, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400}, condition_on_previous_text=False)
    segments: list[Segment] = []
    for s in stream:
        text = s.text.strip()
        words = [Word(w.word.strip(), round(w.start, 3), round(w.end, 3), round(w.probability, 3))
                 for w in (s.words or []) if w.word.strip()]
        segments.append(Segment(round(s.start, 3), round(s.end, 3), text, words))
        _announce(text)
        if progress and info.duration:
            progress(min(1.0, s.end / info.duration))
    return Transcript(info.language, float(info.duration), segments)
