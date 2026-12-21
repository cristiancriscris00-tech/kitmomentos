"""Oportunidades de contenido cruzando vídeos: todo lo que dijiste de un tema, en orden cronológico, y (si hay IA
local conectada) qué declaraciones se contradicen.

Regla de oro: NUNCA se inventa una cita. La IA solo elige números de frase; el texto que se enseña sale siempre,
literal, de la transcripción guardada, con vídeo y minuto. Sin IA conectada se avisa y se da la selección cronológica.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Callable, Optional

from .library import Library
from .text import ts_clock

ChatFn = Callable[[str], str]
NO_AI = ("No hay IA conectada: te enseño todo lo dicho sobre el tema en orden cronológico, sin buscar contradicciones. "
         "Conecta una IA local en Kitora para detectarlas.|No AI connected: here is everything said about the topic in "
         "chronological order, without contradiction checks. Connect a local AI in Kitora to detect them.")


def local_chat() -> Optional[ChatFn]:
    """IA local compatible con la API de OpenAI (LM Studio, Ollama…). Solo 127.0.0.1; None si no responde."""
    base, model = os.environ.get("KITMOMENTOS_AI_URL") or "", os.environ.get("KITMOMENTOS_AI_MODEL") or ""
    if not base:  # la IA local que el usuario eligió en Kitora (ai.json, ruta en KITORA_AI_CONFIG)
        try:
            with open(os.environ.get("KITORA_AI_CONFIG") or "", encoding="utf-8") as f:
                loc = (json.load(f) or {}).get("local") or {}
            base, model = loc.get("url") or "", loc.get("model") or ""
        except (OSError, ValueError):
            return None
    if not base:
        return None
    if not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?(/|$)", base):
        return None                      # nunca se manda una transcripción fuera del ordenador
    model = model or "local"

    def chat(prompt: str) -> str:
        req = urllib.request.Request(base.rstrip("/") + "/chat/completions", method="POST",
                                     headers={"Content-Type": "application/json"},
                                     data=json.dumps({"model": model, "temperature": 0,
                                                      "messages": [{"role": "user", "content": prompt}]}).encode())
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)["choices"][0]["message"]["content"]
    return chat


def _prompt(topic: str, items: list[dict]) -> str:
    lines = "\n".join(f"[{i}] ({it['date']}) {it['text']}" for i, it in enumerate(items))
    return ("Estas son frases literales de varios vídeos del mismo autor sobre el tema «%s».\n"
            "Encuentra parejas que se CONTRADIGAN entre sí (afirman cosas incompatibles). No inventes nada ni reescribas "
            "frases. Responde SOLO con JSON: [{\"a\": n, \"b\": m, \"motivo\": \"una frase breve\"}] usando los números "
            "entre corchetes. Si no hay contradicciones, responde [].\n\n%s" % (topic, lines))


def parse_pairs(raw: str, n: int) -> list[dict]:
    m = re.search(r"\[.*\]", raw, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return []
    out, seen = [], set()
    for d in data if isinstance(data, list) else []:
        try:
            a, b = int(d["a"]), int(d["b"])
        except (KeyError, TypeError, ValueError):
            continue
        if a == b or not (0 <= a < n and 0 <= b < n) or (min(a, b), max(a, b)) in seen:
            continue                      # números inventados o repetidos: se descartan
        seen.add((min(a, b), max(a, b)))
        out.append({"a": min(a, b), "b": max(a, b), "reason": str(d.get("motivo", ""))[:200]})
    return out


def analyze(lib: Library, topic: str, chat: Optional[ChatFn] = None, limit: int = 40) -> dict:
    hits = lib.search(topic, limit=limit, context=0)
    hits.sort(key=lambda h: (h["mtime"], h["media_id"], h["start"]))     # cronológico: fecha del archivo y minuto
    import datetime as dt
    items = [{"source": {"media_id": h["media_id"], "video": h["name"], "path": h["path"], "start": h["start"],
                         "minute": ts_clock(h["start"])},
              "date": dt.date.fromtimestamp(h["mtime"]).isoformat(), "text": h["text"].strip()} for h in hits]
    res: dict = {"topic": topic, "timeline": items, "contradictions": [], "ai": chat is not None}
    if len(items) < 2:
        return res
    if chat is None:
        res["notice"] = NO_AI
        return res
    try:
        pairs = parse_pairs(chat(_prompt(topic, items)), len(items))
    except Exception:  # noqa: BLE001 - la IA local no responde
        res["ai"] = False
        res["notice"] = NO_AI
        return res
    res["contradictions"] = [{"reason": p["reason"], "a": items[p["a"]], "b": items[p["b"]]} for p in pairs]
    return res
