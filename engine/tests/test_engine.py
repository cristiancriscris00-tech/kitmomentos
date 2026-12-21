import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from momentsengine import chapters, indexer, library, media, text
from momentsengine.transcribe import Segment, Transcript


def fake_transcriber(texts_by_name):
    def f(wav, model=None, model_dir=None, progress=None, **_):
        segs = [Segment(i * 5.0, i * 5.0 + 4.0, t) for i, t in enumerate(texts_by_name["x"])]
        if progress:
            progress(1.0)
        return Transcript("es", 20.0, segs)
    return f


def test_normalize_tildes_mayusculas():
    assert text.normalize("¡Ceuta, y la OTÁN!") == "ceuta y la otan"


def test_srt_formato_y_partido():
    srt = text.to_srt([{"start": 0, "end": 2.5, "text": "hola mundo"}, {"start": 3, "end": 3, "text": "  "}])
    assert srt.startswith("1\n00:00:00,000 --> 00:00:02,500\nhola mundo")
    largo = text.to_srt([{"start": 0, "end": 10, "text": "palabra " * 30}])
    assert largo.count("-->") >= 2


def test_ts_srt_horas():
    assert text.ts_srt(3661.5) == "01:01:01,500"


@pytest.fixture
def lib(tmp_path):
    return library.Library(tmp_path / "d" / "k.db")


def _fill(lib, tmp_path, name, frases):
    f = tmp_path / name
    f.write_bytes(b"x")
    lib.add_paths([str(f)])
    mid = [m for m in lib.list_media() if m["name"] == name][0]["id"]
    lib.finish(mid, "es", 100.0, [{"start": i * 5.0, "end": i * 5.0 + 4, "text": t} for i, t in enumerate(frases)])
    return mid


def test_busqueda_entre_varios_videos_sin_tildes(lib, tmp_path):
    a = _fill(lib, tmp_path, "a.mp4", ["Hablamos de Marruecos", "y de Ceuta hoy", "adiós"])
    b = _fill(lib, tmp_path, "b.mp4", ["La OTAN decide", "nada de Ceuta aquí"])
    hits = lib.search("ceuta")
    assert {(h["media_id"], round(h["start"])) for h in hits} == {(a, 5), (b, 5)}
    assert hits[0]["context"]
    assert [h["media_id"] for h in lib.search("otán")] == [b]
    assert lib.search("marru")[0]["media_id"] == a            # prefijo en la última palabra
    assert lib.search('"de ceuta"')[0]["media_id"] == a       # frase exacta
    assert lib.search('"ceuta de"') == []
    assert lib.search("ceuta", media_id=a)[0]["media_id"] == a
    assert lib.search("   ") == []
    assert lib.search('ceuta" OR *') is not None              # no rompe con comillas/operadores


def test_reanudar_tras_corte(tmp_path):
    db = tmp_path / "k.db"
    l1 = library.Library(db)
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    l1.add_paths([str(f)])
    assert l1.next_pending()["status"] == "pending"           # pasa a 'working'
    assert l1.stats()["working"] == 1
    l2 = library.Library(db)                                  # «reabrir Kitora»
    assert l2.stats()["pending"] == 1 and l2.stats()["working"] == 0


