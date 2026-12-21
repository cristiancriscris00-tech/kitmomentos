"""Capítulos y resumen sin IA externa: cortes por pausas largas y cambio de vocabulario; frases clave extractivas."""
from __future__ import annotations

import math
import re
from collections import Counter

from .text import normalize

STOP = set("""a al algo ante aqui asi aun bien con como cual cuando de del desde donde el ella ellos en entre era eran es esa ese eso esta
este esto estoy fue ha han hay la las le les lo los me mi mis muy ni no nos o para pero por porque que se si sin sobre su sus te tu un una
uno unos y ya the a an and are as at be but by for from has have he i in is it its of on or that the this to was we were with you your
yo vamos va voy vas ser son soy tiene tienen tengo todo todos todas pues entonces vale bueno""".split())


def _tokens(text: str) -> list[str]:
    return [w for w in normalize(text).split() if len(w) > 2 and w not in STOP]


def chapters(segments: list[dict], min_len: float = 120.0, max_chapters: int = 20) -> list[dict]:
    """Devuelve [{start, title}]. Un corte cuando pasan `min_len` s y el vocabulario de la ventana siguiente cambia mucho."""
    if not segments:
        return []
    dur = segments[-1]["end"]
    if dur < min_len * 1.5:
        return [{"start": 0.0, "title": _title(segments)}]
    # palabras que salen en muchas frases (muletillas del propio vídeo) no indican cambio de tema
    df = Counter(w for sg in segments for w in set(_tokens(sg["text"])))
    common_words = {w for w, n in df.items() if n > 0.6 * len(segments)}
    cuts = [0]
    win = 6
    for i in range(win, len(segments) - win):
        if segments[i]["start"] - segments[cuts[-1]]["start"] < min_len:
            continue
        a = Counter(w for s in segments[i - win:i] for w in _tokens(s["text"]) if w not in common_words)
        b = Counter(w for s in segments[i:i + win] for w in _tokens(s["text"]) if w not in common_words)
        if not a or not b:
            continue
        common = sum((a & b).values())
        sim = common / max(1, min(sum(a.values()), sum(b.values())))
        gap = segments[i]["start"] - segments[i - 1]["end"]
        if sim < 0.15 or (gap > 2.0 and sim < 0.3):
            cuts.append(i)
    if len(cuts) > max_chapters:  # quedarse con los cortes más repartidos
        step = len(cuts) / max_chapters
        cuts = [cuts[int(k * step)] for k in range(max_chapters)]
    out = []
    for k, c in enumerate(cuts):
        end_i = cuts[k + 1] if k + 1 < len(cuts) else len(segments)
        out.append({"start": float(segments[c]["start"]), "title": _title(segments[c:end_i])})
    return out


def _title(segs: list[dict]) -> str:
    c = Counter(w for s in segs for w in _tokens(s["text"]))
    top = [w for w, _ in c.most_common(3)]
    return " · ".join(top) if top else "…"


def summary(segments: list[dict], n: int = 5) -> list[dict]:
    """Las n frases más representativas (puntuación por frecuencia de palabras), en orden del vídeo."""
    sents = [s for s in segments if len(s["text"].split()) >= 6]
    if not sents:
        return []
    freq = Counter(w for s in sents for w in _tokens(s["text"]))
    scored = []
    for i, s in enumerate(sents):
        t = _tokens(s["text"])
        if not t:
            continue
        sc = sum(freq[w] for w in t) / math.sqrt(len(t))
        scored.append((sc, i))
    best = sorted(sorted(scored, reverse=True)[:n], key=lambda x: x[1])
    return [{"start": float(sents[i]["start"]), "text": sents[i]["text"].strip()} for _, i in best]
