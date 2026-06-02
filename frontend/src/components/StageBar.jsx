// Sektion 0.5 — Berechnungsbalken mit benannten Stufen + Status-Tick.

const ICON = {
  done: "✓", running: "…", error: "✕", skipped: "–", pending: "",
};
const COLOR = {
  done: "bg-green-500 text-white",
  running: "bg-blue-500 text-white animate-pulse",
  error: "bg-red-500 text-white",
  skipped: "bg-slate-300 text-slate-600",
  pending: "bg-slate-200 text-slate-400",
};

export default function StageBar({ stages, page, running }) {
  const status = (name) => page?.stages?.[name] || "pending";
  const doneCount = stages.filter((s) => ["done", "skipped"].includes(status(s))).length;
  const pct = Math.round((doneCount / stages.length) * 100);

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center justify-between mb-3">
        <span className="text-sm font-medium text-slate-700">
          Pipeline-Fortschritt {running ? "" : "· fertig"}
        </span>
        <span className="text-sm text-slate-500">{pct}%</span>
      </div>

      <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden mb-4">
        <div className="h-full bg-blue-500 transition-all duration-500"
          style={{ width: `${pct}%` }} />
      </div>

      <ol className="grid grid-cols-1 sm:grid-cols-5 gap-2">
        {stages.map((s) => {
          const st = status(s);
          return (
            <li key={s} className="flex items-center gap-2 text-sm">
              <span className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold ${COLOR[st]}`}>
                {ICON[st]}
              </span>
              <span className={st === "pending" ? "text-slate-400" : "text-slate-700"}>
                {s}
              </span>
            </li>
          );
        })}
      </ol>

      {page?.diff && (
        <div className="mt-3 text-xs text-slate-500">
          {page.diff.accepted
            ? `Render-Diff abgenommen — SSIM ${page.diff.global_ssim}`
            : `Render-Diff: SSIM ${page.diff.global_ssim} (unter Schwelle)`}
          {page.diff.unsure_count > 0 &&
            ` · ${page.diff.unsure_count} unsichere Region(en)`}
        </div>
      )}
    </div>
  );
}
