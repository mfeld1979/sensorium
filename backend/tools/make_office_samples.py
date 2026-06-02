import os
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "samples")
os.makedirs(out, exist_ok=True)

# --- PPTX (2 Folien) ---
from pptx import Presentation
from pptx.util import Inches, Pt
prs = Presentation()
s1 = prs.slides.add_slide(prs.slide_layouts[0])
s1.shapes.title.text = "Quartalsbericht Q1 2026"
s1.placeholders[1].text = "Vertrieb & Marketing"
s2 = prs.slides.add_slide(prs.slide_layouts[1])
s2.shapes.title.text = "Umsatz nach Region"
tf = s2.placeholders[1].text_frame
tf.text = "Nord: 1,2 Mio €"
for t in ["Süd: 0,9 Mio €", "West: 1,5 Mio €", "Ost: 0,7 Mio €"]:
    tf.add_paragraph().text = t
s2.notes_slide.notes_text_frame.text = "Westen dank Neukunde XY stark gewachsen."
prs.save(os.path.join(out, "test.pptx"))

# --- DOCX ---
from docx import Document as Docx
d = Docx()
d.add_heading("Projektbericht", 0)
d.add_heading("Zusammenfassung", level=1)
d.add_paragraph("Das Projekt verlief planmäßig und wurde fristgerecht abgeschlossen.")
d.add_heading("Ergebnisse", level=1)
for b in ["Ziel A erreicht", "Ziel B übertroffen", "Budget eingehalten"]:
    d.add_paragraph(b, style="List Bullet")
t = d.add_table(rows=3, cols=2)
t.rows[0].cells[0].text = "Kennzahl"; t.rows[0].cells[1].text = "Wert"
t.rows[1].cells[0].text = "Umsatz"; t.rows[1].cells[1].text = "4,3 Mio €"
t.rows[2].cells[0].text = "Marge"; t.rows[2].cells[1].text = "18 %"
d.save(os.path.join(out, "test.docx"))

# --- XLSX ---
from openpyxl import Workbook
wb = Workbook()
ws = wb.active; ws.title = "Produkte"
ws.append(["Name", "Preis", "Bestand"])
ws.append(["Reiniger A", "9,90 €", 120])
ws.append(["Reiniger B", "14,50 €", 80])
ws.append(["Tuch-Set", "7,90 €", 200])
wb.save(os.path.join(out, "test.xlsx"))

print("samples erstellt: test.pptx, test.docx, test.xlsx")
