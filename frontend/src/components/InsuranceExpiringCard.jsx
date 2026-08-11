import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { ShieldAlert, ArrowRight, ShieldCheck, Leaf } from "lucide-react";

const TYPE_LABEL = {
  insurance: "Insurance",
  puc: "PUC",
};

const TYPE_ICON = {
  insurance: ShieldCheck,
  puc: Leaf,
};

export default function InsuranceExpiringCard() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let ok = true;
    (async () => {
      try {
        const { data } = await api.get("/documents/expiring");
        if (ok) setRows((data || []).filter((r) => r.days_left <= 30));
      } catch {
        /* ignore */
      } finally {
        if (ok) setLoading(false);
      }
    })();
    return () => { ok = false; };
  }, []);

  if (loading || rows.length === 0) return null;

  const anyExpired = rows.some((r) => r.days_left < 0);
  const border = anyExpired ? "border-red-500/60" : "border-[#FF5A1F]/60";
  const accent = anyExpired ? "text-red-400" : "text-[#FF5A1F]";

  return (
    <div
      className={`ft-card p-6 border-l-4 ${border} space-y-4`}
      data-testid="insurance-expiring-card"
    >
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <ShieldAlert className={accent} size={22} />
          <div>
            <p className={`ft-overline ${accent}`}>DOCUMENT RENEWALS</p>
            <h3 className="font-display text-2xl font-black tracking-tighter mt-1">
              {rows.length} {rows.length === 1 ? "document needs" : "documents need"} action
            </h3>
          </div>
        </div>
      </div>
      <ul className="space-y-2">
        {rows.map((r) => {
          const expired = r.days_left < 0;
          const Icon = TYPE_ICON[r.doc_type] || ShieldCheck;
          const label = TYPE_LABEL[r.doc_type] || r.doc_type;
          const subtitle =
            r.doc_type === "insurance"
              ? r.insurer || "Insurance policy"
              : r.testing_center
              ? `PUC · ${r.testing_center.split(",")[0]}`
              : "PUC certificate";
          return (
            <li key={r.document_id}>
              <Link
                to={`/vehicles/${r.vehicle_id}`}
                className="flex items-center justify-between gap-3 border border-[#262626] hover:border-[#FF5A1F]/50 hover:bg-[#1A1A1A] px-4 py-3 transition-colors"
                data-testid={`renewal-row-${r.doc_type}-${r.vehicle_id}`}
              >
                <div className="flex items-start gap-3 min-w-0">
                  <Icon size={16} className={`mt-0.5 shrink-0 ${expired ? "text-red-400" : "text-[#FF5A1F]"}`} />
                  <div className="min-w-0">
                    <p className="font-mono text-white text-sm font-bold truncate">
                      {r.vehicle_number || "Vehicle"} · {label}
                    </p>
                    <p className="text-xs text-[#A3A3A3] font-mono mt-0.5 truncate">
                      {subtitle}
                    </p>
                    <p className="text-xs text-[#737373] font-mono mt-0.5">
                      {expired
                        ? `EXPIRED ${Math.abs(r.days_left)} day${Math.abs(r.days_left) !== 1 ? "s" : ""} ago`
                        : `Renew in ${r.days_left} day${r.days_left !== 1 ? "s" : ""}`}
                      {r.expiry_date ? ` · Ends ${r.expiry_date}` : ""}
                    </p>
                  </div>
                </div>
                <ArrowRight size={16} className="text-[#737373] shrink-0" />
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
