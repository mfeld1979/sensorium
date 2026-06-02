"""Render-Diff-Loop: objektive Abnahme statt Bauchgefuehl.

Das aus der IR emittierte Typst wird zu PNG gerendert und gegen das Original
gedifft (SSIM + perzeptueller Pixel-Diff). Regionen oberhalb des Schwellwerts
gelten als *unsicher* und werden im Output sichtbar markiert. Das ist
Maschinen-Iteration -- der Nutzer schiebt nichts nach.
"""
from __future__ import annotations

import io
import os
import tempfile
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity as ssim

from .ir import Document
from .emitters import typst as typst_emit


# Schwellwert fuer die Gesamtseite (SSIM) sowie fuer Bildregionen.
ACCEPT_SSIM = 0.82
# Schwellwert fuer Textregionen (toleranter Ink-Coverage-Score).
ACCEPT_TEXT = 0.55


def _col_profile(crop: np.ndarray) -> np.ndarray:
    """Vertikal projiziertes Tinten-Profil (Tinte pro Spalte), leicht geglaettet.

    Das Profil beschreibt *wo horizontal* Text steht (Buchstaben-/Wortmuster)
    und ist damit weitgehend unabhaengig vom vertikalen Baseline-Versatz.
    """
    bg = float(np.median(crop))
    ink = np.abs(crop.astype(np.float64) - bg)
    col = ink.sum(axis=0)
    sigma = max(1.0, len(col) * 0.01)
    col = cv2.GaussianBlur(col.reshape(1, -1), (0, 0), sigmaX=sigma).ravel()
    return col


def _ncc_shift(a: np.ndarray, b: np.ndarray, max_shift: int) -> float:
    """Beste normalisierte Kreuzkorrelation ueber kleine horizontale Shifts."""
    a = a - a.mean()
    b = b - b.mean()
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0 or nb == 0:
        return 0.0
    best = 0.0
    for s in range(-max_shift, max_shift + 1):
        corr = float(np.dot(a, np.roll(b, s)) / (na * nb))
        if corr > best:
            best = corr
    return best


def _text_region_score(ra: np.ndarray, rb: np.ndarray) -> float:
    """Wie gut deckt sich die gerenderte Tinte mit der Original-Tinte? (0..1)

    Kombination aus (a) Spaltenprofil-Korrelation (shift-tolerant, fuer
    Position/Inhalt) und (b) Tinten-Mengen-Abgleich. Tolerant gegen
    Font-Substitution und Baseline-Versatz, faengt aber fehlenden,
    verschobenen oder voellig anderen Text zuverlaessig.
    """
    bg_a = float(np.median(ra))
    bg_b = float(np.median(rb))
    ta = float(np.abs(ra - bg_a).sum())
    tb = float(np.abs(rb - bg_b).sum())
    blank = ra.size * 2.0  # mittlere Tinten-Intensitaet < 2 => praktisch leer
    if ta < blank and tb < blank:
        return 1.0
    if ta < blank or tb < blank:
        return 0.0
    pa, pb = _trim(_col_profile(ra)), _trim(_col_profile(rb))
    if pa is None or pb is None:
        return 0.0
    # Auf feste Laenge resampeln -> unabhaengig von Font-Breite/-Skalierung und
    # links/rechts-Padding; das Buchstaben-/Wortmuster bleibt unterscheidend.
    L = 128
    pa = np.interp(np.linspace(0, len(pa) - 1, L), np.arange(len(pa)), pa)
    pb = np.interp(np.linspace(0, len(pb) - 1, L), np.arange(len(pb)), pb)
    ncc = _ncc_shift(pa, pb, max_shift=6)
    ratio = min(ta, tb) / max(ta, tb)
    return round(0.7 * max(0.0, ncc) + 0.3 * ratio, 3)


def _trim(prof: np.ndarray):
    """Schneidet ein Profil auf seine Tinten-Ausdehnung (erste..letzte Spalte)."""
    thr = prof.max() * 0.05
    idx = np.where(prof > thr)[0]
    if len(idx) < 2:
        return None
    return prof[idx[0]:idx[-1] + 1]


@dataclass
class RegionDiff:
    index: int                # Index in doc.elements
    bbox: list[float]
    ssim: float
    accepted: bool


