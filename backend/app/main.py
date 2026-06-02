"""FastAPI-App: Upload, SSE-Streaming der Pipeline, Datei-Serving, Frontend.

Endpunkte:
  POST /api/upload         -> Datei speichern, Token zurueck
  GET  /api/stream/{token} -> Server-Sent Events der Pipeline
  GET  /api/files/{token}/{name} -> Original/Render/Assets
  GET  /api/health         -> Status + verfuegbare Provider
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from sse_starlette.sse import EventSourceResponse

from .config import CONFIG
from .pipeline import orchestrator

app = FastAPI(title="Sensorium", version="0.5.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

ACCEPTED_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tiff", ".tif",
                ".bmp", ".heic", ".heif", ".gif",
                ".pptx", ".docx", ".xlsx",
                ".txt", ".md", ".markdown", ".csv", ".tsv", ".html", ".htm",
                ".rtf", ".odt", ".ods", ".odp", ".epub", ".eml", ".msg",
                ".json", ".xml"}

os.makedirs(CONFIG.work_dir, exist_ok=True)


@app.get("/api/health")
async def health():
    from .pipeline.vlm import make_provider
    prov = make_provider(CONFIG.vlm_provider, model_id=CONFIG.vlm_model_id,
                         device=CONFIG.vlm_device)
    ocr_ready = False
    try:
        import paddleocr  # noqa: F401
        ocr_ready = True
    except Exception:
        ocr_ready = False
    ppstructure_ready = False
    try:
        import paddlex.inference.pipelines  # noqa: F401
        from paddleocr import PPStructureV3  # noqa: F401
        ppstructure_ready = ocr_ready
    except Exception:
        ppstructure_ready = False
    entity_ready = (CONFIG.entity_provider == "heuristic"
                    or (CONFIG.entity_provider == "openai" and bool(CONFIG.openai_api_key)))
    return {
        "status": "ok",
        "raster_engine": CONFIG.raster_engine,
        "ppstructure_ready": ppstructure_ready,
        "entity_provider": CONFIG.entity_provider,
        "entity_ready": entity_ready,
        "vlm_provider": CONFIG.vlm_provider,
        "vlm_available": prov.available(),
        "ocr_ready": ocr_ready,
        "diff_enabled": CONFIG.enable_diff,
        "accept_ssim": CONFIG.accept_ssim,
    }


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ACCEPTED_EXT:
        raise HTTPException(400, f"Format {ext or '?'} nicht unterstuetzt.")
    token = secrets.token_hex(8)
    job_dir = os.path.join(CONFIG.work_dir, token)
    os.makedirs(job_dir, exist_ok=True)
    dest = os.path.join(job_dir, f"input{ext}")
    data = await file.read()
    with open(dest, "wb") as f:
        f.write(data)
    return {"token": token, "filename": file.filename, "size": len(data)}


@app.post("/api/crawl")
async def crawl_start(payload: dict):
    """Startet einen Domain-Crawl. Gibt einen Token zurueck; der Fortschritt
    laeuft dann ueber /api/stream/{token} (wie bei einem Datei-Upload)."""
    url = (payload or {}).get("url", "").strip()
    if not url:
        raise HTTPException(400, "url erforderlich.")
    max_pages = max(1, min(int((payload or {}).get("max_pages", 15)), 60))
    token = secrets.token_hex(8)
    job_dir = os.path.join(CONFIG.work_dir, token)
    os.makedirs(job_dir, exist_ok=True)
    with open(os.path.join(job_dir, "crawl.json"), "w", encoding="utf-8") as f:
        json.dump({"url": url, "max_pages": max_pages}, f)
    return {"token": token, "url": url, "max_pages": max_pages}


@app.post("/api/extract")
async def extract(file: UploadFile = File(...), chunks: bool = True):
    """Synchrone Maschinen-Schnittstelle: Datei rein -> ein strukturiertes
    JSON-Bundle (Seiten mit Markdown+Entitaeten, aggregierter Katalog, optional
    RAG-Chunks). Fuer RAG/Scraping/Chatbot-Integration. Hinweis: blockiert bis
    fertig -- fuer sehr grosse PDFs eher /api/stream nutzen.
    """
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ACCEPTED_EXT:
        raise HTTPException(400, f"Format {ext or '?'} nicht unterstuetzt.")
    token = secrets.token_hex(8)
    job_dir = os.path.join(CONFIG.work_dir, token)
    os.makedirs(job_dir, exist_ok=True)
    dest = os.path.join(job_dir, f"input{ext}")
    data = await file.read()
    with open(dest, "wb") as f:
        f.write(data)

    loop = asyncio.get_event_loop()
    bundle = await loop.run_in_executor(
        None, orchestrator.run_to_bundle, dest, token, CONFIG)
    bundle["filename"] = file.filename
    bundle["token"] = token
    if chunks:
        from .pipeline import rag
        bundle["chunks"] = rag.to_chunks(bundle)
    return bundle


@app.get("/api/stream/{token}")
async def stream(token: str):
    job_dir = os.path.join(CONFIG.work_dir, token)
    if not os.path.isdir(job_dir):
        raise HTTPException(404, "Unbekannter Token.")
    crawl_path = os.path.join(job_dir, "crawl.json")
    inputs = [p for p in os.listdir(job_dir) if p.startswith("input")]
    if not inputs and not os.path.isfile(crawl_path):
        raise HTTPException(404, "Keine Eingabe (Datei oder Crawl).")
    file_path = os.path.join(job_dir, inputs[0]) if inputs else ""

    async def event_gen():
        loop = asyncio.get_event_loop()
        q: asyncio.Queue = asyncio.Queue()
        SENTINEL = object()

        def produce():
            collected = []
            try:
                if os.path.isfile(crawl_path):
                    with open(crawl_path, encoding="utf-8") as cf:
                        req = json.load(cf)
                    gen = orchestrator.run_crawl(req["url"], token, CONFIG,
                                                 max_pages=req.get("max_pages", 15))
                else:
                    gen = orchestrator.run(file_path, token, CONFIG)
                for ev in gen:
                    collected.append(ev)
                    loop.call_soon_threadsafe(q.put_nowait, ev)
            except Exception as exc:  # pragma: no cover
                loop.call_soon_threadsafe(
                    q.put_nowait, {"type": "error", "message": str(exc)})
            finally:
                # Bundle + RAG-Chunks persistieren -> fuer den Chat verfuegbar.
                try:
                    bundle = orchestrator.bundle_from_events(collected)
                    from .pipeline import rag
                    bundle["chunks"] = rag.to_chunks(bundle)
                    with open(os.path.join(job_dir, "bundle.json"), "w",
                              encoding="utf-8") as bf:
                        json.dump(bundle, bf, ensure_ascii=False)
                except Exception:
                    pass
                loop.call_soon_threadsafe(q.put_nowait, SENTINEL)

        # Pipeline (blockierend) in Thread; Events ueber Queue streamen.
        fut = loop.run_in_executor(None, produce)
        while True:
            ev = await q.get()
            if ev is SENTINEL:
                break
            yield {"event": "message", "data": json.dumps(ev, ensure_ascii=False)}
        await fut

    return EventSourceResponse(event_gen())


_CHAT_INDEX: dict = {}   # token -> ChatIndex (Embeddings gecacht)


@app.post("/api/chat")
async def chat(payload: dict):
    """Frage zum verarbeiteten Dokument -> Antwort mit Seiten-Zitat.

    Hybrid-Retrieval (Vektor ueber Chunks + Katalog-Tabelle). Baut den Index
    beim ersten Aufruf (Embeddings) und cacht ihn pro Token.
    """
    token = (payload or {}).get("token", "")
    question = (payload or {}).get("question", "").strip()
    if not token or not question:
        raise HTTPException(400, "token und question erforderlich.")
    if not CONFIG.openai_api_key:
        raise HTTPException(400, "Kein OpenAI-Key konfiguriert (.env).")
    bundle_path = os.path.join(CONFIG.work_dir, token, "bundle.json")
    if not os.path.isfile(bundle_path):
        raise HTTPException(404, "Kein verarbeitetes Dokument (Bundle fehlt).")

    loop = asyncio.get_event_loop()

    def work():
        from .pipeline.chat import ChatIndex
        idx = _CHAT_INDEX.get(token)
        if idx is None:
            with open(bundle_path, encoding="utf-8") as f:
                bundle = json.load(f)
            idx = ChatIndex(bundle, CONFIG.openai_api_key)
            _CHAT_INDEX[token] = idx
        return idx.answer(question, model=CONFIG.openai_model)

    return await loop.run_in_executor(None, work)


@app.get("/api/files/{token}/{name:path}")
async def files(token: str, name: str):
    base = os.path.realpath(os.path.join(CONFIG.work_dir, token))
    target = os.path.realpath(os.path.join(base, name))
    if not target.startswith(base) or not os.path.isfile(target):
        raise HTTPException(404, "Datei nicht gefunden.")
    return FileResponse(target)


# --- Gebautes Frontend ausliefern (falls vorhanden) ------------------------
_STATIC = Path(__file__).parent / "static"
if (_STATIC / "index.html").exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=str(_STATIC), html=True), name="static")
else:
    @app.get("/", response_class=HTMLResponse)
    async def root():
        return (
            "<h1>Sensorium Backend</h1>"
            "<p>Backend laeuft. Frontend im Dev-Modus unter "
            "<a href='http://localhost:5173'>http://localhost:5173</a> "
            "starten (npm run dev) oder bauen (npm run build).</p>"
            "<p><a href='/api/health'>/api/health</a></p>"
        )
