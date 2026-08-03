import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { X, Loader2, Wrench, ClipboardCheck } from "lucide-react";
import { toast } from "sonner";
export default function QuickLogModal({ open, onClose, vehicles, onSaved, defaultKind = "routine" }) {
  const [kind, setKind] = useState(defaultKind);
  const [form, setForm] = useState({ vehicle_id: "", odometer: "", title: "" });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open) return;
    setKind(defaultKind);
    setForm({ vehicle_id: vehicles[0]?.id || "", odometer: "", title: "" });
    setError("");
  }, [open, defaultKind, vehicles]);

  if (!open) return null;

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (!form.vehicle_id) { setError("Select a vehicle"); return toast.error("Select a vehicle"); }
    if (!form.odometer) { setError("Enter odometer"); return toast.error("Enter odometer"); }
    if (kind === "repair" && !form.title.trim()) { setError("Repair title is required"); return toast.error("Repair title is required"); }
    setSaving(true);
    try {
      await api.post("/service-logs", {
        vehicle_id: form.vehicle_id,
        kind,
        odometer: Number(form.odometer),
        title: kind === "repair" ? form.title.trim() : null,
      });
      toast.success(kind === "routine" ? "Routine service logged" : "Repair logged");
      onSaved && onSaved();
      onClose();
    } catch (e2) {
      const msg = formatApiError(e2);
      setError(msg);
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4" onClick={onClose}>
      <form onSubmit={submit} onClick={(e) => e.stopPropagation()} className="bg-[#0A0A0A] border border-[#262626] w-full max-w-md p-6 space-y-4" data-testid="quick-log-modal">
        <div className="flex items-center justify-between">
          <div>
            <p className="ft-overline">QUICK LOG</p>
            <h3 className="font-display text-2xl font-bold tracking-tight mt-1">
              {kind === "routine" ? "Routine service" : "Repair"}
            </h3>
          </div>
          <button type="button" onClick={onClose} className="text-[#A3A3A3] hover:text-white p-2"><X size={18} /></button>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setKind("routine")}
            className={`flex-1 px-4 py-3 font-bold border inline-flex items-center justify-center gap-2 transition-colors ${kind === "routine" ? "bg-[#FF5A1F] text-black border-[#FF5A1F]" : "border-[#262626] text-[#A3A3A3] hover:text-white hover:border-[#FF5A1F]"}`}
            data-testid="quick-log-kind-routine"
          >
            <ClipboardCheck size={16} /> Routine
          </button>
          <button
            type="button"
            onClick={() => setKind("repair")}
            className={`flex-1 px-4 py-3 font-bold border inline-flex items-center justify-center gap-2 transition-colors ${kind === "repair" ? "bg-[#FF5A1F] text-black border-[#FF5A1F]" : "border-[#262626] text-[#A3A3A3] hover:text-white hover:border-[#FF5A1F]"}`}
            data-testid="quick-log-kind-repair"
          >
            <Wrench size={16} /> Repair
          </button>
        </div>

        <div>
          <label className="ft-overline block mb-2">Vehicle</label>
          <select required value={form.vehicle_id} onChange={(e) => setForm({ ...form, vehicle_id: e.target.value })} className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F]" data-testid="quick-log-vehicle">
            {vehicles.map((v) => (<option key={v.id} value={v.id}>{`${v.number} · ${v.name}`}</option>))}
          </select>
        </div>
        <div>
          <label className="ft-overline block mb-2">Odometer (km)</label>
          <input required type="number" step="0.01" value={form.odometer} onChange={(e) => setForm({ ...form, odometer: e.target.value })} placeholder="e.g. 26000" className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white text-xl focus:outline-none focus:border-[#FF5A1F]" data-testid="quick-log-odometer" />
        </div>
        {kind === "repair" && (
          <div>
            <label className="ft-overline block mb-2">Title</label>
            <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="e.g. Battery replacement" className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F]" data-testid="quick-log-title" />
          </div>
        )}
        <p className="text-xs text-[#737373]">
          {kind === "routine"
            ? "Just vehicle + odometer. Used to track average km between services."
            : "Vehicle + odometer + short title."}
        </p>
        <div className="flex justify-end gap-2 pt-2 border-t border-[#262626]">
          <button type="button" onClick={onClose} className="border border-[#262626] px-6 py-3 text-[#A3A3A3] hover:text-white hover:bg-[#1A1A1A] transition-colors">Cancel</button>
          <button type="submit" disabled={saving} className="bg-[#FF5A1F] text-black px-6 py-3 font-bold inline-flex items-center gap-2 hover:bg-[#E04F1A] transition-colors disabled:opacity-60" data-testid="quick-log-submit">
            {saving ? <Loader2 size={16} className="animate-spin" /> : <ClipboardCheck size={16} />} Save
          </button>
        </div>
      </form>
    </div>
  );
}
tid="quick-log-submit">
            {saving ? <Loader2 size={16} className="animate-spin" /> : <ClipboardCheck size={16} />} Save
          </button>
        </div>
      </form>
    </div>
  );
}
