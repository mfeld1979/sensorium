// Chat-Panel: Frage zum verarbeiteten Dokument -> Antwort mit Seiten-Zitat.
// Hybrid-Retrieval (Vektor über Chunks + Katalog-Tabelle) im Backend.
import { useState, useRef, useEffect } from "react";
import { askChat } from "../api.js";

export default function ChatPanel({ token, onJumpToPage }) {
  const [open, setOpen] = useState(true);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [msgs, setMsgs] = useState([]); // {role, text, sources?}
  const [err, setErr] = useState("");
  const endRef = useRef(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy]);

  const send = async () => {
    const question = q.trim();
    if (!question || busy || !token) return;
    setErr("");
    setMsgs((m) => [...m, { role: "user", text: question }]);
    setQ(""); setBusy(true);
    try {
      const r = await askChat(token, question);
      setMsgs((m) => [...m, { role: "bot", text: r.answer, sources: r.sources || [] }]);
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  const examples = [
    "Welche Produkte gibt es unter 20 €?",
    "Was hilft gegen Fettverschmutzungen?",
    "Fasse die teuersten 3 Produkte zusammen.",
  ];

  return (
    <div className="rounded-xl border-2 border-emerald-200 bg-emerald-50/40 overflow-hidden">
      <button onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between px-5 py-3 text-left hover:bg-emerald-50">
        <span className="flex items-center gap-3">
          <span className={`text-lg transition-transform ${open ? "rotate-90" : ""}`}>▸</span>
          <span className="font-semibold text-slate-800">💬 Dokument fragen (RAG · Seiten-Zitate)</span>
        </span>
        <span className="text-xs text-slate-500">{msgs.filter(m=>m.role==="user").length} Frage(n)</span>
      </button>

      {open && (
        <div className="border-t border-emerald-100 p-4 space-y-3">
          <div className="thin-scroll max-h-96 overflow-auto space-y-2 pr-1">
            {msgs.length === 0 && (
              <div className="text-sm text-slate-500">
                Frag etwas zum Dokument. Beispiele:
                <div className="flex flex-wrap gap-2 mt-2">
                  {examples.map((ex) => (
                    <button key={ex} onClick={() => setQ(ex)}
                      className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs hover:bg-slate-50">
                      {ex}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {msgs.map((m, i) => (
              <div key={i} className={m.role === "user" ? "text-right" : "text-left"}>
                <div className={`inline-block max-w-[85%] rounded-lg px-3 py-2 text-sm whitespace-pre-wrap ${
                  m.role === "user" ? "bg-slate-900 text-white" : "bg-white border border-slate-200 text-slate-800"}`}>
                  {m.text}
                  {m.role === "bot" && m.sources?.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {m.sources.map((p) => (
                        <button key={p} onClick={() => onJumpToPage && onJumpToPage(p)}
                          className="rounded bg-emerald-100 px-1.5 py-0.5 text-[11px] text-emerald-700 hover:bg-emerald-200">
                          Seite {p}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {busy && <div className="text-sm text-slate-400 animate-pulse">denkt nach…</div>}
            <div ref={endRef} />
          </div>

          {err && <div className="text-xs text-red-600">{err}</div>}

          <div className="flex gap-2">
            <input value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && send()}
              placeholder="Frage zum Dokument…"
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-400" />
            <button onClick={send} disabled={busy || !q.trim()}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50 hover:bg-emerald-700">
              Senden
            </button>
          </div>
          <p className="text-[11px] text-slate-400">
            Antworten basieren auf dem extrahierten Katalog + Textauszügen; Seiten-Chips springen zur Quelle.
          </p>
        </div>
      )}
    </div>
  );
}
