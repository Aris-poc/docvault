import { useEffect, useState } from "react";
import { CheckCircle2, ShieldCheck, XCircle } from "lucide-react";
import { api, fmtSize, type Status } from "../api";
import { PageHeader } from "../components/ui";
import { t } from "../i18n";
import { tj } from "../i18n/rich";

const PROFILES: Record<string, string> = {
  leger: t("Léger (GPU ≤ 6 Go ou sans GPU)"),
  equilibre: t("Équilibré (GPU 6 à 10 Go)"),
  qualite: t("Qualité (GPU ≥ 10 Go)"),
};

export default function StatusPage() {
  const [s, setS] = useState<Status | null>(null);
  useEffect(() => {
    const load = () => api.get<Status>("/api/status").then(setS);
    load();
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, []);
  if (!s) return <div className="p-10 text-muted">{t("Chargement…")}</div>;

  const Ok = ({ ok }: { ok: boolean }) =>
    ok ? <CheckCircle2 className="size-5 text-emerald-600" aria-label={t("opérationnel")} /> : <XCircle className="size-5 text-red-600" aria-label="indisponible" />;

  const rows: [string, React.ReactNode][] = [
    [t("Modèle de langage"), <span className="flex flex-wrap items-center gap-2"><Ok ok={s.llm.ok} /> {s.llm.modele || "–"}
      {s.llm.fournisseur && <span className="font-normal text-muted">· {s.llm.fournisseur}</span>}
      <a href="#/modeles" className="font-normal text-brand hover:underline">{t("Changer")}</a></span>],
    [t("Recherche sémantique (bge-m3)"), <span className="flex items-center gap-2"><Ok ok={s.embeddings.ok} /> {s.embeddings.ok ? t("Opérationnelle") : t("Indisponible")}</span>],
    [t("Conversions Office → PDF (LibreOffice)"), s.office ? (
      <span className="flex items-start gap-2"><Ok ok={s.office.ok} />
        <span>{s.office.ok ? t("Opérationnelles") : <>{t("Indisponibles")}{s.office.note ? <> — <span className="font-normal text-muted">{s.office.note}</span></> : null}</>}</span>
      </span>) : "–"],
    [t("Profil matériel"), PROFILES[s.profil] ?? s.profil],
    [t("Carte graphique"), s.gpu ?? t("Aucune détectée (calcul sur le processeur)")],
    [t("Couches du modèle sur le GPU"), s.llm.couches_gpu === null ? t("Géré par le logiciel fournisseur") : String(s.llm.couches_gpu)],
    [t("Contexte du modèle"), t("{n} jetons", { n: s.llm.contexte })],
    [t("Tâches"), Object.entries(s.taches).map(([k, v]) => `${v} ${t(k.replace("_", " "))}`).join(" · ") || t("aucune")],
    [t("Données"), t("{v} dans {dossier_donnees}", { v: fmtSize(s.donnees_octets), dossier_donnees: s.dossier_donnees })],
    [t("Version"), s.version],
  ];

  return (
    <div className="mx-auto max-w-4xl px-5 py-8 lg:px-10">
      <PageHeader title={t("État du système")} subtitle={t("Ce qui tourne sur votre poste, et avec quels réglages. Utile en cas de lenteur ou de problème.")} />
      <div className="card mb-5 flex gap-3 p-4">
        <ShieldCheck className="size-6 shrink-0 text-emerald-600" />
        <div className="text-sm">
          <div className="font-semibold">{t("Fonctionnement 100 % local")}</div>
          <div className="text-muted">{s.reseau}</div>
        </div>
      </div>
      <div className="card">
        <dl>
          {rows.map(([k, v]) => (
            <div key={k} className="grid gap-1 border-b border-line px-5 py-3 last:border-0 sm:grid-cols-[minmax(0,260px)_minmax(0,1fr)]">
              <dt className="text-sm text-muted">{k}</dt>
              <dd className="break-words text-sm font-medium">{v}</dd>
            </div>
          ))}
        </dl>
      </div>
      <p className="mt-4 text-sm text-muted">
        {tj("Le modèle de langage rédige les réponses et les résumés ; la recherche sémantique retrouve les passages pertinents de vos documents. Les couches sur le GPU indiquent la part du modèle chargée sur la carte graphique : plus elle est élevée, plus les réponses sont rapides. Pour comprendre comment l'ensemble fonctionne, voir la page {lien}.", { lien: <a className="font-semibold text-brand" href="#/architecture">{t("Architecture")}</a> })}
      </p>
      {!s.llm.ok && (
        <p className="mt-4 rounded-lg bg-red-50 p-4 text-sm text-red-800">
          {tj("Le modèle ne répond pas. S'il vient d'un autre logiciel (Ollama, LM Studio…), vérifiez que celui-ci est lancé ; sinon fermez DocVault puis relancez-le. Si le problème persiste, consultez les journaux dans le dossier {dossier}.", { dossier: <code>data/logs</code> })}
        </p>
      )}
    </div>
  );
}
