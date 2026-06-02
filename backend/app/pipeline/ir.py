"""Intermediate Representation (IR).

Beide Eingangspfade (nativer PDF-Pfad und Raster-/Bild-Pfad) muenden in
*dieselbe* IR. Alle Ausgabeformate (Markdown, Typst, HTML, React) werden aus
der IR erzeugt, niemals direkt aus Modell-/OCR-Output.

Koordinatensystem: Ursprung oben-links. ``bbox = [x, y, w, h]`` im
Koordinatenraum der Seite (``page.unit`` -- "pt" beim PDF-Pfad, "px" beim
Raster-Pfad). Emitter rechnen bei Bedarf um.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Any, Literal, Optional

# ---------------------------------------------------------------------------
# Typen
# ---------------------------------------------------------------------------

Role = Literal["heading", "body", "caption", "button", "label"]
ElemType = Literal["text", "rect", "image", "table"]
Unit = Literal["pt", "px"]


@dataclass
class Page:
    w: float
    h: float
    unit: Unit = "pt"
    dpi: int = 72


@dataclass
class Element:
    """Ein Element der IR.

    Nur die fuer ``type`` relevanten Felder werden befuellt; der Rest bleibt
    auf den Defaults. ``confidence`` 0..1 (1.0 = deterministisch ausgelesen).
    """
    type: ElemType
    bbox: list[float]                       # [x, y, w, h]
    confidence: float = 1.0

    # text
    content: str = ""
    font: str = ""
    size: float = 0.0
    weight: str = "normal"                  # "normal" | "bold" | numeric str
    italic: bool = False
    color: str = "#000000"
    align: Literal["left", "center", "right", "justify"] = "left"
    role: Optional[Role] = None

    # rect
    fill: str = ""
    stroke: str = ""
    radius: float = 0.0

    # image
    src: str = ""

    # table  -> cells: list[list[str]] (Zeilen x Spalten)
    cells: list[list[str]] = field(default_factory=list)

    # Laufzeit-Hilfe (nicht Teil des IR-JSON): Block-Gruppierung fuer Markdown.
    # Aufeinanderfolgende Text-Elemente mit gleicher block-id bilden einen
    # logischen Block (eine Ueberschrift / einen Absatz).
    block: int = -1

    def to_dict(self) -> dict[str, Any]:
        """Schlanke Dict-Repraesentation: nur typrelevante Felder."""
        base: dict[str, Any] = {
            "type": self.type,
            "bbox": [round(v, 2) for v in self.bbox],
            "confidence": round(self.confidence, 3),
        }
        if self.type == "text":
            base.update(
                content=self.content, font=self.font, size=round(self.size, 2),
                weight=self.weight, italic=self.italic, color=self.color,
                align=self.align, role=self.role,
            )
        elif self.type == "rect":
            base.update(fill=self.fill, stroke=self.stroke, radius=self.radius)
        elif self.type == "image":
            base.update(src=self.src)
        elif self.type == "table":
            base.update(cells=self.cells)
        return base


@dataclass
class Document:
    """Eine Seite als IR. Mehrseitige Eingaben -> Liste von Documents."""
    page: Page
    elements: list[Element] = field(default_factory=list)
    source_path: Literal["native", "raster"] = "native"
    page_index: int = 0
    # Pfad zum gerenderten Original-Thumbnail (PNG) fuer Side-by-side/Heatmap.
    original_png: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "page": asdict(self.page),
            "source_path": self.source_path,
            "page_index": self.page_index,
            "elements": [e.to_dict() for e in self.elements],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    # -- Hilfen ------------------------------------------------------------
    def texts(self) -> list[Element]:
        return [e for e in self.elements if e.type == "text"]

    def has_text(self) -> bool:
        return any(e.content.strip() for e in self.texts())

    def in_reading_order(self) -> list[Element]:
        """Top-to-bottom, dann left-to-right -- robuste Default-Lesereihenfolge.

        Zeilen werden anhand vertikaler Ueberlappung gruppiert, damit
        nebeneinander stehende Elemente nicht falsch sortiert werden.
        """
        elems = [e for e in self.elements if e.type in ("text", "table")]
        if not elems:
            return []
        elems = sorted(elems, key=lambda e: (e.bbox[1], e.bbox[0]))
        rows: list[list[Element]] = []
        for e in elems:
            placed = False
            ey = e.bbox[1]
            for row in rows:
                ry = row[0].bbox[1]
                rh = row[0].bbox[3]
                if abs(ey - ry) < max(rh, e.bbox[3]) * 0.6:
                    row.append(e)
                    placed = True
                    break
            if not placed:
                rows.append([e])
        out: list[Element] = []
        for row in rows:
            out.extend(sorted(row, key=lambda e: e.bbox[0]))
        return out


# ---------------------------------------------------------------------------
# Validierung (leichtgewichtig, ohne externe Schema-Lib)
# ---------------------------------------------------------------------------

def validate(doc: Document) -> list[str]:
    """Gibt eine Liste von Problemen zurueck (leer = ok)."""
    issues: list[str] = []
    if doc.page.w <= 0 or doc.page.h <= 0:
        issues.append(f"page hat ungueltige Groesse: {doc.page.w}x{doc.page.h}")
    for i, e in enumerate(doc.elements):
        if len(e.bbox) != 4:
            issues.append(f"element[{i}] bbox muss 4 Werte haben, ist {e.bbox}")
            continue
        x, y, w, h = e.bbox
        if w < 0 or h < 0:
            issues.append(f"element[{i}] negative Groesse {w}x{h}")
        if not (0.0 <= e.confidence <= 1.0):
            issues.append(f"element[{i}] confidence ausserhalb 0..1: {e.confidence}")
        if e.type == "text" and not e.content:
            issues.append(f"element[{i}] text ohne content")
    return issues


# JSON-Schema (informativ, fuer Doku/Frontend) -------------------------------

IR_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["page", "elements"],
    "properties": {
        "page": {
            "type": "object",
            "required": ["w", "h", "unit", "dpi"],
            "properties": {
                "w": {"type": "number"}, "h": {"type": "number"},
                "unit": {"enum": ["pt", "px"]}, "dpi": {"type": "integer"},
            },
        },
        "elements": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["type", "bbox", "confidence"],
                "properties": {
                    "type": {"enum": ["text", "rect", "image", "table"]},
                    "bbox": {"type": "array", "items": {"type": "number"},
                             "minItems": 4, "maxItems": 4},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                },
            },
        },
    },
}
