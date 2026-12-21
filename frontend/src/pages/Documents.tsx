import { useCallback, useEffect, useMemo, useState } from "react";
import { Download, FileText, Search, Sparkles, Trash2 } from "lucide-react";
import { api, fmtDate, fmtSize, type Doc } from "../api";
import Upload from "../components/Upload";
import { Empty, PageHeader, Progress, StatusBadge } from "../components/ui";

export default function Documents() {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [q, setQ] = useState("");
  const [confirm, setConfirm] = useState<Doc | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => api.get<Doc[]>("/api/documents").then(setDocs).catch((e) => setError(e.message)), []);
  useEffect(() => {
    load();
  }, [load]);
  // rafraîchit tant qu'une analyse est en cours
  useEffect(() => {
    if (!docs?.some((d) => d.status === "en_attente" || d.status === "indexation")) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [docs, load]);

  const shown = useMemo(() => (docs ?? []).filter((d) => d.name.toLowerCase().includes(q.toLowerCase())), [docs, q]);

  async function analyze(d: Doc) {
    await api.post(`/api/documents/${d.id}/analyze`).catch((e) => setError(e.message));
    load();
  }
  async function remove(d: Doc) {
    await api.del(`/api/documents/${d.id}`).catch((e) => setError(e.message));
    setConfirm(null);
    load();
  }

  return (
    <div className="mx-auto max-w-6xl px-5 py-8 lg:px-10">
      <PageHeader title="Mes documents" subtitle="Tous les PDF importés sur ce poste. Les fichiers restent dans le dossier de données de DocVault." />
      <p className="-mt-3 mb-5 max-w-3xl text-sm text-muted">
        Un document « Prêt » a été analysé : vous pouvez l'interroger et le résumer. L'analyse se fait en arrière-plan ; vous pouvez
        continuer à travailler pendant ce temps, et elle reprend d'elle-même si DocVault est fermé. Supprimer un document efface aussi
        son index, ses résumés et ses conversations.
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
            placeholder="Filtrer par nom"
            className="w-full bg-transparent py-1 text-[15px] outline-none"
            aria-label="Filtrer par nom"
          />
        </div>
        {docs && shown.length === 0 ? (
          <Empty icon={<FileText className="size-8" />} title={docs.length ? "Aucun document ne correspond" : "Aucun document"}>
            {docs.length ? "Modifiez le filtre." : "Déposez un PDF ci-dessus pour commencer."}
          </Empty>
        ) : (
          <ul>
            {shown.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-3 last:border-0">
                <FileText className="size-5 shrink-0 text-muted" />
                <a href={`#/document/${d.id}`} className="min-w-0 flex-1 basis-60">
                  <div className="truncate font-medium hover:text-brand">{d.name}</div>
                  <div className="text-xs text-muted">
                    {d.pages} pages · {fmtSize(d.size)} · importé le {fmtDate(d.created_at)}
                  </div>
                  {(d.status === "indexation" || d.status === "en_attente") && (
                    <div className="mt-1.5 max-w-sm">
                      <Progress value={d.progress} />
                      <div className="mt-1 text-xs text-muted">{d.message ?? "En attente d'analyse"}</div>
                    </div>
                  )}
                  {d.status === "erreur" && <div className="mt-1 text-xs text-red-700">{d.message}</div>}
                  {d.status === "pret" && d.message && <div className="mt-1 text-xs text-amber-800">{d.message}</div>}
                </a>
                <StatusBadge doc={d} />
                <div className="flex items-center gap-1">
                  {(d.status === "fichier" || d.status === "erreur") && (
                    <button className="btn-ghost" onClick={() => analyze(d)} title="Analyser avec l'IA">
                      <Sparkles className="size-4 text-brand" /> Analyser
                    </button>
                  )}
                  <a className="btn-ghost" href={`/api/documents/${d.id}/file`} title="Télécharger l'original" aria-label="Télécharger">
                    <Download className="size-4" />
                  </a>
                  <button className="btn-ghost" onClick={() => setConfirm(d)} title="Supprimer" aria-label="Supprimer">
                    <Trash2 className="size-4" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {confirm && (
        <div className="fixed inset-0 z-40 grid place-items-center bg-black/40 p-4" role="dialog" aria-modal="true">
          <div className="card w-full max-w-md p-6">
            <h2 className="mb-2 text-lg font-bold">Supprimer ce document ?</h2>
            <p className="mb-5 text-sm text-muted">
              « {confirm.name} » sera supprimé définitivement, avec son index, ses résumés et ses conversations. Cette action est irréversible.
            </p>
            <div className="flex justify-end gap-2">
              <button className="btn-outline" onClick={() => setConfirm(null)}>
                Annuler
              </button>
              <button className="btn-primary" onClick={() => remove(confirm)}>
                Supprimer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
