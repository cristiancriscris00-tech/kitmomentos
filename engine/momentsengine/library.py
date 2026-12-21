"""Biblioteca local: SQLite + FTS5. Todo queda en el ordenador del usuario."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

from . import chapters as ch
from .media import is_media
from .text import fts_query, normalize

SCHEMA = """
CREATE TABLE IF NOT EXISTS media(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, name TEXT, folder TEXT, duration REAL DEFAULT 0,
  size INTEGER DEFAULT 0, mtime REAL DEFAULT 0, status TEXT DEFAULT 'pending', error TEXT, language TEXT,
  progress REAL DEFAULT 0, added REAL, indexed REAL, chapters TEXT, summary TEXT);
CREATE TABLE IF NOT EXISTS segments(
  id INTEGER PRIMARY KEY, media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
  idx INTEGER, start REAL, end REAL, text TEXT);
CREATE INDEX IF NOT EXISTS seg_media ON segments(media_id, idx);
CREATE VIRTUAL TABLE IF NOT EXISTS seg_fts USING fts5(norm, seg_id UNINDEXED, media_id UNINDEXED, tokenize='unicode61');
"""


class Library:
    def __init__(self, db_path: str | Path):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        # reanudar: lo que se quedó a medias vuelve a la cola
        self.db.execute("UPDATE media SET status='pending', progress=0 WHERE status='working'")
        self.db.commit()

    # --- alta de archivos
    def add_paths(self, paths: list[str], recursive: bool = True) -> dict:
        files: list[Path] = []
        for raw in paths:
            p = Path(raw).expanduser()
            if p.is_dir():
                it = p.rglob("*") if recursive else p.glob("*")
                files += sorted(f for f in it if f.is_file() and is_media(f))
            elif p.is_file() and is_media(p):
                files.append(p)
        added = skipped = changed = 0
        with self.lock:
            for f in files:
                st = f.stat()
                row = self.db.execute("SELECT id,size,mtime FROM media WHERE path=?", (str(f),)).fetchone()
                if row is None:
                    self.db.execute("INSERT INTO media(path,name,folder,size,mtime,added) VALUES(?,?,?,?,?,?)",
                                    (str(f), f.name, str(f.parent), st.st_size, st.st_mtime, time.time()))
                    added += 1
                elif row["size"] != st.st_size or abs(row["mtime"] - st.st_mtime) > 1:
                    self._clear(row["id"])
                    self.db.execute("UPDATE media SET status='pending',size=?,mtime=?,error=NULL,progress=0 WHERE id=?",
                                    (st.st_size, st.st_mtime, row["id"]))
                    changed += 1
                else:
                    skipped += 1
            self.db.commit()
        return {"found": len(files), "added": added, "changed": changed, "skipped": skipped}

    def _clear(self, media_id: int) -> None:
        self.db.execute("DELETE FROM seg_fts WHERE media_id=?", (media_id,))
        self.db.execute("DELETE FROM segments WHERE media_id=?", (media_id,))

    def remove(self, media_id: int) -> None:
        with self.lock:
            self._clear(media_id)
            self.db.execute("DELETE FROM media WHERE id=?", (media_id,))
            self.db.commit()

    # --- cola
    def next_pending(self) -> Optional[sqlite3.Row]:
        with self.lock:
            r = self.db.execute("SELECT * FROM media WHERE status='pending' ORDER BY id LIMIT 1").fetchone()
            if r:
                self.db.execute("UPDATE media SET status='working',progress=0 WHERE id=?", (r["id"],))
                self.db.commit()
            return r

    def set_progress(self, media_id: int, p: float) -> None:
        with self.lock:
            self.db.execute("UPDATE media SET progress=? WHERE id=?", (round(p, 4), media_id))
            self.db.commit()

    def fail(self, media_id: int, msg: str) -> None:
        with self.lock:
            self.db.execute("UPDATE media SET status='error',error=? WHERE id=?", (msg, media_id))
            self.db.commit()

    def retry_errors(self) -> int:
        with self.lock:
            c = self.db.execute("UPDATE media SET status='pending',error=NULL WHERE status='error'").rowcount
            self.db.commit()
            return c

    def finish(self, media_id: int, language: str, duration: float, segments: list[dict]) -> None:
        """Guarda la transcripción entera de una vez (o nada): así un corte nunca deja un vídeo a medias."""
        chap = ch.chapters(segments)
        summ = ch.summary(segments)
        with self.lock:
            self._clear(media_id)
            for i, s in enumerate(segments):
                cur = self.db.execute("INSERT INTO segments(media_id,idx,start,end,text) VALUES(?,?,?,?,?)",
                                      (media_id, i, s["start"], s["end"], s["text"]))
                self.db.execute("INSERT INTO seg_fts(norm,seg_id,media_id) VALUES(?,?,?)",
                                (normalize(s["text"]), cur.lastrowid, media_id))
            self.db.execute("UPDATE media SET status='done',progress=1,language=?,duration=?,indexed=?,chapters=?,summary=?,"
                            "error=NULL WHERE id=?",
                            (language, duration, time.time(), json.dumps(chap, ensure_ascii=False),
                             json.dumps(summ, ensure_ascii=False), media_id))
            self.db.commit()

    # --- consulta
    def list_media(self) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(
                "SELECT id,path,name,folder,duration,status,error,language,progress,indexed FROM media ORDER BY name")]

    def get(self, media_id: int) -> Optional[dict]:
        with self.lock:
            r = self.db.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
            if not r:
                return None
            d = dict(r)
            d["chapters"] = json.loads(d["chapters"] or "[]")
            d["summary"] = json.loads(d["summary"] or "[]")
            return d

    def segments(self, media_id: int) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.db.execute(
                "SELECT idx,start,end,text FROM segments WHERE media_id=? ORDER BY idx", (media_id,))]

    def stats(self) -> dict:
        with self.lock:
            rows = self.db.execute("SELECT status, COUNT(*) n, COALESCE(SUM(duration),0) d FROM media GROUP BY status").fetchall()
            out = {"pending": 0, "working": 0, "done": 0, "error": 0, "seconds_done": 0.0}
            for r in rows:
                out[r["status"]] = r["n"]
                if r["status"] == "done":
                    out["seconds_done"] = r["d"]
            return out

    def search(self, query: str, folder: Optional[str] = None, media_id: Optional[int] = None, limit: int = 50,
               context: int = 1) -> list[dict]:
        q = fts_query(query)
        if not q:
            return []
        sql = ("SELECT s.id seg_id, s.media_id, s.idx, s.start, s.end, s.text, m.name, m.path, m.folder, m.mtime "
               "FROM seg_fts f JOIN segments s ON s.id=f.seg_id JOIN media m ON m.id=s.media_id WHERE seg_fts MATCH ?")
        args: list = [q]
        if folder:
            sql += " AND m.folder LIKE ?"
            args.append(str(folder).rstrip("/\\") + "%")
        if media_id:
            sql += " AND s.media_id=?"
            args.append(media_id)
        sql += " ORDER BY m.name, s.start LIMIT ?"
        args.append(limit)
        with self.lock:
            hits = [dict(r) for r in self.db.execute(sql, args)]
            for h in hits:
                ctx = self.db.execute("SELECT text FROM segments WHERE media_id=? AND idx BETWEEN ? AND ? ORDER BY idx",
                                      (h["media_id"], h["idx"] - context, h["idx"] + context)).fetchall()
                h["context"] = " ".join(c["text"].strip() for c in ctx)
        return hits
