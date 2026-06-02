"""Format-Adapter: Office-Dateien -> IR (dieselbe Document/Element-Struktur).

Struktur-tragende Formate bringen ihre Logik mit (Folien-Shapes, Word-
Ueberschriften, Excel-Zellen). Der Adapter parst sie *direkt* in die IR --
ohne OCR/Lesereihenfolge-Rekonstruktion. Downstream (Markdown/Typst/HTML/React/
Entitaeten/Graph/RAG) bleibt unveraendert.

  - PPTX : Folie = Seite; Shapes -> Text/Bild/Tabelle mit echten Positionen.
  - DOCX : Fluss -> Bloecke (Ueberschriften/Absaetze/Listen/Tabellen), auf einer
           synthetischen Seite vertikal gestapelt (block-id pro Block).
  - XLSX : Blatt = Seite; benutzter Bereich -> Tabellen-Element.
"""
from __future__ import annotations

import csv as _csv
import os
import re
from functools import lru_cache

from .ir import Document, Element, Page

_EMU_PER_PX = 9525.0          # 96 dpi
_EMU_PER_PT = 12700.0

OFFICE_EXT = {".pptx", ".docx", ".xlsx"}
# Alle struktur-tragenden Formate (direkt geparst, kein OCR).
ADAPTER_EXT = OFFICE_EXT | {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".html", ".htm",
    ".rtf", ".odt", ".ods", ".odp", ".epub", ".eml", ".msg", ".json", ".xml"}


