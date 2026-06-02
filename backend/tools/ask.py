import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.config import CONFIG
from app.pipeline.chat import ChatIndex

bundle = json.load(open(sys.argv[1], encoding="utf-8-sig"))
print(f"Bundle: {bundle['page_count']} Seiten, "
      f"{len((bundle.get('catalog') or {}).get('products', []))} Produkte, "
      f"{len(bundle.get('chunks', []))} Chunks")
print("Baue Index (Embeddings)…")
idx = ChatIndex(bundle, CONFIG.openai_api_key)

questions = sys.argv[2:] or [
    "Was kostet Special Force und wie groß ist die Packung?",
    "Welches Produkt hilft gegen Fettverschmutzungen?",
    "Gibt es ein Produkt unter 10 Euro?",
]
for q in questions:
    r = idx.answer(q)
    print(f"\nFRAGE: {q}\nANTWORT: {r['answer']}\nQuellen: Seiten {r['sources']}")
