import type { ReactNode } from "react";
import type { Doc } from "../api";

export function StatusBadge({ doc }: { doc: Doc }) {
  const map: Record<Doc["status"], [string, string]> = {
    fichier: ["Non analysé", "bg-gray-100 text-gray-700"],
    en_attente: ["En attente", "bg-amber-50 text-amber-800"],
    indexation: [`Analyse ${Math.round(doc.progress * 100)} %`, "bg-amber-50 text-amber-800"],
    pret: ["Prêt", "bg-emerald-50 text-emerald-800"],
    erreur: ["Erreur", "bg-red-50 text-red-800"],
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
        <h1 className="text-[26px] font-bold leading-tight tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-muted">{subtitle}</p>}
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
