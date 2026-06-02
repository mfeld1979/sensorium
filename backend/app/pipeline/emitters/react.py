"""IR -> React, lauffaehiges Komponenten-File.

Erzeugt eine eigenstaendige Funktionskomponente mit absolut positionierten
Elementen (inline styles). Unsichere Regionen werden per Code-Kommentar
markiert.
"""
from __future__ import annotations

import json

from ..ir import Document, Element


def _px(v: float, doc: Document) -> float:
    if doc.page.unit == "pt":
        return v * 96.0 / 72.0
    return v


def _style_obj(el: Element, doc: Document) -> dict:
    x = _px(el.bbox[0], doc); y = _px(el.bbox[1], doc)
    w = _px(el.bbox[2], doc); h = _px(el.bbox[3], doc)
    st: dict = {"position": "absolute", "left": round(x, 1),
                "top": round(y, 1), "width": round(w, 1)}
    if el.type == "text":
        st["fontSize"] = round(_px(el.size, doc) if el.size else 14, 1)
        st["color"] = el.color
        st["fontWeight"] = 700 if el.weight == "bold" else 400
        st["textAlign"] = el.align
        if el.italic:
            st["fontStyle"] = "italic"
        if el.font:
            st["fontFamily"] = f"'{el.font}', sans-serif"
    elif el.type == "rect":
        st["height"] = round(h, 1)
        if el.fill:
            st["background"] = el.fill
        if el.stroke:
            st["border"] = f"1px solid {el.stroke}"
        if el.radius:
            st["borderRadius"] = el.radius
    elif el.type == "image":
        st["height"] = round(h, 1)
    return st


def emit(doc: Document, component: str = "DesignPage", asset_url: str = "assets") -> str:
    pw = _px(doc.page.w, doc); ph = _px(doc.page.h, doc)
    lines: list[str] = []
    for el in doc.elements:
        style = json.dumps(_style_obj(el, doc), ensure_ascii=False)
        warn = "      // ⚠ niedrige Konfidenz\n" if el.confidence < 0.6 else ""
        if el.type == "text":
            content = json.dumps(el.content, ensure_ascii=False)
            lines.append(f"{warn}      <div style={{{style}}}>{{{content}}}</div>")
        elif el.type == "rect":
            lines.append(f"{warn}      <div style={{{style}}} />")
        elif el.type == "image":
            src = json.dumps(f"{asset_url}/{el.src}")
            lines.append(f'{warn}      <img style={{{style}}} src={{{src}}} alt="" />')

    body = "\n".join(lines)
    page_style = json.dumps({
        "position": "relative", "width": round(pw, 1), "height": round(ph, 1),
        "margin": "0 auto", "background": "#fff", "overflow": "hidden",
    }, ensure_ascii=False)

    return f"""// Auto-generiert aus der IR von Design2Editable.
// Lauffaehige React-Komponente, layout-treu (absolute Positionierung).
export default function {component}() {{
  return (
    <div style={{{page_style}}}>
{body}
    </div>
  );
}}
"""
