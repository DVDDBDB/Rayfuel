import { useEffect, useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { api, formatApiError } from "@/lib/api";
import { Upload, ScanLine, Loader2, Sparkles, CheckCircle2, CloudOff } from "lucide-react";
import { toast } from "sonner";
import { enqueueRefuel } from "@/lib/offlineQueue";

const RECEIPT_BANNER = "https://images.unsplash.com/photo-1695561324569-5e47c76dc0a3?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjAzNDR8MHwxfHNlYXJjaHwxfHxnYXMlMjBzdGF0aW9uJTIwbmVvbiUyMG5pZ2h0fGVufDB8fHx8MTc4NTIyNzI3M3ww&ixlib=rb-4.1.0&q=85";

const FUEL_TYPES = ["Petrol", "Diesel", "CNG", "EV"];

export default function NewRefuel() {
  const nav = useNavigate();
  const [vehicles, setVehicles] = useState([]);
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [scanning, setScanning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [autoFilled, setAutoFilled] = useState({});
  const [online, setOnline] = useState(navigator.onLine);
  const fileRef = useRef(null);
  const [form, setForm] = useState({
    vehicle_id: "",
    odometer: "",
    litres: "",
    rate: "",
    amount: "",
    station: "",
    fuel_type: "",
    refuelled_at: new Date().toISOString().slice(0, 16),
    notes: "",
  });

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/vehicles");
        setVehicles(data);
        if (data[0]) setForm((f) => ({ ...f, vehicle_id: data[0].id, fuel_type: data[0].fuel_type }));
      } catch (e) {
        toast.error(formatApiError(e));
      }
    })();
    const onOn = () => setOnline(true);
    const onOff = () => setOnline(false);
    window.addEventListener("online", onOn);
    window.addEventListener("offline", onOff);
    return () => {
      window.removeEventListener("online", onOn);
      window.removeEventListener("offline", onOff);
    };
  }, []);

  const onPickFile = (f) => {
    if (!f) return;
    setFile(f);
    setPreviewUrl(URL.createObjectURL(f));
  };

  const runOcr = async () => {
    if (!file) {
      toast.error("Upload a receipt image first");
      return;
    }
    if (!navigator.onLine) {
      toast.error("Scanning needs internet — fill fields manually and we'll save the entry offline.");
      return;
    }
    setScanning(true);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const { data } = await api.post("/ocr/receipt", fd, { headers: { "Content-Type": "multipart/form-data" } });
      const patch = {};
      const filled = {};
      if (data.amount) { patch.amount = String(data.amount); filled.amount = true; }
      if (data.rate) { patch.rate = String(data.rate); filled.rate = true; }
      if (data.litres) { patch.litres = String(data.litres); filled.litres = true; }
      if (data.station) { patch.station = data.station; filled.station = true; }
      if (data.fuel_type) { patch.fuel_type = data.fuel_type; filled.fuel_type = true; }
      if (data.refuelled_at) {
        const dt = data.refuelled_at.length >= 16 ? data.refuelled_at.slice(0, 16) : data.refuelled_at;
        patch.refuelled_at = dt;
        filled.refuelled_at = true;
      }
      const a = parseFloat(patch.amount || form.amount);
      const r = parseFloat(patch.rate || form.rate);
      const l = parseFloat(patch.litres || form.litres);
      if (!isNaN(a) && !isNaN(r) && (isNaN(l) || !patch.litres)) {
        patch.litres = (a / r).toFixed(2);
        filled.litres = true;
      } else if (!isNaN(a) && !isNaN(l) && (isNaN(r) || !patch.rate)) {
        patch.rate = (a / l).toFixed(2);
        filled.rate = true;
      } else if (!isNaN(r) && !isNaN(l) && (isNaN(a) || !patch.amount)) {
        patch.amount = (r * l).toFixed(2);
        filled.amount = true;
      }
      setForm((f) => ({ ...f, ...patch }));
      setAutoFilled(filled);
      toast.success("Receipt scanned — verify fields below");
    } catch (e) {
      toast.error(formatApiError(e));
    } finally {
      setScanning(false);
    }
  };

  const buildPayload = () => ({
    vehicle_id: form.vehicle_id,
    odometer: Number(form.odometer),
    litres: Number(form.litres),
    rate: Number(form.rate),
    amount: Number(form.amount),
    station: form.station || null,
    fuel_type: form.fuel_type || null,
    refuelled_at: form.refuelled_at ? new Date(form.refuelled_at).toISOString() : null,
    notes: form.notes || null,
  });

  const submit = async (e) => {
    e.preventDefault();
    if (!form.vehicle_id) return toast.error("Select a vehicle");
    setSaving(true);
    const payload = buildPayload();
    if (!navigator.onLine) {
      enqueueRefuel(payload);
      toast.success("You're offline — refuel queued. It will sync automatically.");
      setSaving(false);
      nav("/refuels");
      return;
    }
    try {
      const { data: created } = await api.post("/refuels", payload);
      // upload receipt if a file is selected
      if (file && created?.id) {
        try {
          const fd = new FormData();
          fd.append("file", file);
          await api.post(`/refuels/${created.id}/receipt`, fd, { headers: { "Content-Type": "multipart/form-data" } });
        } catch (up) {
          toast.error("Refuel saved but receipt upload failed: " + formatApiError(up));
        }
      }
      toast.success("Refuel logged");
      nav("/refuels");
    } catch (e2) {
      const isNetErr = !e2?.response;
      if (isNetErr) {
        enqueueRefuel(payload);
        toast.success("Network hiccup — refuel queued for sync.");
        nav("/refuels");
      } else {
        toast.error(formatApiError(e2));
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-8">
      <div className="relative overflow-hidden border border-[#262626]">
        <img src={RECEIPT_BANNER} alt="" className="absolute inset-0 w-full h-full object-cover opacity-30" />
        <div className="absolute inset-0 bg-gradient-to-r from-[#0A0A0A] via-[#0A0A0A]/70 to-transparent" />
        <div className="relative p-8 sm:p-12">
          <p className="ft-overline text-[#FF5A1F] mb-2">SCAN · VERIFY · SAVE</p>
          <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">New Refuel</h1>
          <p className="mt-3 text-[#A3A3A3] max-w-xl">
            Upload a photo of your pump receipt — Gemini reads amount, rate & litres. Add your odometer & vehicle, we compute the rest.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: upload + preview */}
        <div className="ft-card p-6">
          <p className="ft-overline mb-4">1 · RECEIPT SCAN <span className="text-[#FF5A1F]">(OPTIONAL)</span></p>
          {!online && (
            <div className="mb-4 border border-[#F59E0B]/40 bg-[#F59E0B]/10 text-[#F59E0B] text-sm p-3 flex items-center gap-2" data-testid="offline-banner">
              <CloudOff size={16} />
              You're offline. Scanning is disabled — fill fields manually. The refuel will queue and sync automatically once you're back online.
            </div>
          )}
          {!previewUrl ? (
            <label
              className="border-2 border-dashed border-[#404040] bg-[#0A0A0A] hover:border-[#FF5A1F] transition-colors duration-200 p-10 flex flex-col items-center justify-center cursor-pointer text-center"
              data-testid="receipt-dropzone"
            >
              <Upload size={40} className="text-[#FF5A1F]" />
              <p className="mt-4 font-display text-xl font-bold">Drop your receipt image</p>
              <p className="text-[#737373] text-sm mt-1">PNG, JPG or WEBP · max 8MB</p>
              <input
                ref={fileRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => onPickFile(e.target.files?.[0])}
                data-testid="receipt-file-input"
              />
            </label>
          ) : (
            <div className="space-y-4">
              <div className="border border-[#262626] bg-[#0A0A0A] p-2">
                <img src={previewUrl} alt="Receipt preview" className="max-h-80 mx-auto" data-testid="receipt-preview" />
              </div>
              <div className="flex gap-3 flex-wrap">
                <button
                  onClick={runOcr}
                  disabled={scanning || !online}
                  className="bg-[#FF5A1F] text-black px-5 py-3 font-bold inline-flex items-center gap-2 hover:bg-[#E04F1A] transition-colors duration-200 disabled:opacity-60"
                  data-testid="scan-receipt-button"
                >
                  {scanning ? <Loader2 size={16} className="animate-spin" /> : <ScanLine size={16} />}
                  {scanning ? "Scanning…" : "Scan with AI"}
                </button>
                <button
                  onClick={() => { setFile(null); setPreviewUrl(null); setAutoFilled({}); if (fileRef.current) fileRef.current.value = ""; }}
                  className="border border-[#262626] px-5 py-3 hover:bg-[#1A1A1A] text-[#A3A3A3] hover:text-white transition-colors duration-200"
                  data-testid="clear-receipt-button"
                >
                  Clear
                </button>
              </div>
              <p className="text-xs text-[#737373] flex items-center gap-2">
                <Sparkles size={12} className="text-[#FF5A1F]" /> Powered by Gemini 3 Flash · fields marked with a spark were auto-filled — verify before saving.
              </p>
            </div>
          )}
        </div>

        {/* Right: form */}
        <form onSubmit={submit} className="ft-card p-6 space-y-4" data-testid="refuel-form">
          <p className="ft-overline mb-2">2 · REFUEL DETAILS</p>

          <div>
            <label className="ft-overline block mb-2">Vehicle</label>
            <select
              required
              value={form.vehicle_id}
              onChange={(e) => {
                const v = vehicles.find((x) => x.id === e.target.value);
                setForm({ ...form, vehicle_id: e.target.value, fuel_type: v?.fuel_type || form.fuel_type });
              }}
              className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
              data-testid="refuel-vehicle-select"
            >
              <option value="">Select vehicle…</option>
              {vehicles.map((v) => (
                <option key={v.id} value={v.id}>{v.number} · {v.name} ({v.fuel_type})</option>
              ))}
            </select>
            {vehicles.length === 0 && (
              <p className="text-xs text-[#F59E0B] mt-2">No vehicles yet. Ask an admin to add one first.</p>
            )}
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Odometer (km)" testid="refuel-odometer-input" value={form.odometer} onChange={(v) => setForm({ ...form, odometer: v })} type="number" step="0.01" required />
            <Field label="Date & Time" testid="refuel-datetime-input" value={form.refuelled_at} onChange={(v) => setForm({ ...form, refuelled_at: v })} type="datetime-local" filled={autoFilled.refuelled_at} required />
          </div>

          <div className="grid grid-cols-3 gap-4">
            <Field label="Litres" testid="refuel-litres-input" value={form.litres} onChange={(v) => setForm({ ...form, litres: v })} type="number" step="0.01" filled={autoFilled.litres} required />
            <Field label="Rate ₹/L" testid="refuel-rate-input" value={form.rate} onChange={(v) => setForm({ ...form, rate: v })} type="number" step="0.01" filled={autoFilled.rate} required />
            <Field label="Amount ₹" testid="refuel-amount-input" value={form.amount} onChange={(v) => setForm({ ...form, amount: v })} type="number" step="0.01" filled={autoFilled.amount} required />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Field label="Station" testid="refuel-station-input" value={form.station} onChange={(v) => setForm({ ...form, station: v })} filled={autoFilled.station} placeholder="e.g. IOCL Whitefield" />
            <div>
              <label className="ft-overline block mb-2">Fuel Type {autoFilled.fuel_type && <span className="text-[#FF5A1F]">•</span>}</label>
              <select
                value={form.fuel_type}
                onChange={(e) => setForm({ ...form, fuel_type: e.target.value })}
                className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
                data-testid="refuel-fueltype-select"
              >
                <option value="">—</option>
                {FUEL_TYPES.map((f) => (<option key={f}>{f}</option>))}
              </select>
            </div>
          </div>

          <div>
            <label className="ft-overline block mb-2">Notes</label>
            <textarea
              rows={2}
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
              className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
              data-testid="refuel-notes-input"
            />
          </div>

          <button
            type="submit"
            disabled={saving}
            className="w-full bg-[#FF5A1F] text-black px-6 py-3 font-bold inline-flex items-center justify-center gap-2 hover:bg-[#E04F1A] transition-colors duration-200 disabled:opacity-60"
            data-testid="refuel-submit-button"
          >
            {saving ? <Loader2 size={16} className="animate-spin" /> : <CheckCircle2 size={16} />}
            {online ? "Log refuel" : "Queue refuel (offline)"}
          </button>
        </form>
      </div>
    </div>
  );
}

function Field({ label, value, onChange, type = "text", step, required, placeholder, filled, testid }) {
  return (
    <div>
      <label className="ft-overline block mb-2">
        {label} {filled && <span className="text-[#FF5A1F]">•</span>}
      </label>
      <input
        type={type}
        step={step}
        required={required}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        className={`w-full bg-[#0A0A0A] border px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200 ${filled ? "border-[#FF5A1F]/60" : "border-[#262626]"}`}
        data-testid={testid}
      />
    </div>
  );
}
