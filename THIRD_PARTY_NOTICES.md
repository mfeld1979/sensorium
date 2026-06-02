# Third-Party Notices

Sensorium's own code is licensed under the MIT License (see `LICENSE`). It builds
on the following third-party libraries, each under its own license. This is an
overview for convenience, not legal advice — consult each project for the
authoritative terms.

## ⚠️ Copyleft — read this

| Library | License | Notes |
|---|---|---|
| **PyMuPDF** (`pymupdf` / `fitz`) | **AGPL-3.0** or commercial | Powers the deterministic **native-PDF path** (`backend/app/pipeline/path_native.py`). **Optional** — not redistributed here; you install it yourself. If you deploy Sensorium with PyMuPDF, AGPL-3.0 applies to that deployment (incl. its network-use clause). For a fully permissive build, the native-PDF path can be re-based on `pdfplumber` / `pypdfium2` (both already permissive and present in the stack). |

## Permissive dependencies

| Library | License |
|---|---|
| FastAPI, Uvicorn, python-multipart, sse-starlette | MIT / BSD |
| PaddleOCR, PaddlePaddle | Apache-2.0 |
| Typst (CLI) | Apache-2.0 |
| OpenCV (`opencv-python-headless`) | Apache-2.0 / BSD |
| Pillow, pillow-heif | MIT-CMU / permissive |
| NumPy, scikit-image | BSD |
| pdfplumber, pdfminer.six | MIT |
| python-pptx, python-docx, openpyxl | MIT |
| beautifulsoup4, lxml, striprtf, extract-msg | MIT / BSD |
| React, Vite, Tailwind CSS | MIT |

Optional model dependencies (`transformers`, `torch`, `accelerate`) and any
hosted API (e.g. OpenAI) are governed by their own licenses and terms of use.
