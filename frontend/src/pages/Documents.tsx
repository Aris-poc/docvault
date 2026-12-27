import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Download, FileText, MessagesSquare, Search, Sparkles, Trash2, X } from "lucide-react";
import { go } from "../App";
import { api, fmtDate, fmtSize, type Doc } from "../api";
import Upload from "../components/Upload";
import { ConfirmDialog, Empty, PageHeader, Progress, StatusBadge } from "../components/ui";
import { t, tn } from "../i18n";
import { tb } from "../i18n/server";

export default function Documents() {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [q, setQ] = useState("");
  const [confirm, setConfirm] = useState<Doc | null>(null);
  const [error, setError] = useState("");
  const [sel, setSel] = useState<string[]>([]);

  // numéro de requête : une réponse partie avant une suppression ne réaffiche jamais le document supprimé
  const seq = useRef(0);
  const load = useCallback(() => {
    const id = ++seq.current;
    return api.get<Doc[]>("/api/documents").then((d) => id === seq.current && setDocs(d)).catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  // rafraîchit tant qu'une analyse est en cours
  useEffect(() => {
    if (!docs?.some((d) => d.status === "en_attente" || d.status === "indexation")) return;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [docs, load]);

  const shown = useMemo(() => (docs ?? []).filter((d) => d.name.toLowerCase().includes(q.toLowerCase())), [docs, q]);

  async function analyze(d: Doc) {
    await api.post(`/api/documents/${d.id}/analyze`).catch((e) => setError(e.message));
    load();
  }
  async function remove(d: Doc) {
    await api.del(`/api/documents/${d.id}`);          // une erreur reste affichée dans la boîte
    setDocs((list) => list?.filter((x) => x.id !== d.id) ?? list);
    setSel((x) => x.filter((i) => i !== d.id));
    setConfirm(null);
    await load();
  }

  return (
    <div className="mx-auto max-w-6xl px-5 py-8 lg:px-10">
      <PageHeader title={t("Mes documents")} subtitle={t("Tous les PDF importés sur ce poste. Les fichiers restent dans le dossier de données de DocVault.")} />
      <p className="-mt-3 mb-5 max-w-3xl text-sm text-muted">
        {t("Un document « Prêt » a été analysé : vous pouvez l'interroger et le résumer. Cochez plusieurs documents pour leur poser une question ensemble. L'analyse se fait en arrière-plan et reprend d'elle-même si DocVault est fermé. Supprimer un document efface aussi son index, ses résumés et ses conversations.")}
      </p>
      <div className="mb-6">
        <Upload analyze compact onDone={load} />
      </div>
      {error && <p className="mb-3 text-sm text-brand-dark">{error}</p>}
      <div className="card">
        <div className="flex items-center gap-2 border-b border-line px-4 py-3">
          <Search className="size-4 text-muted" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t("Filtrer par nom")}
            className="w-full bg-transparent py-1 text-[15px] outline-none"
            aria-label={t("Filtrer par nom")}
          />
        </div>
        {docs && shown.length === 0 ? (
          <Empty icon={<FileText className="size-8" />} title={docs.length ? t("Aucun document ne correspond") : t("Aucun document")}>
            {docs.length ? t("Modifiez le filtre.") : t("Déposez un PDF ci-dessus pour commencer.")}
          </Empty>
        ) : (
          <ul>
            {shown.map((d) => {
              const ok = d.status === "pret" || !!d.indexed || !!d.texte_pret;
              const on = sel.includes(d.id);
              return (
              <li key={d.id} className={`flex flex-wrap items-center gap-3 border-b border-line px-4 py-3 last:border-0 ${on ? "bg-brand-soft/60" : ""}`}>
                <input
                  type="checkbox"
                  className="size-4 shrink-0 accent-[var(--color-brand)]"
                  checked={on}
                  disabled={!ok && !on}
                  onChange={() => setSel((x) => (on ? x.filter((i) => i !== d.id) : [...x, d.id].slice(0, 20)))}
                  aria-label={t("Sélectionner {name}", { name: d.name })}
                  title={ok ? t("Sélectionner pour interroger plusieurs documents ensemble") : t("Disponible une fois le texte extrait")}
                />
                <FileText className="size-5 shrink-0 text-muted" />
                <a href={`#/document/${d.id}`} className="min-w-0 flex-1 basis-60">
                  <div className="truncate font-medium hover:text-brand">{d.name}</div>
                  <div className="text-xs text-muted">
                    {t("{pages} pages · {v} · importé le {v2}", { pages: d.pages, v: fmtSize(d.size), v2: fmtDate(d.created_at) })}
                  </div>
                  {(d.status === "indexation" || d.status === "en_attente") && (
                    <div className="mt-1.5 max-w-sm">
                      <Progress value={d.progress} />
                      <div className="mt-1 text-xs text-muted">
                        {tb(d.message) || t("En attente d'analyse")}
                        {d.texte_pret ? t(" — déjà interrogeable") : ""}
                      </div>
                    </div>
                  )}
                  {d.status === "erreur" && <div className="mt-1 text-xs text-red-700">{tb(d.message)}</div>}
                  {d.status === "pret" && d.message && <div className="mt-1 text-xs text-amber-800">{tb(d.message)}</div>}
                </a>
                <StatusBadge doc={d} />
                <div className="flex items-center gap-1">
                  {(d.status === "fichier" || d.status === "erreur") && (
                    <button className="btn-ghost" onClick={() => analyze(d)} title={t("Analyser avec l'IA")}>
                      <Sparkles className="size-4 text-brand" /> {" "}{t("Analyser")}
                    </button>
                  )}
                  <a className="btn-ghost" href={`/api/documents/${d.id}/file`} title={t("Télécharger l'original")} aria-label={t("Télécharger")}>
                    <Download className="size-4" />
                  </a>
                  <button className="btn-ghost" onClick={() => setConfirm(d)} title={t("Supprimer")} aria-label={t("Supprimer")}>
                    <Trash2 className="size-4" />
                  </button>
                </div>
              </li>
              );
            })}
          </ul>
        )}
      </div>

      {sel.length > 0 && (
        <div className="sticky bottom-4 z-10 mt-4 flex flex-wrap items-center gap-3 rounded-2xl bg-ink px-4 py-3 text-white shadow-pop" role="region" aria-label={t("Sélection")}>
          <span className="text-sm font-semibold">{tn(sel.length, "{n} document sélectionné", "{n} documents sélectionnés")}</span>
          <button className="btn ms-auto text-white/80 hover:bg-white/10" onClick={() => setSel([])}>
            <X className="size-4" /> {" "}{t("Désélectionner")}
          </button>
          <button className="btn bg-white text-ink hover:bg-brand-soft" onClick={() => go(`/assistant/nouveau/${sel.join(",")}`)}>
            <MessagesSquare className="size-4" /> {sel.length > 1 ? t("Interroger ensemble") : t("Interroger dans l'assistant")}
          </button>
        </div>
      )}

      <ConfirmDialog open={!!confirm} title={t("Supprimer ce document ?")} onCancel={() => setConfirm(null)} onConfirm={() => (confirm ? remove(confirm) : undefined)}>
        {t("« {v} » sera supprimé définitivement, avec son index, ses résumés et ses conversations. Cette action est irréversible.", { v: confirm?.name })}
      </ConfirmDialog>
    </div>
  );
}
