import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { Plus, Trash2, Car, Loader2, X, ArrowUpRight } from "lucide-react";
import { toast } from "sonner";
import { Link } from "react-router-dom";

const FUEL_TYPES = ["Petrol", "Diesel", "CNG", "EV", "CNG+Petrol"];

export default function Vehicles() {
  const [vehicles, setVehicles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({ number: "", name: "", fuel_type: "Petrol", initial_odometer: 0, service_interval_km: 10000, service_interval_months: 6 });

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/vehicles");
      setVehicles(data);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, []);

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.post("/vehicles", { ...form, initial_odometer: Number(form.initial_odometer), service_interval_km: Number(form.service_interval_km) || 10000, service_interval_months: Number(form.service_interval_months) || 6 });
      toast.success("Vehicle added");
      setForm({ number: "", name: "", fuel_type: "Petrol", initial_odometer: 0, service_interval_km: 10000, service_interval_months: 6 });
      setShowForm(false);
      load();
    } catch (e2) {
      toast.error(formatApiError(e2));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (v) => {
    if (!window.confirm(`Delete ${v.number}? This also removes its refuel history.`)) return;
    try {
      await api.delete(`/vehicles/${v.id}`);
      toast.success("Vehicle removed");
      load();
    } catch (e2) {
      toast.error(formatApiError(e2));
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <p className="ft-overline mb-2">FLEET ROSTER</p>
          <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">Vehicles</h1>
          <p className="mt-3 text-[#A3A3A3]">Admin-only. Add each car, bike or truck once — every future refuel picks from this list.</p>
        </div>
        <button
          onClick={() => setShowForm((v) => !v)}
          className="bg-[#FF5A1F] text-black px-5 py-3 font-bold inline-flex items-center gap-2 hover:bg-[#E04F1A] transition-colors duration-200"
          data-testid="add-vehicle-button"
        >
          {showForm ? <X size={16} /> : <Plus size={16} />} {showForm ? "Cancel" : "Add Vehicle"}
        </button>
      </div>

      {showForm && (
        <form onSubmit={submit} className="ft-card p-6 grid grid-cols-1 md:grid-cols-4 gap-4 ft-fade-up" data-testid="vehicle-form">
          <div>
            <label className="ft-overline block mb-2">Number Plate</label>
            <input
              required
              value={form.number}
              onChange={(e) => setForm({ ...form, number: e.target.value.toUpperCase() })}
              placeholder="KA05MJ1234"
              className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
              data-testid="vehicle-number-input"
            />
          </div>
          <div>
            <label className="ft-overline block mb-2">Name / Model</label>
            <input
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Honda City"
              className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
              data-testid="vehicle-name-input"
            />
          </div>
          <div>
            <label className="ft-overline block mb-2">Fuel Type</label>
            <select
              value={form.fuel_type}
              onChange={(e) => setForm({ ...form, fuel_type: e.target.value })}
              className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
              data-testid="vehicle-fueltype-select"
            >
              {FUEL_TYPES.map((f) => (<option key={f}>{f}</option>))}
            </select>
          </div>
          <div>
            <label className="ft-overline block mb-2">Initial Odometer</label>
            <input
              type="number"
              step="0.01"
              value={form.initial_odometer}
              onChange={(e) => setForm({ ...form, initial_odometer: e.target.value })}
              className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
              data-testid="vehicle-odo-input"
            />
          </div>
          <div>
            <label className="ft-overline block mb-2">Service interval (km)</label>
            <input
              type="number"
              value={form.service_interval_km}
              onChange={(e) => setForm({ ...form, service_interval_km: e.target.value })}
              className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
              data-testid="vehicle-interval-km"
            />
          </div>
          <div>
            <label className="ft-overline block mb-2">Service interval (months)</label>
            <input
              type="number"
              value={form.service_interval_months}
              onChange={(e) => setForm({ ...form, service_interval_months: e.target.value })}
              className="w-full bg-[#0A0A0A] border border-[#262626] px-4 py-3 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
              data-testid="vehicle-interval-months"
            />
          </div>
          <div className="md:col-span-4 flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="bg-[#FF5A1F] text-black px-6 py-3 font-bold inline-flex items-center gap-2 hover:bg-[#E04F1A] transition-colors duration-200 disabled:opacity-60"
              data-testid="vehicle-submit-button"
            >
              {saving && <Loader2 size={16} className="animate-spin" />} Save Vehicle
            </button>
          </div>
        </form>
      )}

      <div className="ft-card p-0 overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-[#737373]">Loading…</div>
        ) : vehicles.length === 0 ? (
          <div className="p-12 text-center">
            <Car className="mx-auto text-[#404040]" size={40} />
            <p className="mt-4 text-[#A3A3A3]">No vehicles yet. Add your first vehicle to start tracking.</p>
          </div>
        ) : (
          <table className="w-full" data-testid="vehicles-table">
            <thead>
              <tr>
                <th className="text-left py-4 px-4 text-xs uppercase tracking-wider font-bold text-[#737373] border-b border-[#262626]">Number</th>
                <th className="text-left py-4 px-4 text-xs uppercase tracking-wider font-bold text-[#737373] border-b border-[#262626]">Name</th>
                <th className="text-left py-4 px-4 text-xs uppercase tracking-wider font-bold text-[#737373] border-b border-[#262626]">Fuel</th>
                <th className="text-right py-4 px-4 text-xs uppercase tracking-wider font-bold text-[#737373] border-b border-[#262626]">Initial Odo</th>
                <th className="text-right py-4 px-4 text-xs uppercase tracking-wider font-bold text-[#737373] border-b border-[#262626]">Actions</th>
              </tr>
            </thead>
            <tbody className="font-mono text-sm">
              {vehicles.map((v) => (
                <tr key={v.id} className="border-b border-[#262626] hover:bg-[#1A1A1A] transition-colors duration-150" data-testid={`vehicle-row-${v.id}`}>
                  <td className="py-4 px-4 font-bold text-white">{v.number}</td>
                  <td className="py-4 px-4 text-[#A3A3A3]">{v.name}</td>
                  <td className="py-4 px-4">
                    <span className="px-2 py-1 text-xs font-bold uppercase tracking-wider border border-[#FF5A1F]/40 text-[#FF5A1F] bg-[#FF5A1F]/10">
                      {v.fuel_type}
                    </span>
                  </td>
                  <td className="py-4 px-4 text-right text-[#A3A3A3]">{v.initial_odometer?.toLocaleString?.() ?? v.initial_odometer} km</td>
                  <td className="py-4 px-4 text-right">
                    <div className="inline-flex items-center gap-1">
                      <Link
                        to={`/vehicles/${v.id}`}
                        className="text-[#FF5A1F] hover:text-white hover:bg-[#FF5A1F] px-3 py-1.5 transition-colors duration-200 inline-flex items-center gap-2 border border-[#FF5A1F]/40"
                        data-testid={`vehicle-view-${v.id}`}
                      >
                        <ArrowUpRight size={14} /> View
                      </Link>
                      <button
                        onClick={() => remove(v)}
                        className="text-[#EF4444] hover:text-white hover:bg-[#EF4444] px-3 py-1.5 transition-colors duration-200 inline-flex items-center gap-2"
                        data-testid={`vehicle-delete-${v.id}`}
                      >
                        <Trash2 size={14} /> Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
