"""VLM-gestuetzte OCR-Korrektur fuer stilisierte/Schreibschrift-Texte.

PaddleOCR verliest dekorative/handschriftliche Fonts (z. B. eine geschwungene
Headline). Diese Stufe behaelt die exakte OCR-**Geometrie**, laesst aber ein
Vision-Modell (GPT-4o) den **Textinhalt** dort korrigieren, wo OCR klar daneben
lag -- es *sieht* das Bild und liest, was wirklich dasteht.

Konservativ: nur eindeutig falsche Snippets werden geaendert; korrekte bleiben
unangetastet. Laeuft vor den Emittern -> Markdown/Typst/HTML/React/Diff/Entities
nutzen den korrigierten Text. Nutzt denselben OpenAI-Key wie der Entity-Layer.
"""
from __future__ import annotations

import base64
import io
import json
import urllib.request

from .ir import Document, Element

_SYS = (
    "Du verbesserst eine OCR-Erfassung anhand des Bildes. Du bekommst die "
    "Original-Bildgroesse, das Bild und OCR-Schnipsel (id, bbox=[x,y,w,h] in "
    "Originalpixeln, text).\n"
    "WICHTIGSTE AUFGABE -- FEHLENDER TEXT: Scanne das GANZE Bild. Finde jeden "
    "sichtbaren Text, der in KEINEM Schnipsel vorkommt. Das betrifft vor allem "
    "grosse GESCHWUNGENE/HANDSCHRIFTLICHE Headlines und stilisierte Logos, die "
    "OCR komplett uebersieht. Gib sie mit ungefaehrer bbox [x,y,w,h] in "
    "Originalpixeln und role (heading|body|caption|button|label) zurueck.\n"
    "AUSSERDEM -- KORREKTUR: Schnipsel, die falsch gelesen wurden (Tippfehler, "
    "verschmolzene Woerter, falsche Umlaute), korrigiert zurueckgeben; korrekte "
    "WEGLASSEN.\n"
    "Nichts erfinden, exakt lesen, Umlaute beibehalten. Antworte "
    'AUSSCHLIESSLICH mit JSON: {"missing":[{"text":"","bbox":[x,y,w,h],'
    '"role":"heading"}],"corrections":{"id":"text"}}'
)
_ROLES = {"heading", "body", "caption", "button", "label"}


def correct(image_png: bytes, doc: Document, api_key: str,
            model: str = "gpt-4o-mini", max_dim: int = 1400) -> int:
    """Korrigiert Text-Elemente in ``doc`` in place. Gibt die Anzahl Aenderungen."""
    if not api_key:
        return 0
    text_ids = [i for i, e in enumerate(doc.elements)
                if e.type == "text" and e.content.strip()]
    if not text_ids:
        return 0
    snippets = [{"id": i, "bbox": [round(v) for v in doc.elements[i].bbox],
                 "text": doc.elements[i].content[:80]} for i in text_ids]
    W, H = int(doc.page.w), int(doc.page.h)
    b64 = base64.b64encode(_shrink(image_png, max_dim)).decode()
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": _SYS},
            {"role": "user", "content": [
                {"type": "text", "text": f"Bildgroesse: {W}x{H} Pixel.\nSchnipsel:\n"
                    + json.dumps(snippets, ensure_ascii=False)},
                {"type": "image_url", "image_url": {
                    "url": f"data:image/png;base64,{b64}", "detail": "high"}},
            ]},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "max_tokens": 1500,
    }
    try:
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {api_key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read())
        obj = json.loads(data["choices"][0]["message"]["content"])
    except Exception as exc:
        print(f"[ocr_correct] Fehler: {exc!r}")
        return 0

    changed = 0
    corr = obj.get("corrections", {})
    if isinstance(corr, dict):
        for k, v in corr.items():
            try:
                i = int(k)
            except (TypeError, ValueError):
                continue
            new = str(v).strip()
            if 0 <= i < len(doc.elements) and new and new != doc.elements[i].content.strip():
                doc.elements[i].content = new
                changed += 1

    # Fehlenden Text (z. B. nicht erkannte Schreibschrift) als Elemente ergaenzen.
    for m in obj.get("missing", []) if isinstance(obj.get("missing"), list) else []:
        if not isinstance(m, dict):
            continue
        text = str(m.get("text", "")).strip()
        bb = m.get("bbox")
        if not text or not isinstance(bb, list) or len(bb) != 4:
            continue
        try:
            x, y, w, h = (float(v) for v in bb)
        except (TypeError, ValueError):
            continue
        # Plausibilitaet: in der Seite, sinnvolle Groesse.
        if w <= 0 or h <= 0 or x < -10 or y < -10 or x > W or y > H:
            continue
        role = str(m.get("role", "body")).lower()
        role = role if role in _ROLES else "body"
        color = _sample_color(image_png, [x, y, w, h])
        doc.elements.append(Element(
            type="text", bbox=[x, y, w, h], content=text,
            font="sans-serif", size=h * 0.6,
            weight="bold" if role == "heading" else "normal",
            color=color, role=role, confidence=0.7))
        changed += 1
    return changed


def _sample_color(png: bytes, bbox: list[float]) -> str:
    """Textfarbe der (ergaenzten) Region aus dem Original schaetzen."""
    try:
        import numpy as np
        from PIL import Image
        from .path_raster import _sample_text_style
        img = np.array(Image.open(io.BytesIO(png)).convert("RGB"))
        color, _ = _sample_text_style(img, bbox)
        return color
    except Exception:
        return "#1a1a1a"


def _shrink(png: bytes, max_dim: int) -> bytes:
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    w, h = im.size
    s = min(1.0, max_dim / max(w, h))
    if s < 1.0:
        im = im.resize((int(w * s), int(h * s)))
    buf = io.BytesIO(); im.save(buf, format="PNG")
    return buf.getvalue()
