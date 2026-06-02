// Sektion 2 — Markdown als Ausgabe (read-only Vorschau + Copy/Download).
// Die frühere Live-Bearbeitungsschicht wird nicht mehr benötigt; Markdown
// bleibt aber Output (auch in Bundle/RAG-Chunks).
import { marked } from "marked";
import { CopyButton, DownloadButton, CodeBlock } from "./ui.jsx";
import { useState } from "react";

export default function Section2Markdown({ data }) {
  const [view, setView] = useState("preview"); // preview | source
  if (!data) return null;
  if (data.has_text === false) {
    return (
      <div className="text-sm text-slate-500">
        Kein editierbarer Text – reines Grafik-Design.
      </div>
    );
  }
  const md = data.markdown || "";
  const html = marked.parse(md, { breaks: true });

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <div className="flex gap-2 text-sm">
          <Tab id="preview" view={view} setView={setView}>Vorschau</Tab>
          <Tab id="source" view={view} setView={setView}>Quelltext</Tab>
        </div>
        <div className="flex gap-2">
          <CopyButton text={md} />
          <DownloadButton text={md} filename="content.md" mime="text/markdown" />
        </div>
      </div>
      {view === "preview" ? (
        <div className="thin-scroll max-h-[32rem] overflow-auto rounded-lg border border-slate-200 bg-white p-4 prose-d2e"
          dangerouslySetInnerHTML={{ __html: html }} />
      ) : (
        <CodeBlock code={md} language="markdown" />
      )}
      <p className="mt-2 text-xs text-slate-400">
        Markdown ist Ausgabe (auch im Extract-Bundle und in den RAG-Chunks).
      </p>
    </div>
  );
}

function Tab({ id, view, setView, children }) {
  return (
    <button onClick={() => setView(id)}
      className={`px-3 py-1.5 rounded-md border ${
        view === id ? "bg-slate-900 text-white border-slate-900"
          : "bg-white border-slate-300 hover:bg-slate-50"}`}>
      {children}
    </button>
  );
}
