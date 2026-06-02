"""Raster-/Bild-Pfad: Struktur wird *rekonstruiert*.

Ablauf: OpenCV-Vorverarbeitung -> PaddleOCR (Geometrie + Text, exakt) ->
VLMProvider (Rolle + Lesereihenfolge) -> Nicht-Text-Grafiken als Bildausschnitte
-> Zusammenfuehrung in die IR.

Grundsatz: **Koordinaten kommen immer aus OCR/Bildanalyse**, nie aus dem VLM.
Das VLM liefert nur semantische Rollen und Lesereihenfolge.

Visuelle Rekonstruktion: Bereiche mit visuellem Inhalt (Icons, Logos, farbige
Flaechen, kleine Illustrationen), die *nicht* von OCR-Text abgedeckt sind,
werden aus dem Original pixelgenau ausgeschnitten und als ``image``-Elemente
eingebettet. So bleiben Icons und Farbflaechen erhalten, ohne sie zu vektorisieren.
"""
from __future__ import annotations

import io
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image

from .ir import Document, Element, Page
from .preprocess import preprocess
from .vlm.base import VLMProvider


# ---------------------------------------------------------------------------
# PaddleOCR-Wrapper (lazy, einmalig instanziiert)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _get_ocr():
    """Instanziiert PaddleOCR einmalig. Wirft mit klarer Meldung, wenn fehlt."""
    try:
        from paddleocr import PaddleOCR
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "PaddleOCR ist nicht installiert/ladbar. Bitte den OCR-Stack "
            "installieren (siehe README). Urspruenglicher Fehler: " + str(exc)
        ) from exc
    # enable_mkldnn=False umgeht einen oneDNN/PIR-Bug von PaddlePaddle 3.x auf
    # CPU. Doc-Orientation/Unwarping aus -- Deskew macht bereits OpenCV.
    try:
        return PaddleOCR(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=True,
            lang="german",
            enable_mkldnn=False,
        )
    except TypeError:
        # Aeltere/abweichende Signatur: ohne mkldnn-Kwarg.
        return PaddleOCR(use_textline_orientation=True, lang="german")


def _run_ocr(image_png: bytes) -> list[dict]:
    """Fuehrt OCR aus und normalisiert das Ergebnis zu Regions.

    Region: ``{"bbox": [x,y,w,h], "text": str, "score": float, "poly": [...]}``
    Robust gegen die unterschiedlichen Result-Formate der PaddleOCR-Versionen.
    """
    ocr = _get_ocr()
    arr = np.array(Image.open(io.BytesIO(image_png)).convert("RGB"))

    raw = None
    if hasattr(ocr, "predict"):
        try:
            raw = ocr.predict(arr)
        except Exception:
            raw = None
    if raw is None:
        raw = ocr.ocr(arr)

    regions: list[dict] = []

    # Format A (PaddleOCR 3.x .predict): Liste von dicts mit rec_texts/rec_polys
    if raw and isinstance(raw, list) and raw and isinstance(raw[0], dict):
        res = raw[0]
        texts = res.get("rec_texts", [])
        scores = res.get("rec_scores", [])
        polys = res.get("rec_polys", res.get("dt_polys", []))
        for i, text in enumerate(texts):
            poly = polys[i] if i < len(polys) else None
            if poly is None:
                continue
            regions.append(_region(np.array(poly), text,
                                   float(scores[i]) if i < len(scores) else 0.9))
        return regions

    # Format B (klassisch .ocr): [[ [poly, (text, score)], ... ]]
    page = raw[0] if raw and isinstance(raw[0], list) else raw
    for line in page or []:
        try:
            poly, (text, score) = line[0], line[1]
        except Exception:
            continue
        regions.append(_region(np.array(poly), text, float(score)))
    return regions


def _region(poly: np.ndarray, text: str, score: float) -> dict:
    xs, ys = poly[:, 0], poly[:, 1]
    x, y = float(xs.min()), float(ys.min())
    w, h = float(xs.max() - xs.min()), float(ys.max() - ys.min())
    return {"bbox": [x, y, w, h], "text": text, "score": score,
            "poly": poly.tolist()}


# ---------------------------------------------------------------------------
# Farb-/Stil-Schaetzung aus dem Bild
# ---------------------------------------------------------------------------

def _estimate_bg(crop: np.ndarray) -> np.ndarray:
    """Schaetzt die Hintergrundfarbe einer Region (haeufigste/hellste Randfarbe)."""
    h, w = crop.shape[:2]
    border = np.concatenate([
        crop[0, :], crop[-1, :], crop[:, 0], crop[:, -1],
    ]).reshape(-1, 3)
    # Median des helleren Drittels -> robust gegen Tinte am Rand.
    lum = border @ np.array([0.299, 0.587, 0.114])
    bright = border[lum >= np.percentile(lum, 50)]
    return np.median(bright if len(bright) else border, axis=0)


