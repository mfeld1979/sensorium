# Sensorium

**Documents of any kind in → structured data out.**

Sensorium is a **universal document parser** and structure extractor: whether it's
a PDF, an image, an Office file, an email, an e-book, a web page, or maximally
messy raw data — Sensorium ingests it, understands its structure, and returns
**clean, structured data** (Markdown, entities, catalog tables, knowledge-graph
nodes, RAG chunks) — ready for analysis, a database, or a chatbot. Runs locally;
the one AI step (entities/chat) is optional.

> **A note on authorship.** I'm not a software developer — I work in strategic
> communication and AI transformation. Sensorium is a *concept*: the idea, the
> architecture, and the hardening against deliberately unruly documents are mine;
> the code was implemented with AI assistance. The guiding idea is to make a
> document's *machine-readability measurable* — the render-diff is the instrument
> for that. More on how I think: [margenfeld.com](https://margenfeld.com).

### What it's for
- **Marketing & market analysis** — catalogs, brochures, competitor material,
  whole websites → structured product/topic databases.
- **Document management** — bring heterogeneous archives (Office, mail, scans,
  web) into one uniform, searchable format.
- **Data structuring** — turn maximally messy sources (scanned magazines, photo
  designs, table chaos, JSON/XML dumps) into reliable, typed records.
- **RAG / chatbots / knowledge graph** — Sensorium is the **extraction front end**
  that solves the most stubborn first step: turning any source into clean,
  structured, citable input.

### What goes in
PDF · images (PNG/JPG/WEBP/TIFF/BMP/HEIC/GIF) · PowerPoint/Word/Excel ·
TXT/Markdown/CSV/TSV/HTML · RTF · OpenDocument (ODT/ODS/ODP) · EPUB ·
email (EML/MSG) · JSON/XML — **and whole domains** (crawl of the sub-pages).

### What comes out
1. **IR** (Intermediate Representation, JSON) — the single intermediate structure
   that *all* formats funnel into.
2. **Markdown** of the content layer (output, read-only).
3. **Structured entities** (e.g. product: name/price/size/description) +
   a **document catalog** (CSV/JSON) across all pages/sources.
4. **Graph-ready nodes + intra-document edges** (JSON/GraphML).
5. **RAG chunks** (with page citation) + a **chat** over the document/corpus.
6. Optionally **layout-faithful outputs** (Typst/HTML/React) with original
   comparison — for visual designs/slides, not the main focus.

### How it does it — one adapter per source, one IR
Every format is converted into the *same IR* through an **adapter**; the entire
downstream (Markdown/entities/catalog/graph/RAG/chat) is independent of it.
Three input classes:
- **Structure-bearing** (Office, Markdown, HTML, ODF, EPUB, mail, JSON/XML) —
  *parsed directly*, no OCR.
- **Native PDF path** (deterministic) — PyMuPDF reads text + geometry *out*.
- **Raster/image path** (reconstructed) — OpenCV → PaddleOCR/PP-StructureV3 →
  optional VLM. The VLM **never** invents coordinates; for uncertain regions there
  is honest confidence reporting (render-diff via SSIM against the original).

> *Note: only the venv is still historically named `design2editable-env` (it lives
> outside the project; not renamed, to avoid breaking paths).*

---

## Setup (once)

Requirements: **Python 3.10–3.12** (not 3.13/3.14 — PaddleOCR has no wheels for
those yet), **Node 18+**.

```powershell
# 1) Python venv (example: outside OneDrive, avoids GB-scale sync)
py -3.10 -m venv C:\Dev\design2editable-env\.venv
C:\Dev\design2editable-env\.venv\Scripts\python.exe -m pip install -U pip wheel
C:\Dev\design2editable-env\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2) Build the frontend
.\build-frontend.ps1
```

> The venv paths live in `start.ps1` / `.claude/launch.json`. If you put the venv
> elsewhere, adjust them there.

## Run

```powershell
.\start.ps1            # backend + built frontend -> http://localhost:8000
```

On the first raster image, PaddleOCR downloads its models to
`~/.paddlex/official_models` (once, a few hundred MB).

### Frontend development (hot reload)

```powershell
.\start.ps1            # terminal 1: backend on :8000
.\dev-frontend.ps1     # terminal 2: Vite on :5173 (proxies /api -> :8000)
```

---

## Configuration (via environment variables, no code changes)

| Variable | Default | Meaning |
|---|---|---|
| `VLM_PROVIDER` | `heuristic` | `heuristic` (offline) · `local` (Qwen3-VL) · `api` |
| `VLM_MODEL_ID` | `Qwen/Qwen3-VL-4B-Instruct` | model for `local` |
| `D2E_ACCEPT_SSIM` | `0.82` | acceptance threshold (page/image regions) |
| `D2E_ENABLE_DIFF` | `1` | render-diff loop on/off |
| `D2E_WORK_DIR` | `~/.design2editable/work` | work/asset directory |
| `VLM_API_BASE` / `VLM_API_KEY` / `VLM_API_MODEL` | – | for `VLM_PROVIDER=api` |

**VLM providers:**
- `heuristic` — derives role/reading order from geometry. Fully offline, instant,
  no download. Default for pure local operation.
- `local` — local Qwen3-VL via `transformers` (additionally `pip install
  transformers torch accelerate`). Practical mainly with a GPU.
- `api` — OpenAI-compatible endpoint.

---

## Architecture

```
backend/app/
  main.py                 FastAPI: upload, SSE stream, file serving, SPA
  config.py               config from environment variables
  pipeline/
    ingest.py             classify PDF text-layer vs. raster
    path_native.py        path A: PyMuPDF -> IR (deterministic)
    preprocess.py         OpenCV: deskew, adaptive threshold, upscaling
    path_raster.py        path B: PaddleOCR + VLM -> IR
    ir.py                 IR schema, validation, reading order
    diff.py               render (Typst->PNG) + SSIM/ink-profile diff
    orchestrator.py       staged pipeline, streams events
    emitters/             ir -> markdown | typst | html | react
    vlm/                  VLMProvider: base · heuristic · local_qwen · api
frontend/                 React + Tailwind (Vite); accordion UI
```

### Pipeline stages (named in the progress bar)

`Preprocessing → Layout analysis → Text recognition → Structure reconstruction → Render & diff`

Each finished stage pushes its result to the frontend via Server-Sent Events; the
corresponding accordion section opens automatically.

---

## Input formats & adapters

All formats funnel into the **same IR** and the same downstream (Markdown/
Typst/HTML/React/entities/catalog/graph/RAG/chat). Three input classes:

- **Native PDF path** (deterministic) — PDF with a text layer.
- **Raster path** (OCR/PP-Structure/VLM) — images, scanned PDFs.
- **Office adapters** ([`app/pipeline/adapters.py`](backend/app/pipeline/adapters.py),
  path type `structured`) — **structure-bearing** formats, parsed *directly*
  (no OCR/reading-order needed):
  - **`.pptx`** — slide = page; shapes → text/image/table with real positions;
    speaker notes as caption.
  - **`.docx`** — headings/paragraphs/lists/tables → blocks (block-grouped).
  - **`.xlsx`** — sheet = page; used range → table element.
  - **`.txt` / `.md`** — plain/Markdown → blocks (headings/lists/tables).
  - **`.csv` / `.tsv`** — table.
  - **`.html` / `.htm`** — main content via BeautifulSoup → blocks.
  - **`.rtf`** — text via striprtf. **`.odt/.ods/.odp`** — OpenDocument (content.xml,
    odp = slides). **`.epub`** — chapters (spine) = pages. **`.eml/.msg`** — email
    (subject/sender/body/attachments; msg via extract-msg). **`.json/.xml`** —
    structured data (record lists → table, otherwise text).
  For these there is no pixel source → the **IR is rendered to PNG** (serves as
  "original"/preview; render-diff trivially ~1.0). Needs
  `python-pptx python-docx openpyxl beautifulsoup4 lxml`.
  *(Video later: keyframes + Whisper.)*

### Domain crawl as input
Instead of a file, pass a **domain** → `POST /api/crawl {url, max_pages}`
([`app/pipeline/crawl.py`](backend/app/pipeline/crawl.py)) follows internal links
on the same domain (BFS, **robots.txt-aware**, limited), processes each page via
the HTML adapter and **aggregates** entities/catalog/graph/RAG across the whole
site. In the UI: the "🌐 Crawl domain" field. **Only for your own/permitted
domains** (ToS/law). Verified: margenfeld.com → 4 pages, graph of 23 nodes, chat
with page citations.

## Raster engines (switchable)

The image/raster path has two engines (`RASTER_ENGINE`):

- **`ppstructure`** (default, **document-oriented**): PaddleOCR **PP-StructureV3**
  yields blocks in reading order with a semantic label (title, paragraph, image,
  table). Hybrid in [`app/pipeline/ppstructure.py`](backend/app/pipeline/ppstructure.py):
  **line geometry** for layout-faithful placement + **block assignment** for role,
  reading order and Markdown grouping (merges e.g. a title split into words into
  *one* heading). Figures → `image` crops. CPU-native, **no VLM/API** — ideal for
  document scenarios. Falls back automatically to `ocr` if `paddlex[ocr]` is missing.
- **`ocr`** (design-oriented): line OCR + saturation-based graphic/color-area
  reconstruction + heuristic/VLM roles. Lighter, good for pure graphic designs.

Extra install for PP-StructureV3: `pip install "paddlex[ocr]"`.

### VLM (optional, `ocr` engine only)
`VLM_PROVIDER` switches the semantics source: `heuristic` (offline) | `local`
(Qwen3-VL via transformers, **GPU recommended** — 8 GB only suffices for 2B/4B,
4-bit currently has a bnb×transformers vision bug) | `api` (OpenAI-compatible).
Finding: for reading order/structure, **PP-StructureV3 on CPU** beats the small
local VLM; a VLM only pays off from 8B upward (GPU/API).

## Entity layer: related elements → structured records

Above the flat IR elements sits a **meaning layer**: elements that belong together
(e.g. a *product* = photo + name + price + size + description) are grouped into
**entities with typed fields** ([`app/pipeline/entities.py`](backend/app/pipeline/entities.py)).
Two stages behind a provider interface (`ENTITY_PROVIDER`):

- **`heuristic`** — spatial grouping (local, no model): clusters elements by
  proximity, assigns text-in-image. Gives "belongs together" but no field typing.
- **`openai`** — **GPT-4o (vision)**: sees the image + the detected elements,
  groups *and* extracts structured fields (name/price/…). Also reads **text inside
  product images** correctly (solves OCR weaknesses with stylized fonts). Covers
  "grouping" and "semantic interpretation" in one.
- **`off`** — entity layer disabled.

The result appears as **section 4 "Entities"** (cards with fields, JSON export).

### VLM OCR correction (script / stylized fonts)
PaddleOCR misreads decorative/handwritten type. An optional stage
([`app/pipeline/ocr_correct.py`](backend/app/pipeline/ocr_correct.py), raster path
only, `OCR_CORRECT=1`) lets **GPT-4o** correct the text content (keeping the OCR
geometry) **and** adds text that OCR misses entirely (e.g. swashy headlines) as new
elements. Runs before the emitters, so Markdown/outputs/diff/entities all benefit.
Verified: a dense catalog → 39 corrections + recovery of the script headline
"Schnell gewaschen, …".

### Secrets / API keys
Keys live in a **`.env` outside the project** (no OneDrive sync): default path
`C:\Dev\design2editable-env\.env`, overridable via `D2E_ENV`. Expected variables:
`OPENAI_API_KEY`, `ENTITY_PROVIDER`, `OPENAI_MODEL` (default `gpt-4o-mini`). Loaded
automatically on start (python-dotenv). **Never** write keys into the project
folder (OneDrive) or `launch.json`.

## Machine interface, RAG & chatbot

The tool is also a **structure-extraction front end** for RAG/chatbots/scraping:

- **`POST /api/extract`** (synchronous) → one JSON bundle: `pages[]` (Markdown +
  entities + SSIM per page), an aggregated `catalog`, and (optionally) **RAG
  chunks** (`?chunks=true`). For large PDFs prefer `/api/stream`.
- **RAG chunks** ([`app/pipeline/rag.py`](backend/app/pipeline/rag.py)): two kinds —
  `entity` (structured facts: name/price/size/description) and `text` (Markdown by
  heading), each with `page` (citation) + metadata. Directly embeddable (pgvector
  or similar).
- **Hybrid-retrieval chatbot** ([`app/pipeline/chat.py`](backend/app/pipeline/chat.py)):
  vector search over chunks **+** the catalog table in context → answers with page
  citation. Handles **structured** questions ("product under €10?") *and*
  **semantic** ones ("what dissolves grease?"). CLI demo: `python tools/ask.py bundle.json`.
- **Graph-ready output** ([`entities.build_graph`](backend/app/pipeline/entities.py)):
  entities = **nodes** (with a canonical key for later entity resolution), plus
  **intra-document edges** (`on_page`, `refers_to_page` from "page N" cross-
  references) + resolution hints (`same_canonical`). Export as `graph.json` +
  `graph.graphml`. **Deliberately intra-document only**: the cross-document
  knowledge graph (entity resolution, world knowledge) belongs in the integration
  layer, not in a single-document tool. Sensorium is the KG *supplier*, not the KG.
- **Batch/scraping mode** ([`tools/batch.py`](backend/tools/batch.py)): a folder of
  files → `merged_catalog.csv` + `chunks.jsonl` + `manifest.json` (each with
  `source`). Turns the tool into a content harvester.

## Generalization: self-calibrating + self-tuning

The raster path does **not** need hand-tuning per image. Two levels:

1. **Self-calibration (runtime).** Style-dependent thresholds are derived from the
   statistics *of the individual image* (`app/pipeline/params.py`):
   - Color saturation for icons via **Otsu** → adapts to pastel/vivid palettes.
   - `nonbg` threshold for panels from the **background noise level**.
   - Background color, bold threshold, area/size filters relative to the page.

2. **Offline self-tuning (corpus).** The built-in render-diff (**SSIM**) is an
   automatic quality signal *without human labels*. It lets you optimize the
   remaining constants over a set of images:

   ```powershell
   # Measure mean SSIM of current parameters over a folder:
   .\.venv\…\python.exe backend\tools\benchmark.py samples

   # Optimize parameters against SSIM (writes tuned_params.json):
   .\.venv\…\python.exe backend\tools\tune.py samples --trials 40
   ```

   `tools/tune.py` searches for the structural parameters that maximize mean SSIM
   and writes the best to `backend/tuned_params.json` (auto-loaded by the
   pipeline). OCR is cached per image (`backend/.ocr_cache`) to keep tuning
   practical.

   > **Corpus note:** with few images the gain is in the noise and can overfit —
   > the benefit comes with a larger, *diverse* set of images. Then `tune.py` also
   > acts as a **regression guard**: algorithm changes can be checked objectively
   > (SSIM) against the corpus. Please use **openly licensed** images rather than
   > scraping the web.

## Acceptance criteria

- [x] Upload of all named formats + PDF, including multi-page
- [x] Named staged progress bar, no silent hang
- [x] Four accordion sections (0/0.5/1/2/3), opened as each completes
- [x] Markdown live-editable; output tabs with live preview + original comparison
- [x] Native-PDF path runs without AI
- [x] VLM stage switchable between local and API via config
- [x] Confidence report visible; uncertain regions flagged in code
- [x] Render-diff below threshold = automatic acceptance, no user iteration

---

## Known notes / troubleshooting

- **Python 3.13/3.14:** PaddleOCR/PaddlePaddle have no wheels (yet) → use a
  3.10–3.12 venv. The native PDF path would also run on 3.14.
- **PaddlePaddle oneDNN error on CPU** (`ConvertPirAttribute2RuntimeAttribute`):
  worked around via `enable_mkldnn=False` (set in `path_raster.py`).
- **Fonts:** the Typst render uses the fallback chain Arial → Liberation Sans →
  DejaVu Sans. If a very specific original font is missing, the layout stays
  faithful but glyph shapes may differ slightly (honestly visible in the diff).
- **Local Qwen3-VL** is very slow on pure CPU; for top quality a GPU is
  recommended. Without a model the pipeline falls back automatically to `heuristic`.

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
