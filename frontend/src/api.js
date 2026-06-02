// API-Client: Upload + Server-Sent-Events-Stream der Pipeline.

const BASE = ""; // im Dev von Vite nach :8000 geproxied, im Build same-origin

export async function fetchHealth() {
  try {
    const r = await fetch(`${BASE}/api/health`);
    return await r.json();
  } catch {
    return null;
  }
}

export async function uploadFile(file) {
  const fd = new FormData();
  fd.append("file", file);
  const r = await fetch(`${BASE}/api/upload`, { method: "POST", body: fd });
  if (!r.ok) {
    const msg = await r.text();
    throw new Error(`Upload fehlgeschlagen: ${msg}`);
  }
  return r.json(); // { token, filename, size }
}

export async function startCrawl(url, maxPages = 15) {
  const r = await fetch(`${BASE}/api/crawl`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, max_pages: maxPages }),
  });
  if (!r.ok) throw new Error((await r.text()) || `HTTP ${r.status}`);
  return r.json(); // { token, url, max_pages }
}

export async function askChat(token, question) {
  const r = await fetch(`${BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, question }),
  });
  if (!r.ok) {
    const msg = await r.text();
    throw new Error(msg || `HTTP ${r.status}`);
  }
  return r.json(); // { answer, sources: [pages] }
}

// Oeffnet den SSE-Stream und ruft onEvent(parsedEvent) je Nachricht.
// Gibt eine Funktion zum Schliessen zurueck.
export function streamPipeline(token, onEvent, onDone, onError) {
  const es = new EventSource(`${BASE}/api/stream/${token}`);
  es.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      onEvent(data);
      if (data.type === "done") {
        es.close();
        onDone && onDone();
      }
    } catch (err) {
      onError && onError(err);
    }
  };
  es.onerror = () => {
    es.close();
    onDone && onDone();
  };
  return () => es.close();
}
