import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import {
  BarChart, Bar, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from "recharts";
import { AlertTriangle, TrendingUp, Fuel, Gauge, Calendar, RefreshCw } from "lucide-react";

const INR = (n) => `₹${(n ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

const PRESETS = [
  { key: "7", label: "7D", days: 7 },
  { key: "30", label: "30D", days: 30 },
  { key: "90", label: "90D", days: 90 },
  { key: "365", label: "1Y", days: 365 },
  { key: "ytd", label: "YTD" },
  { key: "custom", label: "Custom" },
];

function isoDate(d) {
  return d.toISOString().slice(0, 10);
}

export default function Reports() {
  const [summary, setSummary] = useState(null);
  const [economy, setEconomy] = useState(null);
  const [selectedVehicle, setSelectedVehicle] = useState("");
  const [loading, setLoading] = useState(true);
  const [preset, setPreset] = useState("30");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const navigate = useNavigate();

  const currentRange = () => {
    const now = new Date();
    if (preset === "custom") {
      return { from, to };
    }
    if (preset === "ytd") {
      return { from: `${now.getUTCFullYear()}-01-01`, to: isoDate(now) };
    }
    const days = Number(preset);
    if (!Number.isNaN(days)) {
      const d = new Date(now);
      d.setUTCDate(d.getUTCDate() - days);
      return { from: isoDate(d), to: isoDate(now) };
    }
    return { from: "", to: "" };
  };

  const fetchSummary = async () => {
    setLoading(true);
    const { from: f, to: t } = currentRange();
    try {
      const params = {};
      if (f) params.date_from = f;
      if (t) params.date_to = t;
      const { data } = await api.get("/reports/summary", { params });
      setSummary(data);
      if (!selectedVehicle && data.per_vehicle?.[0]) setSelectedVehicle(data.per_vehicle[0].id);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchSummary(); /* eslint-disable-next-line */ }, [preset, from, to]);

  useEffect(() => {
    if (!selectedVehicle) return;
    (async () => {
      const { data } = await api.get(`/reports/economy/${selectedVehicle}`);
      setEconomy(data);
    })();
  }, [selectedVehicle]);

  if (loading && !summary) return <div className="text-[#737373]">Loading reports…</div>;

  const worst = summary?.worst_vehicle;
  const per = summary?.per_vehicle || [];
  const rangeTotal = summary?.range_total;
  const yearTotal = summary?.totals?.year;

  return (
    <div className="space-y-10">
      <div>
        <p className="ft-overline mb-2">ANALYTICS</p>
        <h1 className="font-display text-4xl sm:text-5xl font-black tracking-tighter leading-none">Reports</h1>
        <p className="mt-3 text-[#A3A3A3]">Where the money goes, which vehicle bleeds most, and how mileage trends over time.</p>
      </div>

      {/* Date range control */}
      <div className="ft-card p-4 sm:p-5 flex items-center flex-wrap gap-3" data-testid="date-range-panel">
        <Calendar size={16} className="text-[#FF5A1F]" />
        <span className="ft-overline">DATE RANGE</span>
        <div className="flex gap-1 flex-wrap">
          {PRESETS.map((p) => (
            <button
              key={p.key}
              onClick={() => setPreset(p.key)}
              className={`px-3 py-1.5 text-xs font-bold uppercase tracking-wider border transition-colors duration-200 ${preset === p.key ? "bg-[#FF5A1F] text-black border-[#FF5A1F]" : "border-[#262626] text-[#A3A3A3] hover:text-white hover:border-[#FF5A1F]"}`}
              data-testid={`preset-${p.key}`}
            >
              {p.label}
            </button>
          ))}
        </div>
        {preset === "custom" && (
          <div className="flex gap-2 items-center flex-wrap">
            <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="bg-[#0A0A0A] border border-[#262626] px-3 py-1.5 font-mono text-white text-xs focus:outline-none focus:border-[#FF5A1F]" data-testid="range-from" />
            <span className="text-[#737373]">→</span>
            <input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="bg-[#0A0A0A] border border-[#262626] px-3 py-1.5 font-mono text-white text-xs focus:outline-none focus:border-[#FF5A1F]" data-testid="range-to" />
          </div>
        )}
        <button onClick={fetchSummary} className="ml-auto border border-[#262626] hover:border-[#FF5A1F] text-[#A3A3A3] hover:text-white px-3 py-1.5 inline-flex items-center gap-2 text-xs transition-colors" data-testid="refresh-reports">
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {/* Range totals + year */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 sm:gap-6">
        <div className="ft-card p-6" data-testid="range-total-card">
          <p className="ft-overline">SELECTED RANGE</p>
          <p className="font-mono text-3xl font-medium mt-3 text-white">{INR(rangeTotal?.amount)}</p>
          <p className="mt-2 text-xs text-[#737373]">
            {rangeTotal ? `${rangeTotal.count} refuels · ${(rangeTotal.litres || 0).toFixed(1)} L` : "—"}
          </p>
        </div>
        <div className="ft-card p-6" data-testid="year-total-card">
          <p className="ft-overline text-[#FF5A1F]">THIS YEAR</p>
          <p className="font-mono text-3xl font-medium mt-3 text-[#FF5A1F]">{INR(yearTotal?.amount)}</p>
          <p className="mt-2 text-xs text-[#737373]">
            {yearTotal ? `${yearTotal.count} refuels · ${(yearTotal.litres || 0).toFixed(1)} L` : "—"}
          </p>
        </div>
        <div className="ft-card p-6">
          <p className="ft-overline">AVG DAILY SPEND</p>
          <p className="font-mono text-3xl font-medium mt-3 text-white">
            {rangeTotal && rangeTotal.count ? INR((rangeTotal.amount || 0) / Math.max(1, (summary?.daily_spend?.length || 1))) : "—"}
          </p>
          <p className="mt-2 text-xs text-[#737373]">Over {summary?.daily_spend?.length || 0} refuelling days</p>
        </div>
      </div>

      {/* Worst vehicle callout */}
      {worst ? (
        <div className="border border-[#EF4444]/40 bg-[#EF4444]/5 p-6 sm:p-8" data-testid="worst-vehicle-callout">
          <div className="flex items-start gap-4">
            <AlertTriangle size={28} className="text-[#EF4444] flex-shrink-0" />
            <div className="flex-1">
              <p className="ft-overline text-[#EF4444]">MOST POORLY RUN VEHICLE</p>
              <h2 className="font-display text-3xl sm:text-4xl font-black tracking-tighter mt-2">
                {worst.number} · <span className="text-[#A3A3A3]">{worst.name}</span>
              </h2>
              <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-4">
                <Metric label="Avg mileage" value={`${worst.avg_mileage} km/l`} danger />
                <Metric label="Cost per km" value={`₹${worst.cost_per_km}`} />
                <Metric label="Total spent" value={INR(worst.total_amount)} />
                <Metric label="Refuels" value={worst.refuel_count} />
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="border border-[#262626] bg-[#121212] p-6 text-[#A3A3A3]">
          Log at least 2 refuels per vehicle so we can rank them.
        </div>
      )}

      {/* Per-vehicle spend chart */}
      <div className="ft-card p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <p className="ft-overline">SPEND BY VEHICLE</p>
            <h3 className="font-display text-2xl font-bold tracking-tight mt-1">Total ₹ per car</h3>
          </div>
          <Fuel size={20} className="text-[#FF5A1F]" />
        </div>
        <div className="h-72">
          {per.length ? (
            <ResponsiveContainer>
              <BarChart data={per} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                <XAxis dataKey="number" stroke="#737373" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis stroke="#737373" fontSize={11} tickLine={false} axisLine={false} tickFormatter={(v) => `₹${v}`} />
                <Tooltip contentStyle={{ background: "#121212", border: "1px solid #262626", borderRadius: 0 }} formatter={(v) => INR(v)} />
                <Bar dataKey="total_amount" fill="#FF5A1F" />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <EmptyChart />
          )}
        </div>
      </div>

      {/* Vehicle-wise table */}
      <div className="ft-card p-0 overflow-auto">
        <div className="p-6 pb-3">
          <p className="ft-overline">PER-VEHICLE BREAKDOWN</p>
          <h3 className="font-display text-2xl font-bold tracking-tight mt-1">Efficiency ranked</h3>
        </div>
        <table className="w-full" data-testid="per-vehicle-table">
          <thead>
            <tr>
              {["Vehicle", "Total ₹", "Litres", "KM Driven", "Avg km/l", "₹/km", "Refuels"].map((h) => (
                <th key={h} className="text-left py-4 px-4 text-xs uppercase tracking-wider font-bold text-[#737373] border-b border-[#262626]">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="font-mono text-sm">
            {per.map((p) => (
              <tr key={p.id} className={`border-b border-[#262626] hover:bg-[#1A1A1A] transition-colors duration-150 cursor-pointer ${worst && p.id === worst.id ? "bg-[#EF4444]/5" : ""}`} onClick={() => navigate(`/vehicles/${p.id}`)} data-testid={`report-vehicle-row-${p.id}`}>
                <td className="py-4 px-4"><span className="font-bold text-white">{p.number}</span> <span className="text-[#A3A3A3] ml-2">{p.name}</span></td>
                <td className="py-4 px-4 text-white">{INR(p.total_amount)}</td>
                <td className="py-4 px-4 text-[#A3A3A3]">{p.total_litres.toFixed(1)} L</td>
                <td className="py-4 px-4 text-[#A3A3A3]">{p.total_km.toFixed(0)} km</td>
                <td className="py-4 px-4 text-[#FF5A1F]">{p.avg_mileage ?? "—"}</td>
                <td className="py-4 px-4">{p.cost_per_km ? `₹${p.cost_per_km}` : "—"}</td>
                <td className="py-4 px-4 text-[#A3A3A3]">{p.refuel_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Fuel economy trend */}
      <div className="ft-card p-6">
        <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
          <div>
            <p className="ft-overline">FUEL ECONOMY TREND</p>
            <h3 className="font-display text-2xl font-bold tracking-tight mt-1">km/l over time</h3>
          </div>
          <select
            value={selectedVehicle}
            onChange={(e) => setSelectedVehicle(e.target.value)}
            className="bg-[#0A0A0A] border border-[#262626] px-3 py-2 font-mono text-white focus:outline-none focus:border-[#FF5A1F] transition-colors duration-200"
            data-testid="economy-vehicle-select"
          >
            {per.map((p) => (
              <option key={p.id} value={p.id}>{p.number} · {p.name}</option>
            ))}
          </select>
        </div>
        <div className="h-72">
          {economy?.trend?.filter((t) => t.mileage != null).length ? (
            <ResponsiveContainer>
              <LineChart data={economy.trend} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                <XAxis dataKey="date" stroke="#737373" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis stroke="#737373" fontSize={11} tickLine={false} axisLine={false} />
                <Tooltip contentStyle={{ background: "#121212", border: "1px solid #262626", borderRadius: 0 }} />
                <Legend />
                <Line type="monotone" name="km/l" dataKey="mileage" stroke="#FF5A1F" strokeWidth={2} dot={{ r: 3, fill: "#FF5A1F" }} />
                <Line type="monotone" name="₹/km" dataKey="cost_per_km" stroke="#3B82F6" strokeWidth={2} dot={{ r: 2, fill: "#3B82F6" }} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-full flex items-center justify-center text-[#737373] text-sm">Need at least 2 refuels for this vehicle to compute trend.</div>
          )}
        </div>
      </div>

      {/* Station-wise spend */}
      <div className="ft-card p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <p className="ft-overline">STATION-WISE SPEND</p>
            <h3 className="font-display text-2xl font-bold tracking-tight mt-1">Where you fill up most</h3>
          </div>
          <Gauge size={20} className="text-[#FF5A1F]" />
        </div>
        <div className="h-72">
          {summary?.station_spend?.length ? (
            <ResponsiveContainer>
              <BarChart data={summary.station_spend} layout="vertical" margin={{ top: 8, right: 24, left: 40, bottom: 0 }}>
                <CartesianGrid stroke="rgba(255,255,255,0.05)" horizontal={false} />
                <XAxis type="number" stroke="#737373" fontSize={11} tickLine={false} axisLine={false} tickFormatter={(v) => `₹${v}`} />
                <YAxis type="category" dataKey="station" stroke="#737373" fontSize={11} tickLine={false} axisLine={false} width={120} />
                <Tooltip contentStyle={{ background: "#121212", border: "1px solid #262626", borderRadius: 0 }} formatter={(v) => INR(v)} />
                <Bar dataKey="amount" fill="#3B82F6" />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <EmptyChart />
          )}
        </div>
      </div>
    </div>
  );
}

function Metric({ label, value, danger }) {
  return (
    <div>
      <p className="ft-overline">{label}</p>
      <p className={`font-mono text-2xl font-medium mt-2 ${danger ? "text-[#EF4444]" : "text-white"}`}>{value}</p>
    </div>
  );
}

function EmptyChart() {
  return (
    <div className="h-full flex items-center justify-center text-[#737373] text-sm">
      No data yet.
    </div>
  );
}