@lru_cache(maxsize=8)
def adapt(file_path: str, asset_dir: str) -> tuple:
    """Parst eine struktur-tragende Datei in IR-Documents (eine je Seite)."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pptx":
        return tuple(_pptx(file_path, asset_dir))
    if ext == ".docx":
        return tuple(_docx(file_path, asset_dir))
    if ext == ".xlsx":
        return tuple(_xlsx(file_path))
    if ext == ".txt":
        return (_flow_doc(_txt_items(_read_text(file_path))),)
    if ext in (".md", ".markdown"):
        return (_flow_doc(_md_items(_read_text(file_path))),)
    if ext in (".csv", ".tsv"):
        return (_csv_doc(file_path, "\t" if ext == ".tsv" else ","),)
    if ext in (".html", ".htm"):
        return (_flow_doc(_html_items(_read_text(file_path))),)
    if ext == ".rtf":
        return (_flow_doc(_rtf_items(file_path)),)
    if ext in (".odt", ".ods"):
        return (_flow_doc(_odf_items(file_path)),)
    if ext == ".odp":
        return tuple(_odp(file_path))
    if ext == ".epub":
        return tuple(_epub(file_path))
    if ext == ".eml":
        return (_flow_doc(_eml_items(file_path)),)
    if ext == ".msg":
        return (_flow_doc(_msg_items(file_path)),)
    if ext == ".json":
        return (_flow_doc(_json_items(file_path)),)
    if ext == ".xml":
        return (_flow_doc(_xml_items(file_path)),)
    raise ValueError(f"Kein Adapter fuer {ext}")


def page_count(file_path: str) -> int:
    """Seitenzahl ohne vollstaendiges Parsen (fuer die Klassifizierung)."""
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".pptx":
            from pptx import Presentation
            return len(Presentation(file_path).slides)
        if ext == ".xlsx":
            from openpyxl import load_workbook
            return len(load_workbook(file_path, read_only=True).worksheets)
        if ext == ".odp":
            return max(1, len(_odp(file_path)))
        if ext == ".epub":
            return max(1, len(_epub(file_path)))
    except Exception:
        return 1
    return 1


def badge_for(ext: str) -> str:
    return {".pptx": "PowerPoint-Folien", ".docx": "Word-Dokument",
            ".xlsx": "Excel-Tabelle", ".txt": "Textdatei",
            ".md": "Markdown", ".markdown": "Markdown",
            ".csv": "CSV-Tabelle", ".tsv": "TSV-Tabelle",
            ".html": "HTML-Seite", ".htm": "HTML-Seite",
            ".rtf": "RTF-Dokument", ".odt": "OpenDocument Text",
            ".ods": "OpenDocument Tabelle", ".odp": "OpenDocument Präsentation",
            ".epub": "E-Book (EPUB)", ".eml": "E-Mail", ".msg": "Outlook-E-Mail",
            ".json": "JSON-Daten", ".xml": "XML-Daten"}.get(ext, "Dokument")


def _read_text(path: str) -> str:
    # utf-8-sig entfernt ein evtl. BOM (sonst bricht z. B. json.loads).
    with open(path, "rb") as f:
        return f.read().decode("utf-8-sig", errors="replace")


# ---------------------------------------------------------------------------
# PowerPoint
# ---------------------------------------------------------------------------

def _pptx(path: str, asset_dir: str) -> list[Document]:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    prs = Presentation(path)
    W = prs.slide_width / _EMU_PER_PX
    H = prs.slide_height / _EMU_PER_PX
    docs: list[Document] = []
    for si, slide in enumerate(prs.slides):
        doc = Document(page=Page(w=float(W), h=float(H), unit="px", dpi=96),
                       source_path="native", page_index=si)
        block = 0
        for shape in slide.shapes:
            x = (shape.left or 0) / _EMU_PER_PX
            y = (shape.top or 0) / _EMU_PER_PX
            w = (shape.width or 0) / _EMU_PER_PX
            h = (shape.height or 0) / _EMU_PER_PX
            try:
                if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    name = _save_blob(shape.image.blob, shape.image.ext,
                                      asset_dir, f"s{si}_{block}")
                    doc.elements.append(Element(type="image", bbox=[x, y, w, h],
                                                src=name, confidence=1.0))
                    block += 1
                elif shape.has_table:
                    cells = [[c.text for c in row.cells] for row in shape.table.rows]
                    doc.elements.append(Element(type="table", bbox=[x, y, w, h],
                                                cells=cells, confidence=1.0))
                    block += 1
                elif shape.has_text_frame and shape.text_frame.text.strip():
                    is_title = bool(shape.is_placeholder
                                    and shape.placeholder_format.idx == 0)
                    paras = [p for p in shape.text_frame.paragraphs if p.text.strip()]
                    ph = h / max(1, len(paras))
                    for ppi, para in enumerate(paras):
                        size_pt = _para_size(para, 30 if is_title else 16)
                        color = _para_color(para)
                        doc.elements.append(Element(
                            type="text", bbox=[x, y + ppi * ph, w, ph],
                            content=para.text.strip(),
                            font="sans-serif", size=size_pt,
                            weight="bold" if is_title else "normal",
                            color=color,
                            role="heading" if is_title else "body",
                            confidence=1.0, block=block))
                        block += 1   # jeder Absatz = eigene Zeile (Bullet)
            except Exception:
                continue
        # Sprechernotizen als caption (wertvoll fuer RAG) ----------------
        try:
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    doc.elements.append(Element(
                        type="text", bbox=[0, H, W, 14], content=notes,
                        font="sans-serif", size=9, role="caption",
                        confidence=1.0, block=block))
        except Exception:
            pass
        docs.append(doc)
    return docs


def _para_size(para, default: float) -> float:
    try:
        for r in para.runs:
            if r.font.size:
                return float(r.font.size) / _EMU_PER_PT
        if para.font.size:
            return float(para.font.size) / _EMU_PER_PT
    except Exception:
        pass
    return float(default)


def _para_color(para) -> str:
    try:
        for r in para.runs:
            c = r.font.color
            if c and c.type is not None and c.rgb is not None:
                return "#" + str(c.rgb)
    except Exception:
        pass
    return "#222222"


def _save_blob(blob: bytes, ext: str, asset_dir: str, key: str) -> str:
    os.makedirs(asset_dir, exist_ok=True)
    ext = (ext or "png").lstrip(".")
    name = f"office_{key}.{ext}"
    with open(os.path.join(asset_dir, name), "wb") as f:
        f.write(blob)
    return name


# ---------------------------------------------------------------------------
# Word
# ---------------------------------------------------------------------------

def _docx(path: str, asset_dir: str) -> list[Document]:
    from docx import Document as Docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    d = Docx(path)
    W = 794.0                       # A4 @96 dpi
    elems: list[Element] = []
    y = 40.0
    block = 0
    for child in _iter_block_items(d, Paragraph, Table):
        if isinstance(child, Paragraph):
            text = child.text.strip()
            if not text:
                continue
            style = (child.style.name or "") if child.style else ""
            role, size = _docx_role(style)
            h = size * 1.5
            elems.append(Element(type="text", bbox=[40, y, 714, h],
                                 content=text, font="sans-serif", size=size,
                                 weight="bold" if role == "heading" else "normal",
                                 color="#1a1a1a", role=role, confidence=1.0,
                                 block=block))
            y += h + 6
            block += 1
        elif isinstance(child, Table):
            cells = [[c.text for c in row.cells] for row in child.rows]
            h = max(24.0, len(cells) * 22.0)
            elems.append(Element(type="table", bbox=[40, y, 714, h],
                                 cells=cells, confidence=1.0, block=block))
            y += h + 12
            block += 1
    page = Page(w=W, h=max(1123.0, y + 40), unit="px", dpi=96)
    doc = Document(page=page, source_path="native", page_index=0)
    doc.elements = elems
    return [doc]


def _docx_role(style: str) -> tuple[str, float]:
    s = style.lower()
    if s == "title":
        return "heading", 30.0
    if s.startswith("heading"):
        lvl = "".join(ch for ch in s if ch.isdigit())
        n = int(lvl) if lvl else 1
        return "heading", max(16.0, 30.0 - (n - 1) * 4)
    if "caption" in s:
        return "caption", 11.0
    return "body", 13.0


def _iter_block_items(parent, Paragraph, Table):
    """Absaetze UND Tabellen in Dokument-Reihenfolge (python-docx-Rezept)."""
    from docx.document import Document as _Doc
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    body = parent.element.body if isinstance(parent, _Doc) else parent
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)
        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Flow-Formate (txt / md / html / csv) -> synthetische Seite, vertikal gestapelt
# ---------------------------------------------------------------------------

def _flow_doc(items: list[dict]) -> Document:
    """Baut eine IR aus einer Block-Liste (kind=text|table) auf synth. A4."""
    W = 794.0
    y = 40.0
    block = 0
    elems: list[Element] = []
    for it in items:
        if it.get("kind") == "table":
            cells = it["cells"]
            h = max(24.0, len(cells) * 22.0)
            elems.append(Element(type="table", bbox=[40, y, 714, h],
                                 cells=cells, confidence=1.0, block=block))
            y += h + 12
        else:
            text = (it.get("content") or "").strip()
            if not text:
                continue
            role = it.get("role", "body")
            size = float(it.get("size", 13))
            h = size * 1.5
            elems.append(Element(type="text", bbox=[40, y, 714, h], content=text,
                                 font="sans-serif", size=size,
                                 weight="bold" if role == "heading" else "normal",
                                 color="#1a1a1a", role=role, confidence=1.0,
                                 block=block))
            y += h + 6
        block += 1
    doc = Document(page=Page(w=W, h=max(1123.0, y + 40), unit="px", dpi=96),
                   source_path="native", page_index=0)
    doc.elements = elems
    return doc


def _txt_items(text: str) -> list[dict]:
    items: list[dict] = []
    for para in re.split(r"\n\s*\n", text):
        p = para.strip()
        if p:
            items.append({"kind": "text", "role": "body", "size": 13,
                          "content": " ".join(p.split())})
    return items


def _md_items(text: str) -> list[dict]:
    items: list[dict] = []
    para: list[str] = []
    tbl: list[str] = []

    def flush_para():
        if para:
            items.append({"kind": "text", "role": "body", "size": 13,
                          "content": " ".join(para).strip()})
            para.clear()

    def flush_tbl():
        if tbl:
            rows = []
            for r in tbl:
                cells = [c.strip() for c in r.strip().strip("|").split("|")]
                if all(set(c) <= set("-: ") for c in cells):
                    continue                      # Trennzeile
                rows.append(cells)
            if rows:
                items.append({"kind": "table", "cells": rows})
            tbl.clear()

    in_code = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            para.append(line)
            continue
        if s.startswith("|") and s.endswith("|") and s.count("|") >= 2:
            flush_para(); tbl.append(s); continue
        flush_tbl()
        if not s:
            flush_para(); continue
        m = re.match(r"(#{1,6})\s+(.*)", s)
        if m:
            flush_para()
            lvl = len(m.group(1))
            items.append({"kind": "text", "role": "heading",
                          "size": max(16, 30 - (lvl - 1) * 3), "content": m.group(2)})
            continue
        b = re.match(r"[-*+]\s+(.*)", s) or re.match(r"\d+\.\s+(.*)", s)
        if b:
            flush_para()
            items.append({"kind": "text", "role": "body", "size": 13,
                          "content": "• " + b.group(1)})
            continue
        para.append(s)
    flush_tbl(); flush_para()
    return items


def _html_items(html: str) -> list[dict]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside",
                     "noscript", "form", "svg"]):
        tag.decompose()
    items: list[dict] = []
    title = soup.title.get_text(strip=True) if soup.title else ""
    if title:
        items.append({"kind": "text", "role": "heading", "size": 30, "content": title})
    main = soup.find("main") or soup.find("article") or soup.body or soup
    for el in main.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "table"]):
        name = el.name
        if name[0] == "h" and name[1:].isdigit():
            txt = el.get_text(" ", strip=True)
            lvl = int(name[1:])
            if txt:
                items.append({"kind": "text", "role": "heading",
                              "size": max(16, 30 - (lvl - 1) * 3), "content": txt})
        elif name == "p":
            txt = el.get_text(" ", strip=True)
            if txt:
                items.append({"kind": "text", "role": "body", "size": 13, "content": txt})
        elif name == "li":
            txt = el.get_text(" ", strip=True)
            if txt:
                items.append({"kind": "text", "role": "body", "size": 13,
                              "content": "• " + txt})
        elif name == "table":
            rows = [[c.get_text(" ", strip=True) for c in r.find_all(["td", "th"])]
                    for r in el.find_all("tr")]
            rows = [r for r in rows if any(c.strip() for c in r)]
            if rows:
                items.append({"kind": "table", "cells": rows})
    return items


def html_doc_from_string(html: str) -> Document:
    """IR aus HTML-String (fuer den Crawler -- ohne Datei-Umweg)."""
    return _flow_doc(_html_items(html))


def _trunc(v, n=200) -> str:
    return (" ".join(str(v).split()))[:n]


# --- RTF ---
def _rtf_items(path: str) -> list[dict]:
    from striprtf.striprtf import rtf_to_text
    return _txt_items(rtf_to_text(_read_text(path)))


# --- OpenDocument (odt/ods/odp) ---
def _odf_root(path: str):
    import zipfile
    from lxml import etree
    with zipfile.ZipFile(path) as z:
        return etree.fromstring(z.read("content.xml"))


def _ln(el) -> str:
    from lxml import etree
    return etree.QName(el).localname


def _odf_walk(el, items: list[dict]):
    for child in el:
        ln = _ln(child)
        if ln == "table":                       # table:table
            rows = []
            for r in child.iter():
                if _ln(r) == "table-row":
                    cells = [" ".join("".join(c.itertext()).split())
                             for c in r if _ln(c) == "table-cell"]
                    if any(cells):
                        rows.append(cells)
            if rows:
                items.append({"kind": "table", "cells": rows})
        elif ln == "h":                          # text:h (Ueberschrift)
            txt = " ".join("".join(child.itertext()).split())
            if txt:
                lvl = 1
                for k, v in child.attrib.items():
                    if k.endswith("outline-level"):
                        try: lvl = int(v)
                        except ValueError: pass
                items.append({"kind": "text", "role": "heading",
                              "size": max(16, 30 - (lvl - 1) * 3), "content": txt})
        elif ln == "p":                          # text:p
            txt = " ".join("".join(child.itertext()).split())
            if txt:
                items.append({"kind": "text", "role": "body", "size": 13,
                              "content": txt})
        else:
            _odf_walk(child, items)              # in Container absteigen


def _odf_items(path: str) -> list[dict]:
    items: list[dict] = []
    _odf_walk(_odf_root(path), items)
    return items


def _odp(path: str) -> list[Document]:
    root = _odf_root(path)
    docs = []
    for pg in root.iter():
        if _ln(pg) == "page":                    # draw:page = Folie
            items: list[dict] = []
            _odf_walk(pg, items)
            docs.append(_flow_doc(items))
    return docs or [_flow_doc(_odf_items(path))]


# --- EPUB (Kapitel = Seiten via Spine) ---
def _epub(path: str) -> list[Document]:
    import os as _os
    import zipfile
    from lxml import etree
    docs = []
    with zipfile.ZipFile(path) as z:
        try:
            cont = etree.fromstring(z.read("META-INF/container.xml"))
            opf_path = cont.find(".//{*}rootfile").get("full-path")
            opf = etree.fromstring(z.read(opf_path))
        except Exception:
            return [_flow_doc([])]
        base = _os.path.dirname(opf_path)
        manifest = {it.get("id"): it.get("href")
                    for it in opf.iter("{*}item") if it.get("id")}
        for ref in opf.iter("{*}itemref"):
            href = manifest.get(ref.get("idref"))
            if not href:
                continue
            full = (base + "/" + href if base else href).replace("\\", "/")
            try:
                html = z.read(full).decode("utf-8", errors="replace")
            except KeyError:
                continue
            items = _html_items(html)
            if items:
                docs.append(_flow_doc(items))
    return docs or [_flow_doc([])]


# --- E-Mail (eml/msg) ---
def _eml_items(path: str) -> list[dict]:
    import email
    from email import policy
    with open(path, "rb") as f:
        msg = email.message_from_binary_file(f, policy=policy.default)
    items = [{"kind": "text", "role": "heading", "size": 22,
              "content": msg.get("subject", "(ohne Betreff)")}]
    items.append({"kind": "text", "role": "caption", "size": 11,
                  "content": f"Von: {msg.get('from','')} · An: {msg.get('to','')}"
                             f" · {msg.get('date','')}"})
    try:
        body = msg.get_body(preferencelist=("plain", "html"))
        if body is not None:
            content = body.get_content()
            if body.get_content_type() == "text/html":
                items += _html_items(content)
            else:
                items += _txt_items(content)
    except Exception:
        pass
    atts = [a.get_filename() for a in msg.iter_attachments() if a.get_filename()]
    if atts:
        items.append({"kind": "text", "role": "caption", "size": 11,
                      "content": "Anhänge: " + ", ".join(atts)})
    return items


def _msg_items(path: str) -> list[dict]:
    import extract_msg
    m = extract_msg.Message(path)
    items = [{"kind": "text", "role": "heading", "size": 22,
              "content": m.subject or "(ohne Betreff)"}]
    items.append({"kind": "text", "role": "caption", "size": 11,
                  "content": f"Von: {m.sender or ''} · {m.date or ''}"})
    if m.body:
        items += _txt_items(m.body)
    atts = [a.longFilename or a.shortFilename for a in m.attachments
            if (a.longFilename or a.shortFilename)]
    if atts:
        items.append({"kind": "text", "role": "caption", "size": 11,
                      "content": "Anhänge: " + ", ".join(atts)})
    return items


# --- JSON / XML (strukturierte Daten) ---
def _json_items(path: str) -> list[dict]:
    import json as _json
    data = _json.loads(_read_text(path))
    head = {"kind": "text", "role": "heading", "size": 20,
            "content": os.path.splitext(os.path.basename(path))[0]}
    if isinstance(data, list) and data and all(isinstance(x, dict) for x in data):
        keys = []
        for r in data:
            for k in r:
                if k not in keys:
                    keys.append(k)
        rows = [keys] + [[_trunc(r.get(k, "")) for k in keys] for r in data[:200]]
        return [head, {"kind": "table", "cells": rows}]
    txt = _json.dumps(data, ensure_ascii=False, indent=2)
    return [head, {"kind": "text", "role": "body", "size": 12, "content": txt[:8000]}]


def _xml_items(path: str) -> list[dict]:
    from lxml import etree
    root = etree.parse(path).getroot()
    children = list(root)
    tags = {_ln(c) for c in children}
    if len(children) > 2 and len(tags) <= 2:          # Datensaetze -> Tabelle
        keys: list[str] = []
        recs = []
        for c in children:
            rec = {}
            for sub in c:
                k = _ln(sub)
                rec[k] = (sub.text or "").strip()
                if k not in keys:
                    keys.append(k)
            recs.append(rec)
        rows = [keys] + [[rec.get(k, "") for k in keys] for rec in recs[:200]]
        return [{"kind": "text", "role": "heading", "size": 20, "content": _ln(root)},
                {"kind": "table", "cells": rows}]
    text = " ".join(t.strip() for t in root.itertext() if t and t.strip())
    return [{"kind": "text", "role": "heading", "size": 20, "content": _ln(root)},
            {"kind": "text", "role": "body", "size": 12, "content": text[:8000]}]


def _csv_doc(path: str, delim: str) -> Document:
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        rows = []
        for r in _csv.reader(f, delimiter=delim):
            rows.append([("" if c is None else str(c)) for c in r[:30]])
            if len(rows) >= 200:
                break
    while rows and not any(c.strip() for c in rows[-1]):
        rows.pop()
    ncol = max((len(r) for r in rows), default=1)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    name = os.path.splitext(os.path.basename(path))[0]
    items = [{"kind": "text", "role": "heading", "size": 20, "content": name},
             {"kind": "table", "cells": rows or [[""]]}]
    return _flow_doc(items)


def _xlsx(path: str) -> list[Document]:
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    docs: list[Document] = []
    for si, ws in enumerate(wb.worksheets):
        rows = []
        for r in ws.iter_rows(values_only=True):
            if r is None:
                continue
            rows.append(["" if v is None else str(v) for v in r[:30]])
            if len(rows) >= 200:
                break
        # leere Rand-Spalten/Zeilen trimmen
        while rows and not any(c.strip() for c in rows[-1]):
            rows.pop()
        if not rows:
            continue
        ncol = max(len(r) for r in rows)
        rows = [r + [""] * (ncol - len(r)) for r in rows]
        page = Page(w=max(400.0, ncol * 120), h=max(200.0, len(rows) * 24 + 60),
                    unit="px", dpi=96)
        doc = Document(page=page, source_path="native", page_index=si)
        doc.elements.append(Element(type="text", bbox=[20, 16, page.w - 40, 30],
                                    content=ws.title, font="sans-serif", size=20,
                                    weight="bold", role="heading", confidence=1.0,
                                    block=0))
        doc.elements.append(Element(type="table", bbox=[20, 56, page.w - 40,
                                    page.h - 76], cells=rows, confidence=1.0,
                                    block=1))
        docs.append(doc)
    return docs
