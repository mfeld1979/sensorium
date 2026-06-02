// Sektion 1 — IR als JSON + Rohdaten + Confidence-Heatmap ueber dem Original.
import { useState } from "react";
import { CodeBlock } from "./ui.jsx";

export default function Section1Technical({ data, diff, originalUrl }) {
  const [tab, setTab] = useState("ir");
  const [heat, setHeat] = useState(false);
  if (!data) return null;

  return (
    <div className="space-y-4">
      <div className="flex gap-2 text-sm">
        <Tab id="ir" tab={tab} setTab={setTab}>IR (JSON)</Tab>
        <Tab id="raw" tab={tab} setTab={setTab}>Rohdaten</Tab>
        <Tab id="heat" tab={tab} setTab={setTab}>Confidence-Heatmap</Tab>
      </div>

      {tab === "ir" && (
        <>
          <p className="text-xs text-slate-500">
            {data.element_count} Elemente · Validierung:{" "}
            {data.validation?.length
              ? <span className="text-amber-600">{data.validation.length} Hinweis(e)</span>
              : <span className="text-green-600">ok</span>}
            {data.ocr_corrections > 0 && <span className="ml-2 text-blue-600">· {data.ocr_corrections} VLM-Textkorrektur(en)</span>}
            {data.refined && <span className="ml-2 text-blue-600">· nach Render-Diff verfeinert</span>}
          </p>
          <CodeBlock code={data.ir_json} language="json" filename="ir.json" />
        </>
      )}

      {tab === "raw" && (
        <div className="grid sm:grid-cols-2 gap-4">
          <Card title="Schriftliste">
            {data.fonts?.length
              ? <ul className="text-sm text-slate-700 list-disc pl-5">
                  {data.fonts.map((f) => <li key={f}>{f}</li>)}
                </ul>
              : <Empty />}
          </Card>
          <Card title="Farbpalette">
            {data.palette?.length
              ? <div className="flex flex-wrap gap-2">
                  {data.palette.map((c) => (
                    <div key={c} className="flex items-center gap-1.5 text-xs">
                      <span className="h-5 w-5 rounded border border-slate-300"
                        style={{ background: c }} />
                      <span className="font-mono">{c}</span>
                    </div>
                  ))}
                </div>
              : <Empty />}
          </Card>
          <Card title="Element-Typen">
            <ElementTypes ir={data.ir} />
          </Card>
          <Card title="Validierung">
            {data.validation?.length
              ? <ul className="text-sm text-amber-700 list-disc pl-5">
                  {data.validation.map((v, i) => <li key={i}>{v}</li>)}
                </ul>
              : <span className="text-sm text-green-600">Keine Probleme.</span>}
          </Card>
        </div>
      )}

      {tab === "heat" && (
        <Heatmap originalUrl={originalUrl} ir={data.ir} diff={diff}
          heat={heat} setHeat={setHeat} />
      )}
    </div>
  );
}

function Tab({ id, tab, setTab, children }) {
  return (
    <button onClick={() => setTab(id)}
      className={`px-3 py-1.5 rounded-md border ${
        tab === id ? "bg-slate-900 text-white border-slate-900"
          : "bg-white border-slate-300 hover:bg-slate-50"}`}>
      {children}
    </button>
  );
}
function Card({ title, children }) {
  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="text-xs font-semibold text-slate-500 mb-2">{title}</div>
      {children}
    </div>
  );
}
const Empty = () => <span className="text-sm text-slate-400">—</span>;

function ElementTypes({ ir }) {
  const counts = {};
  (ir?.elements || []).forEach((e) => { counts[e.type] = (counts[e.type] || 0) + 1; });
  const keys = Object.keys(counts);
  if (!keys.length) return <Empty />;
  return (
    <div className="flex flex-wrap gap-2 text-xs">
      {keys.map((k) => (
        <span key={k} className="rounded-full bg-slate-100 px-2 py-0.5">
          {k}: <b>{counts[k]}</b>
        </span>
      ))}
    </div>
  );
}

// Confidence-Heatmap: Boxen ueber dem Original-Thumbnail, eingefaerbt nach Sicherheit.
function Heatmap({ originalUrl, ir, diff, heat, setHeat }) {
  if (!originalUrl) return <Empty />;
  const pw = ir?.page?.w || 1, ph = ir?.page?.h || 1;
  const boxes = (ir?.elements || []).filter((e) =>
    ["text", "image", "table"].includes(e.type));

  return (
    <div>
      <label className="flex items-center gap-2 text-sm mb-2">
        <input type="checkbox" checked={heat} onChange={(e) => setHeat(e.target.checked)} />
        Boxen einblenden (grün = sicher, rot = unsicher)
      </label>
      <div className="relative inline-block border border-slate-200 rounded overflow-hidden max-w-full">
        <img src={originalUrl} alt="Original" className="block max-w-full h-auto" />
        {heat && (
          <svg viewBox={`0 0 ${pw} ${ph}`} className="absolute inset-0 w-full h-full"
            preserveAspectRatio="none">
            {boxes.map((e, i) => {
              const c = e.confidence ?? 1;
              const color = c >= 0.6 ? "#16a34a" : "#dc2626";
              return (
                <rect key={i} x={e.bbox[0]} y={e.bbox[1]} width={e.bbox[2]} height={e.bbox[3]}
                  fill={color} fillOpacity={c >= 0.6 ? 0.18 : 0.3}
                  stroke={color} strokeWidth={Math.max(pw, ph) / 400} />
              );
            })}
          </svg>
        )}
      </div>
    </div>
  );
}
