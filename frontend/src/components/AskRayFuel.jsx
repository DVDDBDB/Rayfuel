import { useEffect, useRef, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { Sparkles, Send, Loader2, ChevronDown, ChevronUp, Database } from "lucide-react";
import { toast } from "sonner";

const SUGGESTIONS = [
  "Which vehicle costs the most per km this year?",
  "Show me any repeated repairs across my fleet",
  "Is any car's mileage dropping unexpectedly?",
  "How much did I spend on service last month?",
  "Any duplicate refuels I should clean up?",
];

export default function AskRayFuel({ vehicleId = null, className = "" }) {
  const [turns, setTurns] = useState([]);
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(false);
  const [openRecords, setOpenRecords] = useState({});
  const listRef = useRef(null);

  useEffect(() => {
    const url = vehicleId ? `/ai/history?vehicle_id=${vehicleId}&limit=8` : `/ai/history?limit=8`;
    api.get(url).then(({ data }) => setTurns(data)).catch(() => {});
  }, [vehicleId]);

  useEffect(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [turns, loading]);

  const ask = async (question) => {
    const text = (question || "").trim();
    if (!text || loading) return;
    setLoading(true);
    setQ("");
    // optimistic
    const tempId = `t-${Date.now()}`;
    setTurns((prev) => [...prev, { id: tempId, question: text, answer: null, records_used: [] }]);
    try {
      const payload = { question: text };
      if (vehicleId) payload.vehicle_id = vehicleId;
      const { data } = await api.post("/ai/ask", payload);
      setTurns((prev) => prev.map((t) => (t.id === tempId ? data : t)));
    } catch (e) {
      setTurns((prev) => prev.filter((t) => t.id !== tempId));
      toast.error(formatApiError(e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className={`border border-[color:var(--border-line,#262626)] bg-[color:var(--bg-surface,#121212)] ${className}`} data-testid="ask-rayfuel-panel">
      <div className="px-4 py-3 border-b border-[color:var(--border-line,#262626)] flex items-center gap-2">
        <Sparkles size={18} className="text-[color:var(--accent,#FF5A1F)]" />
        <span className="font-display text-lg font-black tracking-tight">Ask RayFuel</span>
        <span className="ft-overline text-[10px] text-[color:var(--text-tertiary,#737373)] ml-auto">
          {vehicleId ? "VEHICLE CONTEXT" : "FLEET CONTEXT"}
        </span>
      </div>

      <div ref={listRef} className="max-h-[400px] overflow-y-auto p-4 space-y-4" data-testid="ask-rayfuel-thread">
        {turns.length === 0 && !loading && (
          <div className="text-sm text-[color:var(--text-secondary,#A3A3A3)]">
            Ask a question grounded in your own records. Answers cite the records used.
          </div>
        )}
        {turns.map((t, idx) => (
          <div key={t.id} className="space-y-2" data-testid={`ask-turn-${idx}`}>
            <div className="text-sm text-[color:var(--text-primary,#FFFFFF)] font-semibold" data-testid={`ask-turn-question-${idx}`}>
              You: {t.question}
            </div>
            {t.answer === null ? (
              <div className="text-sm text-[color:var(--text-secondary,#A3A3A3)] flex items-center gap-2">
                <Loader2 className="animate-spin" size={14} /> Thinking…
              </div>
            ) : (
              <>
                <div className="text-sm text-[color:var(--text-secondary,#A3A3A3)] whitespace-pre-wrap leading-relaxed" data-testid={`ask-turn-answer-${idx}`}>
                  {t.answer}
                </div>
                {(t.records_used || []).length > 0 && (
                  <div className="border-l-2 border-[color:var(--accent,#FF5A1F)]/60 pl-3">
                    <button
                      className="text-xs text-[color:var(--text-tertiary,#737373)] hover:text-[color:var(--accent,#FF5A1F)] flex items-center gap-1"
                      onClick={() => setOpenRecords((s) => ({ ...s, [t.id]: !s[t.id] }))}
                      data-testid={`ask-view-records-${idx}`}
                    >
                      <Database size={12} /> View records used ({t.records_used.length})
                      {openRecords[t.id] ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                    </button>
                    {openRecords[t.id] && (
                      <ul className="mt-2 space-y-1 text-xs font-mono text-[color:var(--text-tertiary,#737373)]">
                        {t.records_used.slice(0, 20).map((r, i) => (
                          <li key={i} className="truncate">
                            {r.kind} · {(r.id || "").slice(0, 8)} · {r.date || "—"} {r.amount ? `· ₹${r.amount}` : ""}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </>
            )}
          </div>
        ))}
      </div>

      {turns.length === 0 && (
        <div className="px-4 pb-3">
          <div className="ft-overline text-[10px] text-[color:var(--text-tertiary,#737373)] mb-2">TRY</div>
          <div className="flex flex-wrap gap-2">
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                onClick={() => ask(s)}
                className="text-xs border border-[color:var(--border-line,#262626)] px-2.5 py-1.5 hover:border-[color:var(--accent,#FF5A1F)] hover:text-[color:var(--accent,#FF5A1F)] transition-colors"
                data-testid="ask-suggestion"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

      <form
        onSubmit={(e) => { e.preventDefault(); ask(q); }}
        className="border-t border-[color:var(--border-line,#262626)] p-3 flex gap-2"
      >
        <input
          type="text"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ask about your fleet…"
          disabled={loading}
          className="flex-1 bg-[color:var(--bg-elevated,#1A1A1A)] border border-[color:var(--border-line,#262626)] px-3 py-2.5 text-sm focus:outline-none focus:border-[color:var(--accent,#FF5A1F)]"
          data-testid="ask-input"
        />
        <button
          type="submit" disabled={loading || !q.trim()}
          className="bg-[color:var(--accent,#FF5A1F)] hover:bg-[color:var(--accent-hover,#E04F1A)] text-[color:var(--accent-fg,#000)] px-4 disabled:opacity-50"
          data-testid="ask-send"
        >
          {loading ? <Loader2 className="animate-spin" size={16} /> : <Send size={16} />}
        </button>
      </form>
    </div>
  );
}
