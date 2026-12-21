import { useEffect, useState } from "react";
import { Download, History as HistoryIcon } from "lucide-react";
import { api, fmtDate, type Operation } from "../api";
import { Empty, PageHeader } from "../components/ui";

const LABELS: Record<string, string> = {
  fusionner: "Fusion",
  diviser: "Division",
  extraire: "Extraction de pages",
  supprimer: "Suppression de pages",
  pivoter: "Rotation",
  reorganiser: "Réorganisation",
};

type Entry = { id: number; ts: number; action: string; detail: string | null };
const ACTIONS: Record<string, string> = {
  import: "Import",
  indexation: "Analyse IA",
  resume: "Résumé",
  question: "Question posée",
  suppression: "Suppression",
  outil_pdf: "Outil PDF",
};

export default function HistoryPage() {
  const [ops, setOps] = useState<Operation[] | null>(null);
  const [journal, setJournal] = useState<Entry[]>([]);
  useEffect(() => {
    api.get<Operation[]>("/api/operations").then(setOps);
    api.get<Entry[]>("/api/journal").then(setJournal);
  }, []);

  return (
    <div className="mx-auto max-w-6xl px-5 py-8 lg:px-10">
      <PageHeader title="Historique" subtitle="Les opérations PDF et le journal d'activité de ce poste." />
      <p className="-mt-3 mb-5 max-w-3xl text-sm text-muted">
        Les résultats des outils restent téléchargeables ici. Le journal garde une trace de ce qui a été fait (import, analyse, question,
        suppression), sans le contenu de vos questions ni aucun mot de passe.
      </p>
      <section className="card mb-6">
        <h2 className="border-b border-line px-5 py-3.5 font-bold">Opérations PDF</h2>
        {ops && ops.length === 0 ? (
          <Empty icon={<HistoryIcon className="size-8" />} title="Aucune opération pour l'instant" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-muted">
                  <th className="px-5 py-2 font-semibold">Date</th>
                  <th className="px-3 py-2 font-semibold">Outil</th>
                  <th className="px-3 py-2 font-semibold">Résultat</th>
                  <th className="px-3 py-2 font-semibold">Durée</th>
                  <th className="px-5 py-2" />
                </tr>
              </thead>
              <tbody>
                {(ops ?? []).map((o) => (
                  <tr key={o.id} className="border-t border-line">
                    <td className="whitespace-nowrap px-5 py-2.5">{fmtDate(o.created_at)}</td>
                    <td className="px-3 py-2.5 font-medium">{LABELS[o.tool] ?? o.tool}</td>
                    <td className="px-3 py-2.5">
                      {o.status === "erreur" ? <span className="text-red-800">Échec : {o.message}</span> : o.output_name ?? "En cours"}
                    </td>
                    <td className="px-3 py-2.5 text-muted">{o.duration_ms !== null ? `${o.duration_ms} ms` : "–"}</td>
                    <td className="px-5 py-2.5 text-right">
                      {o.status === "termine" && (
                        <a className="btn-ghost px-2 py-1" href={`/api/operations/${o.id}/download`} aria-label="Télécharger">
                          <Download className="size-4" />
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="card">
        <h2 className="border-b border-line px-5 py-3.5 font-bold">Journal d'activité</h2>
        <ul className="max-h-[480px] overflow-y-auto text-sm">
          {journal.map((e) => {
            let d: Record<string, unknown> = {};
            try {
              d = e.detail ? JSON.parse(e.detail) : {};
            } catch {
              /* détail non JSON */
            }
            return (
              <li key={e.id} className="flex gap-4 border-t border-line px-5 py-2 first:border-0">
                <span className="w-32 shrink-0 text-muted">{fmtDate(e.ts)}</span>
                <span className="w-36 shrink-0 font-medium">{ACTIONS[e.action] ?? e.action}</span>
                <span className="min-w-0 truncate text-muted">{String(d.nom ?? d.resultat ?? d.type ?? (d.fragments ? `${d.fragments} fragments, ${d.duree_s} s` : ""))}</span>
              </li>
            );
          })}
          {journal.length === 0 && <li className="px-5 py-6 text-center text-muted">Journal vide.</li>}
        </ul>
      </section>
    </div>
  );
}
