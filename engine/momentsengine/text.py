"""Normalización de texto para buscar (sin tildes ni mayúsculas) y formato SRT/TXT."""
from __future__ import annotations

import re
import unicodedata


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s)).strip()


def fts_query(q: str) -> str:
    """Convierte lo que escribe el usuario en una consulta FTS5 segura: todas las palabras, la última como prefijo.
    Entre comillas se busca la frase exacta."""
    q = q.strip()
    if len(q) > 1 and q[0] == '"' and q[-1] == '"':
        words = normalize(q).split()
        return '"' + " ".join(words) + '"' if words else ""
    words = normalize(q).split()
    if not words:
        return ""
    parts = [f'"{w}"' for w in words[:-1]] + [f'"{words[-1]}"*']
    return " ".join(parts)


def ts_srt(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def ts_clock(t: float) -> str:
    t = int(t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def to_srt(segments: list[dict], max_chars: int = 84) -> str:
    out, n = [], 1
    for s in segments:
        text = s["text"].strip()
        if not text:
            continue
        start, end = float(s["start"]), float(s["end"])
        if end <= start:
            end = start + 0.5
        # partir frases largas en trozos legibles, repartiendo el tiempo según los caracteres
        chunks, cur = [], ""
        for w in text.split():
            if cur and len(cur) + 1 + len(w) > max_chars:
                chunks.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
        if cur:
            chunks.append(cur)
        total = sum(len(c) for c in chunks) or 1
        t = start
        for c in chunks:
            d = (end - start) * len(c) / total
            out.append(f"{n}\n{ts_srt(t)} --> {ts_srt(t + d)}\n{c}\n")
            n += 1
            t += d
    return "\n".join(out)


def to_txt(segments: list[dict]) -> str:
    return "\n".join(f"[{ts_clock(s['start'])}] {s['text'].strip()}" for s in segments if s["text"].strip())
