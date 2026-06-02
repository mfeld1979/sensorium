# Sensorium

**Dokumente aller Art rein → strukturierte Daten raus.**

Sensorium ist ein **universeller Dokumenten-Parser** und Struktur-Extraktor:
Egal ob PDF, Bild, Office-Datei, E-Mail, E-Book, Web-Seite oder maximal
unordentliche Rohdaten — Sensorium nimmt sie auf, versteht ihre Struktur und
liefert **saubere, strukturierte Daten** (Markdown, Entitäten, Katalog-Tabellen,
Knowledge-Graph-Knoten, RAG-Chunks) — bereit für Auswertung, Datenbank oder
Chatbot. Lokal lauffähig; ein KI-Schritt (Entitäten/Chat) ist optional.

> **Zur Autorenschaft.** Ich bin kein Entwickler — ich arbeite in strategischer
> Kommunikation und KI-Transformation. Sensorium ist ein *Konzept*: Idee,
> Architektur und die Härtung an absichtlich widerspenstigen Dokumenten kommen
> von mir; den Code habe ich mit KI-Unterstützung umgesetzt. Die Leitidee ist,
> *Maschinen-Lesbarkeit eines Dokuments messbar zu machen* — der Render-Diff ist
> das Instrument dafür. Mehr zu meiner Haltung: [margenfeld.com](https://margenfeld.com).

### Wofür
- **Marketing & Marktanalyse** — Kataloge, Broschüren, Konkurrenz-Material,
  ganze Websites → strukturierte Produkt-/Themen-Datenbanken.
- **Dokumenten-Management** — heterogene Ablagen (Office, Mail, Scans, Web) in
  ein einheitliches, durchsuchbares Format überführen.
- **Datenstrukturierung** — aus maximal unordentlichen Quellen (gescannte
  Magazine, Foto-Designs, Tabellen-Wirrwarr, JSON/XML-Dumps) verlässliche,
  typisierte Records gewinnen.
- **RAG / Chatbots / Knowledge Graph** — Sensorium ist das **Extraktions-Frontend**,
  das die hartnäckigste Vorstufe löst: aus jeder Quelle sauberen, strukturierten,
  zitierbaren Input zu machen.

### Was hineingeht
PDF · Bilder (PNG/JPG/WEBP/TIFF/BMP/HEIC/GIF) · PowerPoint/Word/Excel ·
TXT/Markdown/CSV/TSV/HTML · RTF · OpenDocument (ODT/ODS/ODP) · EPUB ·
E-Mail (EML/MSG) · JSON/XML — **und ganze Domains** (Crawl der Unterseiten).

### Was herauskommt
1. **IR** (Intermediate Representation, JSON) — die einheitliche Zwischenstruktur,
   in die *alle* Formate münden.
2. **Markdown** der Inhaltsebene (Output, read-only).
3. **Strukturierte Entitäten** (z. B. Produkt: Name/Preis/Größe/Beschreibung) +
   **Dokument-Katalog** (CSV/JSON) über alle Seiten/Quellen.
4. **Graph-fertige Knoten + intra-document-Kanten** (JSON/GraphML).
5. **RAG-Chunks** (mit Seiten-Zitat) + ein **Chat** über das Dokument/den Korpus.
6. Optional **layout-treue Ausgaben** (Typst/HTML/React) mit Original-Vergleich —
   für visuelle Designs/Slides, nicht der Schwerpunkt.

### Wie es das schafft — ein Adapter je Quelle, eine IR
Jedes Format wird über einen **Adapter** in *dieselbe IR* überführt; der gesamte
Downstream (Markdown/Entitäten/Katalog/Graph/RAG/Chat) ist davon unabhängig.
Drei Eingangsklassen:
- **Struktur-tragend** (Office, Markdown, HTML, ODF, EPUB, Mail, JSON/XML) —
  *direkt geparst*, kein OCR.
- **Nativer PDF-Pfad** (deterministisch) — PyMuPDF liest Text + Geometrie *aus*.
- **Raster-/Bild-Pfad** (rekonstruiert) — OpenCV → PaddleOCR/PP-StructureV3 →
  optional VLM. Das VLM erfindet **nie** Koordinaten; für unsichere Regionen gibt
  es ehrliches Confidence-Reporting (Render-Diff per SSIM gegen das Original).

> *Hinweis: Nur die venv heißt historisch noch `design2editable-env` (liegt
> außerhalb des Projekts; nicht umbenannt, um Pfade nicht zu brechen).*

---

## Setup (einmalig)

Voraussetzungen: **Python 3.10–3.12** (nicht 3.13/3.14 — PaddleOCR hat dafür
noch keine Wheels), **Node 18+**.

```powershell
# 1) Python-venv (Beispiel: außerhalb von OneDrive, vermeidet GB-Sync)
py -3.10 -m venv C:\Dev\design2editable-env\.venv
C:\Dev\design2editable-env\.venv\Scripts\python.exe -m pip install -U pip wheel
C:\Dev\design2editable-env\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2) Frontend bauen
.\build-frontend.ps1
```

> Die Pfade zur venv stehen in `start.ps1` / `.claude/launch.json`. Wenn du die
> venv woanders anlegst, dort anpassen.

## Starten

```powershell
.\start.ps1            # Backend + gebautes Frontend -> http://localhost:8000
```

Beim ersten Rasterbild lädt PaddleOCR seine Modelle nach
`~/.paddlex/official_models` (einmalig, einige hundert MB).

### Frontend-Entwicklung (Hot-Reload)

```powershell
.\start.ps1            # Terminal 1: Backend auf :8000
.\dev-frontend.ps1     # Terminal 2: Vite auf :5173 (proxyt /api -> :8000)
```

---

## Konfiguration (per Umgebungsvariable, kein Code-Eingriff)

| Variable | Default | Bedeutung |
|---|---|---|
| `VLM_PROVIDER` | `heuristic` | `heuristic` (offline) · `local` (Qwen3-VL) · `api` |
| `VLM_MODEL_ID` | `Qwen/Qwen3-VL-4B-Instruct` | Modell für `local` |
| `D2E_ACCEPT_SSIM` | `0.82` | Abnahme-Schwelle (Seite/Bildregionen) |
| `D2E_ENABLE_DIFF` | `1` | Render-Diff-Loop an/aus |
| `D2E_WORK_DIR` | `~/.design2editable/work` | Arbeits-/Asset-Verzeichnis |
| `VLM_API_BASE` / `VLM_API_KEY` / `VLM_API_MODEL` | – | für `VLM_PROVIDER=api` |

**VLM-Provider:**
- `heuristic` — leitet Rolle/Lesereihenfolge aus Geometrie ab. Komplett
  offline, sofort, kein Download. Default für reinen Lokal-Betrieb.
- `local` — lokales Qwen3-VL über `transformers` (zusätzlich `pip install
  transformers torch accelerate`). Praktikabel v. a. mit GPU.
- `api` — OpenAI-kompatibler Endpoint.

---

## Architektur

```
backend/app/
  main.py                 FastAPI: Upload, SSE-Stream, Datei-Serving, SPA
  config.py               Config aus Umgebungsvariablen
  pipeline/
    ingest.py             Klassifizierung PDF-Textlayer vs. Raster
    path_native.py        Pfad A: PyMuPDF -> IR (deterministisch)
    preprocess.py         OpenCV: Deskew, adaptive Threshold, Upscaling
    path_raster.py        Pfad B: PaddleOCR + VLM -> IR
    ir.py                 IR-Schema, Validierung, Lesereihenfolge
    diff.py               Render (Typst->PNG) + SSIM/Tinten-Profil-Diff
    orchestrator.py       Stufen-Pipeline, streamt Events
    emitters/             ir -> markdown | typst | html | react
    vlm/                  VLMProvider: base · heuristic · local_qwen · api
frontend/                 React + Tailwind (Vite); Accordion-UI
```

### Pipeline-Stufen (im Fortschrittsbalken benannt)

`Vorverarbeitung → Layout-Analyse → Texterkennung → Struktur-Rekonstruktion → Render & Diff`

Jede fertige Stufe pusht ihr Ergebnis per Server-Sent Events ans Frontend; die
zugehörige Accordion-Sektion klappt automatisch auf.

---

## Eingabeformate & Adapter

Alle Formate münden in **dieselbe IR** und denselben Downstream (Markdown/
Typst/HTML/React/Entitäten/Katalog/Graph/RAG/Chat). Drei Eingangsklassen:

- **Nativer PDF-Pfad** (deterministisch) — PDF mit Textlayer.
- **Raster-Pfad** (OCR/PP-Structure/VLM) — Bilder, Scan-PDFs.
- **Office-Adapter** ([`app/pipeline/adapters.py`](backend/app/pipeline/adapters.py),
  Path-Type `structured`) — **struktur-tragende** Formate, *direkt* geparst
  (kein OCR/Lesereihenfolge nötig):
  - **`.pptx`** — Folie = Seite; Shapes → Text/Bild/Tabelle mit echten
    Positionen; Sprechernotizen als Caption.
  - **`.docx`** — Überschriften/Absätze/Listen/Tabellen → Blöcke (block-gruppiert).
  - **`.xlsx`** — Blatt = Seite; benutzter Bereich → Tabellen-Element.
  - **`.txt` / `.md`** — Plain/Markdown → Blöcke (Überschriften/Listen/Tabellen).
  - **`.csv` / `.tsv`** — Tabelle.
  - **`.html` / `.htm`** — Hauptinhalt via BeautifulSoup → Blöcke.
  - **`.rtf`** — Text via striprtf. **`.odt/.ods/.odp`** — OpenDocument (content.xml,
    odp = Folien). **`.epub`** — Kapitel (Spine) = Seiten. **`.eml/.msg`** — E-Mail
    (Betreff/Absender/Body/Anhänge; msg via extract-msg). **`.json/.xml`** —
    strukturierte Daten (Datensatz-Listen → Tabelle, sonst Text).
  Für diese gibt es keine Pixel-Quelle → die **IR wird zu PNG gerendert**
  (dient als „Original"/Vorschau; Render-Diff trivial ~1.0). Braucht
  `python-pptx python-docx openpyxl beautifulsoup4 lxml`.
  *(Video später: Keyframes + Whisper.)*

### Domain-Crawl als Eingabe
Statt einer Datei eine **Domain** angeben → `POST /api/crawl {url, max_pages}`
([`app/pipeline/crawl.py`](backend/app/pipeline/crawl.py)) folgt internen Links
derselben Domain (BFS, **robots.txt-bewusst**, Limit), verarbeitet jede Seite via
HTML-Adapter und **aggregiert** Entitäten/Katalog/Graph/RAG über die ganze Site.
Im UI: Feld „🌐 Domain crawlen". **Nur für eigene/erlaubte Domains** (ToS/Recht).
Verifiziert: margenfeld.com → 4 Seiten, Graph 23 Knoten, Chat mit Seiten-Zitaten.

## Raster-Engines (umschaltbar)

Der Bild-/Raster-Pfad hat zwei Engines (`RASTER_ENGINE`):

- **`ppstructure`** (Default, **dokument-orientiert**): PaddleOCR **PP-StructureV3**
  liefert Bloecke in Lesereihenfolge mit semantischem Label (Titel, Absatz, Bild,
  Tabelle). Hybrid in [`app/pipeline/ppstructure.py`](backend/app/pipeline/ppstructure.py):
  **Zeilen-Geometrie** fuer layout-treue Platzierung + **Block-Zuordnung** fuer
  Rolle, Lesereihenfolge und Markdown-Gruppierung (verschmilzt z. B. einen in
  Woerter zerlegten Titel zu *einer* Ueberschrift). Figuren -> `image`-Crops.
  CPU-nativ, **ohne VLM/API** — ideal fuer Dokument-Szenarien. Faellt bei Fehlen
  von `paddlex[ocr]` automatisch auf `ocr` zurueck.
- **`ocr`** (design-orientiert): Zeilen-OCR + Sättigungs-basierte Grafik-/
  Farbflaechen-Rekonstruktion + heuristische/VLM-Rollen. Leichter, gut fuer
  reine Grafik-Designs.

Zusatz-Install fuer PP-StructureV3: `pip install "paddlex[ocr]"`.

### VLM (optional, nur `ocr`-Engine)
`VLM_PROVIDER` schaltet die Semantik-Quelle: `heuristic` (offline) | `local`
(Qwen3-VL via transformers, **GPU empfohlen** — 8 GB reichen nur fuer 2B/4B,
4-bit hat aktuell einen bnb×transformers-Vision-Bug) | `api` (OpenAI-kompatibel).
Erkenntnis: Fuer Lesereihenfolge/Struktur ist **PP-StructureV3 auf CPU** dem
kleinen lokalen VLM ueberlegen; ein VLM lohnt erst ab 8B (GPU/API).

## Entity-Layer: zusammengehörige Elemente → strukturierte Records

Über den flachen IR-Elementen liegt eine **Bedeutungsebene**: Elemente, die
zusammengehören (z. B. ein *Produkt* = Foto + Name + Preis + Größe +
Beschreibung), werden zu **Entitäten mit typisierten Feldern** gruppiert
([`app/pipeline/entities.py`](backend/app/pipeline/entities.py)). Zwei Stufen
hinter einem Provider-Interface (`ENTITY_PROVIDER`):

- **`heuristic`** — Spatial-Gruppierung (lokal, kein Modell): clustert Elemente
  per Nähe, ordnet Text-in-Bild zu. Liefert „gehört zusammen", aber keine
  Feld-Typisierung.
- **`openai`** — **GPT-4o (Vision)**: sieht das Bild + die erkannten Elemente,
  gruppiert *und* extrahiert strukturierte Felder (name/preis/…). Liest auch
  **Text in Produktbildern** korrekt (löst OCR-Schwächen bei stilisierten
  Schriften). Deckt „Gruppierung" und „semantische Auswertung" in einem ab.
- **`off`** — Entity-Layer aus.

Ergebnis erscheint als **Sektion 4 „Entitäten"** (Karten mit Feldern, JSON-Export).

### VLM-OCR-Korrektur (Schreibschrift / stilisierte Fonts)
PaddleOCR verliest dekorative/handschriftliche Schrift. Eine optionale Stufe
([`app/pipeline/ocr_correct.py`](backend/app/pipeline/ocr_correct.py), nur
Raster-Pfad, `OCR_CORRECT=1`) lässt **GPT-4o** den Textinhalt korrigieren
(behält die OCR-Geometrie) **und** ergänzt Text, den OCR komplett übersieht
(z. B. geschwungene Headlines) als neue Elemente. Läuft vor den Emittern, also
profitieren Markdown/Outputs/Diff/Entitäten. Verifiziert: dichter Katalog →
39 Korrekturen + Recovery der Schreibschrift-Headline „Schnell gewaschen, …".

### Secrets / API-Keys
Keys liegen in einer **`.env` außerhalb des Projekts** (kein OneDrive-Sync):
Standardpfad `C:\Dev\design2editable-env\.env`, überschreibbar via `D2E_ENV`.
Erwartete Variablen: `OPENAI_API_KEY`, `ENTITY_PROVIDER`, `OPENAI_MODEL`
(Default `gpt-4o-mini`). Wird beim Start automatisch geladen (python-dotenv).
**Niemals** Keys in den Projektordner (OneDrive) oder `launch.json` schreiben.

## Maschinen-Schnittstelle, RAG & Chatbot

Das Tool ist auch ein **Struktur-Extraktions-Frontend** für RAG/Chatbots/Scraping:

- **`POST /api/extract`** (synchron) → ein JSON-Bundle: `pages[]` (Markdown +
  Entitäten + SSIM je Seite), aggregierter `catalog`, und (optional) **RAG-
  Chunks** (`?chunks=true`). Für große PDFs eher `/api/stream`.
- **RAG-Chunks** ([`app/pipeline/rag.py`](backend/app/pipeline/rag.py)): zwei
  Arten — `entity` (strukturierte Fakten: name/preis/größe/beschreibung) und
  `text` (Markdown nach Überschriften), je mit `page` (Zitat) + Metadaten.
  Direkt embeddbar (pgvector o. ä.).
- **Hybrid-Retrieval-Chatbot** ([`app/pipeline/chat.py`](backend/app/pipeline/chat.py)):
  Vektor-Suche über Chunks **+** Katalog-Tabelle im Kontext → Antworten mit
  Seiten-Zitat. Kann **strukturierte** Fragen („Produkt unter 10 €?") *und*
  **semantische** („Was löst Fett?"). CLI-Demo: `python tools/ask.py bundle.json`.
- **Graph-fertige Ausgabe** ([`entities.build_graph`](backend/app/pipeline/entities.py)):
  Entitäten = **Knoten** (mit kanonischem Schlüssel für spätere Entity-Resolution),
  plus **intra-document-Kanten** (`on_page`, `refers_to_page` aus „Seite N"-
  Querverweisen) + Resolutions-Hinweise (`same_canonical`). Export als
  `graph.json` + `graph.graphml`. **Bewusst nur intra-document**: der
  dokumentübergreifende Knowledge Graph (Entity-Resolution, Welt-Wissen) gehört
  in die Integrations-Schicht (Super-Ego), nicht ins Einzeldokument-Tool. D2E ist
  der KG-*Lieferant*, nicht der KG.
- **Batch-/Scraping-Modus** ([`tools/batch.py`](backend/tools/batch.py)): Ordner
  mit Dateien → `merged_catalog.csv` + `chunks.jsonl` + `manifest.json` (jeweils
  mit `source`). Macht das Tool zum Content-Harvester.

## Generalisierung: selbst-kalibrierend + selbst-tunend

Der Raster-Pfad muss **nicht pro Bild von Hand** getunt werden. Zwei Ebenen:

1. **Selbst-Kalibrierung (Laufzeit).** Stilabhaengige Schwellen werden aus der
   Statistik *des jeweiligen Bildes* abgeleitet (`app/pipeline/params.py`):
   - Farbsaettigung fuer Icons via **Otsu** → passt sich an Pastell-/Vivid-Paletten an.
   - `nonbg`-Schwelle fuer Panels aus dem **Hintergrund-Rauschpegel**.
   - Hintergrundfarbe, Bold-Schwelle, Flaechen-/Groessenfilter relativ zur Seite.

2. **Offline-Selbst-Tuning (Korpus).** Der eingebaute Render-Diff (**SSIM**) ist
   ein automatisches Qualitaetssignal *ohne menschliche Labels*. Damit lassen
   sich die verbleibenden Konstanten ueber einen Bildersatz optimieren:

   ```powershell
   # Mittleres SSIM der aktuellen Parameter ueber einen Ordner messen:
   .\.venv\…\python.exe backend\tools\benchmark.py samples

   # Parameter automatisch gegen das SSIM optimieren (schreibt tuned_params.json):
   .\.venv\…\python.exe backend\tools\tune.py samples --trials 40
   ```

   `tools/tune.py` sucht die strukturellen Parameter, die das mittlere SSIM
   maximieren, und schreibt das Beste nach `backend/tuned_params.json` (wird von
   der Pipeline automatisch geladen). OCR wird pro Bild gecached
   (`backend/.ocr_cache`), damit das Tuning praktikabel bleibt.

   > **Korpus-Hinweis:** Mit wenigen Bildern ist der Gewinn im Rauschen und
   > kann ueberanpassen — der Nutzen entsteht mit einem groesseren, *vielfaeltigen*
   > Bildersatz. Dann fungiert `tune.py` zugleich als **Regressionsschutz**:
   > Algorithmus-Aenderungen lassen sich objektiv (SSIM) gegen den Korpus pruefen.
   > Bilder bitte aus **offen lizenzierten** Quellen statt wildem Web-Scraping.

## Akzeptanzkriterien

- [x] Upload aller genannten Formate + PDF, inkl. Mehrseiten
- [x] Benannter Stufen-Fortschrittsbalken, kein stiller Hänger
- [x] Vier Accordion-Sektionen (0/0.5/1/2/3), je nach Fertigstellung geöffnet
- [x] Markdown live editierbar; Output-Tabs mit Live-Preview + Original-Vergleich
- [x] Nativer-PDF-Pfad ohne KI lauffähig
- [x] VLM-Stufe per Config zwischen lokal und API umschaltbar
- [x] Confidence-Report sichtbar; unsichere Regionen im Code markiert
- [x] Render-Diff unter Schwelle = automatische Abnahme, ohne Nutzer-Iteration

---

## Bekannte Hinweise / Troubleshooting

- **Python 3.13/3.14:** PaddleOCR/PaddlePaddle haben (noch) keine Wheels →
  venv mit 3.10–3.12 nutzen. Der native PDF-Pfad liefe auch auf 3.14.
- **PaddlePaddle oneDNN-Fehler auf CPU** (`ConvertPirAttribute2RuntimeAttribute`):
  wird durch `enable_mkldnn=False` umgangen (in `path_raster.py` gesetzt).
- **Schriften:** Der Typst-Render nutzt die Fallback-Kette Arial → Liberation
  Sans → DejaVu Sans. Fehlt eine sehr spezielle Originalschrift, bleibt das
  Layout treu, die Glyphenform kann leicht abweichen (ehrlich im Diff sichtbar).
- **Lokales Qwen3-VL** ist auf reiner CPU sehr langsam; für Top-Qualität GPU
  empfohlen. Ohne Modell fällt die Pipeline automatisch auf `heuristic` zurück.

## License

Sensorium's own source code is licensed under the **[MIT License](LICENSE)**
© 2026 Stefan Margenfeld.

It builds on third-party libraries — almost all permissive (PaddleOCR & Typst:
Apache-2.0; OpenCV: Apache/BSD; Pillow, scikit-image, pdfplumber, the Office
adapters: MIT/BSD) — with **one exception to know about:**

> **PyMuPDF is AGPL-3.0** (or commercial). It powers the deterministic
> native-PDF path (`backend/app/pipeline/path_native.py`) and is an *optional*
> dependency you install yourself — this repo does not redistribute it. If you
> deploy Sensorium with PyMuPDF, AGPL-3.0 applies to that use; review it for
> commercial scenarios. The native-PDF path can be re-based on
> `pdfplumber`/`pypdfium2` (both permissive, already in the stack) for a fully
> permissive build.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the full overview.
*(This is not legal advice.)*
