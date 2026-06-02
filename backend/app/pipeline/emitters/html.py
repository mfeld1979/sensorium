"""IR -> HTML, layout-treu ueber absolut positionierte Elemente.

Ein Container in Seitengroesse, jedes Element absolut platziert. Unsichere
Regionen tragen die Klasse ``unsure`` (gestrichelter Rahmen) und einen
Kommentar.
"""
from __future__ import annotations

import html as _html

from ..ir import Document, Element


def _px(v: float, doc: Document) -> float:
    # HTML rendert in px; pt -> px bei 96 dpi.
    if doc.page.unit == "pt":
        return v * 96.0 / 72.0
    return v


def _style(el: Element, doc: Document) -> str:
    x = _px(el.bbox[0], doc); y = _px(el.bbox[1], doc)
    w = _px(el.bbox[2], doc); h = _px(el.bbox[3], doc)
    s = [f"left:{x:.1f}px", f"top:{y:.1f}px", f"width:{w:.1f}px"]
    if el.type == "text":
        size = _px(el.size, doc) if el.size else 14
        s += [f"font-size:{size:.1f}px", f"color:{el.color}",
              f"font-weight:{'700' if el.weight == 'bold' else '400'}",
              f"text-align:{el.align}"]
        if el.italic:
            s.append("font-style:italic")
        if el.font:
            s.append(f"font-family:'{el.font}',sans-serif")
    elif el.type == "rect":
        s.append(f"height:{h:.1f}px")
        if el.fill:
            s.append(f"background:{el.fill}")
        if el.stroke:
            s.append(f"border:1px solid {el.stroke}")
        if el.radius:
            s.append(f"border-radius:{el.radius}px")
    elif el.type == "image":
        s.append(f"height:{h:.1f}px")
    return ";".join(s)


def emit(doc: Document, asset_url: str = "assets", fragment: bool = False) -> str:
    pw = _px(doc.page.w, doc); ph = _px(doc.page.h, doc)
    parts: list[str] = [
        f'<div class="d2e-page" style="position:relative;width:{pw:.1f}px;'
        f'height:{ph:.1f}px;margin:0 auto;background:#fff;overflow:hidden">'
    ]
    for el in doc.elements:
        unsure = ' class="unsure"' if el.confidence < 0.6 else ""
        if el.confidence < 0.6:
            parts.append(f"  <!-- ⚠ niedrige Konfidenz ({el.confidence:.2f}) -->")
        style = _style(el, doc)
        if el.type == "text":
            parts.append(
                f'  <div{unsure} style="position:absolute;{style}">'
                f'{_html.escape(el.content)}</div>')
        elif el.type == "rect":
            parts.append(f'  <div{unsure} style="position:absolute;{style}"></div>')
        elif el.type == "image":
            parts.append(
                f'  <img{unsure} style="position:absolute;{style}" '
                f'src="{asset_url}/{el.src}" alt="">')
    parts.append("</div>")
    body = "\n".join(parts)

    if fragment:
        return body

    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<title>Design2Editable – HTML-Ausgabe</title>
<style>
  body {{ margin:0; background:#f3f4f6; }}
  .d2e-page div, .d2e-page img {{ box-sizing:border-box; }}
  .unsure {{ outline:1px dashed #f59e0b; outline-offset:1px; }}
</style></head>
<body>
{body}
</body></html>
"""
