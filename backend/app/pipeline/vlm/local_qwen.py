"""Lokaler Qwen3-VL-Provider (Open-Source-Alternative zur API).

Laedt das Modell ueber transformers, sofern installiert und ein Gewicht
vorhanden ist. Auf reiner CPU ist die Inferenz langsam -- praktikabel ist
das vor allem mit GPU. Faellt das Modell aus, signalisiert ``available()``
False und die Pipeline nutzt den HeuristicProvider.

Per Config (``VLM_PROVIDER=local``) aktivierbar, ohne Code-Eingriff.
"""
from __future__ import annotations

import os
import re

from .base import RoleHint, VLMProvider

_PROMPT = (
    "Du bekommst ein Design-Bild. Gib die Textregionen in Lesereihenfolge "
    "als HTML aus. Jede Region als <div data-bbox=\"x,y,w,h\" "
    "data-role=\"heading|body|caption|button|label\">TEXT</div>. "
    "Erfinde KEINE Koordinaten und KEINEN Text -- nutze nur was sichtbar ist."
)

# Robuster Ansatz: nicht das VLM bboxes erfinden lassen, sondern ihm die
# bereits per OCR erkannten Fragmente (mit Index + Position) zeigen und nur
# Rolle + Lesereihenfolge per Index zuordnen lassen.
_STRUCT_PROMPT = (
    "Du siehst ein Design-Bild und darunter die per OCR erkannten Text-"
    "Fragmente, je mit Index und ungefaehrer Position (x%,y% = Mitte).\n"
    "Aufgabe: Bestimme die natuerliche LESEREIHENFOLGE und die ROLLE jedes "
    "Fragments. Rollen: heading, body, caption, button, label.\n"
    "Antworte AUSSCHLIESSLICH mit JSON in genau dieser Form:\n"
    '{\"order\": [Indizes in Lesereihenfolge], '
    '\"roles\": {\"Index\": \"rolle\"}}\n'
    "Nutze NUR die vorhandenen Indizes, erfinde nichts.\n\nFragmente:\n"
)


class LocalQwen3VL(VLMProvider):
    name = "local-qwen3vl"

    def __init__(self, model_id: str = "Qwen/Qwen3-VL-4B-Instruct", device: str = "auto",
                 load_4bit: str = "auto"):
        # Env-Overrides erlauben Umschalten ohne Code-Eingriff.
        self.model_id = os.environ.get("VLM_MODEL_ID", model_id)
        self.device = device
        # 4-bit: "auto" -> an, wenn weniger als ~12 GB VRAM (z. B. 8-GB-Laptop-GPU).
        self.load_4bit = os.environ.get("VLM_4BIT", load_4bit)
        # Bildaufloesung fuer das VLM begrenzen -> spart VRAM (in Pixeln^2).
        self.max_pixels = int(os.environ.get("VLM_MAX_PIXELS", str(1280 * 1280)))
        self._model = None
        self._processor = None

    def _want_4bit(self) -> bool:
        if str(self.load_4bit).lower() in ("1", "true", "yes", "on"):
            return True
        if str(self.load_4bit).lower() in ("0", "false", "no", "off"):
            return False
        # auto: an 4-bit, wenn CUDA da ist und VRAM < 12 GB.
        try:
            import torch
            if not torch.cuda.is_available():
                return False
            vram = torch.cuda.get_device_properties(0).total_memory
            return vram < 12 * 1024 ** 3
        except Exception:
            return False

    # -- Laden (lazy) ------------------------------------------------------
    def _ensure_loaded(self) -> bool:
        if self._model is not None:
            return True
        try:
            import torch  # noqa: F401
            from transformers import AutoModelForImageTextToText, AutoProcessor
            try:
                self._processor = AutoProcessor.from_pretrained(
                    self.model_id, max_pixels=self.max_pixels)
            except Exception:
                self._processor = AutoProcessor.from_pretrained(self.model_id)
            # Quantisierte Modelle: alles explizit auf GPU 0 (nicht "auto",
            # sonst landen FP4-Layer ungueltig teils auf CPU).
            device_map = self.device
            if device_map == "auto" and torch.cuda.is_available():
                device_map = {"": 0}
            kwargs = dict(device_map=device_map)
            prequant = any(t in self.model_id.lower() for t in ("4bit", "bnb", "awq", "gptq"))
            if prequant:
                # Bereits quantisiertes Checkpoint -> nicht erneut quantisieren.
                print(f"[LocalQwen3VL] lade vorquantisiertes {self.model_id}")
            elif self._want_4bit():
                from transformers import BitsAndBytesConfig
                kwargs["quantization_config"] = BitsAndBytesConfig(
                    load_in_4bit=True, bnb_4bit_quant_type="nf4",
                    bnb_4bit_compute_dtype=torch.float16,
                    bnb_4bit_use_double_quant=True,
                )
                print(f"[LocalQwen3VL] lade {self.model_id} in 4-bit (NF4)")
            else:
                kwargs["torch_dtype"] = "auto"
            self._model = AutoModelForImageTextToText.from_pretrained(
                self.model_id, **kwargs)
            return True
        except Exception as exc:  # Modell/Lib fehlt oder OOM
            print(f"[LocalQwen3VL] nicht verfuegbar: {exc}")
            return False

    def available(self) -> bool:
        return self._ensure_loaded()

    # -- Inferenz ----------------------------------------------------------
    def _generate(self, image_png: bytes, prompt_text: str, max_new_tokens: int = 2048) -> str:
        import io
        from PIL import Image
        img = Image.open(io.BytesIO(image_png)).convert("RGB")
        messages = [{
            "role": "user",
            "content": [{"type": "image", "image": img}, {"type": "text", "text": prompt_text}],
        }]
        inputs = self._processor.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True,
            return_dict=True, return_tensors="pt",
        ).to(self._model.device)
        out = self._model.generate(**inputs, max_new_tokens=max_new_tokens)
        # Nur die *neu generierten* Tokens dekodieren (Prompt abschneiden).
        gen = out[:, inputs["input_ids"].shape[1]:]
        return self._processor.batch_decode(gen, skip_special_tokens=True)[0]

    def _infer_html(self, image_png: bytes) -> str:
        return self._generate(image_png, _PROMPT)

    def extract_structure(self, image_png: bytes) -> str:
        if not self._ensure_loaded():
            return "<!-- local qwen3-vl nicht verfuegbar -->"
        return self._infer_html(image_png)

    def role_hints(self, image_png: bytes, regions: list[dict]) -> list[RoleHint]:
        """Weist Rolle + Lesereihenfolge per Index zu (robust, kein bbox-Roundtrip).

        Dem VLM werden Bild + nummerierte OCR-Fragmente gezeigt; es liefert
        JSON mit Lesereihenfolge (Index-Liste) und Rollen je Index. Bei
        Fehlern/Unverfuegbarkeit -> leere Liste (Aufrufer nutzt Heuristik).
        """
        if not self._ensure_loaded() or not regions:
            return []
        # Bildgroesse fuer Prozent-Positionen.
        import io
        from PIL import Image
        W, H = Image.open(io.BytesIO(image_png)).size
        lines = []
        for i, r in enumerate(regions):
            x, y, w, h = r["bbox"]
            cx, cy = (x + w / 2) / max(W, 1) * 100, (y + h / 2) / max(H, 1) * 100
            txt = (r.get("text") or "").strip().replace("\n", " ")[:40]
            lines.append(f"[{i}] ({cx:.0f}%,{cy:.0f}%): {txt}")
        prompt = _STRUCT_PROMPT + "\n".join(lines)
        try:
            raw = self._generate(image_png, prompt, max_new_tokens=4096)
        except Exception as exc:
            import traceback
            print(f"[LocalQwen3VL] Inferenz-Fehler: {exc!r}")
            traceback.print_exc()
            return []
        order, roles = _parse_struct_json(raw, len(regions))
        if order is None:
            print("[LocalQwen3VL] JSON nicht parsebar -> Heuristik-Fallback")
            return []
        # reading_order: Position in der VLM-Reihenfolge; fehlende ans Ende.
        pos = {idx: rank for rank, idx in enumerate(order)}
        hints: list[RoleHint] = []
        for i, r in enumerate(regions):
            hints.append(RoleHint(
                bbox=r["bbox"], role=roles.get(i, "body"),
                reading_order=pos.get(i, len(order) + i), confidence=0.75))
        return hints


