"""Pipeline-Orchestrierung mit Streaming.

Fuehrt eine hochgeladene Datei durch die benannten Stufen und ``yield``et nach
jeder Stufe ein Event. ``main.py`` serialisiert diese Events als Server-Sent
Events; jede fertige Stufe laesst im Frontend eine Accordion-Sektion aufklappen.

Stufen (wie im Fortschrittsbalken):
  Vorverarbeitung -> Layout-Analyse -> Texterkennung
  -> Struktur-Rekonstruktion -> Render & Diff
"""
from __future__ import annotations

import base64
import os
from typing import Iterator

from ..config import Config
from . import ingest
from .ir import Document, Page, validate
from .emitters import markdown as md_emit, typst as typ_emit
from .emitters import html as html_emit, react as react_emit
from . import path_native, path_raster, diff as diff_mod
from .vlm import make_provider

STAGES = ["Vorverarbeitung", "Layout-Analyse", "Texterkennung",
          "Struktur-Rekonstruktion", "Render & Diff"]


def _ev(**kw) -> dict:
    return kw


def _render_doc(doc, asset_dir: str) -> bytes:
    """Rendert eine (vom Office-Adapter geparste) IR zu PNG -- dient als
    'Original'/Vorschau, da Office-Dateien keine Pixel-Quelle haben."""
    try:
        src = typ_emit.emit(doc, asset_url="assets")
        png = diff_mod.render_typst_to_png(src, asset_dir, doc.page.w)
        if png:
            return png
    except Exception:
        import traceback
        traceback.print_exc()
    # Fallback: weisse Seite in Seitengroesse.
    import io
    from PIL import Image
    im = Image.new("RGB", (max(1, int(doc.page.w)), max(1, int(doc.page.h))), "white")
    b = io.BytesIO(); im.save(b, "PNG")
    return b.getvalue()


def run(file_path: str, token: str, cfg: Config) -> Iterator[dict]:
    """Generator: yieldet Pipeline-Events fuer genau eine hochgeladene Datei."""
    job_dir = os.path.join(cfg.work_dir, token)
    asset_dir = os.path.join(job_dir, "assets")
    os.makedirs(asset_dir, exist_ok=True)

    # --- Klassifizieren --------------------------------------------------
    try:
        jobs = ingest.classify(file_path)
    except Exception as exc:
        yield _ev(type="error", message=f"Klassifizierung fehlgeschlagen: {exc}")
        return

    yield _ev(type="classified", stages=STAGES, jobs=[
        {"path_type": j.path_type, "badge": j.badge, "page_index": j.page_index}
        for j in jobs
    ])

    vlm = make_provider(cfg.vlm_provider, model_id=cfg.vlm_model_id,
                        device=cfg.vlm_device)

    all_entities: list[dict] = []          # Dokument-Ebene: alle Seiten
    for job in jobs:
        pi = job.page_index
        try:
            for ev in _run_page(job, pi, job_dir, asset_dir, token, cfg, vlm):
                # Entities pro Seite einsammeln (mit Seitennummer).
                if ev.get("type") == "section" and ev.get("section") == 4:
                    for e in ev["data"].get("entities", []):
                        all_entities.append({**e, "page": pi + 1})
                yield ev
        except Exception as exc:
            import traceback
            traceback.print_exc()
            yield _ev(type="stage", page=pi, stage="Struktur-Rekonstruktion",
                      status="error", message=str(exc))

    # Dokument-Ebene: Entitaeten aller Seiten zu einem Katalog aggregieren.
    if all_entities:
        from .entities import aggregate
        yield _ev(type="document", data=aggregate(all_entities))

    yield _ev(type="done")


def _short_url(u: str) -> str:
    from urllib.parse import urlparse
    p = urlparse(u)
    path = (p.path or "/").rstrip("/") or "/"
    return path[-40:]


