// Dokument-Ebene: Katalog aller Seiten -- aggregierte Produkttabelle + Export.
import { useState } from "react";
import { CopyButton, DownloadButton } from "./ui.jsx";

export default function SectionDocument({ data }) {
  const [open, setOpen] = useState(true);
  if (!data) return null;
  const cols = data.columns || ["page", "name", "price", "size", "description"];
  const rows = data.products || [];

  return (
    <div className="rounded-xl border-2 border-blue-200 bg-blue-50/40 overflow-hidden">
      <button onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between px-5 py-3 text-left hover:bg-blue-50">
        <span className="flex items-center gap-3">
          <span className={`text-lg transition-transform ${open ? "rotate-90" : ""}`}>▸</span>
          <span className="font-semibold text-slate-800">
            Katalog · {data.product_count} Produkte über {data.page_count} Seite(n)
          </span>
        </span>
        <span className="text-xs text-slate-500">{data.entity_count} Entitäten gesamt</span>
      </button>

      {open && (
        <div className="border-t border-blue-100 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            {data.graph && (
              <span className="text-xs text-slate-500">
                Graph-fertig: <b>{data.graph.node_count}</b> Knoten ·{" "}
                <b>{data.graph.edge_count}</b> Kanten (intra-document)
              </span>
            )}
            <div className="flex flex-wrap gap-2">
              <CopyButton text={data.csv} label="CSV kopieren" />
              <DownloadButton text={data.csv} filename="katalog.csv" mime="text/csv" />
              <DownloadButton text={JSON.stringify(data.products, null, 2)}
                filename="katalog.json" mime="application/json" />
              {data.graph && (
                <>
                  <DownloadButton
                    text={JSON.stringify({ nodes: data.graph.nodes, edges: data.graph.edges }, null, 2)}
                    filename="graph.json" mime="application/json" />
                  <DownloadButton text={data.graph.graphml}
                    filename="graph.graphml" mime="application/xml" />
                </>
              )}
            </div>
          </div>

          {rows.length ? (
            <div className="overflow-auto rounded-lg border border-slate-200 bg-white thin-scroll"
              style={{ maxHeight: "26rem" }}>
              <table className="w-full text-sm">
                <thead className="bg-slate-50 sticky top-0">
                  <tr>
                    {cols.map((c) => (
                      <th key={c} className="px-3 py-2 text-left font-semibold text-slate-600 border-b border-slate-200 whitespace-nowrap">
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => (
                    <tr key={i} className="border-b border-slate-100 align-top hover:bg-slate-50">
                      {cols.map((c) => (
                        <td key={c} className={`px-3 py-1.5 ${c === "description" ? "text-slate-600" : "text-slate-800"} ${c === "page" ? "text-center" : ""}`}>
                          {r[c]}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="text-sm text-slate-500">Keine Produkte erkannt.</div>
          )}
        </div>
      )}
    </div>
  );
}