def _sample_text_style(img: np.ndarray, bbox: list[float]) -> tuple[str, float]:
    """Schaetzt (Textfarbe, Tinten-Deckung) aus der Region.

    Textfarbe = Median der Pixel, die am weitesten von der lokalen
    Hintergrundfarbe entfernt sind (die eigentliche Tinte -- damit kommt die
    gruene Ueberschrift auch gruen heraus, nicht ausgewaschen).
    Tinten-Deckung dient (adaptiv) der Bold-Erkennung im Aufrufer.
    """
    x, y, w, h = (int(round(v)) for v in bbox)
    H, W = img.shape[:2]
    x, y = max(0, x), max(0, y)
    x2, y2 = min(W, x + max(1, w)), min(H, y + max(1, h))
    crop = img[y:y2, x:x2]
    if crop.size == 0:
        return "#000000", 0.0
    bg = _estimate_bg(crop)
    flat = crop.reshape(-1, 3).astype(np.float64)
    dist = np.linalg.norm(flat - bg, axis=1)
    thr = max(40.0, dist.max() * 0.5)
    ink = flat[dist > thr]
    if len(ink) < 5:
        ink = flat[dist > np.median(dist)]
    color = np.median(ink, axis=0) if len(ink) else np.array([0, 0, 0])
    coverage = float((dist > max(40.0, dist.max() * 0.35)).mean())
    return _rgb_hex(color), coverage


