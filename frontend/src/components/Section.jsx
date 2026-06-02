// Generische Accordion-Sektion. Klappt auf, sobald `ready`, bleibt manuell
// auf-/zuklappbar.

export default function Section({ title, badge, isOpen, onToggle, ready, children }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white overflow-hidden">
      <button
        onClick={onToggle}
        className="w-full flex items-center justify-between px-5 py-3 text-left hover:bg-slate-50"
      >
        <span className="flex items-center gap-3">
          <span className={`text-lg transition-transform ${isOpen ? "rotate-90" : ""}`}>▸</span>
          <span className="font-semibold text-slate-800">{title}</span>
          {badge && (
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
              {badge}
            </span>
          )}
        </span>
        <span className="text-xs">
          {ready
            ? <span className="text-green-600">bereit ✓</span>
            : <span className="text-slate-400">berechne&hellip;</span>}
        </span>
      </button>
      {isOpen && (
        <div className="d2e-open border-t border-slate-100 p-5">
          {ready ? children : (
            <div className="text-sm text-slate-400">Wird berechnet&hellip;</div>
          )}
        </div>
      )}
    </div>
  );
}
