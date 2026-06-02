"""VLMProvider-Interface.

Das VLM liefert *Rolle* und *Lesereihenfolge* -- es erfindet niemals
Koordinaten. Die Geometrie kommt immer aus OCR/Layout (PaddleOCR).

Vertraglich: ``extract_structure(image_png) -> html_with_bboxes``. Das ist das
native Staerkenformat moderner VLMs (HTML mit Bounding-Boxen), das spaeter in
die IR geparst wird. Implementierungen sind per Config umschaltbar, ohne
Code-Eingriff (siehe ``vlm.factory``).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class RoleHint:
    """Eine semantische Aussage des VLM ueber eine OCR-Region."""
    bbox: list[float]                 # [x, y, w, h] in Pixeln (von OCR)
    role: str                         # heading|body|caption|button|label
    reading_order: int                # 0-basiert
    confidence: float = 0.7


class VLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def extract_structure(self, image_png: bytes) -> str:
        """Gibt HTML mit Bounding-Boxen zurueck (VLM-Staerkenformat)."""

    @abstractmethod
    def role_hints(self, image_png: bytes, regions: list[dict]) -> list[RoleHint]:
        """Reichert OCR-Regionen um Rolle + Lesereihenfolge an.

        ``regions``: Liste von ``{"bbox": [x,y,w,h], "text": str}`` aus OCR.
        Rueckgabe in gleicher Reihenfolge wie ``regions``.
        """

    def available(self) -> bool:
        """Ob der Provider einsatzbereit ist (Modell geladen / API erreichbar)."""
        return True
