"""Provider-Auswahl per Config -- kein Code-Eingriff noetig.

``VLM_PROVIDER`` in der Umgebung/Config steuert die Implementierung:
  - ``heuristic`` (Default): offline, kein Modell, sofort einsatzbereit
  - ``local``    : lokales Qwen3-VL (transformers)
  - ``api``      : OpenAI-kompatibler Endpoint
"""
from __future__ import annotations

from .base import VLMProvider
from .heuristic import HeuristicProvider


def make_provider(name: str = "heuristic", **kwargs) -> VLMProvider:
    name = (name or "heuristic").lower()
    if name in ("heuristic", "off", "none"):
        return HeuristicProvider()
    if name in ("local", "qwen", "local-qwen3vl"):
        from .local_qwen import LocalQwen3VL
        return LocalQwen3VL(**{k: v for k, v in kwargs.items()
                               if k in ("model_id", "device")})
    if name == "api":
        from .api import ApiProvider
        return ApiProvider(**{k: v for k, v in kwargs.items()
                              if k in ("base_url", "api_key", "model")})
    return HeuristicProvider()
