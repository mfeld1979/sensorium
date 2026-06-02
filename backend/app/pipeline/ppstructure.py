"""Dokument-orientierter Raster-Pfad via PaddleOCR PP-StructureV3 (Hybrid).

PP-StructureV3 liefert in *einem* Aufruf:
- ``parsing_res_list``: Bloecke in Lesereihenfolge mit semantischem Label
  (doc_title, paragraph_title, text, image, table, ...),
- ``overall_ocr_res``: die Textzeilen mit exakter Geometrie.

Hybrid-Ansatz: **Zeilen-Geometrie** fuer layout-treue Platzierung +
**Block-Zuordnung** fuer Rolle, Lesereihenfolge und Markdown-Gruppierung
(verschmilzt z. B. einen in Woerter zerlegten Titel zu einer Ueberschrift).
Figuren/Tabellen werden als ``image``-Elemente eingebettet. Alles muendet in
dieselbe IR. CPU-nativ, ohne VLM/API -- ideal fuer Dokument-Szenarien.
"""
from __future__ import annotations

import io
from functools import lru_cache

import numpy as np
from PIL import Image

from .ir import Document, Element, Page
from .preprocess import preprocess
from .path_raster import (_sample_text_style, _save_crop, _run_ocr,
                          detect_graphic_regions, detect_fill_panels, _overlap)

_HEADING = {"doc_title", "paragraph_title", "title", "chapter_title",
            "sub_title", "subtitle"}
_CAPTION = {"figure_title", "table_title", "chart_title", "figure_caption",
            "table_caption", "caption", "header", "footer", "footnote", "number"}
_AS_IMAGE = {"image", "figure", "chart", "table", "seal", "formula",
             "equation", "qr_code", "barcode"}


@lru_cache(maxsize=1)
def _get_pp():
    """Instanziiert PP-StructureV3 einmalig (mkldnn aus -> oneDNN/PIR-Bug)."""
    try:
        from paddleocr import PPStructureV3
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "PP-StructureV3 nicht verfuegbar. `pip install \"paddlex[ocr]\"`. "
            "Fehler: " + str(exc)) from exc
    try:
        return PPStructureV3(use_doc_orientation_classify=False,
                             use_doc_unwarping=False, enable_mkldnn=False)
    except TypeError:
        return PPStructureV3(use_doc_orientation_classify=False,
                             use_doc_unwarping=False)


def _role_for(label: str) -> str:
    if label in _HEADING:
        return "heading"
    if label in _CAPTION:
        return "caption"
    return "body"


def _analyze(img: np.ndarray) -> tuple[list[dict], list[dict]]:
    """Ein PP-StructureV3-Lauf -> (Bloecke, Textzeilen)."""
    res = list(_get_pp().predict(img))
    if not res:
        return [], []
    r = res[0]
    d = r.json if callable(getattr(r, "json", None)) else getattr(r, "json", r)
    inner = d.get("res", d) if isinstance(d, dict) else {}

    blocks = []
    for b in inner.get("parsing_res_list", []) or []:
        if not isinstance(b, dict):
            continue
        bb = b.get("block_bbox") or b.get("bbox")
        if not bb or len(bb) != 4:
            continue
        blocks.append({
            "label": (b.get("block_label") or b.get("label") or "text").lower(),
            "bbox4": [float(v) for v in bb],
            "order": b.get("block_order", b.get("block_id", len(blocks))),
        })
    blocks.sort(key=lambda x: x["order"] if isinstance(x["order"], (int, float)) else 0)

    lines = _lines_from_ocr(inner.get("overall_ocr_res", {}))
    return blocks, lines


def _lines_from_ocr(ocr: dict) -> list[dict]:
    """Normalisiert overall_ocr_res zu [{bbox:[x,y,w,h], text, score}]."""
    if not isinstance(ocr, dict):
        return []
    texts = ocr.get("rec_texts", [])
    scores = ocr.get("rec_scores", [])
    polys = ocr.get("rec_polys") or ocr.get("dt_polys") or []
    boxes = ocr.get("rec_boxes")
    out = []
    for i, t in enumerate(texts):
        if not str(t).strip():
            continue
        if i < len(polys):
            arr = np.array(polys[i])
            x, y = float(arr[:, 0].min()), float(arr[:, 1].min())
            w, h = float(arr[:, 0].max() - x), float(arr[:, 1].max() - y)
        elif boxes is not None and i < len(boxes):
            x1, y1, x2, y2 = (float(v) for v in boxes[i])
            x, y, w, h = x1, y1, x2 - x1, y2 - y1
        else:
            continue
        out.append({"bbox": [x, y, max(1.0, w), max(1.0, h)], "text": str(t),
                    "score": float(scores[i]) if i < len(scores) else 0.9})
    return out


def _xywh(bb4: list[float]) -> list[float]:
    x1, y1, x2, y2 = bb4
    return [x1, y1, max(1.0, x2 - x1), max(1.0, y2 - y1)]


