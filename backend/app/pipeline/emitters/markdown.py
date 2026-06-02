"""IR -> Markdown (Content-/Bearbeitungsschicht).

Linearer Text in Lesereihenfolge. Rollen steuern die Markdown-Syntax
(Heading/Caption/Button). Das ist die einzige vorgesehene manuelle
Bearbeitungsschicht des Nutzers.
"""
from __future__ import annotations

from ..ir import Document, Element


def _heading_level(size: float, median: float) -> int:
    if size >= median * 2.0:
        return 1
    if size >= median * 1.5:
        return 2
    return 3


def emit(doc: Document) -> str:
    texts = [e for e in doc.elements if e.type == "text" and e.content.strip()]
    has_table = any(e.type == "table" and e.cells for e in doc.elements)
    if not texts and not has_table:
        return "_Kein editierbarer Text – reines Grafik-Design._\n"

    sizes = sorted(t.size for t in texts if t.size > 0)
    median = sizes[len(sizes) // 2] if sizes else 12.0

    # Einfuegereihenfolge = Lesereihenfolge. Aufeinanderfolgende Text-Elemente
    # mit gleicher block-id (und Rolle) bilden eine logische Einheit
    # (z. B. ein in Woerter/Zeilen zerlegter Titel -> eine Ueberschrift).
    units: list[tuple[str, object]] = []
    cur: dict | None = None
    for el in doc.elements:
        if el.type == "table":
            if cur:
                units.append(("text", cur)); cur = None
            units.append(("table", el))
            continue
        if el.type != "text" or not el.content.strip():
            continue
        # Gleicher Block -> eine logische Einheit (Rolle = die des groessten
        # Spans, damit eine Headline mit gemischten Groessen nicht zerfaellt).
        same = (cur is not None and el.block != -1 and el.block == cur["block"])
        if same:
            cur["parts"].append(el.content.strip())
            if (el.size or 0) > cur["size"]:
                cur["size"] = el.size or 0
                cur["role"] = el.role
            cur["unsure"] = cur["unsure"] or el.confidence < 0.6
        else:
            if cur:
                units.append(("text", cur))
            cur = {"block": el.block, "role": el.role,
                   "parts": [el.content.strip()], "size": el.size or median,
                   "unsure": el.confidence < 0.6}
    if cur:
        units.append(("text", cur))

    lines: list[str] = []
    for kind, u in units:
        if kind == "table":
            lines.append(_table_md(u)); lines.append("")
            continue
        text = " ".join(u["parts"]).strip()
        if not text:
            continue
        unsure = " <!-- ⚠ niedrige Konfidenz -->" if u["unsure"] else ""
        role, size = u["role"], u["size"]
        if role == "heading":
            lvl = _heading_level(size or median, median)
            lines += ["", f"{'#' * lvl} {text}{unsure}", ""]
        elif role == "caption":
            lines.append(f"_{text}_{unsure}")
        elif role == "button":
            lines.append(f"**[{text}]**{unsure}")
        elif role == "label":
            lines.append(f"**{text}**{unsure}")
        else:
            lines.append(f"{text}{unsure}")

    # Mehrfache Leerzeilen zusammenfassen.
    out: list[str] = []
    for ln in lines:
        if ln == "" and out and out[-1] == "":
            continue
        out.append(ln)
    return "\n".join(out).strip() + "\n"


def _table_md(el: Element) -> str:
    rows = el.cells
    if not rows:
        return ""
    head = rows[0]
    md = ["| " + " | ".join(head) + " |",
          "| " + " | ".join("---" for _ in head) + " |"]
    for row in rows[1:]:
        md.append("| " + " | ".join(row) + " |")
    return "\n".join(md)
