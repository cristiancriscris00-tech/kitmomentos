"""API local del motor de KitMomentos (solo 127.0.0.1).

Arranque: KITMOMENTOS_TOKEN=<secreto> python -m momentsengine.server --port 8770
Todas las rutas piden la cabecera X-Kitmomentos-Token. Errores como "español|english".
"""
from __future__ import annotations

import argparse
import os
import secrets
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from . import __version__
from .indexer import Indexer
from .library import Library
from . import topics
from .text import to_srt, to_txt

TOKEN = os.environ.get("KITMOMENTOS_TOKEN") or secrets.token_urlsafe(24)
app = FastAPI(title="KitMomentos engine", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.add_middleware(CORSMiddleware,
                   allow_origins=["kitmod://localhost", "http://kitmod.localhost", "https://kitmod.localhost"],
                   allow_origin_regex=r"http://(localhost|127\.0\.0\.1):(1421|5173|4173)",
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type", "X-Kitmomentos-Token"])

_lib: Optional[Library] = None
_idx: Optional[Indexer] = None


def init(data_dir: str, models_dir: Optional[str] = None, model: str = "small", transcriber=None) -> None:
    global _lib, _idx
    _lib = Library(Path(data_dir) / "kitmomentos.db")
    _idx = Indexer(_lib, model=model, model_dir=models_dir, transcriber=transcriber)
    _idx.start()


def lib() -> Library:
    if _lib is None:
        init(os.environ.get("KITMOMENTOS_DATA") or str(Path.home() / ".kitmomentos"),
             os.environ.get("KITMOMENTOS_MODELS"))
    return _lib  # type: ignore[return-value]


def idx() -> Indexer:
    lib()
    return _idx  # type: ignore[return-value]


def auth(x_kitmomentos_token: Optional[str] = Header(None)) -> None:
    if not secrets.compare_digest(x_kitmomentos_token or "", TOKEN):
        raise HTTPException(401, "Token no válido|Invalid token")


class PathsIn(BaseModel):
    paths: list[str]
    recursive: bool = True


@app.get("/health")
def health() -> dict:
    return {"ok": True, "version": __version__}


@app.get("/meta", dependencies=[Depends(auth)])
def meta() -> dict:
    return {"name": "KitMomentos", "version": __version__, "free": True,
            "note": "Indexar muchos vídeos puede tardar horas; sigue en segundo plano y se reanuda.|"
                    "Indexing many videos can take hours; it keeps going in the background and resumes."}


@app.get("/library", dependencies=[Depends(auth)])
def library() -> dict:
    i = idx()
    return {"media": lib().list_media(), "stats": lib().stats(), "paused": i.paused,
            "current": i.current, "live": i.live}


@app.post("/add", dependencies=[Depends(auth)])
def add(body: PathsIn) -> dict:
    r = lib().add_paths(body.paths, body.recursive)
    if r["found"] == 0:
        raise HTTPException(400, "No hay vídeos ni audios en esa ruta.|No videos or audio found in that path.")
    idx().kick()
    return r


@app.post("/queue/{action}", dependencies=[Depends(auth)])
def queue(action: str) -> dict:
    i = idx()
    if action == "pause":
        i.paused = True
    elif action == "resume":
        i.paused = False
        i.kick()
    elif action == "retry":
        lib().retry_errors()
        i.kick()
    else:
        raise HTTPException(404, "Acción desconocida|Unknown action")
    return {"paused": i.paused}


@app.post("/remove/{media_id}", dependencies=[Depends(auth)])
def remove(media_id: int) -> dict:
    lib().remove(media_id)   # solo olvida el archivo en la biblioteca; nunca borra el original
    return {"ok": True}


@app.get("/search", dependencies=[Depends(auth)])
def search(q: str, folder: Optional[str] = None, media_id: Optional[int] = None, limit: int = Query(50, le=200)) -> dict:
    return {"hits": lib().search(q, folder, media_id, limit)}


@app.get("/topic", dependencies=[Depends(auth)])
def topic(q: str) -> dict:
    """Todo lo dicho sobre un tema, cronológico y con fuentes; con IA local, además las contradicciones."""
    return topics.analyze(lib(), q, _chat or topics.local_chat())


_chat = None


@app.get("/media/{media_id}", dependencies=[Depends(auth)])
def media_info(media_id: int) -> dict:
    m = lib().get(media_id)
    if not m:
        raise HTTPException(404, "No está en la biblioteca|Not in the library")
    m["segments"] = lib().segments(media_id)
    return m


@app.get("/export/{media_id}.{fmt}", dependencies=[Depends(auth)])
def export(media_id: int, fmt: str) -> PlainTextResponse:
    if fmt not in ("srt", "txt") or not lib().get(media_id):
        raise HTTPException(404, "No encontrado|Not found")
    segs = lib().segments(media_id)
    return PlainTextResponse(to_srt(segs) if fmt == "srt" else to_txt(segs))


@app.post("/export/{media_id}/save", dependencies=[Depends(auth)])
def export_save(media_id: int, fmt: str = "srt") -> dict:
    """Guarda el SRT/TXT junto al vídeo (mismo nombre)."""
    m = lib().get(media_id)
    if not m or fmt not in ("srt", "txt"):
        raise HTTPException(404, "No encontrado|Not found")
    segs = lib().segments(media_id)
    out = Path(m["path"]).with_suffix("." + fmt)
    out.write_text(to_srt(segs) if fmt == "srt" else to_txt(segs), encoding="utf-8")
    return {"path": str(out)}


def main() -> None:
    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args()
    lib()
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