def extract(image_png: bytes, asset_dir: str = "", dpi: int = 96,
            params=None) -> Document:
    """Rekonstruiert eine IR aus PP-StructureV3 (Hybrid: Zeilen + Bloecke)."""
    pre = preprocess(image_png)
    color_png = pre["color_png"]
    w, h = pre["size"]
    img = np.array(Image.open(io.BytesIO(color_png)).convert("RGB"))

    from .params import load_params
    p = params or load_params()

    blocks, lines = _analyze(img)
    if not lines:                      # Fallback, falls overall_ocr_res leer
        lines = _run_ocr(color_png)

    ir = Document(page=Page(w=float(w), h=float(h), unit="px", dpi=dpi),
                  source_path="raster", page_index=0)

    # --- Farbflaechen/Panels als rect-Fuellungen (ganz hinten) -------------
    # PP-StructureV3 ist dokument-orientiert und erkennt dekorative Flaechen
    # (z. B. farbige Kreise in Katalogen) nicht -> ergaenzend rekonstruieren.
    try:
        for bbox, fill, radius in detect_fill_panels(img, p):
            ir.elements.append(Element(type="rect", bbox=bbox, fill=fill,
                                       radius=radius, confidence=0.8))
    except Exception as exc:
        print(f"[ppstructure] Panel-Ergaenzung uebersprungen: {exc}")

    # --- Figuren/Tabellen als Bildelemente (PP-StructureV3) ----------------
    text_blocks = []                   # (bbox4, label, order, block_id)
    image_boxes = []                   # zur Dedup gegen ergaenzte Grafiken
    img_idx = 0
    for bid, b in enumerate(blocks):
        if b["label"] in _AS_IMAGE:
            if asset_dir:
                bb = _xywh(b["bbox4"])
                name = _save_crop(img, bb, asset_dir, img_idx)
                img_idx += 1
                ir.elements.append(Element(type="image", bbox=bb, src=name,
                                           confidence=0.9))
                image_boxes.append(bb)
        else:
            text_blocks.append((b["bbox4"], b["label"], b["order"], bid))

    # --- Ergaenzende Grafik-Erkennung (Fotos/Icons, die PP-Structure verpasst)
    if asset_dir:
        try:
            for gb in detect_graphic_regions(img, lines, p):
                if any(_overlap(gb, ib) > 0.5 for ib in image_boxes):
                    continue           # schon als PP-Structure-Figur erfasst
                name = _save_crop(img, gb, asset_dir, img_idx)
                img_idx += 1
                ir.elements.append(Element(type="image", bbox=gb, src=name,
                                           confidence=0.85))
                image_boxes.append(gb)
        except Exception as exc:
            print(f"[ppstructure] Grafik-Ergaenzung uebersprungen: {exc}")

    # --- Jede Textzeile ihrem Block zuordnen (Rolle + Reihenfolge) ---------
    def find_block(cx, cy):
        best, best_area = None, float("inf")
        for bb4, label, order, bid in text_blocks:
            x1, y1, x2, y2 = bb4
            if x1 <= cx <= x2 and y1 <= cy <= y2:
                area = (x2 - x1) * (y2 - y1)
                if area < best_area:
                    best_area, best = area, (label, order, bid)
        return best

    from collections import defaultdict
    by_block: dict = defaultdict(list)
    block_meta: dict = {}
    for ln in lines:
        x, y, wd, ht = ln["bbox"]
        cx, cy = x + wd / 2, y + ht / 2
        b = find_block(cx, cy)
        if b:
            label, order, bid = b
            role = _role_for(label)
        else:
            order, bid, role = 10_000, -1, "body"
        order_key = order if isinstance(order, (int, float)) else 10_000
        by_block[bid].append((cy, cx, ln, role))
        block_meta[bid] = order_key

    # Bloecke in Lesereihenfolge; Zeilen *innerhalb* eines Blocks zeilenweise
    # gruppieren (Reihe oben->unten, in der Reihe links->rechts) -> korrekte
    # Wortfolge auch bei wort-zerlegten Titeln.
    items = []
    for bid in sorted(by_block, key=lambda b: (block_meta[b], b)):
        group = by_block[bid]
        hs = [g[2]["bbox"][3] for g in group]
        rh = max(8.0, float(np.median(hs)))
        for cy, cx, ln, role in sorted(group, key=lambda g: (round(g[0] / rh), g[1])):
            items.append((ln, role, bid))

    for ln, role, bid in items:
        color, cov = _sample_text_style(img, ln["bbox"])
        size_px = ln["bbox"][3]        # Zeilenhoehe = echte Glyphenhoehe
        weight = "bold" if (role == "heading" or cov > 0.30) else "normal"
        ir.elements.append(Element(
            type="text", bbox=ln["bbox"], content=ln["text"],
            font="sans-serif", size=size_px * 0.75, weight=weight,
            color=color, role=role, confidence=round(min(ln["score"], 0.95), 3),
            block=bid))

    return ir