def run_crawl(start_url: str, token: str, cfg, max_pages: int = 20):
    """Crawlt eine Domain und streamt die Pipeline-Events (wie ``run``).

    Jede gecrawlte Seite wird wie eine 'structured'-Seite verarbeitet; am Ende
    werden die Entitaeten aller Seiten zu einem Katalog/Graphen aggregiert.
    """
    job_dir = os.path.join(cfg.work_dir, token)
    asset_dir = os.path.join(job_dir, "assets")
    os.makedirs(asset_dir, exist_ok=True)
    from . import crawl as crawler
    from .ingest import PageJob
    try:
        sites = crawler.crawl(start_url, max_pages=max_pages)
    except Exception as exc:
        yield _ev(type="error", message=f"Crawl fehlgeschlagen: {exc}")
        return
    if not sites:
        yield _ev(type="error",
                  message="Keine Seiten gecrawlt (robots.txt / Erreichbarkeit?).")
        return

    jobs = []
    for i, (u, html) in enumerate(sites):
        fp = os.path.join(job_dir, f"crawl_{i}.html")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(html)
        jobs.append(PageJob(path_type="structured", page_index=i, doc_index=0,
                            src_path=fp, badge=_short_url(u)))

    yield _ev(type="classified", stages=STAGES, jobs=[
        {"path_type": j.path_type, "badge": j.badge, "page_index": j.page_index}
        for j in jobs])

    vlm = make_provider(cfg.vlm_provider, model_id=cfg.vlm_model_id,
                        device=cfg.vlm_device)
    all_entities: list[dict] = []
    for job in jobs:
        pi = job.page_index
        try:
            for ev in _run_page(job, pi, job_dir, asset_dir, token, cfg, vlm):
                if ev.get("type") == "section" and ev.get("section") == 4:
                    for e in ev["data"].get("entities", []):
                        all_entities.append({**e, "page": pi + 1, "url": sites[pi][0]})
                yield ev
        except Exception as exc:
            import traceback
            traceback.print_exc()
            yield _ev(type="stage", page=pi, stage="Struktur-Rekonstruktion",
                      status="error", message=str(exc))

    if all_entities:
        from .entities import aggregate
        yield _ev(type="document", data=aggregate(all_entities))
    yield _ev(type="done")


def run_to_bundle(file_path: str, token: str, cfg) -> dict:
    """Fuehrt die Pipeline synchron aus und sammelt das Ergebnis zu EINEM Bundle.

    Maschinen-Schnittstelle (kein SSE) fuer RAG/Scraping/Chatbot-Integration:
    pro Seite Markdown + Entitaeten + SSIM, plus der aggregierte Katalog.
    """
    return bundle_from_events(run(file_path, token, cfg))


def bundle_from_events(events) -> dict:
    """Baut das Bundle aus einer Event-Folge (von ``run``). Wird auch vom
    SSE-Endpoint genutzt, um das Bundle fuer den Chat zu persistieren."""
    pages: dict[int, dict] = {}
    catalog = None
    error = None
    for ev in events:
        t = ev.get("type")
        if t == "stage" and ev.get("stage") == "Vorverarbeitung" and ev.get("status") == "done":
            p = pages.setdefault(ev["page"], {"page": ev["page"] + 1})
            p["path_type"] = ev.get("path_type", "")
            p["badge"] = ev.get("badge", "")
            p["original_url"] = ev.get("original_url", "")
        elif t == "section" and ev.get("section") == 2:
            pages.setdefault(ev["page"], {"page": ev["page"] + 1})["markdown"] = ev["data"].get("markdown", "")
        elif t == "section" and ev.get("section") == 4:
            pages.setdefault(ev["page"], {"page": ev["page"] + 1})["entities"] = ev["data"].get("entities", [])
        elif t == "diff":
            pages.setdefault(ev["page"], {"page": ev["page"] + 1})["global_ssim"] = ev["data"].get("global_ssim")
        elif t == "document":
            catalog = ev["data"]
        elif t == "error":
            error = ev.get("message")
    ordered = [pages[k] for k in sorted(pages)]
    bundle = {"page_count": len(ordered), "pages": ordered, "catalog": catalog}
    if error:
        bundle["error"] = error
    return bundle


