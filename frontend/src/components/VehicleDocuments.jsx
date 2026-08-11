import { useEffect, useRef, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { FileText, ShieldCheck, Upload, Trash2, Camera, RefreshCw, CalendarClock } from "lucide-react";
import ReceiptViewer from "@/components/ReceiptViewer";

const DOC_META = {
  rc: {
    label: "Registration Certificate (RC)",
    icon: FileText,
    fields: [
      ["registration_number", "Registration No"],
      ["owner_name", "Owner"],
      ["chassis_number", "Chassis No"],
      ["engine_number", "Engine No"],
      ["fuel_type", "Fuel Type"],
      ["vehicle_class", "Class"],
      ["maker", "Maker"],
      ["model", "Model"],
      ["colour", "Colour"],
      ["manufacture_year", "Mfg. Year"],
      ["registration_date", "Registered On"],
      ["expiry_date", "Registration Expiry"],
      ["fitness_valid_upto", "Fitness Valid Upto"],
    ],
  },
  insurance: {
    label: "Insurance Policy",
    icon: ShieldCheck,
    fields: [
      ["policy_number", "Policy No"],
      ["insurer", "Insurer"],
      ["insured_name", "Insured Name"],
      ["registration_number", "Vehicle No"],
      ["policy_start", "Policy Start"],
      ["policy_end", "Policy End"],
      ["premium", "Premium (₹)"],
      ["coverage_type", "Coverage"],
      ["idv", "IDV (₹)"],
    ],
  },
};

export default function VehicleDocuments({ vehicleId }) {
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploadingType, setUploadingType] = useState(null); // "rc" | "insurance" | null
  const rcInputRef = useRef(null);
  const insInputRef = useRef(null);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get(`/vehicles/${vehicleId}/documents`);
      setDocs(data || []);
    } catch (e) {
      toast.error(formatApiError(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vehicleId]);

  const uploadDoc = async (docType, file) => {
    if (!file) return;
    setUploadingType(docType);
    try {
      const form = new FormData();
      form.append("file", file);
      await api.post(
        `/vehicles/${vehicleId}/documents/upload?doc_type=${docType}`,
        form,
        { headers: { "Content-Type": "multipart/form-data" }, timeout: 90000 }
      );
      toast.success(`${DOC_META[docType].label} uploaded — AI extracted the fields`);
      await load();
    } catch (e) {
      toast.error(formatApiError(e) || "Upload failed");
    } finally {
      setUploadingType(null);
    }
  };

  const removeDoc = async (doc) => {
    if (!window.confirm(`Delete this ${DOC_META[doc.doc_type].label}?`)) return;
    try {
      await api.delete(`/documents/${doc.id}`);
      toast.success("Document deleted");
      await load();
    } catch (e) {
      toast.error(formatApiError(e));
    }
  };

  const rcDoc = docs.find((d) => d.doc_type === "rc") || null;
  const insDoc = docs.find((d) => d.doc_type === "insurance") || null;

  return (
    <div className="ft-card p-6 space-y-6" data-testid="vehicle-documents-section">
      <div>
        <p className="ft-overline mb-2">DOCUMENTS · AI EXTRACTED</p>
        <h2 className="text-2xl font-black tracking-tighter">Registration &amp; Insurance</h2>
        <p className="text-sm text-[#A3A3A3] mt-1">
          Upload the RC and insurance policy. Gemini reads the details and flags renewal 30 days before expiry.
        </p>
      </div>

      <input
        ref={rcInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="hidden"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) uploadDoc("rc", f); }}
        data-testid="rc-upload-input"
      />
      <input
        ref={insInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        capture="environment"
        className="hidden"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) uploadDoc("insurance", f); }}
        data-testid="insurance-upload-input"
      />

      <DocCard
        docType="rc"
        doc={rcDoc}
        uploading={uploadingType === "rc"}
        onUpload={() => rcInputRef.current?.click()}
        onDelete={removeDoc}
        loading={loading}
      />
      <DocCard
        docType="insurance"
        doc={insDoc}
        uploading={uploadingType === "insurance"}
        onUpload={() => insInputRef.current?.click()}
        onDelete={removeDoc}
        loading={loading}
      />
    </div>
  );
}

