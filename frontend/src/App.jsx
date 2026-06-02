import { useEffect, useState, useCallback } from "react";
import { fetchHealth, uploadFile, streamPipeline, startCrawl } from "./api.js";
import UploadZone from "./components/UploadZone.jsx";
import CrawlEntry from "./components/CrawlEntry.jsx";
import StageBar from "./components/StageBar.jsx";
import Section from "./components/Section.jsx";
import Section1Technical from "./components/Section1Technical.jsx";
import Section2Markdown from "./components/Section2Markdown.jsx";
import Section3Outputs from "./components/Section3Outputs.jsx";
import Section4Entities from "./components/Section4Entities.jsx";
import SectionDocument from "./components/SectionDocument.jsx";
import ChatPanel from "./components/ChatPanel.jsx";

const STAGES = [
  "Vorverarbeitung", "Layout-Analyse", "Texterkennung",
  "Struktur-Rekonstruktion", "Render & Diff",
];

function emptyPage(badge = "", pathType = "") {
  return {
    badge, pathType, stages: {}, original_url: "",
    section1: null, section2: null, section3: null, diff: null,
  };
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [stages, setStages] = useState(STAGES);
  const [pages, setPages] = useState({});      // index -> page state
  const [activePage, setActivePage] = useState(0);
  const [docData, setDocData] = useState(null);   // Dokument-Ebene (Katalog)
  const [token, setToken] = useState(null);       // fuer den Chat
  const [open, setOpen] = useState({ 1: false, 2: false, 3: false, 4: false });

  useEffect(() => { fetchHealth().then(setHealth); }, []);

  const handleEvent = useCallback((ev) => {
    if (ev.type === "classified") {
      setStages(ev.stages || STAGES);
      const init = {};
      ev.jobs.forEach((j) => { init[j.page_index] = emptyPage(j.badge, j.path_type); });
      setPages(init);
      setActivePage(ev.jobs[0]?.page_index ?? 0);
    } else if (ev.type === "stage") {
      setPages((p) => {
        const pg = { ...(p[ev.page] || emptyPage()) };
        pg.stages = { ...pg.stages, [ev.stage]: ev.status };
        if (ev.original_url) pg.original_url = ev.original_url;
        if (ev.badge) pg.badge = ev.badge;
        if (ev.path_type) pg.pathType = ev.path_type;
        return { ...p, [ev.page]: pg };
      });
      // Sektionen automatisch aufklappen, sobald ihre Stufe fertig ist.
      if (ev.status === "done") {
        if (ev.stage === "Struktur-Rekonstruktion")
          setOpen((o) => ({ ...o, 1: true, 2: true, 3: true }));
      }
    } else if (ev.type === "section") {
      setPages((p) => {
        const pg = { ...(p[ev.page] || emptyPage()) };
        pg[`section${ev.section}`] = { ...(pg[`section${ev.section}`] || {}), ...ev.data };
        return { ...p, [ev.page]: pg };
      });
      setOpen((o) => ({ ...o, [ev.section]: true }));
    } else if (ev.type === "diff") {
      setPages((p) => {
        const pg = { ...(p[ev.page] || emptyPage()) };
        pg.diff = ev.data;
        return { ...p, [ev.page]: pg };
      });
    } else if (ev.type === "document") {
      setDocData(ev.data);
    } else if (ev.type === "error") {
      setError(ev.message || "Unbekannter Fehler");
    }
  }, []);

  const _reset = useCallback(() => {
    setError(""); setPages({}); setDocData(null); setToken(null); setRunning(true);
    setOpen({ 1: false, 2: false, 3: false, 4: false });
  }, []);

  const _begin = useCallback((token) => {
    setToken(token);
    streamPipeline(token, handleEvent, () => setRunning(false),
      (e) => setError(String(e)));
  }, [handleEvent]);

  const start = useCallback(async (file) => {
    _reset();
    try {
      const { token } = await uploadFile(file);
      _begin(token);
    } catch (e) {
      setError(String(e.message || e)); setRunning(false);
    }
  }, [_reset, _begin]);

  const startCrawlRun = useCallback(async (url, maxPages) => {
    _reset();
    try {
      const { token } = await startCrawl(url, maxPages);
      _begin(token);
    } catch (e) {
      setError(String(e.message || e)); setRunning(false);
    }
  }, [_reset, _begin]);

  const pageIdxs = Object.keys(pages).map(Number).sort((a, b) => a - b);
  const page = pages[activePage];
  const hasResult = pageIdxs.length > 0;

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-6 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold tracking-tight">Sensorium</h1>
            <p className="text-sm text-slate-500">
              Dokumente aller Art rein &rarr; strukturierte Daten raus.
            </p>
          </div>
          <HealthBadge health={health} />
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-6 space-y-4">
        {/* Sektion 0 — Upload (immer offen) */}
        <UploadZone onFile={start} running={running} />

        {/* Sektion 0b — Domain crawlen (interne Unterseiten) */}
        <CrawlEntry onCrawl={startCrawlRun} running={running} />

        {error && (
          <div className="rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700">
            <span className="font-semibold">Fehler:</span> {error}
            <button onClick={() => setError("")}
              className="ml-3 underline">schliessen</button>
          </div>
        )}

        {/* Sektion 0.5 — Berechnungsbalken */}
        {hasResult && (
          <StageBar stages={stages} page={page} running={running} />
        )}

        {/* Dokument-Ebene — aggregierter Katalog über alle Seiten */}
        {docData && <SectionDocument data={docData} />}

        {/* Chat — Dokument fragen (RAG, nach Abschluss der Verarbeitung) */}
        {hasResult && token && !running && (
          <ChatPanel token={token}
            onJumpToPage={(p) => { if (pages[p - 1]) setActivePage(p - 1); }} />
        )}

        {/* Mehrseiten-Auswahl */}
        {pageIdxs.length > 1 && (
          <div className="flex gap-2 items-center text-sm">
            <span className="text-slate-500">Seite:</span>
            {pageIdxs.map((i) => (
              <button key={i} onClick={() => setActivePage(i)}
                className={`px-3 py-1 rounded-md border ${
                  i === activePage
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-white border-slate-300 hover:bg-slate-100"}`}>
                {i + 1}
              </button>
            ))}
          </div>
        )}

        {/* Sektion 1 — Technische Formate */}
        {hasResult && (
          <Section title="1 · Technische Formate (IR / JSON / Rohdaten)"
            badge={page?.badge}
            isOpen={open[1]} onToggle={() => setOpen((o) => ({ ...o, 1: !o[1] }))}
            ready={!!page?.section1}>
            <Section1Technical data={page?.section1} diff={page?.diff}
              originalUrl={page?.original_url} />
          </Section>
        )}

        {/* Sektion 2 — Markdown */}
        {hasResult && (
          <Section title="2 · Markdown (Ausgabe)"
            isOpen={open[2]} onToggle={() => setOpen((o) => ({ ...o, 2: !o[2] }))}
            ready={!!page?.section2}>
            <Section2Markdown data={page?.section2} />
          </Section>
        )}

        {/* Sektion 3 — Ausgabeformate */}
        {hasResult && (
          <Section title="3 · Ausgabeformate (Typst / HTML / React)"
            isOpen={open[3]} onToggle={() => setOpen((o) => ({ ...o, 3: !o[3] }))}
            ready={!!page?.section3}>
            <Section3Outputs data={page?.section3} diff={page?.diff}
              originalUrl={page?.original_url}
              pageInfo={page?.section1?.ir?.page} />
          </Section>
        )}

        {/* Sektion 4 — Entitäten (strukturierte Auswertung) */}
        {hasResult && page?.section4 && (
          <Section title="4 · Entitäten (strukturierte Auswertung)"
            badge={page?.section4?.provider}
            isOpen={open[4]} onToggle={() => setOpen((o) => ({ ...o, 4: !o[4] }))}
            ready={!!page?.section4}>
            <Section4Entities data={page?.section4} />
          </Section>
        )}
      </main>

      <footer className="mx-auto max-w-6xl px-6 py-8 text-xs text-slate-400">
        Sensorium · universeller Dokumenten-Parser · Dokumente aller Art →
        strukturierte Daten (IR · Markdown · Entitäten · Katalog · Graph · RAG).
      </footer>
    </div>
  );
}

function HealthBadge({ health }) {
  if (!health) return <span className="text-xs text-slate-400">Backend offline?</span>;
  const ocr = health.ocr_ready;
  const engine = health.raster_engine === "ppstructure"
    ? (health.ppstructure_ready ? "PP-StructureV3 ✓" : "PP-Structure (Fallback→OCR)")
    : "OCR + Rekonstruktion";
  return (
    <div className="text-right text-xs text-slate-500 space-y-0.5">
      <div>Engine: <span className="font-medium">{engine}</span></div>
      <div>Entitäten: <span className="font-medium">{health.entity_provider}</span>
        {health.entity_ready ? " ✓" : " (kein Key)"}</div>
      <div>OCR: {ocr ? "PaddleOCR bereit ✓" : "nicht installiert"}</div>
      <div>VLM: <span className="font-medium">{health.vlm_provider}</span>
        {health.vlm_available ? " ✓" : " (Fallback)"}</div>
      <div>Diff-Schwelle SSIM: {health.accept_ssim}</div>
    </div>
  );
}
