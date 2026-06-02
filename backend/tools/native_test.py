import os, sys, io
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fitz
from PIL import Image
from app.config import CONFIG
from app.pipeline import path_native, diff
from app.pipeline.emitters import markdown as md_emit, typst as te
from app.pipeline.entities import make_extractor
from collections import Counter

pdf = sys.argv[1]
page = int(sys.argv[2]) if len(sys.argv) > 2 else 5   # 1-basiert
base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ad = os.path.join(base, "tools", "_natassets"); os.makedirs(ad, exist_ok=True)

doc = path_native.extract(pdf, page - 1, ad)
print(f"Seite {page}: {dict(Counter(e.type for e in doc.elements))}")
print(f"Rollen: {dict(Counter(e.role for e in doc.texts()))}")

print("\n=== Markdown (erste 25 Zeilen) ===")
for ln in md_emit.emit(doc).splitlines()[:25]:
    print(ln)

# Render Typst -> PNG
src = te.emit(doc, asset_url="assets")
out = diff.render_typst_to_png(src, ad, doc.page.w)
Image.open(io.BytesIO(out)).save(os.path.join(base, "tools", "_nat_out.png"))

# Original-PNG (fuer Diff + Entities)
with fitz.open(pdf) as d:
    orig = d[page-1].get_pixmap(dpi=150).tobytes("png")
res = diff.compute_diff(doc, orig, ad)
print(f"\nRender-SSIM: {res.global_ssim}  unsicher: {len(res.unsure_indices)}/{len(res.regions)}")

print("\n=== Entitaeten (OpenAI) ===")
ex = make_extractor(CONFIG.entity_provider, api_key=CONFIG.openai_api_key, model=CONFIG.openai_model)
ents = ex.extract(orig, doc) if ex else []
print(f"{len(ents)} Entitaet(en):")
for e in ents:
    print(f"  [{e.type}] {e.fields}")
print("wrote tools/_nat_out.png")
