import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Image as ImageIcon, X, Loader2 } from "lucide-react";

/**
 * Shows a receipt image linked to a refuel.
 * Props: path (string, receipt storage path). Fetches as blob using axios (so Authorization header is respected).
 */
export default function ReceiptViewer({ path, size = "sm" }) {
  const [url, setUrl] = useState(null);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState(false);

  useEffect(() => {
    let objectUrl = null;
    let cancelled = false;
    if (!path) { setLoading(false); return; }
    (async () => {
      try {
        setLoading(true); setErr(false);
        const { data } = await api.get(`/files/${path}`, { responseType: "blob" });
        objectUrl = URL.createObjectURL(data);
        if (!cancelled) setUrl(objectUrl);
      } catch (e) {
        if (!cancelled) setErr(true);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);

  if (!path) return null;
  if (loading) return <Loader2 size={14} className="animate-spin text-[#737373]" />;
  if (err) return <span className="text-[#EF4444] text-xs">receipt error</span>;

  const dims = size === "lg" ? "w-32 h-32" : "w-10 h-10";

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`${dims} border border-[#262626] bg-[#0A0A0A] overflow-hidden hover:border-[#FF5A1F] transition-colors`}
        data-testid="receipt-thumb"
        title="View receipt"
      >
        <img src={url} alt="receipt" className="w-full h-full object-cover" />
      </button>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 backdrop-blur p-6" onClick={() => setOpen(false)}>
          <button className="absolute top-4 right-4 text-white hover:text-[#FF5A1F]" onClick={() => setOpen(false)}><X size={28} /></button>
          <img src={url} alt="receipt full" className="max-w-full max-h-full border border-[#262626]" data-testid="receipt-fullsize" />
        </div>
      )}
    </>
  );
}

export function ReceiptEmpty() {
  return (
    <span className="inline-flex items-center gap-1 text-[#404040] text-xs">
      <ImageIcon size={12} /> none
    </span>
  );
}