_VALID_ROLES = {"heading", "body", "caption", "button", "label"}


def _parse_struct_json(raw: str, n: int):
    """Parst {"order":[...], "roles":{...}} robust aus dem VLM-Output.

    Rueckgabe (order_list, role_map) -- order_list ist None bei Misserfolg.
    """
    import json
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None, {}
    blob = raw[start:end + 1]
    try:
        data = json.loads(blob)
    except Exception:
        return None, {}
    order_raw = data.get("order", [])
    roles_raw = data.get("roles", {})
    order, seen = [], set()
    for v in order_raw if isinstance(order_raw, list) else []:
        try:
            idx = int(v)
        except (TypeError, ValueError):
            continue
        if 0 <= idx < n and idx not in seen:
            order.append(idx)
            seen.add(idx)
    roles = {}
    if isinstance(roles_raw, dict):
        for k, val in roles_raw.items():
            try:
                idx = int(k)
            except (TypeError, ValueError):
                continue
            role = str(val).strip().lower()
            if 0 <= idx < n and role in _VALID_ROLES:
                roles[idx] = role
    if not order and not roles:
        return None, {}
    return order, roles


_DIV_RE = re.compile(
    r'data-bbox="([\d.,\s]+)"[^>]*data-role="(\w+)"[^>]*>(.*?)</div>',
    re.IGNORECASE | re.DOTALL,
)


def _parse_vlm_html(html: str) -> list[tuple[list[float], str]]:
    out = []
    for m in _DIV_RE.finditer(html):
        try:
            nums = [float(v) for v in m.group(1).split(",")]
            if len(nums) == 4:
                out.append((nums, m.group(2).lower()))
        except ValueError:
            continue
    return out


def _iou(a: list[float], b: list[float]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def _best_role(bbox: list[float], vlm_boxes: list[tuple[list[float], str]]) -> tuple[str, float]:
    best, best_iou = "body", 0.0
    for vb, role in vlm_boxes:
        i = _iou(bbox, vb)
        if i > best_iou:
            best_iou, best = i, role
    conf = 0.5 + 0.4 * best_iou  # 0.5..0.9 je nach Ueberlappung
    return best, round(conf, 3)
