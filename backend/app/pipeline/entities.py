"""Entity-Layer: zusammengehoerige Elemente -> strukturierte Entitaeten.

Ueber den flachen IR-Elementen (Text/Bild/Rect) liegt eine Bedeutungsebene:
*Entitaeten* (z. B. ein Produkt = Foto + Name + Preis + Groesse + Beschreibung).
Zwei Intelligenz-Stufen, hinter einem Provider-Interface (wie VLMProvider):

- ``HeuristicExtractor``  -- Spatial-Gruppierung (lokal, kein Modell): clustert
  Elemente per Naehe zu Gruppen, ordnet Text-in-Bild dem Bild zu.
- ``OpenAIExtractor``     -- GPT-4o (Vision): gruppiert + typisiert Felder
  (name/preis/...), liest auch Text in Produktbildern. Stufe 2 + 3 in einem.

Umschaltbar per ``ENTITY_PROVIDER``.
"""
from __future__ import annotations

import base64
import io
import json
import re
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict

from .ir import Document


@dataclass
class Entity:
    type: str                       # "product" | "section" | "group" | ...
    fields: dict                    # {name, price, size, description, ...}
    bbox: list[float]               # [x, y, w, h] umschliessend
    element_ids: list[int] = field(default_factory=list)
    confidence: float = 0.7

    def to_dict(self) -> dict:
        d = asdict(self)
        d["bbox"] = [round(v, 1) for v in self.bbox]
        return d


def _union_bbox(doc: Document, ids: list[int]) -> list[float]:
    xs1, ys1, xs2, ys2 = [], [], [], []
    for i in ids:
        if 0 <= i < len(doc.elements):
            x, y, w, h = doc.elements[i].bbox
            xs1.append(x); ys1.append(y); xs2.append(x + w); ys2.append(y + h)
    if not xs1:
        return [0, 0, 0, 0]
    x1, y1, x2, y2 = min(xs1), min(ys1), max(xs2), max(ys2)
    return [x1, y1, x2 - x1, y2 - y1]


class EntityExtractor(ABC):
    name = "base"

    @abstractmethod
    def extract(self, image_png: bytes, doc: Document) -> list[Entity]:
        ...

    def available(self) -> bool:
        return True


# ---------------------------------------------------------------------------
# Stufe 1: Spatial-Gruppierung (lokal)
# ---------------------------------------------------------------------------

class HeuristicExtractor(EntityExtractor):
    name = "heuristic"

    def extract(self, image_png: bytes, doc: Document) -> list[Entity]:
        els = doc.elements
        n = len(els)
        if not n:
            return []
        pagespan = max(doc.page.w, doc.page.h)
        margin = pagespan * 0.025          # Naehe-Schwelle
        parent = list(range(n))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]; a = parent[a]
            return a

        def union(a, b):
            parent[find(a)] = find(b)

        # Verbinde Elemente, deren (leicht gewachsene) Boxen sich beruehren.
        boxes = [self._grow(e.bbox, margin) for e in els]
        for i in range(n):
            for j in range(i + 1, n):
                if _intersects(boxes[i], boxes[j]):
                    union(i, j)

        groups: dict[int, list[int]] = {}
        for i in range(n):
            groups.setdefault(find(i), []).append(i)

        entities = []
        for ids in groups.values():
            if len(ids) < 2:
                continue                    # Einzelteil = keine Entitaet
            ids.sort()
            texts = [els[i].content.strip() for i in ids
                     if els[i].type == "text" and els[i].content.strip()]
            n_img = sum(1 for i in ids if els[i].type == "image")
            entities.append(Entity(
                type="group",
                fields={"text": " · ".join(texts[:12]), "n_images": n_img},
                bbox=_union_bbox(doc, ids), element_ids=ids, confidence=0.6))
        entities.sort(key=lambda e: (e.bbox[1], e.bbox[0]))
        return entities

    @staticmethod
    def _grow(b, m):
        return [b[0] - m, b[1] - m, b[2] + 2 * m, b[3] + 2 * m]


def _intersects(a, b):
    return not (a[0] + a[2] < b[0] or b[0] + b[2] < a[0] or
                a[1] + a[3] < b[1] or b[1] + b[3] < a[1])


# ---------------------------------------------------------------------------
# Stufe 2+3: OpenAI GPT-4o (Vision)
# ---------------------------------------------------------------------------

