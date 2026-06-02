"""Erzeugt ein kleines Test-PDF mit Text, Heading und Rechteck."""
import fitz, sys

doc = fitz.open()
page = doc.new_page(width=420, height=300)
page.draw_rect(fitz.Rect(20, 20, 400, 80), fill=(0.13, 0.4, 0.85))
page.insert_text((40, 60), "Design2Editable", fontsize=26,
                 color=(1, 1, 1), fontname="helv")
page.insert_text((40, 130), "Bild/PDF rein - bearbeitbare Ausgabe raus.",
                 fontsize=13, color=(0.1, 0.1, 0.1), fontname="helv")
page.insert_text((40, 160), "Layout-treu in Typst, HTML und React.",
                 fontsize=13, color=(0.1, 0.1, 0.1), fontname="helv")
page.insert_text((40, 220), "Kleiner Caption-Text als Beispiel.",
                 fontsize=9, color=(0.4, 0.4, 0.4), fontname="helv")
out = sys.argv[1] if len(sys.argv) > 1 else "sample.pdf"
doc.save(out)
print("wrote", out)
