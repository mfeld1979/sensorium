"""Parameter des Raster-Pfads -- selbst-kalibrierend + tunebar.

Zwei Ebenen der Anpassung, damit *nicht* pro Bild von Hand getunt werden muss:

1. **Selbst-Kalibrierung (Laufzeit):** Schwellen, die stark vom Bildstil
   abhaengen (Farbsaettigung, Hintergrundrauschen), werden aus der *Statistik
   des jeweiligen Bildes* abgeleitet (Otsu / Perzentile). Derselbe Code passt
   sich so an Pastell-, Vivid-, Hell- und Dunkel-Designs an.

2. **Offline-Tuning (Korpus):** Die verbleibenden Konstanten lassen sich per
   ``tools/tune.py`` gegen den eingebauten Render-Diff (SSIM) ueber einen
   Bildersatz optimieren. Das Ergebnis wird als JSON geladen.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict, fields

import cv2
import numpy as np


@dataclass
class RasterParams:
    # --- Grafik-/Icon-Erkennung ---
    sat_auto: bool = True          # Saettigungs-Schwelle per Otsu kalibrieren
    sat_thr: float = 55.0          # Fallback/Manuell
    graphic_min_area: float = 0.0003   # Anteil der Seitenflaeche
    graphic_max_area: float = 0.18
    graphic_min_dim: int = 16
    graphic_close: float = 0.006   # Close-Kernel als Anteil von min(H,W)
    graphic_density: float = 0.10  # min. Anteil farbiger Pixel in der Box

    # --- Farbflaechen/Panels ---
    panel_nonbg_auto: bool = True  # nonbg-Schwelle aus Hintergrundrauschen
    panel_nonbg: float = 12.0
    panel_detail: float = 4.0      # Flachheits-Schwelle
    panel_min_area: float = 0.012
    panel_max_area: float = 0.45
    panel_fillratio: float = 0.45
    panel_color_dist: float = 22.0
    panel_aspect_max: float = 6.0

    # --- Text-Stil ---
    bold_factor: float = 1.4       # Bold, wenn Deckung > factor * Median
    bold_floor: float = 0.22

    # ------------------------------------------------------------------
    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_dict(cls, d: dict) -> "RasterParams":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in known})


def load_params() -> RasterParams:
    """Laedt getunte Parameter aus JSON, falls vorhanden (sonst Defaults).

    Pfad ueber ``D2E_RASTER_PARAMS`` oder ``backend/tuned_params.json``.
    """
    path = os.environ.get("D2E_RASTER_PARAMS")
    if not path:
        here = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        path = os.path.join(here, "tuned_params.json")
    if path and os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as f:
                return RasterParams.from_dict(json.load(f))
        except Exception as exc:  # pragma: no cover
            print(f"[params] tuned_params.json ignoriert: {exc}")
    return RasterParams()


# ---------------------------------------------------------------------------
# Selbst-Kalibrierung aus Bildstatistik
# ---------------------------------------------------------------------------

def calibrated_sat_threshold(img: np.ndarray, fallback: float = 55.0) -> float:
    """Saettigungs-Schwelle, die farbige Grafiken vom (grauen) Text trennt.

    Otsu auf den Saettigungswerten der farbigen Pixel -> passt sich an blasse
    wie kraeftige Paletten an. Bei nahezu grauem Bild greift der Fallback.
    """
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]
    cand = sat[(val > 40) & (val < 250) & (sat > 8)]
    if cand.size < 500 or int(cand.max()) < 40:
        return fallback
    thr, _ = cv2.threshold(cand.astype(np.uint8), 0, 255,
                           cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return float(np.clip(thr, 40.0, 110.0))


def calibrated_nonbg_threshold(img: np.ndarray, bg: np.ndarray,
                               fallback: float = 12.0) -> float:
    """nonbg-Schwelle aus dem Rauschpegel des Hintergrunds.

    Knapp oberhalb der Streuung echter Hintergrundpixel -> erkennt zarte
    Tint-Flaechen, ohne JPEG-Rauschen als Flaeche zu werten.
    """
    dist = np.abs(img.astype(np.int32) - bg.astype(np.int32)).sum(axis=2)
    near = dist[dist < 40]                 # plausible Hintergrundpixel
    if near.size < 1000:
        return fallback
    noise = float(np.percentile(near, 95))
    return float(np.clip(noise * 1.4, 8.0, 30.0))
