import { NavLink, useNavigate } from "react-router-dom";
import {
  Fuel, Zap, Wrench, Receipt, FileCheck2, ChevronRight, ArrowLeft, Plus,
} from "lucide-react";
import { useEntitlements } from "@/context/EntitlementsContext";

const OPTIONS = [
  {
    id: "refuel",
    to: "/new",
    icon: Fuel,
    title: "Add Refuel",
    hint: "Log petrol / diesel / CNG fill-ups. Scan the receipt to auto-fill.",
    testId: "add-hub-refuel",
    accent: "var(--accent, #FF5A1F)",
  },
  {
    id: "charging",
    to: "/new/charging",
    icon: Zap,
    title: "Add Charging",
    hint: "Log an EV / PHEV charging session — kWh, cost, home or public.",
    testId: "add-hub-charging",
    accent: "#22D3EE",
    flag: "ev_charging",
  },
  {
    id: "service",
    to: "/service?action=new",
    icon: Wrench,
    title: "Log Service or Repair",
    hint: "Raise a service request or record a completed routine service.",
    testId: "add-hub-service",
    accent: "#FBBF24",
  },
  {
    id: "bill",
    to: "/service?tab=bills&action=new",
    icon: Receipt,
    title: "Upload Service Bill",
    hint: "Scan a garage bill — AI OCR extracts vendor, items and total.",
    testId: "add-hub-bill",
    accent: "#F472B6",
  },
  {
    id: "document",
    to: "/documents",
    icon: FileCheck2,
    title: "Upload Document",
    hint: "RC, Insurance or PUC — kept in the vault with expiry reminders.",
    testId: "add-hub-document",
    accent: "#34D399",
  },
];

export default function AddHub() {
  const nav = useNavigate();
  const { flag } = useEntitlements();

  return (
    <div className="max-w-2xl mx-auto space-y-6" data-testid="add-hub-page">
      <div className="flex items-center gap-3">
        <button
          onClick={() => nav(-1)}
          className="w-9 h-9 border border-[color:var(--border-line,#262626)] hover:bg-[color:var(--bg-elevated,#1A1A1A)] flex items-center justify-center transition-colors"
          data-testid="add-hub-back"
          aria-label="Back"
        >
          <ArrowLeft size={18} />
        </button>
        <div>
          <div className="ft-overline text-xs">QUICK CAPTURE</div>
          <h1 className="font-display text-3xl sm:text-4xl font-black tracking-tighter">What do you want to log?</h1>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3">
        {OPTIONS.map((o) => {
          if (o.flag && !flag(o.flag)) return null;
          const Icon = o.icon;
          return (
            <NavLink
              key={o.id}
              to={o.to}
              className="group flex items-center gap-4 border border-[color:var(--border-line,#262626)] bg-[color:var(--bg-surface,#121212)] p-4 sm:p-5 hover:bg-[color:var(--bg-elevated,#1A1A1A)] transition-colors"
              data-testid={o.testId}
            >
              <div
                className="w-14 h-14 flex items-center justify-center flex-shrink-0"
                style={{ background: o.accent, color: "#000" }}
              >
                <Icon size={26} strokeWidth={2.4} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="font-display text-lg font-black tracking-tight">{o.title}</div>
                <div className="text-sm text-[color:var(--text-secondary,#A3A3A3)] mt-0.5">{o.hint}</div>
              </div>
              <ChevronRight size={20} className="text-[color:var(--text-tertiary,#737373)] group-hover:text-[color:var(--accent,#FF5A1F)] transition-colors" />
            </NavLink>
          );
        })}
      </div>

      <div className="border border-dashed border-[color:var(--border-line,#262626)] p-4 text-xs text-[color:var(--text-tertiary,#737373)] flex items-center gap-2">
        <Plus size={14} /> More capture types (charging photo OCR, mileage snapshots) coming in the next Pro release.
      </div>
    </div>
  );
}