_SYS = (
    "Du strukturierst erkannte Design-/Dokument-Elemente in semantische "
    "Entitaeten. Du bekommst ein Bild und eine Liste erkannter Elemente "
    "(id, typ, rolle, bbox=[x,y,w,h], text).\n"
    "VOLLSTAENDIGKEIT IST PFLICHT: Scanne das GANZE Bild und erfasse JEDE "
    "Entitaet -- uebersieh KEINE. Jedes Produkt mit eigener Abbildung/eigenem "
    "Namen/Preis ist eine eigene Entitaet (achte besonders auf weiter unten "
    "oder am Rand stehende Produkte). Gruppiere zusammengehoerige Elemente "
    "(Produkt: Foto + Name + Preis + Groesse + Beschreibung); Text, der TEIL "
    "eines Produktbildes ist, gehoert zu dessen Entitaet.\n"
    "Antworte AUSSCHLIESSLICH mit JSON:\n"
    '{"entities":[{"type":"product|section|group|...",'
    '"element_ids":[...],"fields":{"name":"","price":"","size":"",'
    '"description":""}}]}\n'
    "Nur vorhandene element_ids nutzen, nichts erfinden. Felder weglassen, "
    "die nicht zutreffen."
)


class OpenAIExtractor(EntityExtractor):
    name = "openai"

    def __init__(self, api_key: str = "", model: str = "gpt-4o-mini",
                 max_dim: int = 1024):
        self.api_key = api_key
        self.model = model
        self.max_dim = max_dim

    def available(self) -> bool:
        return bool(self.api_key)

    def extract(self, image_png: bytes, doc: Document) -> list[Entity]:
        if not self.available():
            return []
        elems = []
        for i, e in enumerate(doc.elements):
            elems.append({
                "id": i, "type": e.type, "role": e.role or "",
                "bbox": [round(v) for v in e.bbox],
                "text": (e.content or "")[:80],
            })
        b64 = base64.b64encode(self._shrink(image_png)).decode()
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": _SYS},
                {"role": "user", "content": [
                    {"type": "text", "text": "Elemente:\n" + json.dumps(
                        elems, ensure_ascii=False)},
                    {"type": "image_url", "image_url": {
                        "url": f"data:image/png;base64,{b64}", "detail": "high"}},
                ]},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "max_tokens": 2000,
        }
        try:
            data = self._call(payload)
            content = data["choices"][0]["message"]["content"]
            obj = json.loads(content)
        except Exception as exc:
            print(f"[OpenAIExtractor] Fehler: {exc!r}")
            return []
        return self._parse(obj, doc)

    def _parse(self, obj: dict, doc: Document) -> list[Entity]:
        out = []
        for e in obj.get("entities", []):
            if not isinstance(e, dict):
                continue
            ids = [int(i) for i in e.get("element_ids", [])
                   if isinstance(i, (int, float)) and 0 <= int(i) < len(doc.elements)]
            fields = e.get("fields", {}) if isinstance(e.get("fields"), dict) else {}
            fields = {k: str(v) for k, v in fields.items() if v not in (None, "")}
            etype = str(e.get("type", "group"))
            # Leere Entitaeten (kein Feld, kaum Elemente) verwerfen -- Rauschen.
            if not fields and len(ids) < 2 and etype != "product":
                continue
            out.append(Entity(
                type=etype, fields=fields,
                bbox=_union_bbox(doc, ids) if ids else [0, 0, 0, 0],
                element_ids=ids, confidence=0.8))
        return out

    def _shrink(self, png: bytes) -> bytes:
        from PIL import Image
        im = Image.open(io.BytesIO(png)).convert("RGB")
        w, h = im.size
        s = min(1.0, self.max_dim / max(w, h))
        if s < 1.0:
            im = im.resize((int(w * s), int(h * s)))
        buf = io.BytesIO(); im.save(buf, format="PNG")
        return buf.getvalue()

    def _call(self, payload: dict) -> dict:
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read())


def aggregate(entities: list[dict]) -> dict:
    """Dokument-Ebene: Entitaeten aller Seiten zu einem Katalog buendeln.

    ``entities`` = Liste von Entity-Dicts (je mit ``page``). Liefert eine flache
    Produkttabelle + CSV + die Gesamtzahlen fuer Export/UI.
    """
    import csv as _csv
    import io as _io

    # Felder ueber alle Produkte einsammeln (dynamische Spalten).
    products = [e for e in entities if e.get("type") == "product"]
    field_keys: list[str] = []
    for e in products:
        for k in (e.get("fields") or {}):
            if k not in field_keys:
                field_keys.append(k)
    # Sinnvolle Reihenfolge: bekannte zuerst.
    pref = [k for k in ("name", "price", "size", "description") if k in field_keys]
    field_keys = pref + [k for k in field_keys if k not in pref]

    rows = []
    for e in products:
        f = e.get("fields") or {}
        row = {"page": e.get("page", "")}
        for k in field_keys:
            row[k] = f.get(k, "")
        rows.append(row)

    # CSV (robust gegen Kommas/Zeilenumbrueche/Anfuehrungszeichen).
    buf = _io.StringIO()
    cols = ["page"] + field_keys
    w = _csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)

    pages = sorted({e.get("page") for e in entities if e.get("page")})
    graph = build_graph(entities)
    graph["graphml"] = to_graphml(graph)
    return {
        "entity_count": len(entities),
        "product_count": len(products),
        "page_count": len(pages),
        "columns": cols,
        "products": rows,
        "all_entities": entities,
        "csv": buf.getvalue(),
        "graph": graph,
    }


