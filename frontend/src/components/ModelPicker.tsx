import { useCallback, useEffect, useRef, useState } from "react";
import { Check, ChevronDown, Cpu, Download, Loader2, TriangleAlert } from "lucide-react";
import { api, type ActiveModel } from "../api";
import { loadModels, useModels } from "../modelsStore";
import { localeTag, t } from "../i18n";
import { tb } from "../i18n/server";

/** Petit sélecteur affiché sous la zone de question : change de modèle en un clic, sans quitter la conversation. */
export default function ModelPicker({ onState }: { onState?: (a: ActiveModel) => void }) {
  const [active, setActive] = useState<ActiveModel | null>(null);
  const { info, refresh: refreshModels } = useModels();   // préchargé dès l'affichage du chat
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    const a = await api.get<ActiveModel>("/api/models/active");
    setActive(a);
    onState?.(a);
    return a;
  }, [onState]);

  useEffect(() => {
    refresh().catch(() => undefined);
  }, [refresh]);

  // pendant un chargement, on suit l'état jusqu'à ce que le modèle soit prêt
  useEffect(() => {
    if (active?.etat !== "chargement") return;
    const timer = setInterval(() => refresh().catch(() => undefined), 1500);
    return () => clearInterval(timer);
  }, [active?.etat, refresh]);

  useEffect(() => {
    if (!open) return;
    refreshModels();             // la liste connue s'affiche aussitôt, mise à jour en arrière-plan
    const close = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open, refreshModels]);

  const choose = async (provider: string, model: string) => {
    setError(null);
    setOpen(false);
    try {
      const a = await api.post<ActiveModel>("/api/models/active", { provider, model });
      setActive(a);
      onState?.(a);
      loadModels(false, true);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const loading = active?.etat === "chargement";
  const label = loading ? t("Chargement de {v}", { v: active?.cible?.nom ?? "…" }) : active?.nom || t("Aucun modèle");

  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-haspopup="listbox"
        aria-expanded={open}
        title={t("Changer de modèle d'IA")}
        className="flex max-w-[260px] items-center gap-1.5 rounded-md px-1.5 py-0.5 text-[12px] font-medium text-muted hover:bg-brand-soft hover:text-ink"
      >
        {loading ? <Loader2 className="size-3.5 shrink-0 animate-spin" /> : active?.etat === "erreur" ? <TriangleAlert className="size-3.5 shrink-0 text-amber-600" /> : <Cpu className="size-3.5 shrink-0" />}
        <span className="truncate">{label}</span>
        <ChevronDown className="size-3.5 shrink-0" />
      </button>
      {error && <div className="absolute bottom-7 start-0 z-30 w-80 rounded-lg bg-red-50 p-2.5 text-xs text-red-800 shadow">{error}</div>}
      {active?.etat === "erreur" && active.message && !open && (
        <div className="mt-1 max-w-md text-[11.5px] text-amber-800">{tb(active.message)}</div>
      )}
      {open && (
        <div role="listbox" className="absolute bottom-8 start-0 z-30 max-h-[420px] w-[340px] overflow-y-auto rounded-xl border border-line bg-white p-1.5 shadow-lg">
          {!info && (
            <div className="flex items-center gap-2 p-3 text-sm text-muted">
              <Loader2 className="size-4 animate-spin" /> {" "}{t("Recherche des modèles…")}
            </div>
          )}
          {info?.fournisseurs
            .filter((p) => p.installes.length > 0)
            .map((p) => (
              <div key={p.id} className="mb-1">
                <div className="px-2.5 pb-1 pt-2 text-[12px] font-semibold text-muted">
                  {p.nom}
                  {!p.disponible && p.kind !== "integre" && t(" — ne répond pas")}
                </div>
                {p.installes.map((m) => {
                  const current = active?.provider === p.id && active?.model === m.id;
                  return (
                    <button
                      key={m.id}
                      role="option"
                      aria-selected={current}
                      disabled={current || loading}
                      onClick={() => choose(p.id, m.id)}
                      className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-start text-sm ${current ? "bg-brand-soft font-semibold text-ink" : "hover:bg-slate-50"} disabled:cursor-default`}
                    >
                      <span className="min-w-0 flex-1 truncate">{m.nom}</span>
                      {m.taille_go ? <span className="shrink-0 text-xs text-muted">{t("{taille_go} Go", { taille_go: m.taille_go.toLocaleString(localeTag()) })}</span> : null}
                      {current && <Check className="size-4 shrink-0 text-brand" />}
                    </button>
                  );
                })}
              </div>
            ))}
          {info && (
            <a href="#/modeles" onClick={() => setOpen(false)} className="mt-1 flex items-center gap-2 border-t border-line px-2.5 pb-1.5 pt-2.5 text-sm font-medium text-brand hover:text-brand-dark">
              <Download className="size-4" /> {" "}{t("Télécharger d'autres modèles…")}
            </a>
          )}
          <p className="px-2.5 pb-1 text-[11px] text-muted">{t("La conversation continue avec le modèle choisi ; l'historique est conservé.")}</p>
        </div>
      )}
    </div>
  );
}
