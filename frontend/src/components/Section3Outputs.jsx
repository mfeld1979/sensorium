// Sektion 3 — Typst / HTML / React: Code + Live-Preview + Original-Vergleich.
import { useState, useRef, useEffect } from "react";
import { CodeBlock } from "./ui.jsx";

const TABS = [
  { id: "typst", label: "Typst", lang: "typst", file: "design.typ", key: "typst" },
  { id: "html", label: "HTML", lang: "html", file: "design.html", key: "html" },
  { id: "react", label: "React", lang: "jsx", file: "DesignPage.jsx", key: "react" },
];

export default function Section3Outputs({ data, diff, originalUrl, pageInfo }) {
  const [tab, setTab] = useState("typst");
  if (!data) return null;
  const t = TABS.find((x) => x.id === tab);
  const code = data[t.key] || "";

  return (
    <div className="space-y-4">
      <div className="flex gap-2 text-sm">
        {TABS.map((x) => (
          <button key={x.id} onClick={() => setTab(x.id)}
            className={`px-3 py-1.5 rounded-md border ${
              tab === x.id ? "bg-slate-900 text-white border-slate-900"
                : "bg-white border-slate-300 hover:bg-slate-50"}`}>
            {x.label}
          </button>
        ))}
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <div>
          <div className="text-xs font-semibold text-slate-500 mb-1">Code</div>
          <CodeBlock code={code} language={t.lang} filename={t.file} />
        </div>
        <div>
          <div className="text-xs font-semibold text-slate-500 mb-1">
            Live-Preview &amp; Vergleich mit Original
          </div>
          <CompareView tab={tab} data={data} diff={diff}
            originalUrl={originalUrl} pageInfo={pageInfo} />
        </div>
      </div>
    </div>
  );
}

function CompareView({ tab, data, diff, originalUrl, pageInfo }) {
  const [mode, setMode] = useState("overlay"); // overlay | side
  const [reveal, setReveal] = useState(60);     // % Ausgabe-Deckkraft im Overlay

  // Seiten-Pixelmasse der Ausgabe (HTML rendert in px; pt -> px @96dpi).
  const pageW = pageInfo
    ? (pageInfo.unit === "pt" ? pageInfo.w * 96 / 72 : pageInfo.w)
    : 0;
  const pageH = pageInfo
    ? (pageInfo.unit === "pt" ? pageInfo.h * 96 / 72 : pageInfo.h)
    : 0;

  // Preview-Knoten je Tab. Typst = Bild (skaliert selbst). HTML/React =
  // iframe in nativer Seitengroesse -> per FitScaled auf Breite herunterskaliert.
  const renderUrl = diff?.render_url;
  let output;
  if (tab === "typst") {
    output = renderUrl
      ? <img src={renderUrl} alt="Typst-Render" className="block w-full h-auto" />
      : <Placeholder text="Typst-Render erscheint nach der Render-Diff-Stufe." />;
  } else if (tab === "html") {
    output = (
      <FitScaled natW={pageW} natH={pageH}>
        <iframe title="html" srcDoc={data.html} sandbox=""
          style={{ width: pageW, height: pageH, border: 0, background: "#fff" }} />
      </FitScaled>
    );
  } else {
    output = (
      <div>
        <FitScaled natW={pageW} natH={pageH}>
          <iframe title="react" srcDoc={wrapReact(data.html_fragment)} sandbox=""
            style={{ width: pageW, height: pageH, border: 0, background: "#fff" }} />
        </FitScaled>
        <div className="bg-amber-50 px-2 py-1 text-[11px] text-amber-700">
          React-Komponente erzeugt dasselbe absolute Layout — Vorschau zeigt das gerenderte Resultat.
        </div>
      </div>
    );
  }

  const original = originalUrl
    ? <img src={originalUrl} alt="Original" className="block w-full h-auto" />
    : <Placeholder text="Kein Original." />;

  return (
    <div className="rounded-lg border border-slate-200 overflow-hidden">
      <div className="flex items-center justify-between gap-3 bg-slate-50 px-3 py-1.5 border-b border-slate-200 text-xs">
        <div className="flex gap-1">
          <Seg id="overlay" mode={mode} setMode={setMode}>Überlagern</Seg>
          <Seg id="side" mode={mode} setMode={setMode}>Nebeneinander</Seg>
        </div>
        {mode === "overlay" && (
          <label className="flex items-center gap-2 text-slate-500">
            Original
            <input type="range" min="0" max="100" value={reveal}
              onChange={(e) => setReveal(+e.target.value)} />
            Ausgabe
          </label>
        )}
      </div>

      {mode === "side" ? (
        <div className="grid grid-cols-2 divide-x divide-slate-200">
          <div><Label>Original</Label>{original}</div>
          <div><Label>Ausgabe</Label>{output}</div>
        </div>
      ) : (
        <div className="relative">
          {original}
          <div className="absolute inset-0" style={{ opacity: reveal / 100 }}>
            {output}
          </div>
        </div>
      )}
    </div>
  );
}

function Seg({ id, mode, setMode, children }) {
  return (
    <button onClick={() => setMode(id)}
      className={`px-2 py-1 rounded ${
        mode === id ? "bg-slate-900 text-white" : "bg-white border border-slate-300"}`}>
      {children}
    </button>
  );
}
const Label = ({ children }) => (
  <div className="bg-slate-100 px-2 py-0.5 text-[11px] text-slate-500">{children}</div>
);
const Placeholder = ({ text }) => (
  <div className="flex h-48 items-center justify-center bg-slate-50 p-4 text-center text-xs text-slate-400">
    {text}
  </div>
);

// Skaliert nativ dimensionierten Inhalt (natW x natH) auf die Containerbreite
// herunter -> die ganze Seite ist sichtbar, statt rechts/unten herauszufliessen.
function FitScaled({ natW, natH, children }) {
  const ref = useRef(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, []);
  if (!natW || !natH) {
    return <div ref={ref}>{children}</div>;
  }
  const scale = w / natW;
  return (
    <div ref={ref} style={{ width: "100%", height: natH * scale, overflow: "hidden" }}>
      <div style={{ width: natW, height: natH, transform: `scale(${scale})`,
                    transformOrigin: "0 0" }}>
        {children}
      </div>
    </div>
  );
}

function wrapReact(fragment) {
  return `<!doctype html><html><head><meta charset="utf-8">
  <style>body{margin:0;background:#fff}.unsure{outline:1px dashed #f59e0b}</style>
  </head><body>${fragment || ""}</body></html>`;
}
