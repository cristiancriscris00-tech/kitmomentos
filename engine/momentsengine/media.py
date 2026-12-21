"""FFmpeg: duración y audio a 16 kHz mono para Whisper."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma", ".aif", ".aiff", ".webm"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".flv", ".ts", ".mts"}
_NOWIN = 0x08000000 if hasattr(subprocess, "STARTUPINFO") else 0


class MediaError(RuntimeError):
    pass


def _bin(name: str) -> str:
    p = shutil.which(name)
    if not p:
        raise MediaError(f"No se encuentra '{name}'. Reinstala KitMomentos.|'{name}' not found. Reinstall KitMomentos.")
    return p


def duration(path: str | Path) -> float:
    r = subprocess.run([_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True, creationflags=_NOWIN, encoding="utf-8", errors="replace")
    try:
        return float(json.loads(r.stdout)["format"]["duration"])
    except Exception as e:  # noqa: BLE001
        raise MediaError("No se puede leer este archivo.|Cannot read this file.") from e


def to_16k_mono(src: str | Path, dst: str | Path) -> Path:
    r = subprocess.run([_bin("ffmpeg"), "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
                        "-c:a", "pcm_s16le", str(dst)], capture_output=True, text=True, creationflags=_NOWIN,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise MediaError("No hay audio que transcribir en este archivo.|There is no audio to transcribe in this file.")
    return Path(dst)


def is_media(p: Path) -> bool:
    return p.suffix.lower() in AUDIO_EXT | VIDEO_EXT
