"""API-basierter VLMProvider (OpenAI-kompatibles Chat-Completions-Schema).

Nur aktiv, wenn per Config gewaehlt (``VLM_PROVIDER=api``) und ein Key gesetzt
ist. Im reinen Lokal-Betrieb wird dieser Provider nicht benoetigt -- er ist
vorhanden, um die Umschaltbarkeit laut Spezifikation zu erfuellen.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.request

from .base import RoleHint, VLMProvider
from .local_qwen import _parse_vlm_html, _best_role, _PROMPT


class ApiProvider(VLMProvider):
    name = "api"

    def __init__(self, base_url: str = "", api_key: str = "", model: str = ""):
        self.base_url = base_url or os.environ.get("VLM_API_BASE", "")
        self.api_key = api_key or os.environ.get("VLM_API_KEY", "")
        self.model = model or os.environ.get("VLM_API_MODEL", "qwen3-vl")

    def available(self) -> bool:
        return bool(self.base_url and self.api_key)

    def _call(self, image_png: bytes) -> str:
        b64 = base64.b64encode(image_png).decode()
        payload = {
            "model": self.model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": _PROMPT},
                    {"type": "image_url",
                     "image_url": {"url": f"data:image/png;base64,{b64}"}},
                ],
            }],
            "max_tokens": 2048,
        }
        req = urllib.request.Request(
            self.base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read())
        return data["choices"][0]["message"]["content"]

    def extract_structure(self, image_png: bytes) -> str:
        if not self.available():
            return "<!-- api provider nicht konfiguriert -->"
        return self._call(image_png)

    def role_hints(self, image_png: bytes, regions: list[dict]) -> list[RoleHint]:
        if not self.available():
            return []
        try:
            html = self._call(image_png)
        except Exception as exc:
            print(f"[ApiProvider] Fehler: {exc}")
            return []
        vlm_boxes = _parse_vlm_html(html)
        hints: list[RoleHint] = []
        for order, r in enumerate(regions):
            role, conf = _best_role(r["bbox"], vlm_boxes)
            hints.append(RoleHint(bbox=r["bbox"], role=role,
                                  reading_order=order, confidence=conf))
        return hints
