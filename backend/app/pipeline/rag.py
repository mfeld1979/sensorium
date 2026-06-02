"""Bundle -> RAG-fertige Chunks.

Aus dem Extraktions-Bundle (pro Seite Markdown + Entitaeten) werden Chunks mit
Metadaten erzeugt -- direkt embeddbar (pgvector o. a.). Zwei Chunk-Arten:

- **entity**  : ein Chunk je Entitaet (Produkt) -- strukturierte Fakten
  (name/preis/groesse/beschreibung) + Felder als Metadaten. Ideal fuer
  praezise/gefilterte Antworten ("Produkte unter 20 EUR").
- **text**    : Markdown nach Ueberschriften gesplittet -- fuer semantische
  Prosa-Antworten.

Jeder Chunk traegt ``page`` (Zitat-Quelle) + ``heading_path``.
"""
from __future__ import annotations


def to_chunks(bundle: dict) -> list[dict]:
    chunks: list[dict] = []
    for p in bundle.get("pages", []):
        page = p.get("page")
        # --- Entity-Chunks (strukturiert) ---
        for i, e in enumerate(p.get("entities", []) or []):
            f = e.get("fields", {}) if isinstance(e.get("fields"), dict) else {}
            parts = [f.get("name"), f.get("price"), f.get("size"), f.get("description")]
            text = " — ".join([str(x) for x in parts if x])
            if not text.strip():          # leere Entitaet -> kein Chunk
                continue
            chunks.append({
                "id": f"p{page}-e{i}",
                "type": "entity",
                "entity_type": e.get("type", "group"),
                "page": page,
                "text": text,
                "fields": f,
            })
        # --- Text-Chunks (Markdown nach Ueberschriften) ---
        for j, sec in enumerate(_split_markdown(p.get("markdown", "") or "")):
            if not sec["text"].strip():
                continue
            chunks.append({
                "id": f"p{page}-m{j}",
                "type": "text",
                "page": page,
                "heading_path": sec["heading"],
                "text": (sec["heading"] + "\n" + sec["text"]).strip()
                if sec["heading"] else sec["text"].strip(),
            })
    return chunks


def _split_markdown(md: str) -> list[dict]:
    """Teilt Markdown in Abschnitte: jede Ueberschrift startet einen Abschnitt."""
    sections: list[dict] = []
    cur = {"heading": "", "lines": []}
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("#"):
            if cur["lines"] or cur["heading"]:
                sections.append({"heading": cur["heading"],
                                 "text": "\n".join(cur["lines"]).strip()})
            cur = {"heading": s.lstrip("#").strip(), "lines": []}
        else:
            cur["lines"].append(line)
    if cur["lines"] or cur["heading"]:
        sections.append({"heading": cur["heading"],
                         "text": "\n".join(cur["lines"]).strip()})
    return sections
