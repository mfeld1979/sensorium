"""IR -> Typst, layout-treu ueber absolute Platzierung.

Jedes Element wird per ``place(dx, dy)`` absolut gesetzt -- so bleibt das
Layout des Originals erhalten. Unsichere Regionen werden als Kommentar
markiert. Aus diesem Typst wird im Diff-Loop ein PNG gerendert.
"""
from __future__ import annotations

from ..ir import Document, Element

# Punkt-Umrechnung: IR-Einheit kann px (Raster) oder pt (PDF) sein.
def _to_pt(v: float, doc: Document) -> float:
    if doc.page.unit == "px":
        return v * 72.0 / max(doc.page.dpi, 1)
    return v


def _esc(s: str) -> str:
    for a, b in (("\\", "\\\\"), ("#", "\\#"), ("$", "\\$"),
                 ("*", "\\*"), ("_", "\\_"), ("`", "\\`"),
                 ("<", "\\<"), (">", "\\>"), ("@", "\\@"),
                 ("[", "\\["), ("]", "\\]")):
        s = s.replace(a, b)
    return s


def emit(doc: Document, asset_url: str = "assets") -> str:
    pw = _to_pt(doc.page.w, doc)
    ph = _to_pt(doc.page.h, doc)

    out: list[str] = [
        "// Auto-generiert aus der IR von Design2Editable.",
        "// Layout-treu ueber absolute Platzierung (place).",
        f"#set page(width: {pw:.1f}pt, height: {ph:.1f}pt, margin: 0pt)",
        # Font-Fallback-Kette: Arial (Windows) -> Liberation/DejaVu (Linux) ->
        # generische Sans. So bleibt der Render plattformuebergreifend nah am
        # Original (meist Helvetica/Arial).
        # top-edge: cap-height + bottom-edge: baseline -> die Box umschliesst
        # die Glyphen straff (Grossbuchstaben-Oberkante = platzierte y-Koord),
        # statt zusaetzlichen Ascent-/Leading-Raum einzurechnen. Das macht die
        # absolute Platzierung layout-treu zur bbox.
        "#set text(font: (\"Arial\", \"Liberation Sans\", \"DejaVu Sans\","
        " \"Helvetica\"), size: 11pt, top-edge: \"cap-height\","
        " bottom-edge: \"baseline\")",
        "",
    ]

    for el in doc.elements:
        x = _to_pt(el.bbox[0], doc)
        y = _to_pt(el.bbox[1], doc)
        w = _to_pt(el.bbox[2], doc)
        h = _to_pt(el.bbox[3], doc)
        if el.confidence < 0.6:
            out.append(f"// ⚠ niedrige Konfidenz ({el.confidence:.2f})")

        if el.type == "rect":
            fill = f"rgb(\"{el.fill}\")" if el.fill else "none"
            stroke = f"rgb(\"{el.stroke}\")" if el.stroke else "none"
            radius = f", radius: {el.radius:.1f}pt" if el.radius else ""
            out.append(
                f"#place(dx: {x:.1f}pt, dy: {y:.1f}pt, "
                f"rect(width: {w:.1f}pt, height: {h:.1f}pt, "
                f"fill: {fill}, stroke: {stroke}{radius}))")

        elif el.type == "image":
            out.append(
                f"#place(dx: {x:.1f}pt, dy: {y:.1f}pt, "
                f"image(\"{asset_url}/{el.src}\", width: {w:.1f}pt, height: {h:.1f}pt))")

        elif el.type == "text":
            size = _to_pt(el.size, doc) if el.size else 11
            weight = "\"bold\"" if el.weight == "bold" else "\"regular\""
            body = _esc(el.content)
            if el.italic:
                body = f"#emph[{body}]"
            fill = el.color or "#000000"
            out.append(
                f"#place(dx: {x:.1f}pt, dy: {y:.1f}pt, "
                f"box(width: {w + 2:.1f}pt, "
                f"text(size: {size:.1f}pt, weight: {weight}, "
                f"fill: rgb(\"{fill}\"))[{body}]))")

    out.append("")
    return "\n".join(out)