def _run_page(job, pi, job_dir, asset_dir, token, cfg, vlm) -> Iterator[dict]:
    files_url = f"/api/files/{token}"

    # === Stufe 1: Vorverarbeitung (Original-PNG bereitstellen) ===========
    yield _ev(type="stage", page=pi, stage="Vorverarbeitung", status="running")
    structured_doc = None
    if job.path_type == "structured":
        from . import adapters
        docs = adapters.adapt(job.src_path, asset_dir)
        di = job.doc_index
        structured_doc = docs[di] if di < len(docs) else None
        original_png = _render_doc(structured_doc, asset_dir) if structured_doc else b""
    elif job.path_type == "native":
        original_png = ingest.render_pdf_page_to_png(job.pdf_path, pi)
    elif job.image_path:
        original_png = ingest.load_image_as_png(job.image_path)
    else:  # raster aus PDF
        original_png = ingest.render_pdf_page_to_png(job.pdf_path, pi)

    orig_name = f"orig_p{pi}.png"
    with open(os.path.join(job_dir, orig_name), "wb") as f:
        f.write(original_png)
    yield _ev(type="stage", page=pi, stage="Vorverarbeitung", status="done",
              original_url=f"{files_url}/{orig_name}", badge=job.badge,
              path_type=job.path_type)

    # === Stufe 2+3: Layout-Analyse + Texterkennung -> IR =================
    yield _ev(type="stage", page=pi, stage="Layout-Analyse", status="running")
    if job.path_type == "structured":
        doc = structured_doc or Document(page=Page(w=794.0, h=1123.0, unit="px"))
        yield _ev(type="stage", page=pi, stage="Layout-Analyse", status="done",
                  note="Office-Adapter (Struktur geparst)")
        yield _ev(type="stage", page=pi, stage="Texterkennung", status="done",
                  note="strukturiert geparst (kein OCR)")
    elif job.path_type == "native":
        doc = path_native.extract(job.pdf_path, pi, asset_dir)
        yield _ev(type="stage", page=pi, stage="Layout-Analyse", status="done")
        yield _ev(type="stage", page=pi, stage="Texterkennung", status="done",
                  note="deterministisch ausgelesen (kein OCR noetig)")
    else:
        engine = cfg.raster_engine
        doc = None
        if engine == "ppstructure":
            # Dokument-orientiert: PP-StructureV3 macht Layout + OCR in einem.
            try:
                from . import ppstructure
                doc = ppstructure.extract(original_png, asset_dir=asset_dir)
                yield _ev(type="stage", page=pi, stage="Layout-Analyse",
                          status="done", note="PP-StructureV3")
                yield _ev(type="stage", page=pi, stage="Texterkennung",
                          status="done", provider="ppstructure")
            except Exception as exc:
                import traceback
                traceback.print_exc()
                yield _ev(type="stage", page=pi, stage="Layout-Analyse",
                          status="done",
                          note=f"PP-StructureV3 nicht verfuegbar -> OCR-Fallback ({exc})")
                doc = None
        if doc is None:
            # Design-orientierte Engine (Zeilen-OCR + Grafik-/Farbflaechen).
            yield _ev(type="stage", page=pi, stage="Layout-Analyse", status="done")
            yield _ev(type="stage", page=pi, stage="Texterkennung", status="running")
            doc = path_raster.extract(original_png, vlm, asset_dir=asset_dir)
            yield _ev(type="stage", page=pi, stage="Texterkennung", status="done",
                      provider=vlm.name)

    # OCR-Korrektur stilisierter/Schreibschrift-Texte via VLM (nur Raster-Pfad).
    ocr_fixed = 0
    if job.path_type == "raster" and cfg.ocr_correct and cfg.openai_api_key:
        yield _ev(type="stage", page=pi, stage="Texterkennung", status="running",
                  note="VLM-Korrektur stilisierter Schrift…")
        try:
            from . import ocr_correct
            ocr_fixed = ocr_correct.correct(original_png, doc,
                                            cfg.openai_api_key, cfg.openai_model)
        except Exception:
            import traceback
            traceback.print_exc()
        yield _ev(type="stage", page=pi, stage="Texterkennung", status="done",
                  note=f"VLM-Korrektur: {ocr_fixed} Schnipsel")

    # === Stufe 4: Struktur-Rekonstruktion (Emitter) =====================
    yield _ev(type="stage", page=pi, stage="Struktur-Rekonstruktion",
              status="running")
    issues = validate(doc)

    # Sektion 1: IR + Rohdaten + Palette
    palette = []
    if job.path_type != "native":
        try:
            palette = path_raster.dominant_palette(original_png)
        except Exception:
            palette = []
    fonts = sorted({e.font for e in doc.texts() if e.font})
    yield _ev(type="section", section=1, page=pi, data={
        "ir": doc.to_dict(),
        "ir_json": doc.to_json(),
        "fonts": fonts,
        "palette": palette,
        "validation": issues,
        "element_count": len(doc.elements),
        "ocr_corrections": ocr_fixed,
    })

    # Sektion 2: Markdown
    md = md_emit.emit(doc)
    yield _ev(type="section", section=2, page=pi, data={
        "markdown": md, "has_text": doc.has_text(),
    })

    # Sektion 3: Typst / HTML / React
    yield _ev(type="section", section=3, page=pi, data={
        "typst": typ_emit.emit(doc),
        "html": html_emit.emit(doc, asset_url=f"{files_url}/assets"),
        "html_fragment": html_emit.emit(doc, asset_url=f"{files_url}/assets",
                                         fragment=True),
        "react": react_emit.emit(doc, asset_url=f"{files_url}/assets"),
    })
    yield _ev(type="stage", page=pi, stage="Struktur-Rekonstruktion",
              status="done")

    # Sektion 4: Entitaeten (zusammengehoerige Elemente -> strukturierte Felder)
    if cfg.entity_provider and cfg.entity_provider not in ("off", "none"):
        try:
            from .entities import make_extractor
            ex = make_extractor(cfg.entity_provider, api_key=cfg.openai_api_key,
                                model=cfg.openai_model)
            ents = ex.extract(original_png, doc) if ex else []
            provider_used = ex.name if ex else "off"
        except Exception:
            import traceback
            traceback.print_exc()
            ents, provider_used = [], "fehler"
        yield _ev(type="section", section=4, page=pi, data={
            "provider": provider_used,
            "entities": [e.to_dict() for e in ents],
            "count": len(ents),
        })

    # === Stufe 5: Render & Diff =========================================
    if not cfg.enable_diff:
        yield _ev(type="stage", page=pi, stage="Render & Diff", status="skipped")
        return

    yield _ev(type="stage", page=pi, stage="Render & Diff", status="running",
              note="Render & Vergleich gegen Original")
    diff_mod.ACCEPT_SSIM = cfg.accept_ssim
    result = diff_mod.compute_diff(doc, original_png, asset_dir)
    diff_mod.apply_confidence(doc, result)

    render_url = ""
    if result.rendered_png:
        rname = f"render_p{pi}.png"
        with open(os.path.join(job_dir, rname), "wb") as f:
            f.write(result.rendered_png)
        render_url = f"{files_url}/{rname}"

    # Confidence-Report
    n_unsure = len(result.unsure_indices)
    report = {
        "global_ssim": result.global_ssim,
        "accepted": result.accepted,
        "unsure_count": n_unsure,
        "total_regions": len(result.regions),
        "regions": [
            {"bbox": r.bbox, "ssim": r.ssim, "accepted": r.accepted}
            for r in result.regions
        ],
        "render_url": render_url,
    }
    yield _ev(type="diff", page=pi, data=report)

    # Emitter erneut mit aktualisierter Confidence (markiert unsichere Regionen)
    yield _ev(type="section", section=1, page=pi, data={
        "ir": doc.to_dict(), "ir_json": doc.to_json(),
        "fonts": fonts, "palette": palette, "validation": issues,
        "element_count": len(doc.elements), "refined": True,
    })
    yield _ev(type="section", section=3, page=pi, refined=True, data={
        "typst": typ_emit.emit(doc),
        "html": html_emit.emit(doc, asset_url=f"{files_url}/assets"),
        "html_fragment": html_emit.emit(doc, asset_url=f"{files_url}/assets",
                                         fragment=True),
        "react": react_emit.emit(doc, asset_url=f"{files_url}/assets"),
    })
    yield _ev(type="stage", page=pi, stage="Render & Diff", status="done",
              accepted=result.accepted, global_ssim=result.global_ssim,
              unsure=n_unsure)
