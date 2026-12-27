import { useEffect, useRef, useState, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import type { Doc } from "../api";
import { t } from "../i18n";

export function StatusBadge({ doc }: { doc: Doc }) {
  const map: Record<Doc["status"], [string, string]> = {
    fichier: [t("Non analysé"), "bg-gray-100 text-gray-700"],
    en_attente: [t("En attente"), "bg-amber-50 text-amber-800"],
    indexation: doc.texte_pret
      ? [t("Interrogeable · index {v} %", { v: Math.round(doc.progress * 100) }), "bg-sky-50 text-sky-800"]
      : [t("Analyse {v} %", { v: Math.round(doc.progress * 100) }), "bg-amber-50 text-amber-800"],
    pret: [t("Prêt"), "bg-emerald-50 text-emerald-800"],
    erreur: [t("Erreur"), "bg-red-50 text-red-800"],
  };
  const [label, cls] = map[doc.status];
  return <span className={`inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-xs font-semibold ${cls}`}>{label}</span>;
}

export function Progress({ value }: { value: number }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-black/5">
      <div className="h-full rounded-full bg-brand transition-[width] duration-500" style={{ width: `${Math.max(3, value * 100)}%` }} />
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[28px] font-bold leading-tight tracking-[-0.02em]">{title}</h1>
        {subtitle && <p className="mt-1.5 max-w-[70ch] text-[15px] text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-14 text-center">
      <div className="text-muted">{icon}</div>
      <div className="font-semibold">{title}</div>
      {children && <div className="max-w-md text-sm text-muted">{children}</div>}
    </div>
  );
}

/**
 * Boîte de confirmation de DocVault (à la place de la fenêtre « 127.0.0.1 indique… » du navigateur).
 * Échap ou clic à côté : annuler. Pendant l'action, le bouton patiente ; en cas d'échec, l'erreur reste
 * affichée dans la boîte.
 */
export function ConfirmDialog({
  open, title, children, confirmLabel = t("Supprimer"), onConfirm, onCancel,
}: {
  open: boolean;
  title: string;
  children: ReactNode;
  confirmLabel?: string;
  onConfirm: () => Promise<unknown> | void;
  onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    setBusy(false);
    setError(null);
    confirmRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onCancel();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onCancel]);
  if (!open) return null;
  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      await onConfirm();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && !busy && onCancel()}>
      <div className="card w-full max-w-md p-6" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title">
        <h2 id="confirm-title" className="mb-2 text-lg font-bold">{title}</h2>
        <div className="mb-5 text-sm text-muted">{children}</div>
        {error && <p className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
        <div className="flex justify-end gap-2">
          <button className="btn-outline" onClick={onCancel} disabled={busy}>{t("Annuler")}</button>
          <button ref={confirmRef} className="btn-primary" onClick={run} disabled={busy}>
            {busy && <Loader2 className="size-4 animate-spin" />} {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
