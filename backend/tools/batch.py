"""Batch-/Scraping-Modus: ein Ordner mit Dateien -> EIN strukturierter Datensatz.

Verarbeitet jedes PDF/Bild im Ordner durch die Pipeline und fuehrt die
Ergebnisse zusammen:
  - merged_catalog.csv   : alle Produkte aller Dateien (+ Spalte 'source')
  - chunks.jsonl         : alle RAG-Chunks (+ 'source'), direkt embeddbar
  - manifest.json        : Uebersicht (Datei, Seiten, Produkte)

Aufruf:
    python tools/batch.py <ORDNER> [AUSGABE-ORDNER]
"""
import os, sys, csv, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.config import Config
from app.pipeline import orchestrator, rag

EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tiff", ".tif", ".bmp", ".heic", ".gif"}


def main():
    folder = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(folder, "_d2e_out")
    os.makedirs(out, exist_ok=True)
    files = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
             if os.path.splitext(f)[1].lower() in EXTS]
    print(f"{len(files)} Datei(en) in {folder}")

    cfg = Config(work_dir=tempfile.mkdtemp(prefix="d2e_batch_"))
    all_products, all_chunks, manifest, cols = [], [], [], ["source", "page"]
    for fp in files:
        name = os.path.basename(fp)
        print(f"  -> {name} …", flush=True)
        token = os.urandom(6).hex()
        os.makedirs(os.path.join(cfg.work_dir, token), exist_ok=True)
        try:
            bundle = orchestrator.run_to_bundle(fp, token, cfg)
        except Exception as exc:
            print(f"     Fehler: {exc!r}")
            continue
        prods = (bundle.get("catalog") or {}).get("products", [])
        for p in prods:
            row = {"source": name, **p}
            all_products.append(row)
            for k in p:
                if k not in cols:
                    cols.append(k)
        for c in rag.to_chunks(bundle):
            all_chunks.append({"source": name, **c})
        manifest.append({"source": name, "pages": bundle.get("page_count", 0),
                         "products": len(prods)})

    with open(os.path.join(out, "merged_catalog.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(all_products)
    with open(os.path.join(out, "chunks.jsonl"), "w", encoding="utf-8") as f:
        for c in all_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"\nFertig: {len(all_products)} Produkte, {len(all_chunks)} Chunks "
          f"aus {len(manifest)} Datei(en) -> {out}")


if __name__ == "__main__":
    main()