@dataclass
class DiffResult:
    global_ssim: float
    rendered_png: bytes
    regions: list[RegionDiff]
    accepted: bool            # gesamte Seite unter Schwelle?

    @property
    def unsure_indices(self) -> list[int]:
        return [r.index for r in self.regions if not r.accepted]


def render_typst_to_png(typst_src: str, asset_dir: str, target_w: int) -> bytes:
    """Kompiliert Typst-Quelltext zu PNG (via pip-Paket ``typst``)."""
    import typst as typst_lib

    with tempfile.TemporaryDirectory() as td:
        # Assets relativ zum .typ-File verfuegbar machen.
        if asset_dir and os.path.isdir(asset_dir):
            link = os.path.join(td, "assets")
            try:
                os.symlink(asset_dir, link)
            except (OSError, NotImplementedError):
                import shutil
                shutil.copytree(asset_dir, link, dirs_exist_ok=True)
        main = os.path.join(td, "main.typ")
        with open(main, "w", encoding="utf-8") as f:
            f.write(typst_src)
        # ppi so waehlen, dass die Breite ~ target_w trifft.
        png = typst_lib.compile(main, format="png", ppi=144)
    if isinstance(png, list):
        png = png[0]
    return png


def _to_gray(png: bytes, size: tuple[int, int]) -> np.ndarray:
    im = Image.open(io.BytesIO(png)).convert("L").resize(size)
    return np.asarray(im, dtype=np.float64)


def compute_diff(doc: Document, original_png: bytes, asset_dir: str) -> DiffResult:
    """Rendert die IR und vergleicht sie regionenweise mit dem Original."""
    typst_src = typst_emit.emit(doc)
    orig = Image.open(io.BytesIO(original_png)).convert("L")
    W, H = orig.size
    try:
        rendered_png = render_typst_to_png(typst_src, asset_dir, W)
    except Exception as exc:
        # Render fehlgeschlagen -> alles unsicher, aber kein Stillstand.
        print(f"[diff] Typst-Render fehlgeschlagen: {exc}")
        regions = [RegionDiff(i, e.bbox, 0.0, False)
                   for i, e in enumerate(doc.elements) if e.type == "text"]
        return DiffResult(0.0, b"", regions, accepted=False)

    a = np.asarray(orig, dtype=np.float64)
    b = _to_gray(rendered_png, (W, H))
    global_ssim = float(ssim(a, b, data_range=255))

    # Skalierung IR-Koordinaten -> Pixel des Originals.
    sx = W / doc.page.w
    sy = H / doc.page.h

    regions: list[RegionDiff] = []
    for i, el in enumerate(doc.elements):
        if el.type not in ("text", "image", "table"):
            continue
        x = int(el.bbox[0] * sx); y = int(el.bbox[1] * sy)
        w = max(2, int(el.bbox[2] * sx)); h = max(2, int(el.bbox[3] * sy))
        x2, y2 = min(W, x + w), min(H, y + h)
        x, y = max(0, x), max(0, y)
        if x2 - x < 2 or y2 - y < 2:
            continue
        ra = a[y:y2, x:x2]; rb = b[y:y2, x:x2]
        if el.type in ("text", "table"):
            # Toleranter Ink-Coverage-Score (font-/versatz-robust).
            s = _text_region_score(ra, rb)
            accepted = s >= ACCEPT_TEXT
        else:
            # Bildregionen: striktes SSIM.
            win = min(7, ra.shape[0], ra.shape[1])
            if win < 3:
                s = 1.0 - float(np.mean(np.abs(ra - rb))) / 255.0
            else:
                win = win if win % 2 == 1 else win - 1
                s = float(ssim(ra, rb, data_range=255, win_size=win))
            accepted = s >= ACCEPT_SSIM
        regions.append(RegionDiff(i, el.bbox, round(s, 3), accepted))

    page_accepted = global_ssim >= ACCEPT_SSIM
    return DiffResult(round(global_ssim, 4), rendered_png, regions, page_accepted)


def apply_confidence(doc: Document, diff: DiffResult) -> None:
    """Senkt die Confidence unsicherer Regionen, damit Emitter sie markieren."""
    for r in diff.regions:
        if not r.accepted and r.index < len(doc.elements):
            el = doc.elements[r.index]
            # Confidence an SSIM koppeln, aber nie ueber bestehende heben.
            el.confidence = round(min(el.confidence, max(0.3, r.ssim)), 3)
