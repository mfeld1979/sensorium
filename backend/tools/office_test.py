import os, sys, io, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
from app.pipeline import adapters, diff
from app.pipeline.emitters import markdown as md_emit, typst as te
from collections import Counter

base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for fn in ["test.pptx", "test.docx", "test.xlsx"]:
    path = os.path.join(base, "..", "samples", fn)
    ad = os.path.join(base, "tools", "_off_" + fn.split(".")[-1]); os.makedirs(ad, exist_ok=True)
    docs = adapters.adapt(path, ad)
    print(f"\n===== {fn}: {len(docs)} Seite(n) =====")
    for di, doc in enumerate(docs):
        print(f"  Seite {di+1}: {dict(Counter(e.type for e in doc.elements))} "
              f"page={int(doc.page.w)}x{int(doc.page.h)}")
        md = md_emit.emit(doc)
        for ln in md.splitlines()[:8]:
            print("    " + ln)
        # Render zur Sichtkontrolle (nur 1. Seite)
        if di == 0:
            try:
                png = diff.render_typst_to_png(te.emit(doc, asset_url="assets"), ad, doc.page.w)
                Image.open(io.BytesIO(png)).save(os.path.join(base, "tools", f"_off_{fn.split('.')[0]}_{fn.split('.')[-1]}.png"))
            except Exception as e:
                print("    [render-fehler]", repr(e))
