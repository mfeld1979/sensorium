"""Vergleich VLM-Provider (Heuristik vs. lokales Qwen3-VL) am selben Bild.

Isoliert den VLM-Beitrag: OCR-Regionen kommen aus dem Cache, nur die
Rolle/Lesereihenfolge-Hints unterscheiden sich. Misst SSIM + zeigt die
Rollen-/Reihenfolge-Zuordnung. Triggert beim ersten Lauf den Modell-Download.

Aufruf (in der venv, VRAM-arm via 4-bit automatisch):
    python tools/qwen_compare.py ../samples/infographic.png
"""
from __future__ import annotations

import io
import os
import sys
import tempfile

import numpy as np
from PIL import Image

import harness
from app.pipeline import path_raster as pr, diff
from app.pipeline.params import RasterParams
from app.pipeline.emitters import markdown as md_emit
from app.pipeline.vlm.heuristic import HeuristicProvider
from app.pipeline.vlm.local_qwen import LocalQwen3VL

_PARAMS = RasterParams()


def build_and_score(img, w, h, regions, hints):
    with tempfile.TemporaryDirectory() as ad:
        ir = pr.build_ir(img, w, h, regions, hints, ad, 96, _PARAMS)
        res = diff.compute_diff(ir, _color_png, ad)
    return ir, res.global_ssim


def show(name, ir, ssim, hints, regions):
    from collections import Counter
    roles = Counter(h.role for h in hints)
    print(f"\n=== {name}: SSIM {ssim:.4f} (Render) ===")
    print("Rollenverteilung:", dict(roles))
    order = sorted(range(len(regions)), key=lambda i: hints[i].reading_order)
    print("Lesereihenfolge (erste 10):")
    for i in order[:10]:
        print(f"   [{hints[i].role:8}] {regions[i]['text'][:46]}")
    print("--- Markdown (erste 16 Zeilen) ---")
    for ln in md_emit.emit(ir).splitlines()[:16]:
        print("   " + ln)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        harness._BACKEND, "..", "samples", "infographic.png")
    _color_png, img, w, h = harness._prep(path)
    regions = harness.cached_regions(_color_png)
    print(f"Bild: {os.path.basename(path)}  Regionen: {len(regions)}")

    h_hints = HeuristicProvider().role_hints(_color_png, regions)
    h_ir, h_ssim = build_and_score(img, w, h, regions, h_hints)
    show("Heuristik", h_ir, h_ssim, h_hints, regions)

    qwen = LocalQwen3VL()
    print("\nLade Qwen3-VL (erster Lauf laedt das Modell) …")
    if not qwen.available():
        print("Qwen3-VL nicht verfuegbar (siehe Meldung oben). Abbruch.")
        sys.exit(1)
    q_hints = qwen.role_hints(_color_png, regions)
    if not q_hints:
        print("Qwen lieferte keine Hints (Inferenz/Parsing leer).")
        sys.exit(1)
    q_ir, q_ssim = build_and_score(img, w, h, regions, q_hints)
    show("Qwen3-VL", q_ir, q_ssim, q_hints, regions)

    print(f"\nHinweis: SSIM misst nur die Pixeltreue (unveraendert, da Render "
          f"absolute bbox nutzt). Der VLM-Nutzen zeigt sich in Rollen + "
          f"Lesereihenfolge (Markdown oben).")
