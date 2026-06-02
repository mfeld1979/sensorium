"""Domain-Crawler: eine Domain -> ihre (internen) Unterseiten als HTML.

Begrenzter, hoeflicher BFS-Crawl: gleiche Domain, max. Seiten/Tiefe,
robots.txt-bewusst, mit Delay. Liefert [(url, html)]; die Weiterverarbeitung
(HTML-Adapter -> IR -> Entitaeten/Katalog/Graph/RAG) macht die Pipeline.

WICHTIG (rechtlich): Nur auf **eigenen/erlaubten** Domains einsetzen. robots.txt
wird respektiert, aber ToS/Urheberrecht liegen in der Verantwortung des Nutzers.
"""
from __future__ import annotations

import time
import urllib.request
import urllib.robotparser
from urllib.parse import urljoin, urldefrag, urlparse

_UA = "Design2EditableBot/0.1 (+local research tool)"
_MAX_BYTES = 3_000_000


def _fetch(url: str, timeout: int = 15) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.headers.get_content_type() not in ("text/html", "application/xhtml+xml"):
            return None
        charset = r.headers.get_content_charset() or "utf-8"
        return r.read(_MAX_BYTES).decode(charset, errors="replace")


def _canon(url: str) -> str:
    """Kanonische URL (ohne Fragment, ohne Trailing-Slash) -> Dedup."""
    u = urldefrag(url)[0]
    p = urlparse(u)
    path = p.path.rstrip("/")
    return f"{p.scheme}://{p.netloc.lower()}{path}" + (("?" + p.query) if p.query else "")


def _links(html: str, base: str) -> list[str]:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.find_all("a", href=True):
        u = urldefrag(urljoin(base, a["href"]))[0]
        if u.startswith(("http://", "https://")):
            out.append(u)
    return out


def crawl(start_url: str, max_pages: int = 20, max_depth: int = 3,
          delay: float = 0.7, same_domain: bool = True):
    """BFS-Crawl ab ``start_url``. Gibt eine Liste ``(url, html)`` zurueck."""
    if not start_url.startswith(("http://", "https://")):
        start_url = "https://" + start_url
    parsed = urlparse(start_url)
    domain = parsed.netloc

    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.set_url(f"{parsed.scheme}://{domain}/robots.txt")
        rp.read()
    except Exception:
        rp = None

    seen: set[str] = set()
    queue: list[tuple[str, int]] = [(start_url, 0)]
    out: list[tuple[str, str]] = []
    while queue and len(out) < max_pages:
        url, depth = queue.pop(0)
        url = _canon(url)
        if url in seen:
            continue
        seen.add(url)
        if rp is not None and not rp.can_fetch(_UA, url):
            continue
        try:
            html = _fetch(url)
        except Exception:
            continue
        if not html:
            continue
        out.append((url, html))
        if depth < max_depth:
            for link in _links(html, url):
                lp = urlparse(link)
                if same_domain and lp.netloc.lower() != domain.lower():
                    continue
                if _canon(link) not in seen:
                    queue.append((link, depth + 1))
        time.sleep(delay)
    return out