# ---------------------------------------------------------------------------
# Graph-fertige Ausgabe (Knoten + intra-document-Kanten)
# ---------------------------------------------------------------------------
# D2E ist die *Extraktions*-Schicht: Knoten (Entitaeten) + Kanten INNERHALB des
# Dokuments + kanonische Schluessel fuer spaetere Entity-Resolution. Der
# dokumentuebergreifende Knowledge Graph (Resolution, Welt-Wissen) entsteht in
# der Integrations-Schicht (z. B. Super-Ego), nicht hier.

_UNIT_RE = re.compile(r"\b\d+[\.,]?\d*\s*(ml|l|g|kg|cm|mm|stk|st|x)\b", re.I)


def _canonical(name: str) -> str:
    """Kanonischer Schluessel fuer Resolution (lower, ohne Einheiten/Satzzeichen)."""
    s = (name or "").lower()
    s = _UNIT_RE.sub(" ", s)
    s = re.sub(r"[^a-z0-9äöüß ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def build_graph(entities: list[dict]) -> dict:
    """Erzeugt {nodes, edges} aus den (seitenmarkierten) Entitaeten."""
    nodes: list[dict] = []
    edges: list[dict] = []
    pages = set()
    for i, e in enumerate(entities):
        f = e.get("fields", {}) if isinstance(e.get("fields"), dict) else {}
        label = f.get("name") or e.get("type", "entity")
        page = e.get("page")
        nid = f"n{i}"
        nodes.append({"id": nid, "type": e.get("type", "group"), "label": label,
                      "page": page, "canonical": _canonical(label), "props": f})
        if page:
            pages.add(page)
            edges.append({"from": nid, "to": f"page:{page}", "type": "on_page"})
        # Querverweise "Seite N" / "S. N" -> refers_to_page
        blob = " ".join(str(v) for v in f.values())
        for m in re.finditer(r"(?:Seite|S\.)\s*(\d{1,3})", blob):
            edges.append({"from": nid, "to": f"page:{m.group(1)}",
                          "type": "refers_to_page"})
    for p in sorted(pages):
        nodes.append({"id": f"page:{p}", "type": "page",
                      "label": f"Seite {p}", "page": p, "canonical": ""})
    # Resolutions-Hinweise: gleicher kanonischer Schluessel (auch ueber Seiten).
    by_can: dict[str, list[str]] = {}
    for n in nodes:
        if n["type"] != "page" and n["canonical"]:
            by_can.setdefault(n["canonical"], []).append(n["id"])
    for ids in by_can.values():
        for a, b in zip(ids, ids[1:]):
            edges.append({"from": a, "to": b, "type": "same_canonical"})
    return {"nodes": nodes, "edges": edges,
            "node_count": len(nodes), "edge_count": len(edges)}


def to_graphml(graph: dict) -> str:
    """Serialisiert {nodes, edges} als GraphML (fuer Gephi/Neo4j/yEd)."""
    def esc(s):
        return (str(s).replace("&", "&amp;").replace("<", "&lt;")
                .replace(">", "&gt;").replace('"', "&quot;"))
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
           '<key id="label" for="node" attr.name="label" attr.type="string"/>',
           '<key id="type" for="node" attr.name="type" attr.type="string"/>',
           '<key id="page" for="node" attr.name="page" attr.type="string"/>',
           '<key id="etype" for="edge" attr.name="type" attr.type="string"/>',
           '<graph edgedefault="directed">']
    for n in graph.get("nodes", []):
        out.append(f'<node id="{esc(n["id"])}">'
                   f'<data key="label">{esc(n.get("label",""))}</data>'
                   f'<data key="type">{esc(n.get("type",""))}</data>'
                   f'<data key="page">{esc(n.get("page",""))}</data></node>')
    for i, e in enumerate(graph.get("edges", [])):
        out.append(f'<edge id="e{i}" source="{esc(e["from"])}" target="{esc(e["to"])}">'
                   f'<data key="etype">{esc(e.get("type",""))}</data></edge>')
    out += ["</graph>", "</graphml>"]
    return "\n".join(out)


def make_extractor(name: str, **kw) -> EntityExtractor | None:
    name = (name or "off").lower()
    if name in ("off", "none"):
        return None
    if name == "openai":
        return OpenAIExtractor(api_key=kw.get("api_key", ""),
                               model=kw.get("model", "gpt-4o-mini"))
    return HeuristicExtractor()
