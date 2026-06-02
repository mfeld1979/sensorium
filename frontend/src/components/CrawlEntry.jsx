// Eingabe: Domain/URL -> interne Unterseiten crawlen -> Pipeline (wie Upload).
import { useState } from "react";

export default function CrawlEntry({ onCrawl, running }) {
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState(15);

  const go = () => {
    const u = url.trim();
    if (!u || running) return;
    onCrawl(u, Math.max(1, Math.min(60, Number(maxPages) || 15)));
  };

  return (
    <div className={`rounded-xl border border-slate-200 bg-white p-4 ${running ? "opacity-60 pointer-events-none" : ""}`}>
      <div className="flex flex-col sm:flex-row sm:items-center gap-2">
        <span className="text-sm font-medium text-slate-700 whitespace-nowrap">
          🌐 Domain crawlen:
        </span>
        <input
          value={url} onChange={(e) => setUrl(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && go()}
          placeholder="z. B. example.com (interne Unterseiten)"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400" />
        <label className="flex items-center gap-1 text-xs text-slate-500">
          max. Seiten
          <input type="number" min="1" max="60" value={maxPages}
            onChange={(e) => setMaxPages(e.target.value)}
            className="w-16 rounded-lg border border-slate-300 px-2 py-2 text-sm" />
        </label>
        <button onClick={go} disabled={running || !url.trim()}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50 hover:bg-blue-700">
          Crawlen
        </button>
      </div>
      <p className="mt-2 text-[11px] text-slate-400">
        Folgt internen Links derselben Domain, respektiert robots.txt. Nur für
        eigene / erlaubte Domains verwenden (ToS/Urheberrecht beachten).
      </p>
    </div>
  );
}
