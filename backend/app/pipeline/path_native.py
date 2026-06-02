"""Nativer PDF-Pfad: Struktur wird *ausgelesen*, nicht erkannt.

PyMuPDF liefert Textspans mit Bounding-Box, Schrift, Groesse, Farbe sowie
Vektorpfade und eingebettete Bilder -- alles deterministisch, ohne KI.
Confidence ist daher durchgaengig 1.0.
"""
from __future__ import annotations

import os
from pathlib import Path

import fitz  # PyMuPDF

from .ir import Document, Element, Page


def _int_to_hex(color: int) -> str:
    """PyMuPDF-Farb-Int (0xRRGGBB) -> #RRGGBB."""
    if color is None:
        return "#000000"
    r = (color >> 16) & 255
    g = (color >> 8) & 255
    b = color & 255
    return f"#{r:02x}{g:02x}{b:02x}"


def _flags_to_style(flags: int, font: str) -> tuple[str, bool]:
    """PyMuPDF-Span-Flags -> (weight, italic)."""
    italic = bool(flags & 2) or "italic" in font.lower() or "oblique" in font.lower()
    bold = bool(flags & 16) or "bold" in font.lower() or "black" in font.lower()
    return ("bold" if bold else "normal"), italic


def _role_from_size(size: float, median: float) -> str:
    if size >= median * 1.6:
        return "heading"
    if size <= median * 0.8:
        return "caption"
    return "body"


def extract(pdf_path: str, page_index: int, asset_dir: str) -> Document:
    """Liest eine PDF-Seite in eine IR ein."""
    with fitz.open(pdf_path) as doc:
        page = doc[page_index]
        rect = page.rect
        ir = Document(
            page=Page(w=rect.width, h=rect.height, unit="pt", dpi=72),
            source_path="native", page_index=page_index,
        )

        # --- Vektor-Rechtecke (Hintergruende, Buttons, Linien) ------------
        for d in page.get_drawings():
            r = d.get("rect")
            if r is None:
                continue
            if r.width < 1 or r.height < 1:
                continue
            fill = _int_to_hex(_to_int(d.get("fill"))) if d.get("fill") else ""
            stroke = _int_to_hex(_to_int(d.get("color"))) if d.get("color") else ""
            if not fill and not stroke:
                continue
            ir.elements.append(Element(
                type="rect", bbox=[r.x0, r.y0, r.width, r.height],
                fill=fill, stroke=stroke, confidence=1.0,
            ))

        # --- Eingebettete Bilder ------------------------------------------
        for img_index, info in enumerate(page.get_images(full=True)):
            xref = info[0]
            try:
                rects = page.get_image_rects(xref)
            except Exception:
                rects = []
            if not rects:
                continue
            r = rects[0]
            src = _save_image(doc, xref, asset_dir, page_index, img_index)
            ir.elements.append(Element(
                type="image", bbox=[r.x0, r.y0, r.width, r.height],
                src=src, confidence=1.0,
            ))

        # --- Textspans ----------------------------------------------------
        # PyMuPDF liefert eine Block-Struktur (Absaetze/Textboxen). Wir
        # erhalten die Block-Zugehoerigkeit (Element.block) -> der Markdown-
        # Emitter fasst zusammengehoerige Spans zu einer Ueberschrift/einem
        # Absatz zusammen (statt jedes Wort als eigenes Heading).
        sizes: list[float] = []
        raw_spans = []                       # (block_idx, span)
        td = page.get_text("dict")
        for bidx, block in enumerate(td.get("blocks", [])):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if not span.get("text", "").strip():
                        continue
                    sizes.append(span.get("size", 0.0))
                    raw_spans.append((bidx, span))

        median = sorted(sizes)[len(sizes) // 2] if sizes else 12.0

        for bidx, span in raw_spans:
            x0, y0, x1, y1 = span["bbox"]
            font = span.get("font", "")
            weight, italic = _flags_to_style(span.get("flags", 0), font)
            size = span.get("size", median)
            ir.elements.append(Element(
                type="text", bbox=[x0, y0, x1 - x0, y1 - y0],
                content=span["text"], font=_clean_font(font), size=size,
                weight=weight, italic=italic,
                color=_int_to_hex(span.get("color", 0)),
                role=_role_from_size(size, median), confidence=1.0,
                block=bidx,
            ))

    return ir


def _to_int(color) -> int:
    """PyMuPDF-Drawing-Farbe (Tupel 0..1 oder int) -> 0xRRGGBB int."""
    if isinstance(color, (tuple, list)):
        r, g, b = (int(round(c * 255)) for c in color[:3])
        return (r << 16) | (g << 8) | b
    return int(color)


def _clean_font(font: str) -> str:
    """'ABCDEF+Helvetica-Bold' -> 'Helvetica'."""
    if "+" in font:
        font = font.split("+", 1)[1]
    for suffix in ("-Bold", "-Italic", "-BoldItalic", "-Regular", "-Oblique",
                   "MT", "PS"):
        font = font.replace(suffix, "")
    return font.strip("-") or "sans-serif"


def _save_image(doc, xref, asset_dir, page_index, img_index) -> str:
    os.makedirs(asset_dir, exist_ok=True)
    name = f"p{page_index}_asset_{img_index:02d}.png"
    out = Path(asset_dir) / name
    try:
        pix = fitz.Pixmap(doc, xref)
        if pix.n - pix.alpha >= 4:  # CMYK -> RGB
            pix = fitz.Pixmap(fitz.csRGB, pix)
        pix.save(str(out))
    except Exception:
        return name
    return name
