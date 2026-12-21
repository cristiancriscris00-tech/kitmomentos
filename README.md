# 🔎 KitMomentos

**Todos tus vídeos, buscables. Gratis, en tu ordenador.** · **All your videos, searchable. Free, on your computer.**

Añades una carpeta con tus vídeos y pódcast; KitMomentos los transcribe en segundo plano y te deja buscar una frase en
todos a la vez. Te dice **qué vídeo, qué minuto y qué frase**. Sin créditos, sin límites de horas, sin subir nada a la nube.

> ¿Solo quieres usarlo? Descarga **Kitora** y abre KitMomentos desde el menú lateral: **https://kitora.website/kitmomentos.html**
> Just want to use it? Get **Kitora** and open KitMomentos from the side menu: **https://kitora.website/kitmomentos.html**

## Qué hace / What it does

- 🔎 **Búsqueda entre todos tus vídeos**: vídeo + minuto + frase. Ignora tildes y mayúsculas; con comillas, frase exacta.
- 📝 **Transcripción local** (faster-whisper, solo CPU) y **subtítulos SRT / texto** junto a cada vídeo.
- 🗂️ **Capítulos e ideas clave** automáticos (un punto de partida, no un texto acabado).
- 🧭 **Un tema en varios vídeos**: reúne en orden cronológico todo lo que dijiste de un tema, cada frase con su fuente.
  Con una IA **local** conectada, además señala declaraciones que parecen contradecirse. La IA solo elige números de frase:
  **las citas salen siempre literales de la transcripción**, nunca las escribe ella.
- ➡️ **«Enviar a…»** otros programas de Kitora (cuando los tienes instalados).
- 🔌 **Conector de IA** (MCP por stdio): `kitmomentos_search` y `kitmomentos_list`.
- 🔒 **Privado**: tus vídeos y transcripciones no salen de tu ordenador. La IA, si la usas, es solo local (127.0.0.1).

## Estado honesto / Honest status

Versión 0.1. Probada con voz real en Linux; Windows compilado pero poco probado.
Indexar muchas horas de vídeo **tarda horas** en un ordenador normal (trabaja en segundo plano y se reanuda).
La primera vez descarga el modelo de transcripción (~500 MB). Si la voz es poco clara, algunas palabras se entenderán mal
y no se encontrarán. El buscador de contradicciones depende de tu IA local y puede fallar: comprueba siempre el vídeo original.

Requisitos mínimos: Linux o Windows 10/11 de 64 bits, 4 núcleos, 8 GB de RAM, 3 GB de disco. Sin tarjeta gráfica.

## Para desarrolladores / For developers

Este repositorio contiene el **motor** (Python) y la **pantalla** (HTML/JS). La pantalla habla con el motor a través del
puente de Kitora, por lo que funciona dentro de Kitora; el motor se puede usar por su cuenta.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r engine/requirements.txt pytest httpx
cd engine && python -m pytest -q tests          # pruebas (la transcripción se simula)

# motor suelto (necesita ffmpeg y ffprobe en el PATH)
KITMOMENTOS_TOKEN=secreto KITMOMENTOS_DATA=./datos python -m momentsengine.server --port 8770
curl -H "X-Kitmomentos-Token: secreto" "http://127.0.0.1:8770/search?q=mi+frase"
```

Rutas principales: `POST /add` (carpetas o archivos), `GET /library`, `GET /search?q=`, `GET /topic?q=`,
`GET /media/{id}`, `GET /export/{id}.srt`. Solo escucha en `127.0.0.1` y pide el token en cada llamada.
IA local opcional para `/topic`: `KITMOMENTOS_AI_URL=http://127.0.0.1:1234/v1` (y `KITMOMENTOS_AI_MODEL`).

## Licencia / License

Código bajo licencia **MIT** (ver [LICENSE](LICENSE)); componentes de terceros en [NOTICE.md](NOTICE.md).
«Kitora», su logotipo y su estilo visual no están incluidos en la licencia.

---
KitMomentos es el programa gratuito de [Kitora](https://kitora.website/): una colección de programas para creadores que
funcionan en tu ordenador, con pago único y sin suscripciones. Soporte: soporte@kitora.email
