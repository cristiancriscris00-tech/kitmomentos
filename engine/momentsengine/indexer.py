"""Cola de indexado en segundo plano: un vídeo cada vez, con prioridad baja, reanudable."""
from __future__ import annotations

import tempfile
import threading
import traceback
from pathlib import Path
from typing import Callable, Optional

from . import media, transcribe as tr
from .library import Library

Transcriber = Callable[..., "tr.Transcript"]


class Indexer:
    def __init__(self, lib: Library, model: str = "small", model_dir: Optional[str] = None,
                 transcriber: Optional[Transcriber] = None):
        self.lib, self.model, self.model_dir = lib, model, model_dir
        self.transcriber = transcriber or tr.transcribe
        self.wake = threading.Event()
        self.paused = False
        self.current: Optional[dict] = None
        self.live: list[str] = []          # últimas frases: «mientras esperas»
        self._stop = False
        self._t: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._t and self._t.is_alive():
            return
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def kick(self) -> None:
        self.wake.set()

    def stop(self) -> None:
        self._stop = True
        self.wake.set()

    def run_once(self) -> bool:
        """Procesa un vídeo pendiente. Devuelve False si no había nada."""
        row = self.lib.next_pending()
        if row is None:
            return False
        mid = row["id"]
        self.current = {"id": mid, "name": row["name"]}
        self.live = []
        try:
            dur = media.duration(row["path"])
            with tempfile.TemporaryDirectory(prefix="kitmom_") as td:
                wav = media.to_16k_mono(row["path"], Path(td) / "a.wav")
                tr.set_live(self._on_live)
                t = self.transcriber(wav, model=self.model, model_dir=self.model_dir,
                                     progress=lambda p: self.lib.set_progress(mid, p))
            segs = [{"start": s.start, "end": s.end, "text": s.text} for s in t.segments]
            self.lib.finish(mid, t.language, dur or t.duration, segs)
        except Exception as e:  # noqa: BLE001
            msg = str(e) or e.__class__.__name__
            if not isinstance(e, (media.MediaError, RuntimeError)):
                traceback.print_exc()
            self.lib.fail(mid, msg)
        finally:
            tr.set_live(None)
            self.current = None
        return True

    def _on_live(self, text: str) -> None:
        self.live = (self.live + [text])[-8:]

    def _loop(self) -> None:
        try:
            import os
            os.nice(10)
        except Exception:  # noqa: BLE001 - en Windows no existe
            pass
        while not self._stop:
            if self.paused or not self.run_once():
                self.wake.wait(2.0)
                self.wake.clear()
