import os, sys, tempfile, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.pipeline import adapters
from app.pipeline.emitters import markdown as md

d = tempfile.mkdtemp()
ad = tempfile.mkdtemp()

def w(name, content, mode="w"):
    p = os.path.join(d, name)
    if mode == "w":
        open(p, "w", encoding="utf-8").write(content)
    return p

# json
w("a.json", '[{"name":"Apfel","preis":"1,20"},{"name":"Birne","preis":"0,90"}]')
# xml (Datensaetze)
w("a.xml", '<produkte><p><name>Apfel</name><preis>1,20</preis></p>'
           '<p><name>Birne</name><preis>0,90</preis></p>'
           '<p><name>Kirsche</name><preis>3,50</preis></p></produkte>')
# eml (binär schreiben, sonst verdoppelt Windows die \r)
open(os.path.join(d, "a.eml"), "wb").write(
    ("From: a@x.de\r\nTo: b@y.de\r\nSubject: Angebot Reinigung\r\n"
     "Date: Mon, 1 Jun 2026 10:00:00 +0000\r\n\r\nHallo,\r\n\r\n"
     "anbei unser Angebot über 500 €.\r\n\r\nGruß").encode("utf-8"))
# rtf
w("a.rtf", r"{\rtf1\ansi\deff0 Erste Zeile.\par Zweite Zeile mit Inhalt.\par}")

# odt (zip mit content.xml)
ODT = ('<?xml version="1.0"?><office:document-content '
       'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
       'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
       '<office:body><office:text>'
       '<text:h text:outline-level="1">Bericht</text:h>'
       '<text:p>Ein Absatz Text.</text:p>'
       '<text:p>Noch ein Absatz.</text:p>'
       '</office:text></office:body></office:document-content>')
with zipfile.ZipFile(os.path.join(d, "a.odt"), "w") as z:
    z.writestr("content.xml", ODT)

# odp (2 Folien)
ODP = ('<?xml version="1.0"?><office:document-content '
       'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
       'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
       'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
       'xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0">'
       '<office:body><office:presentation>'
       '<draw:page><draw:frame><draw:text-box>'
       '<text:h text:outline-level="1">Folie Eins</text:h>'
       '<text:p>Punkt A</text:p></draw:text-box></draw:frame></draw:page>'
       '<draw:page><draw:frame><draw:text-box>'
       '<text:h text:outline-level="1">Folie Zwei</text:h>'
       '<text:p>Punkt B</text:p></draw:text-box></draw:frame></draw:page>'
       '</office:presentation></office:body></office:document-content>')
with zipfile.ZipFile(os.path.join(d, "a.odp"), "w") as z:
    z.writestr("content.xml", ODP)

# epub (1 Kapitel)
CH = ('<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head>'
      '<title>Kapitel 1</title></head><body><h1>Einleitung</h1>'
      '<p>Dies ist der Kapiteltext.</p></body></html>')
OPF = ('<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0">'
       '<manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
       '</manifest><spine><itemref idref="c1"/></spine></package>')
CONT = ('<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        '</rootfiles></container>')
with zipfile.ZipFile(os.path.join(d, "a.epub"), "w") as z:
    z.writestr("mimetype", "application/epub+zip")
    z.writestr("META-INF/container.xml", CONT)
    z.writestr("OEBPS/content.opf", OPF)
    z.writestr("OEBPS/ch1.xhtml", CH)

for fn in ["a.json", "a.xml", "a.eml", "a.rtf", "a.odt", "a.odp", "a.epub"]:
    try:
        docs = adapters.adapt(os.path.join(d, fn), ad)
        print(f"--- {fn}: {len(docs)} doc(s) ---")
        for di, doc in enumerate(docs):
            for ln in md.emit(doc).splitlines()[:5]:
                print(f"   [{di}] {ln}")
    except Exception as e:
        import traceback; traceback.print_exc()
        print(f"--- {fn}: FEHLER {e!r}")
