// Kleine, wiederverwendbare UI-Bausteine.
import { useState } from "react";

export function CopyButton({ text, label = "Kopieren" }) {
  const [done, setDone] = useState(false);
  return (
    <button
      onClick={async () => {
        try { await navigator.clipboard.writeText(text); setDone(true);
          setTimeout(() => setDone(false), 1200); } catch {}
      }}
      className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs hover:bg-slate-50"
    >
      {done ? "Kopiert ✓" : label}
    </button>
  );
}

export function DownloadButton({ text, filename, mime = "text/plain" }) {
  return (
    <button
      onClick={() => {
        const blob = new Blob([text], { type: mime });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url; a.download = filename; a.click();
        URL.revokeObjectURL(url);
      }}
      className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs hover:bg-slate-50"
    >
      Download
    </button>
  );
}

export function CodeBlock({ code, language = "", filename, maxH = "28rem" }) {
  return (
    <div className="rounded-lg border border-slate-200 overflow-hidden">
      <div className="flex items-center justify-between bg-slate-50 px-3 py-1.5 border-b border-slate-200">
        <span className="text-xs font-mono text-slate-500">{language || "code"}</span>
        <div className="flex gap-2">
          <CopyButton text={code} />
          {filename && <DownloadButton text={code} filename={filename} />}
        </div>
      </div>
      <pre className="thin-scroll overflow-auto bg-slate-900 text-slate-100 text-xs p-3 leading-relaxed"
        style={{ maxHeight: maxH }}>
        <code>{code}</code>
      </pre>
    </div>
  );
}
