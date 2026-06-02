"""Konfiguration -- alles per Umgebungsvariable umschaltbar, kein Code-Eingriff."""
from __future__ import annotations

import os
from dataclasses import dataclass

# Secrets/Settings aus einer .env *ausserhalb* von OneDrive laden (kein Sync).
# Pfad ueber D2E_ENV ueberschreibbar.
try:
    from dotenv import load_dotenv
    _envp = os.environ.get("D2E_ENV", r"C:\Dev\design2editable-env\.env")
    if os.path.isfile(_envp):
        load_dotenv(_envp)
except Exception:
    pass


@dataclass
class Config:
    # Raster-Engine: "ppstructure" (Dokument-orientiert, PP-StructureV3 -- gute
    # Lesereihenfolge/Struktur, CPU) | "ocr" (design-orientiert, Zeilen + Grafik-
    # /Farbflaechen-Rekonstruktion). Default ppstructure mit Fallback auf ocr.
    raster_engine: str = os.environ.get("RASTER_ENGINE", "ppstructure")

    # VLM (nur fuer "ocr"-Engine relevant): "heuristic" | "local" | "api"
    vlm_provider: str = os.environ.get("VLM_PROVIDER", "heuristic")
    vlm_model_id: str = os.environ.get("VLM_MODEL_ID", "Qwen/Qwen3-VL-4B-Instruct")
    vlm_device: str = os.environ.get("VLM_DEVICE", "auto")

    # Render-Diff
    accept_ssim: float = float(os.environ.get("D2E_ACCEPT_SSIM", "0.82"))
    diff_loop_max: int = int(os.environ.get("D2E_DIFF_MAX_ITERS", "2"))

    # Speicherorte (ausserhalb OneDrive standardmaessig vom Aufrufer gesetzt)
    work_dir: str = os.environ.get("D2E_WORK_DIR",
                                   os.path.join(os.path.expanduser("~"),
                                                ".design2editable", "work"))

    enable_diff: bool = os.environ.get("D2E_ENABLE_DIFF", "1") != "0"

    # Entity-Layer: "off" | "heuristic" (lokale Spatial-Gruppierung) |
    # "openai" (GPT-4o Vision -> strukturierte Entitaeten/Felder).
    entity_provider: str = os.environ.get("ENTITY_PROVIDER", "heuristic")
    openai_api_key: str = os.environ.get("OPENAI_API_KEY", "")
    openai_model: str = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    # VLM-OCR-Korrektur fuer stilisierte/Schreibschrift-Texte (braucht OpenAI-Key,
    # nur Raster-Pfad). An/aus per OCR_CORRECT.
    ocr_correct: bool = os.environ.get("OCR_CORRECT", "1") != "0"


CONFIG = Config()
