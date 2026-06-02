"""Benchmark: mittleres Render-Diff-SSIM des Raster-Pfads ueber einen Ordner.

Aufruf (in der venv):
    python tools/benchmark.py [BILDORDNER] [--params tuned_params.json]

Ohne Ordner wird ../samples genutzt. Misst die aktuell geladenen (oder
angegebenen) Parameter -- objektive Generalisierungs-Kennzahl statt Augenmass.
"""
from __future__ import annotations

import argparse
import json
import os

import harness
from app.pipeline.params import RasterParams, load_params


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?",
                    default=os.path.join(harness._BACKEND, "..", "samples"))
    ap.add_argument("--params", default="")
    args = ap.parse_args()

    if args.params and os.path.isfile(args.params):
        params = RasterParams.from_dict(json.load(open(args.params, encoding="utf-8")))
        src = args.params
    else:
        params = load_params()
        src = "geladene/Default-Parameter"

    imgs = harness.list_images(args.folder)
    print(f"Bilder: {len(imgs)} in {os.path.abspath(args.folder)}")
    print(f"Parameter: {src}")
    print(f"{'Bild':32} {'SSIM':>6} {'Grafik':>7} {'Panel':>6} {'Text':>5} {'unsicher':>8}")
    m, rows = harness.mean_ssim(args.folder, params)
    for r in rows:
        print(f"{r['image'][:32]:32} {r['ssim']:6.3f} {r['graphics']:7} "
              f"{r['panels']:6} {r['texts']:5} {r['unsure']:8}")
    print("-" * 70)
    print(f"{'MITTEL':32} {m:6.3f}")


if __name__ == "__main__":
    main()
