// Sektion 4 — Entitaeten: zusammengehoerige Elemente als strukturierte Records.
import { CopyButton, DownloadButton } from "./ui.jsx";

export default function Section4Entities({ data }) {
  if (!data) return null;
  const ents = data.entities || [];

  if (!ents.length) {
    return (
      <div className="text-sm text-slate-500">
        Keine Entitäten erkannt
        {data.provider === "heuristic"
          ? " (Spatial-Gruppierung fand keine zusammengehörigen Gruppen)."
          : data.provider === "off"
            ? " (Entity-Layer deaktiviert)."
            : "."}
      </div>
    );
  }

  const json = JSON.stringify(ents, null, 2);
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-500">
          {ents.length} Entität(en) · Quelle:{" "}
          <span className="font-medium">{data.provider}</span>
        </p>
        <div className="flex gap-2">
          <CopyButton text={json} />
          <DownloadButton text={json} filename="entities.json" mime="application/json" />
        </div>
      </div>

      <div className="grid sm:grid-cols-2 gap-3">
        {ents.map((e, i) => (
          <div key={i} className="rounded-lg border border-slate-200 p-3">
            <div className="flex items-center justify-between mb-2">
              <span className="rounded-full bg-blue-100 px-2 py-0.5 text-xs font-medium text-blue-700">
                {e.type}
              </span>
              <span className="text-[11px] text-slate-400">
                {e.element_ids?.length || 0} Elemente
              </span>
            </div>
            {Object.keys(e.fields || {}).length ? (
              <table className="w-full text-sm">
                <tbody>
                  {Object.entries(e.fields).map(([k, v]) => (
                    <tr key={k} className="align-top">
                      <td className="pr-3 py-0.5 text-slate-500 whitespace-nowrap">{k}</td>
                      <td className="py-0.5 text-slate-800">{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="text-xs text-slate-400">Keine Felder.</div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
