import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import {
  LineChart, Line, ResponsiveContainer, XAxis, YAxis, Tooltip, CartesianGrid,
} from "recharts";
import { ArrowUpRight, Fuel, TrendingDown, TrendingUp, Car, Plus, AlertTriangle, Sparkles, Award, MapPin, Wrench } from "lucide-react";
import InsuranceExpiringCard from "@/components/InsuranceExpiringCard";
import GreenKmSavedCard from "@/components/GreenKmSavedCard";
import AskRayFuel from "@/components/AskRayFuel";
import { useEntitlements } from "@/context/EntitlementsContext";

const INR = (n) => `₹${(n ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

export default function Dashboard() {
  const { flag } = useEntitlements();
  const [summary, setSummary] = useState(null);
  const [recent, setRecent] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [recap, setRecap] = useState(null);
  const [reminders, setReminders] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const [s, r, v, w, rm] = await Promise.all([
          api.get("/reports/summary"),
          api.get("/refuels", { params: { limit: 6 } }),
          api.get("/vehicles"),
          api.get("/reports/weekly-recap"),
          api.get("/reports/service-reminders"),
        ]);
        setSummary(s.data);
        setRecent(r.data);
        setVehicles(v.data);
        setRecap(w.data);
        setReminders(rm.data || []);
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
        <div className="flex gap-2 flex-wrap">
          <Link to="/reports" className="hidden sm:inline-flex items-center gap-2 border border-[color:var(--border-line,#262626)] px-3 py-2 text-xs font-bold uppercase tracking-wider text-[color:var(--text-secondary,#A3A3A3)] hover:text-white transition-colors" data-testid="dashboard-view-reports">
            <TrendingUp size={12} /> View Reports
          </Link>
          <Link to="/insights" className="hidden sm:inline-flex items-center gap-2 border border-[color:var(--border-line,#262626)] px-3 py-2 text-xs font-bold uppercase tracking-wider text-[color:var(--text-secondary,#A3A3A3)] hover:text-white transition-colors" data-testid="dashboard-view-insights">
            <Sparkles size={12} /> Insights
          </Link>
          <Link
            to="/add"
            className="px-5 py-3 font-bold inline-flex items-center gap-2 transition-colors duration-200"
            style={{ background: "var(--accent, #FF5A1F)", color: "var(--accent-fg, #000)" }}
            data-testid="dashboard-add-log"
          >
            <Plus size={16} /> Log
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

      {/* Weekly recap */}
      {recap && !recap.empty && <WeeklyRecap recap={recap} />}

      {/* Insurance expiring alerts (renders only if any policy is <= 30 days) */}
      <InsuranceExpiringCard />

      {/* Green km saved — EV impact widget */}
      {flag("green_km_saved") && <GreenKmSavedCard />}

      {/* Ask RayFuel quick chat */}
      {flag("ai_ask") && <AskRayFuel />}

      {/* Service reminders */}
      {reminders.filter((r) => r.status !== "ok").length > 0 && (
        <ServiceReminders reminders={reminders} />
      )}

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

const INRfull = (n) => `₹${(n ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

function WeeklyRecap({ recap }) {
  const start = (recap.period_start || "").slice(0, 10);
  const end = (recap.period_end || "").slice(0, 10);
  return (
    <div className="ft-card p-6 sm:p-8 relative overflow-hidden" data-testid="weekly-recap-card">
      <div className="absolute -top-16 -right-16 w-56 h-56 rounded-full bg-[#FF5A1F]/10 blur-3xl pointer-events-none" />
      <div className="flex items-start gap-4 flex-wrap">
        <div className="flex-1 min-w-[220px]">
          <p className="ft-overline text-[#FF5A1F] flex items-center gap-2"><Sparkles size={14} /> WEEKLY RECAP</p>
          <h3 className="font-display text-3xl font-black tracking-tighter mt-2">Last 7 days</h3>
          <p className="text-[#737373] font-mono text-xs mt-1">{start} → {end}</p>
        </div>
        <div className="flex-1 grid grid-cols-2 sm:grid-cols-3 gap-4 min-w-[280px]">
          <RecapMetric label="Total spent" value={INRfull(recap.total_amount)} />
          <RecapMetric label="Total km" value={`${Math.round(recap.total_km || 0).toLocaleString()}`} suffix="km" />
          <RecapMetric label="Refuels" value={recap.refuel_count} />
        </div>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mt-6">
        {recap.best_vehicle && (
          <Link to={`/vehicles/${recap.best_vehicle.id}`} className="border border-[#10B981]/40 bg-[#10B981]/5 p-4 hover:border-[#10B981] transition-colors" data-testid="recap-best">
            <p className="ft-overline text-[#10B981] flex items-center gap-2"><Award size={12} /> BEST MILEAGE</p>
            <p className="font-display text-xl font-bold mt-2">{recap.best_vehicle.number}</p>
            <p className="text-[#A3A3A3] text-xs">{recap.best_vehicle.name}</p>
            <p className="ft-metric mt-2 text-[#10B981] text-xl">{recap.best_vehicle.mileage} km/l</p>
          </Link>
        )}
        {recap.worst_vehicle && recap.worst_vehicle.id !== recap.best_vehicle?.id && (
          <Link to={`/vehicles/${recap.worst_vehicle.id}`} className="border border-[#EF4444]/40 bg-[#EF4444]/5 p-4 hover:border-[#EF4444] transition-colors" data-testid="recap-worst">
            <p className="ft-overline text-[#EF4444] flex items-center gap-2"><AlertTriangle size={12} /> WORST MILEAGE</p>
            <p className="font-display text-xl font-bold mt-2">{recap.worst_vehicle.number}</p>
            <p className="text-[#A3A3A3] text-xs">{recap.worst_vehicle.name}</p>
            <p className="ft-metric mt-2 text-[#EF4444] text-xl">{recap.worst_vehicle.mileage} km/l</p>
          </Link>
        )}
        {recap.top_station && (
          <div className="border border-[#262626] p-4" data-testid="recap-top-station">
            <p className="ft-overline flex items-center gap-2"><MapPin size={12} className="text-[#FF5A1F]" /> TOP STATION</p>
            <p className="font-display text-xl font-bold mt-2 truncate">{recap.top_station.station}</p>
            <p className="text-[#A3A3A3] text-xs">Most spent this week</p>
            <p className="ft-metric mt-2 text-[#FF5A1F] text-xl">{INRfull(recap.top_station.amount)}</p>
          </div>
        )}
      </div>
    </div>
  );
}

function RecapMetric({ label, value, suffix }) {
  return (
    <div>
      <p className="ft-overline">{label}</p>
      <p className="font-mono text-2xl font-medium mt-2 text-white">
        {value} {suffix && <span className="text-[#737373] text-sm">{suffix}</span>}
      </p>
    </div>
  );
}

function ServiceReminders({ reminders }) {
  const flagged = reminders.filter((r) => r.status !== "ok");
  return (
    <div className="ft-card p-6 border-[#F59E0B]/40" data-testid="service-reminders-card">
      <div className="flex items-center gap-2 mb-4">
        <Wrench size={16} className="text-[#F59E0B]" />
        <p className="ft-overline text-[#F59E0B]">SERVICE REMINDERS</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {flagged.map((r) => {
          const overdue = r.status === "overdue";
          return (
            <Link
              key={r.vehicle_id}
              to={`/vehicles/${r.vehicle_id}`}
              className={`border p-4 hover:bg-[#1A1A1A] transition-colors ${overdue ? "border-[#EF4444]/50 bg-[#EF4444]/5" : "border-[#F59E0B]/40 bg-[#F59E0B]/5"}`}
              data-testid={`reminder-${r.vehicle_id}`}
            >
              <div className="flex items-center justify-between">
                <p className={`ft-overline ${overdue ? "text-[#EF4444]" : "text-[#F59E0B]"}`}>
                  {overdue ? "OVERDUE" : "DUE SOON"}
                </p>
                <AlertTriangle size={14} className={overdue ? "text-[#EF4444]" : "text-[#F59E0B]"} />
              </div>
              <p className="font-display text-xl font-bold mt-2">{r.number}</p>
              <p className="text-[#A3A3A3] text-sm">{r.name}</p>
              <div className="mt-3 space-y-1 text-xs font-mono">
                <p className="text-[#A3A3A3]">
                  Since last service: <span className="text-white">{Math.round(r.km_since_service).toLocaleString()} km</span>
                </p>
                <p className="text-[#A3A3A3]">
                  {overdue ? "Passed by" : "Due in"}: <span className={overdue ? "text-[#EF4444]" : "text-[#F59E0B]"}>
                    {overdue ? `${Math.abs(Math.round(r.km_remaining)).toLocaleString()} km` : `${Math.round(r.km_remaining).toLocaleString()} km`}
                  </span>
                </p>
              </div>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
