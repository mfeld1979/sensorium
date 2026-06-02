"""OpenCV-Vorverarbeitung fuer den Raster-Pfad.

Deskew (Schieflage korrigieren), optionales Upscaling kleiner Bilder und eine
*Kopie* mit adaptivem Threshold fuer robustere OCR. Wichtig: die Geometrie
(Koordinaten) bezieht sich am Ende auf das **deskewte** Farbbild, damit OCR
und Render-Diff im selben Raum arbeiten.
"""
from __future__ import annotations

import io

import cv2
import numpy as np
from PIL import Image


def _png_to_bgr(png: bytes) -> np.ndarray:
    im = Image.open(io.BytesIO(png)).convert("RGB")
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


def _bgr_to_png(bgr: np.ndarray) -> bytes:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    return buf.getvalue()


def _deskew_angle(gray: np.ndarray) -> float:
    """Schaetzt den Schieflagewinkel ueber die Textmaske (-15..15 Grad)."""
    thr = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thr > 0))
    if len(coords) < 50:
        return 0.0
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = 90 + angle
    if abs(angle) > 15:
        return 0.0
    return float(angle)


def preprocess(png: bytes, min_width: int = 1000) -> dict:
    """Gibt ein Dict mit aufbereiteten Varianten + Skalierungsfaktor zurueck.

    Keys: ``color_png`` (deskewt, ggf. hochskaliert -- Referenz fuer Geometrie),
    ``binary_png`` (adaptiver Threshold), ``scale`` (angewandter Upscale-Faktor),
    ``angle`` (korrigierter Winkel), ``size`` (w, h des color_png).
    """
    bgr = _png_to_bgr(png)
    h, w = bgr.shape[:2]

    # 1) Upscaling kleiner Bilder (bessere OCR-Genauigkeit)
    scale = 1.0
    if w < min_width:
        scale = min_width / w
        bgr = cv2.resize(bgr, (int(w * scale), int(h * scale)),
                         interpolation=cv2.INTER_CUBIC)

    # 2) Deskew
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    angle = _deskew_angle(gray)
    if abs(angle) > 0.1:
        gh, gw = bgr.shape[:2]
        m = cv2.getRotationMatrix2D((gw / 2, gh / 2), angle, 1.0)
        bgr = cv2.warpAffine(bgr, m, (gw, gh),
                             flags=cv2.INTER_CUBIC,
                             borderMode=cv2.BORDER_REPLICATE)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # 3) Adaptive Threshold-Variante (nur als OCR-Hilfe)
    binary = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)

    bh, bw = bgr.shape[:2]
    return {
        "color_png": _bgr_to_png(bgr),
        "binary_png": _bgr_to_png(cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR)),
        "scale": scale,
        "angle": angle,
        "size": (bw, bh),
    }
