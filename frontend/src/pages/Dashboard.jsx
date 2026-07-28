import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import {
  LineChart, Line, ResponsiveContainer, XAxis, YAxis, Tooltip, CartesianGrid,
} from "recharts";
import { ArrowUpRight, Fuel, TrendingDown, TrendingUp, Car, Plus, AlertTriangle } from "lucide-react";

const INR = (n) => `₹${(n ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

export default function Dashboard() {
  const [summary, setSummary] = useState(null);
  const [recent, setRecent] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const [s, r, v] = await Promise.all([
          api.get("/reports/summary"),
          api.get("/refuels", { params: { limit: 6 } }),
          api.get("/vehicles"),
        ]);
        setSummary(s.data);
        setRecent(r.data);
        setVehicles(v.data);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const t = summary?.totals || {};

  return (
    <div className="space-y-8">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <p className="ft-overline mb-2">FLEET COMMAND</p>
          <h1 className="font-display text-4xl sm:text-5xl lg:text-6xl font-black tracking-tighter leading-none">
            Dashboard
          </h1>
          <p className="mt-3 text-[#A3A3A3] max-w-lg">
            Real-time telemetry across every vehicle you refuel — spend, mileage, and the outliers to fix.
          </p>
        </div>
        <div className="flex gap-3">
          <Link
            to="/new"
            className="bg-[#FF5A1F] text-black px-5 py-3 font-bold inline-flex items-center gap-2 hover:bg-[#E04F1A] transition-colors duration-200"
            data-testid="dashboard-new-refuel"
          >
            <Plus size={16} /> New Refuel
          </Link>
        </div>
      </div>

      {/* Bento grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4 sm:gap-6">
        <StatCard label="SPENT TODAY" value={INR(t.day?.amount)} sub={`${t.day?.count ?? 0} refuels`} icon={<Fuel size={16} />} testid="stat-today" />
        <StatCard label="LAST 7 DAYS" value={INR(t.week?.amount)} sub={`${(t.week?.litres ?? 0).toFixed(1)} L`} icon={<TrendingUp size={16} />} testid="stat-week" />
        <StatCard label="LAST 30 DAYS" value={INR(t.month?.amount)} sub={`${t.month?.count ?? 0} refuels`} icon={<ArrowUpRight size={16} />} testid="stat-month" />
        <StatCard label="THIS YEAR" value={INR(t.year?.amount)} sub={`${(t.year?.litres ?? 0).toFixed(1)} L · ${t.year?.count ?? 0} fills`} icon={<TrendingUp size={16} />} testid="stat-year" />
        <StatCard label="VEHICLES" value={vehicles.length} sub={vehicles.length === 0 ? "Add one to begin" : "Under tracking"} icon={<Car size={16} />} testid="stat-vehicles" />

        {/* Spend trend */}
        <div className="ft-card p-6 md:col-span-3 lg:col-span-4 row-span-2" data-testid="chart-spend-trend">
          <div className="flex items-center justify-between mb-4">
            <div>
              <p className="ft-overline">SPEND TREND · 30D</p>
              <h3 className="font-display text-2xl font-bold tracking-tight mt-1">Daily fuel outflow</h3>
            </div>
          </div>
          <div className="h-64">
            {summary?.daily_spend?.length ? (
              <ResponsiveContainer>
                <LineChart data={summary.daily_spend} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.05)" vertical={false} />
                  <XAxis dataKey="date" stroke="#737373" fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis stroke="#737373" fontSize={11} tickLine={false} axisLine={false} tickFormatter={(v) => `₹${v}`} />
                  <Tooltip
                    contentStyle={{ background: "#121212", border: "1px solid #262626", borderRadius: 0, color: "#F5F5F5" }}
                    formatter={(v) => INR(v)}
                    labelStyle={{ color: "#A3A3A3", fontSize: 12 }}
                  />
                  <Line type="monotone" dataKey="amount" stroke="#FF5A1F" strokeWidth={2} dot={{ r: 3, fill: "#FF5A1F" }} />
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <EmptyChart />
            )}
          </div>
        </div>

        {/* Worst / Best */}
        <WorstCard vehicle={summary?.worst_vehicle} />
        <BestCard vehicle={summary?.best_vehicle} />
      </div>

      {/* Recent Refuels */}
      <div className="ft-card p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <p className="ft-overline">EVENT LOG</p>
            <h3 className="font-display text-2xl font-bold tracking-tight mt-1">Recent Refuels</h3>
          </div>
          <Link to="/refuels" className="text-[#FF5A1F] text-sm font-semibold hover:underline inline-flex items-center gap-1" data-testid="link-all-refuels">
            View all <ArrowUpRight size={14} />
          </Link>
        </div>
        {recent.length === 0 ? (
          <EmptyState loading={loading} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="text-[#737373]">
                  <th className="text-left py-3 px-2 text-xs uppercase tracking-wider font-bold border-b border-[#262626]">Date</th>
                  <th className="text-left py-3 px-2 text-xs uppercase tracking-wider font-bold border-b border-[#262626]">Vehicle</th>
                  <th className="text-right py-3 px-2 text-xs uppercase tracking-wider font-bold border-b border-[#262626]">Litres</th>
                  <th className="text-right py-3 px-2 text-xs uppercase tracking-wider font-bold border-b border-[#262626]">Rate</th>
                  <th className="text-right py-3 px-2 text-xs uppercase tracking-wider font-bold border-b border-[#262626]">Amount</th>
                  <th className="text-right py-3 px-2 text-xs uppercase tracking-wider font-bold border-b border-[#262626]">Mileage</th>
                </tr>
              </thead>
              <tbody className="font-mono text-sm">
                {recent.map((r) => {
                  const veh = vehicles.find((v) => v.id === r.vehicle_id);
                  return (
                    <tr key={r.id} className="border-b border-[#262626] hover:bg-[#1A1A1A] transition-colors duration-150" data-testid={`recent-refuel-${r.id}`}>
                      <td className="py-3 px-2 text-[#A3A3A3]">{(r.refuelled_at || "").slice(0, 10)}</td>
                      <td className="py-3 px-2">
                        {veh ? (
                          <Link to={`/vehicles/${veh.id}`} className="text-white hover:text-[#FF5A1F] transition-colors duration-200">
                            {veh.number} · <span className="text-[#A3A3A3]">{veh.name}</span>
                          </Link>
                        ) : (
                          r.vehicle_id.slice(0, 8)
                        )}
                      </td>
                      <td className="py-3 px-2 text-right">{r.litres?.toFixed(2)}</td>
                      <td className="py-3 px-2 text-right">₹{r.rate?.toFixed(2)}</td>
                      <td className="py-3 px-2 text-right text-white">₹{r.amount?.toFixed(0)}</td>
                      <td className="py-3 px-2 text-right">{r.mileage ? `${r.mileage} km/l` : <span className="text-[#737373]">—</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

function StatCard({ label, value, sub, icon, testid }) {
  return (
    <div className="ft-card p-6 ft-fade-up" data-testid={testid}>
      <div className="flex items-center justify-between text-[#737373]">
        <span className="ft-overline">{label}</span>
        <span className="text-[#FF5A1F]">{icon}</span>
      </div>
      <div className="ft-metric mt-4">{value}</div>
      <div className="mt-2 text-xs text-[#737373]">{sub}</div>
    </div>
  );
}

function WorstCard({ vehicle }) {
  const inner = (
    <>
      <div className="flex items-center justify-between">
        <span className="ft-overline text-[#EF4444]">WORST MILEAGE</span>
        <AlertTriangle size={16} className="text-[#EF4444]" />
      </div>
      {vehicle ? (
        <>
          <div className="font-display text-2xl font-bold tracking-tight mt-4">{vehicle.number}</div>
          <div className="text-[#A3A3A3] text-sm">{vehicle.name}</div>
          <div className="ft-metric mt-3 text-[#EF4444]">{vehicle.avg_mileage} km/l</div>
          <div className="mt-2 text-xs text-[#737373]">₹{vehicle.cost_per_km}/km · {vehicle.refuel_count} refuels</div>
        </>
      ) : (
        <div className="mt-4 text-[#737373] text-sm">Log at least 2 refuels per vehicle to identify.</div>
      )}
    </>
  );
  if (vehicle) {
    return (
      <Link to={`/vehicles/${vehicle.id}`} className="ft-card p-6 border-[#EF4444]/40 hover:border-[#EF4444] block" data-testid="worst-vehicle-card">
        {inner}
      </Link>
    );
  }
  return (
    <div className="ft-card p-6 border-[#EF4444]/40 hover:border-[#EF4444]" data-testid="worst-vehicle-card">
      {inner}
    </div>
  );
}

function BestCard({ vehicle }) {
  const inner = (
    <>
      <div className="flex items-center justify-between">
        <span className="ft-overline text-[#10B981]">BEST MILEAGE</span>
        <TrendingDown size={16} className="text-[#10B981] rotate-180" />
      </div>
      {vehicle ? (
        <>
          <div className="font-display text-2xl font-bold tracking-tight mt-4">{vehicle.number}</div>
          <div className="text-[#A3A3A3] text-sm">{vehicle.name}</div>
          <div className="ft-metric mt-3 text-[#10B981]">{vehicle.avg_mileage} km/l</div>
          <div className="mt-2 text-xs text-[#737373]">₹{vehicle.cost_per_km}/km · {vehicle.refuel_count} refuels</div>
        </>
      ) : (
        <div className="mt-4 text-[#737373] text-sm">No data yet.</div>
      )}
    </>
  );
  if (vehicle) {
    return (
      <Link to={`/vehicles/${vehicle.id}`} className="ft-card p-6 block" data-testid="best-vehicle-card">
        {inner}
      </Link>
    );
  }
  return (
    <div className="ft-card p-6" data-testid="best-vehicle-card">
      {inner}
    </div>
  );
}

function EmptyChart() {
  return (
    <div className="h-full flex items-center justify-center text-[#737373] text-sm">
      No refuel data in the last 30 days.
    </div>
  );
}

function EmptyState({ loading }) {
  return (
    <div className="py-12 text-center">
      {loading ? (
        <p className="text-[#737373]">Loading…</p>
      ) : (
        <>
          <p className="text-[#A3A3A3] mb-4">No refuels logged yet.</p>
          <Link
            to="/new"
            className="inline-flex items-center gap-2 bg-[#FF5A1F] text-black px-5 py-3 font-bold hover:bg-[#E04F1A] transition-colors duration-200"
          >
            <Plus size={16} /> Log first refuel
          </Link>
        </>
      )}
    </div>
  );
}
