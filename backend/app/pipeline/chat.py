"""Hybrid-Retrieval-Chatbot ueber einem Extraktions-Bundle.

Demonstriert die RAG-Chance: **semantische** Suche (Embeddings ueber die
Chunks) + **strukturierte** Ebene (die Entity/Katalog-Tabelle direkt im
Kontext) -> Antwort mit Seiten-Zitat. Nutzt OpenAI (Embeddings + Chat).

Fuer EIN Dokument passt die Katalog-Tabelle in den Kontext (praezise Fakten/
Filter); die Vektor-Suche skaliert auf grosse Korpora. Beides kombiniert.
"""
from __future__ import annotations

import json
import math
import urllib.request

_EMBED_URL = "https://api.openai.com/v1/embeddings"
_CHAT_URL = "https://api.openai.com/v1/chat/completions"


def _post(url: str, payload: dict, api_key: str) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read())


def embed(texts: list[str], api_key: str, model: str = "text-embedding-3-small") -> list[list[float]]:
    if not texts:
        return []
    out: list[list[float]] = []
    for i in range(0, len(texts), 256):                 # Batch
        batch = [t[:8000] for t in texts[i:i + 256]]
        data = _post(_EMBED_URL, {"model": model, "input": batch}, api_key)
        out.extend(d["embedding"] for d in data["data"])
    return out


def _cos(a: list[float], b: list[float]) -> float:
    s = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return s / (na * nb) if na and nb else 0.0


class ChatIndex:
    """In-Memory-Index ueber den Chunks eines Bundles (pro Dokument/Korpus)."""

    def __init__(self, bundle: dict, api_key: str):
        self.api_key = api_key
        self.chunks = bundle.get("chunks", [])
        self.catalog = (bundle.get("catalog") or {}).get("products", [])
        self.embeddings = embed([c["text"] for c in self.chunks], api_key)

    def retrieve(self, question: str, k: int = 6) -> list[dict]:
        if not self.embeddings:
            return []
        q = embed([question], self.api_key)[0]
        scored = sorted(zip(self.chunks, self.embeddings),
                        key=lambda ce: _cos(q, ce[1]), reverse=True)
        return [c for c, _ in scored[:k]]

    def answer(self, question: str, model: str = "gpt-4o-mini", k: int = 6) -> dict:
        hits = self.retrieve(question, k)
        ctx_chunks = "\n".join(f"[S{c['page']}] {c['text']}" for c in hits)
        # Kompakte Katalog-Tabelle fuer strukturierte Fragen (Preis/Filter).
        cat = "\n".join(
            f"S{r.get('page')}: {r.get('name','')} | {r.get('price','')} | {r.get('size','')}"
            for r in self.catalog[:200])
        sys = (
            "Beantworte die Frage NUR aus dem Kontext (Katalog-Tabelle + "
            "Auszuege). Nenne konkrete Werte (Preis/Groesse). Zitiere die "
            "Quelle als (S<seite>). Wenn die Antwort nicht im Kontext steht, "
            "sage das ehrlich.")
        user = f"# Katalog\n{cat}\n\n# Relevante Auszuege\n{ctx_chunks}\n\n# Frage\n{question}"
        data = _post(_CHAT_URL, {
            "model": model, "temperature": 0,
            "messages": [{"role": "system", "content": sys},
                         {"role": "user", "content": user}]}, self.api_key)
        return {"answer": data["choices"][0]["message"]["content"],
                "sources": sorted({c["page"] for c in hits})}
