import sys, os, collections
import fitz  # PyMuPDF

pdf = sys.argv[1]
outdir = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(__file__)
doc = fitz.open(pdf)
n = len(doc)
print(f"Seiten: {n}")

native = raster = 0
textlens = []
sizes = collections.Counter()
for i, page in enumerate(doc):
    t = page.get_text("text").strip()
    textlens.append(len(t))
    imgs = len(page.get_images(full=True))
    r = page.rect
    sizes[(round(r.width), round(r.height))] += 1
    if len(t) >= 8:
        native += 1
    else:
        raster += 1

print(f"Nativer Textlayer: {native}  |  Bild/ohne-Text: {raster}")
print(f"Text-Laenge: min={min(textlens)} median={sorted(textlens)[n//2]} max={max(textlens)}")
print("Haeufigste Seitengroessen (pt):")
for sz, c in sizes.most_common(4):
    print(f"   {sz[0]}x{sz[1]}pt  -> {c} Seiten")

# Stichproben rendern
samples = [1, 5, 30, 60, 100, 150, 200]
samples = [s for s in samples if s <= n]
os.makedirs(outdir, exist_ok=True)
for s in samples:
    pix = doc[s-1].get_pixmap(dpi=110)
    p = os.path.join(outdir, f"_pdf_p{s:03d}.png")
    pix.save(p)
print("Rendered:", ", ".join(f"p{s}" for s in samples))