def test_no_duplica_y_detecta_cambios(lib, tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    assert lib.add_paths([str(tmp_path)])["added"] == 1
    assert lib.add_paths([str(tmp_path)])["skipped"] == 1
    f.write_bytes(b"xxxx")
    assert lib.add_paths([str(tmp_path)])["changed"] == 1


def test_ignora_no_media(lib, tmp_path):
    (tmp_path / "notas.txt").write_text("hola")
    assert lib.add_paths([str(tmp_path)])["found"] == 0


def test_indexador_con_whisper_simulado(lib, tmp_path, monkeypatch):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    lib.add_paths([str(f)])
    monkeypatch.setattr(media, "duration", lambda p: 20.0)
    monkeypatch.setattr(media, "to_16k_mono", lambda s, d: Path(d))
    ix = indexer.Indexer(lib, transcriber=fake_transcriber({"x": ["primera frase larga de prueba", "segunda frase"]}))
    assert ix.run_once() is True and ix.run_once() is False
    assert lib.stats()["done"] == 1
    assert lib.search("segunda")[0]["text"] == "segunda frase"


def test_indexador_error_claro(lib, tmp_path, monkeypatch):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    lib.add_paths([str(f)])
    def boom(p):
        raise media.MediaError("No se puede leer este archivo.|Cannot read this file.")
    monkeypatch.setattr(media, "duration", boom)
    indexer.Indexer(lib, transcriber=None).run_once()
    assert lib.stats()["error"] == 1
    assert lib.retry_errors() == 1


def test_capitulos_y_resumen():
    segs = []
    t = 0.0
    for tema in (["motor coche aceite gasolina cilindros motor"], ["receta tomate cebolla sartén aceite tomate"]):
        for _ in range(40):
            segs.append({"start": t, "end": t + 4, "text": f"hoy hablamos del {tema[0]} y mas cosas"})
            t += 5
    cap = chapters.chapters(segs, min_len=60)
    assert len(cap) >= 2 and cap[0]["start"] == 0
    assert 1 <= len(chapters.summary(segs)) <= 5
    assert chapters.chapters([]) == []


def test_api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from momentsengine import server
    server.init(str(tmp_path / "data"), transcriber=lambda *a, **k: Transcript("es", 1, []))
    server._idx.stop()
    c = TestClient(server.app, base_url="http://127.0.0.1")
    h = {"X-Kitmomentos-Token": server.TOKEN}
    assert c.get("/library").status_code == 401
    assert c.get("/health").json()["ok"]
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    assert c.post("/add", json={"paths": [str(tmp_path / "nada")]}, headers=h).status_code == 400
    assert c.post("/add", json={"paths": [str(f)]}, headers=h).json()["added"] == 1
    mid = c.get("/library", headers=h).json()["media"][0]["id"]
    server.lib().finish(mid, "es", 9.0, [{"start": 0, "end": 3, "text": "hola Ceuta"}])
    assert c.get("/search", params={"q": "ceuta"}, headers=h).json()["hits"][0]["text"] == "hola Ceuta"
    assert "hola Ceuta" in c.get(f"/export/{mid}.srt", headers=h).text
    assert c.post(f"/export/{mid}/save", headers=h).json()["path"].endswith("v.srt")
    assert (tmp_path / "v.srt").exists()
    assert c.post("/remove/%d" % mid, headers=h).json()["ok"] and f.exists()   # no borra el original


def test_mcp(lib, tmp_path):
    from momentsengine import mcp_tools
    _fill(lib, tmp_path, "a.mp4", ["hola Ceuta"])
    assert "a.mp4 [0:00] hola Ceuta" in mcp_tools.call("kitmomentos_search", {"query": "ceuta"}, lib)


def _two(lib, tmp_path):
    import os
    a = _fill(lib, tmp_path, "a.mp4", ["La OTAN es buena idea para España hoy", "otra cosa"])
    b = _fill(lib, tmp_path, "b.mp4", ["Salir de la OTAN es lo mejor", "adiós"])
    os.utime(tmp_path / "a.mp4", (1_600_000_000, 1_600_000_000))
    os.utime(tmp_path / "b.mp4", (1_700_000_000, 1_700_000_000))
    lib.db.execute("UPDATE media SET mtime=1600000000 WHERE id=?", (a,))
    lib.db.execute("UPDATE media SET mtime=1700000000 WHERE id=?", (b,))
    lib.db.commit()


def test_tema_cronologico_sin_ia(lib, tmp_path):
    from momentsengine import topics
    _two(lib, tmp_path)
    r = topics.analyze(lib, "otan", chat=None)
    assert [i["source"]["video"] for i in r["timeline"]] == ["a.mp4", "b.mp4"]
    assert r["timeline"][0]["source"]["minute"] == "0:00" and r["contradictions"] == [] and "IA" in r["notice"]


def test_contradicciones_solo_citas_literales(lib, tmp_path):
    from momentsengine import topics
    _two(lib, tmp_path)
    # la IA intenta colar una cita inventada y un número que no existe: solo cuenta lo que sale de la transcripción
    fake = lambda p: '[{"a":0,"b":1,"motivo":"cambia de opinión"},{"a":0,"b":9,"motivo":"x"},{"a":1,"b":1}] "Cita inventada"'
    r = topics.analyze(lib, "otan", chat=fake)
    assert len(r["contradictions"]) == 1
    c = r["contradictions"][0]
    assert c["a"]["text"] == "La OTAN es buena idea para España hoy" and c["b"]["text"] == "Salir de la OTAN es lo mejor"
    assert "inventada" not in str(r)
    assert topics.analyze(lib, "otan", chat=lambda p: 1 / 0)["ai"] is False


def test_ia_solo_local(monkeypatch):
    from momentsengine import topics
    monkeypatch.setenv("KITMOMENTOS_AI_URL", "https://api.ejemplo.com/v1")
    assert topics.local_chat() is None
    monkeypatch.setenv("KITMOMENTOS_AI_URL", "http://127.0.0.1:1234/v1")
    assert topics.local_chat() is not None


def test_ia_de_kitora_ai_json(tmp_path, monkeypatch):
    from momentsengine import topics
    monkeypatch.delenv("KITMOMENTOS_AI_URL", raising=False)
    monkeypatch.delenv("KITORA_AI_CONFIG", raising=False)
    assert topics.local_chat() is None
    cfg = tmp_path / "ai.json"
    cfg.write_text('{"local": {"url": "http://127.0.0.1:1234/v1", "model": "m"}}')
    monkeypatch.setenv("KITORA_AI_CONFIG", str(cfg))
    assert topics.local_chat() is not None
    cfg.write_text('{"local": null}')
    assert topics.local_chat() is None
