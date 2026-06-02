"""Ingest & Klassifizierung.

Entscheidet pro Eingabedatei/-seite zwischen dem nativen PDF-Pfad (Text wird
*ausgelesen*) und dem Raster-/Bild-Pfad (Struktur wird *rekonstruiert*).
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import fitz  # PyMuPDF

# Bildformate, die als Raster-Pfad behandelt werden.
RASTER_EXT = {".png", ".jpg", ".jpeg", ".webp", ".tiff", ".tif",
              ".bmp", ".heic", ".heif", ".gif"}

RENDER_DPI = 300  # fuer das Rastern von Bild-PDFs / Vorschau


@dataclass
class PageJob:
    """Eine zu verarbeitende Seite."""
    path_type: Literal["native", "raster", "structured"]
    page_index: int
    # Genau eine Quelle ist gesetzt:
    pdf_path: str = ""          # fuer native + raster-aus-pdf
    image_path: str = ""        # fuer Bild-Datei-Eingabe
    src_path: str = ""          # fuer Office-/Flow-Adapter (pptx/docx/.../html)
    doc_index: int = 0          # Index im Adapter-Doc-Set (!= page_index bei Crawl)
    badge: str = ""             # Anzeigetext fuers Frontend


def _pdf_page_has_text(page: "fitz.Page") -> bool:
    """Heuristik: hat die Seite einen echten Textlayer (kein reines Scan-Bild)?"""
    txt = page.get_text("text").strip()
    # Mindestens ein paar echte Zeichen -> nativer Textlayer.
    return len(txt) >= 8


def classify(file_path: str) -> list[PageJob]:
    """Klassifiziert eine Datei in eine Liste von PageJobs (Mehrseiten-PDF -> n Jobs)."""
    p = Path(file_path)
    ext = p.suffix.lower()

    if ext == ".pdf":
        jobs: list[PageJob] = []
        with fitz.open(file_path) as doc:
            for i, page in enumerate(doc):
                if _pdf_page_has_text(page):
                    jobs.append(PageJob(
                        path_type="native", page_index=i, pdf_path=file_path,
                        badge="Nativer PDF-Text erkannt",
                    ))
                else:
                    jobs.append(PageJob(
                        path_type="raster", page_index=i, pdf_path=file_path,
                        badge="Bild-PDF – VLM-Pfad",
                    ))
        return jobs

    if ext in RASTER_EXT:
        return [PageJob(
            path_type="raster", page_index=0, image_path=file_path,
            badge="Rasterbild – VLM-Pfad",
        )]

    from . import adapters
    if ext in adapters.ADAPTER_EXT:
        n = max(1, adapters.page_count(file_path))
        badge = adapters.badge_for(ext)
        return [PageJob(path_type="structured", page_index=i, doc_index=i,
                        src_path=file_path, badge=badge) for i in range(n)]

    raise ValueError(f"Nicht unterstuetztes Format: {ext}")


def render_pdf_page_to_png(pdf_path: str, page_index: int, dpi: int = RENDER_DPI) -> bytes:
    """Rendert eine PDF-Seite als PNG-Bytes (fuer Raster-Pfad + Original-Vergleich)."""
    with fitz.open(pdf_path) as doc:
        page = doc[page_index]
        pix = page.get_pixmap(dpi=dpi)
        return pix.tobytes("png")


def load_image_as_png(image_path: str) -> bytes:
    """Laedt ein beliebiges Bildformat und gibt normalisierte PNG-Bytes zurueck.

    Unterstuetzt HEIC/HEIF (via pillow-heif) und nimmt bei GIF den 1. Frame.
    """
    from PIL import Image
    try:
        import pillow_heif  # noqa: F401
        pillow_heif.register_heif_opener()
    except Exception:
        pass

    with Image.open(image_path) as im:
        if getattr(im, "is_animated", False):
            im.seek(0)  # 1. Frame
        im = im.convert("RGB")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()
