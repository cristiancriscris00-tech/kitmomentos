"""Conector de IA mínimo (MCP por stdio, sin dependencias): buscar_frase y listar_biblioteca."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .library import Library
from .text import ts_clock

TOOLS = [
    {"name": "kitmomentos_search", "description": "Busca una frase en todos los vídeos de la biblioteca de KitMomentos.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}},
                     "required": ["query"]}},
    {"name": "kitmomentos_list", "description": "Lista los vídeos indexados y su estado.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def _lib() -> Library:
    return Library(Path(os.environ.get("KITMOMENTOS_DATA") or Path.home() / ".kitmomentos") / "kitmomentos.db")


def call(name: str, args: dict, lib: Library) -> str:
    if name == "kitmomentos_search":
        hits = lib.search(args.get("query", ""), limit=int(args.get("limit", 20)))
        return "\n".join(f"{h['name']} [{ts_clock(h['start'])}] {h['text']}" for h in hits) or "Sin resultados"
    if name == "kitmomentos_list":
        return "\n".join(f"{m['name']} · {m['status']}" for m in lib.list_media()) or "Biblioteca vacía"
    raise ValueError("herramienta desconocida")


def main_stdio() -> None:
    lib = _lib()
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        m, rid = req.get("method"), req.get("id")
        if rid is None:
            continue
        if m == "initialize":
            res = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                   "serverInfo": {"name": "kitmomentos", "version": "0.1.0"}}
        elif m == "tools/list":
            res = {"tools": TOOLS}
        elif m == "tools/call":
            p = req.get("params", {})
            try:
                res = {"content": [{"type": "text", "text": call(p.get("name", ""), p.get("arguments") or {}, lib)}]}
            except Exception as e:  # noqa: BLE001
                res = {"content": [{"type": "text", "text": str(e)}], "isError": True}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": res}) + "\n")
        sys.stdout.flush()
