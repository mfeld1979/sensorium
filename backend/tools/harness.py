"""Gemeinsame Bausteine fuer Benchmark & Tuning des Raster-Pfads.

Kernidee: Der eingebaute Render-Diff (SSIM) ist ein *automatisches*
Qualitaetssignal -- ohne menschliche Labels. Damit laesst sich die Pipeline
ueber einen Bildersatz objektiv messen und automatisch optimieren.

OCR wird pro Bild gecached (per Inhalts-Hash), weil OCR nicht von den
CV-Parametern abhaengt, die getunt werden -> Tuning bleibt praktikabel.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image

# app importierbar machen
_BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from app.pipeline import ingest, path_raster as pr, diff   # noqa: E402
from app.pipeline.vlm.heuristic import HeuristicProvider    # noqa: E402

_OCR_CACHE = os.path.join(_BACKEND, ".ocr_cache")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}


def list_images(folder: str) -> list[str]:
    out = []
    for name in sorted(os.listdir(folder)):
        if os.path.splitext(name)[1].lower() in IMAGE_EXTS:
            out.append(os.path.join(folder, name))
    return out


def _prep(image_path: str):
    png = ingest.load_image_as_png(image_path)
    pre = pr.preprocess(png)
    color_png = pre["color_png"]
    w, h = pre["size"]
    img = np.array(Image.open(io.BytesIO(color_png)).convert("RGB"))
    return color_png, img, w, h


def cached_regions(color_png: bytes) -> list[dict]:
    """OCR-Regionen mit Disk-Cache (Schluessel = Inhalts-Hash des Bildes)."""
    os.makedirs(_OCR_CACHE, exist_ok=True)
    key = hashlib.sha1(color_png).hexdigest()[:16]
    cache_file = os.path.join(_OCR_CACHE, f"{key}.json")
    if os.path.isfile(cache_file):
        with open(cache_file, encoding="utf-8") as f:
            return json.load(f)
    regions = pr._run_ocr(color_png)
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(regions, f)
    return regions


def evaluate(image_path: str, params) -> dict:
    """Baut die IR mit gegebenen Params, rendert und misst SSIM gegen das Bild."""
    color_png, img, w, h = _prep(image_path)
    regions = cached_regions(color_png)
    hints = HeuristicProvider().role_hints(color_png, regions)
    with tempfile.TemporaryDirectory() as ad:
        ir = pr.build_ir(img, w, h, regions, hints, ad, 96, params)
        res = diff.compute_diff(ir, color_png, ad)
    n_img = sum(1 for e in ir.elements if e.type == "image")
    n_rect = sum(1 for e in ir.elements if e.type == "rect")
    n_text = sum(1 for e in ir.elements if e.type == "text")
    return {
        "image": os.path.basename(image_path),
        "ssim": res.global_ssim,
        "graphics": n_img, "panels": n_rect, "texts": n_text,
        "unsure": len(res.unsure_indices),
    }


def mean_ssim(folder: str, params) -> tuple[float, list[dict]]:
    rows = [evaluate(p, params) for p in list_images(folder)]
    m = float(np.mean([r["ssim"] for r in rows])) if rows else 0.0
    return m, rows