function DocCard({ docType, doc, uploading, onUpload, onDelete, loading }) {
  const meta = DOC_META[docType];
  const Icon = meta.icon;
  const fields = doc?.ocr_fields || {};
  const expiryInfo = docType === "insurance" ? computeExpiry(fields.policy_end) : null;

  return (
    <div className="border border-[#262626] p-5 space-y-4" data-testid={`doc-card-${docType}`}>
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-[#1A1A1A] flex items-center justify-center">
            <Icon size={20} className="text-[#FF5A1F]" />
          </div>
          <div>
            <p className="font-bold">{meta.label}</p>
            <p className="text-xs text-[#737373] font-mono">
              {doc ? `Uploaded ${(doc.uploaded_at || "").slice(0, 10)}` : "Not uploaded yet"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={onUpload}
            disabled={uploading || loading}
            className="border border-[#262626] px-3 py-2 text-sm font-semibold hover:bg-[#1A1A1A] hover:border-[#FF5A1F]/50 transition-colors inline-flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
            data-testid={`doc-upload-${docType}`}
          >
            {uploading ? <RefreshCw size={14} className="animate-spin" /> : doc ? <Camera size={14} /> : <Upload size={14} />}
            {uploading ? "Scanning…" : doc ? "Replace" : "Upload & Scan"}
          </button>
          {doc && (
            <button
              onClick={() => onDelete(doc)}
              className="border border-[#262626] px-3 py-2 text-sm text-[#A3A3A3] hover:text-red-400 hover:border-red-500/50 transition-colors inline-flex items-center gap-2"
              data-testid={`doc-delete-${docType}`}
            >
              <Trash2 size={14} />
            </button>
          )}
        </div>
      </div>

      {expiryInfo && (
        <div
          className={`px-4 py-3 border-l-4 ${expiryInfo.severity === "expired" ? "border-red-500 bg-red-500/10 text-red-300" : expiryInfo.severity === "warn" ? "border-[#FF5A1F] bg-[#FF5A1F]/10 text-[#FF5A1F]" : "border-emerald-500 bg-emerald-500/5 text-emerald-300"} flex items-center gap-3`}
          data-testid="insurance-expiry-banner"
        >
          <CalendarClock size={18} />
          <span className="text-sm font-semibold">{expiryInfo.label}</span>
        </div>
      )}

      {doc?.ocr_summary && (
        <p className="text-sm text-[#D4D4D4] leading-relaxed border-l-2 border-[#FF5A1F]/50 pl-3 py-1 italic">
          {doc.ocr_summary}
        </p>
      )}

      {doc?.file_path && (
        <div className="flex items-center gap-3">
          <ReceiptViewer path={doc.file_path} />
          <span className="text-xs text-[#737373]">Tap thumbnail to view full document</span>
        </div>
      )}

      {doc && Object.keys(fields).length > 0 && (
        <dl className="grid grid-cols-2 md:grid-cols-3 gap-x-6 gap-y-3 text-sm">
          {meta.fields.map(([key, label]) => {
            const v = fields[key];
            if (v === undefined || v === null || v === "") return null;
            return (
              <div key={key}>
                <dt className="text-[10px] uppercase tracking-wider text-[#737373] font-mono">{label}</dt>
                <dd className="text-white font-mono mt-0.5 break-words">{String(v)}</dd>
              </div>
            );
          })}
        </dl>
      )}

      {!doc && !loading && (
        <p className="text-sm text-[#737373]">No {meta.label.toLowerCase()} uploaded yet. Tap <b>Upload &amp; Scan</b> above.</p>
      )}
    </div>
  );
}

function computeExpiry(policyEnd) {
  if (!policyEnd) return null;
  try {
    const end = new Date(policyEnd);
    if (isNaN(end.getTime())) return null;
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const days = Math.round((end - today) / (1000 * 60 * 60 * 24));
    if (days < 0) {
      return { severity: "expired", label: `Policy EXPIRED ${Math.abs(days)} day${Math.abs(days) !== 1 ? "s" : ""} ago (${policyEnd})` };
    }
    if (days <= 30) {
      return { severity: "warn", label: `Renewal due in ${days} day${days !== 1 ? "s" : ""} (${policyEnd})` };
    }
    return { severity: "ok", label: `Valid — ${days} days remaining (until ${policyEnd})` };
  } catch {
    return null;
  }
}