def _rgb_hex(rgb) -> str:
    r, g, b = (max(0, min(255, int(round(float(c))))) for c in rgb[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def dominant_palette(image_png: bytes, k: int = 6) -> list[str]:
    """Grobe Farbpalette (haeufigste Farben) fuer Sektion 1."""
    img = np.array(Image.open(io.BytesIO(image_png)).convert("RGB"))
    small = img[::max(1, img.shape[0] // 100), ::max(1, img.shape[1] // 100)]
    pix = (small.reshape(-1, 3) // 24 * 24)
    colors, counts = np.unique(pix, axis=0, return_counts=True)
    order = np.argsort(-counts)[:k]
    return [_rgb_hex(colors[i]) for i in order]


# ---------------------------------------------------------------------------
# Nicht-Text-Grafiken erkennen und ausschneiden
# ---------------------------------------------------------------------------

def detect_graphic_regions(img: np.ndarray, text_regions: list[dict],
                           p: "RasterParams | None" = None) -> list[list[float]]:
    """Findet Bildbereiche mit visuellem Inhalt, die nicht von Text abgedeckt sind.

    Liefert eine Liste von bboxes ``[x, y, w, h]`` (Icons, Logos, farbige
    Flaechen, kleine Illustrationen). Diese werden spaeter aus dem Original
    ausgeschnitten und als ``image``-Elemente eingebettet.
    """
    from .params import RasterParams, calibrated_sat_threshold
    p = p or RasterParams()
    H, W = img.shape[:2]
    page_area = H * W

    # 1) Farbige Grafiken: gesaettigte, nicht zu dunkle Pixel. Das fasst Icons,
    #    Logos und farbige Illustrationen, ignoriert aber schwarzen Text (geringe
    #    Saettigung) und nahezu weisse Karten-Hintergruende. Die Saettigungs-
    #    Schwelle kalibriert sich (Otsu) auf die Palette des Bildes.
    sat_thr = calibrated_sat_threshold(img, p.sat_thr) if p.sat_auto else p.sat_thr
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    sat, val = hsv[:, :, 1], hsv[:, :, 2]
    colored = ((sat > sat_thr) & (val > 40) & (val < 250)).astype(np.uint8)

    # 2) Textbereiche entfernen (leicht dilatiert) -- u. a. farbige Headings,
    #    die OCR bereits als Text erfasst hat.
    text_mask = np.zeros((H, W), np.uint8)
    pad = max(2, int(min(H, W) * 0.004))
    for r in text_regions:
        x, y, w, h = (int(round(v)) for v in r["bbox"])
        cv2.rectangle(text_mask, (max(0, x - pad), max(0, y - pad)),
                      (min(W, x + w + pad), min(H, y + h + pad)), 255, -1)
    graphics = cv2.bitwise_and(colored, colored, mask=cv2.bitwise_not(text_mask))

    # 3) Kleiner Close, der nur eng benachbarte Icon-Teile verbindet (nicht die
    #    ganze Seite). Davor ein Open gegen vereinzelte Specks.
    graphics = cv2.morphologyEx(graphics, cv2.MORPH_OPEN,
                                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    k = max(3, int(min(H, W) * p.graphic_close)) | 1
    graphics = cv2.morphologyEx(graphics, cv2.MORPH_CLOSE,
                                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))

    cnts, _ = cv2.findContours(graphics, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: list[list[float]] = []
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        area = w * h
        if area < page_area * p.graphic_min_area:    # Rauschen
            continue
        if area > page_area * p.graphic_max_area:     # zu gross (ganze Sektion)
            continue
        if w < p.graphic_min_dim or h < p.graphic_min_dim:
            continue
        # Anteil tatsaechlich farbiger Pixel in der Box (gegen sparse Streuung).
        sub = graphics[y:y + h, x:x + w]
        if sub.mean() < p.graphic_density:
            continue
        boxes.append([float(x), float(y), float(w), float(h)])

    return _merge_boxes(boxes)


def _merge_boxes(boxes: list[list[float]], iou_thr: float = 0.2) -> list[list[float]]:
    """Fasst stark ueberlappende Boxen zusammen (vermeidet Doppel-Crops)."""
    boxes = sorted(boxes, key=lambda b: -b[2] * b[3])
    out: list[list[float]] = []
    for b in boxes:
        merged = False
        for o in out:
            if _overlap(b, o) > iou_thr:
                ox, oy = min(o[0], b[0]), min(o[1], b[1])
                ox2 = max(o[0] + o[2], b[0] + b[2])
                oy2 = max(o[1] + o[3], b[1] + b[3])
                o[0], o[1], o[2], o[3] = ox, oy, ox2 - ox, oy2 - oy
                merged = True
                break
        if not merged:
            out.append(list(b))
    return out


def _overlap(a: list[float], b: list[float]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    smaller = min(aw * ah, bw * bh)
    return inter / smaller if smaller > 0 else 0.0


def detect_fill_panels(img: np.ndarray,
                       p: "RasterParams | None" = None) -> list[tuple[list[float], str, float]]:
    """Findet grosse, flache, nicht-weisse Flaechen (Karten/Panels/Balken).

    Liefert ``(bbox, fill_hex, radius)``. Abgrenzung zu Icons: Panels sind
    *gross* und *flach* (geringe innere Detailtiefe), Icons klein/detailreich.
    Panels werden hinter Icons und Text gelegt.
    """
    from .params import RasterParams, calibrated_nonbg_threshold
    p = p or RasterParams()
    H, W = img.shape[:2]
    page_area = H * W

    # Detail-/Flachheitskarte: hoch an Kanten/Glyphen, niedrig auf Flaechen.
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (0, 0), 3)
    detail = cv2.GaussianBlur(cv2.absdiff(gray, blur).astype(np.float32), (0, 0), 15)
    flat = detail < p.panel_detail

    bg = _estimate_bg(img)
    nonbg_thr = (calibrated_nonbg_threshold(img, bg, p.panel_nonbg)
                 if p.panel_nonbg_auto else p.panel_nonbg)
    nonbg = np.abs(img.astype(np.int32) - bg.astype(np.int32)).sum(axis=2) > nonbg_thr
    mask = (flat & nonbg).astype(np.uint8)

    # Loecher (Text/Icons auf der Flaeche) schliessen, Specks entfernen.
    k = max(5, int(min(H, W) * 0.02)) | 1
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))

    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    panels: list[tuple[list[float], str, float]] = []
    for c in cnts:
        x, y, w, h = cv2.boundingRect(c)
        area = w * h
        if area < page_area * p.panel_min_area:    # Panels sind gross
            continue
        if area > page_area * p.panel_max_area:    # kein riesiger Quasi-Hintergrund
            continue
        if w < 60 or h < 40:
            continue
        # Konservativ: nur grob-rechteckige Flaechen (vermeidet "Treppen"-
        # Artefakte aus fragmentierten Regionen). Lieber wenige saubere Panels.
        if cv2.contourArea(c) / max(1, area) < p.panel_fillratio:
            continue
        if max(w, h) / max(1, min(w, h)) > p.panel_aspect_max:
            continue
        comp = np.zeros((H, W), np.uint8)
        cv2.drawContours(comp, [c], -1, 255, -1)
        sel = (comp > 0) & flat
        if int(sel.sum()) < 50:
            continue
        # Fuellfarbe aus den flachen Pixeln; muss klar vom Hintergrund abweichen
        # (trennt echte Tint-Panels sauber von quasi-weissen Flaechen).
        color = np.median(img[sel], axis=0)
        if float(np.abs(color - bg).sum()) < p.panel_color_dist:
            continue
        radius = min(float(min(w, h)) * 0.05, 24.0)
        panels.append(([float(x), float(y), float(w), float(h)],
                       _rgb_hex(color), radius))

    # Grosse zuerst -> liegen hinten.
    panels.sort(key=lambda pp: -pp[0][2] * pp[0][3])
    return panels


def _save_crop(img: np.ndarray, bbox: list[float], asset_dir: str, idx: int) -> str:
    x, y, w, h = (int(round(v)) for v in bbox)
    H, W = img.shape[:2]
    x, y = max(0, x), max(0, y)
    crop = img[y:min(H, y + h), x:min(W, x + w)]
    os.makedirs(asset_dir, exist_ok=True)
    name = f"graphic_{idx:02d}.png"
    Image.fromarray(crop).save(os.path.join(asset_dir, name))
    return name


# ---------------------------------------------------------------------------
# Hauptfunktion
# ---------------------------------------------------------------------------

def extract(image_png: bytes, vlm: VLMProvider, asset_dir: str = "", dpi: int = 96,
            params: "RasterParams | None" = None) -> Document:
    """Rekonstruiert eine IR aus einem Rasterbild (Text + Grafiken)."""
    from .params import RasterParams, load_params
    p = params or load_params() or RasterParams()
    pre = preprocess(image_png)
    color_png = pre["color_png"]
    w, h = pre["size"]
    img = np.array(Image.open(io.BytesIO(color_png)).convert("RGB"))

    regions = _run_ocr(color_png)

    # VLM: Rolle + Lesereihenfolge. Faellt auf Heuristik zurueck, wenn leer.
    hints = vlm.role_hints(color_png, regions)
    if not hints:
        from .vlm.heuristic import HeuristicProvider
        hints = HeuristicProvider().role_hints(color_png, regions)

    return build_ir(img, w, h, regions, hints, asset_dir, dpi, p)


def build_ir(img, w, h, regions, hints, asset_dir, dpi, p) -> Document:
    """Baut die IR aus (bereits vorliegenden) OCR-Regionen + Hints + Params.

    Getrennt von ``extract``, damit der Tuning-Harness denselben Code-Pfad mit
    *gecachten* OCR-Regionen nutzen kann (OCR haengt nicht von den CV-Parametern
    ab, die getunt werden).
    """
    if p is None:
        from .params import load_params
        p = load_params()
    ir = Document(page=Page(w=float(w), h=float(h), unit="px", dpi=dpi),
                  source_path="raster", page_index=0)

    # --- Farbflaechen/Panels als rect-Fuellungen (ganz hinten) -------------
    try:
        for bbox, fill, radius in detect_fill_panels(img, p):
            ir.elements.append(Element(
                type="rect", bbox=bbox, fill=fill, radius=radius, confidence=0.85))
    except Exception as exc:
        print(f"[path_raster] Panel-Erkennung uebersprungen: {exc}")

    # --- Nicht-Text-Grafiken als Bildelemente (dahinter) -------------------
    if asset_dir:
        try:
            graphic_boxes = detect_graphic_regions(img, regions, p)
            for idx, gb in enumerate(graphic_boxes):
                name = _save_crop(img, gb, asset_dir, idx)
                ir.elements.append(Element(
                    type="image", bbox=gb, src=name, confidence=0.9))
        except Exception as exc:  # Grafik-Erkennung darf den Lauf nie kippen
            print(f"[path_raster] Grafik-Erkennung uebersprungen: {exc}")

    # --- Text (nach Lesereihenfolge, liegt vorne) --------------------------
    styles = [_sample_text_style(img, r["bbox"]) for r in regions]
    covs = [c for _, c in styles]
    # Adaptive Bold-Schwelle: deutlich ueber dem Median der Tinten-Deckung.
    med = float(np.median(covs)) if covs else 0.0
    bold_thr = max(p.bold_floor, med * p.bold_factor)

    order = sorted(range(len(regions)), key=lambda i: hints[i].reading_order)
    for i in order:
        r = regions[i]
        hint = hints[i]
        color, cov = styles[i]
        weight = "bold" if cov > bold_thr else "normal"
        size_pt = r["bbox"][3] * 0.75  # px-Hoehe -> grobe pt-Schriftgroesse
        # Confidence kombiniert OCR-Score und VLM-Rollen-Konfidenz.
        conf = round(min(r["score"], 0.99) * 0.6 + hint.confidence * 0.4, 3)
        ir.elements.append(Element(
            type="text", bbox=r["bbox"], content=r["text"],
            font="sans-serif", size=size_pt, weight=weight,
            color=color, role=hint.role, confidence=conf,
        ))

    return ir
