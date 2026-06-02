"""Offline-Selbst-Tuning des Raster-Pfads gegen den eingebauten SSIM-Diff.

Die "Lernschicht": ueber einen Bildersatz werden die strukturellen Parameter
per Zufallssuche so optimiert, dass das *mittlere Render-Diff-SSIM* maximal
wird -- vollautomatisch, ohne menschliche Labels, ohne APIs. Das Ergebnis wird
nach ``tuned_params.json`` geschrieben und von der Pipeline geladen.

Selbst-kalibrierende Schwellen (Saettigung via Otsu, nonbg via Rauschpegel)
bleiben an -- getunt werden nur die verbleibenden Konstanten.

Aufruf (in der venv):
    python tools/tune.py [BILDORDNER] [--trials 30]
"""
from __future__ import annotations

import argparse
import json
import os
import random

import harness
from app.pipeline.params import RasterParams

# Tunebare Parameter: (Name, min, max). Selbst-kalibrierende bleiben fix.
SPACE = {
    "graphic_density":   (0.05, 0.20),
    "graphic_close":     (0.003, 0.012),
    "graphic_min_area":  (0.0001, 0.0008),
    "graphic_max_area":  (0.12, 0.30),
    "panel_fillratio":   (0.30, 0.70),
    "panel_color_dist":  (16.0, 40.0),
    "panel_min_area":    (0.008, 0.030),
    "bold_factor":       (1.2, 1.8),
}


def sample(rng: random.Random) -> RasterParams:
    p = RasterParams()
    for name, (lo, hi) in SPACE.items():
        setattr(p, name, round(rng.uniform(lo, hi), 5))
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?",
                    default=os.path.join(harness._BACKEND, "..", "samples"))
    ap.add_argument("--trials", type=int, default=30)
    ap.add_argument("--out", default=os.path.join(harness._BACKEND, "tuned_params.json"))
    args = ap.parse_args()

    rng = random.Random(0)
    imgs = harness.list_images(args.folder)
    print(f"Tuning ueber {len(imgs)} Bild(er), {args.trials} Trials …\n")

    # Trial 0 = Defaults (Baseline).
    best_p = RasterParams()
    best_m, _ = harness.mean_ssim(args.folder, best_p)
    print(f"[ 0] Default            mean SSIM = {best_m:.4f}")

    for t in range(1, args.trials + 1):
        cand = sample(rng)
        m, _ = harness.mean_ssim(args.folder, cand)
        flag = ""
        if m > best_m:
            best_m, best_p = m, cand
            flag = "  <- neuer Bestwert"
        print(f"[{t:2}] mean SSIM = {m:.4f}{flag}")

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(best_p.to_json())
    print(f"\nBestes mittleres SSIM: {best_m:.4f}")
    print(f"Geschrieben nach: {args.out}")
    print("Wird von der Pipeline automatisch geladen (load_params).")


if __name__ == "__main__":
    main()
