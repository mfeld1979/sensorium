"""Heuristischer VLMProvider -- vollstaendig offline, kein Modell, sofort.

Leitet Rolle + Lesereihenfolge rein aus Geometrie und Textmerkmalen ab. Das
ist der Default fuer den reinen Lokal-Betrieb ohne grosse Modelle: schnell,
deterministisch, kein Download. Liefert ehrliche, eher niedrige Confidence,
damit unsichere Regionen sichtbar markiert werden.
"""
from __future__ import annotations

import html as _html

from .base import RoleHint, VLMProvider


def _median(xs: list[float]) -> float:
    if not xs:
        return 0.0
    s = sorted(xs)
    return s[len(s) // 2]


class HeuristicProvider(VLMProvider):
    name = "heuristic"

    def role_hints(self, image_png: bytes, regions: list[dict]) -> list[RoleHint]:
        if not regions:
            return []
        heights = [r["bbox"][3] for r in regions]
        med = _median(heights) or 1.0

        # Lesereihenfolge: top-to-bottom, dann left-to-right (zeilenweise).
        order = sorted(range(len(regions)),
                       key=lambda i: (regions[i]["bbox"][1], regions[i]["bbox"][0]))
        order_map = {idx: pos for pos, idx in enumerate(order)}

        hints: list[RoleHint] = []
        for i, r in enumerate(regions):
            h = r["bbox"][3]
            text = (r.get("text") or "").strip()
            role = self._role(h, med, text)
            hints.append(RoleHint(
                bbox=r["bbox"], role=role, reading_order=order_map[i],
                confidence=0.6,
            ))
        return hints

    @staticmethod
    def _role(height: float, median: float, text: str) -> str:
        words = text.split()
        if height >= median * 1.5:
            return "heading"
        if height <= median * 0.7:
            return "caption"
        # kurze Texte in Grossbuchstaben -> oft Button/Label
        if len(words) <= 3 and text and text.upper() == text and any(c.isalpha() for c in text):
            return "button"
        if len(words) <= 4:
            return "label"
        return "body"

    def extract_structure(self, image_png: bytes) -> str:
        # Ohne echtes VLM liefern wir kein freies HTML; die IR entsteht hier
        # aus OCR + role_hints. Platzhalter fuer Vertragstreue.
        return "<!-- heuristic provider: HTML wird aus OCR+IR erzeugt -->"
