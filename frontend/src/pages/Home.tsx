import { useEffect, useState } from "react";
import { ArrowRight, FileText, Layers, LockKeyhole, MessageSquare, Minimize2, ScanText, Scissors, SquarePen, FileType } from "lucide-react";
import { api, fmtDate, type Doc, type Status } from "../api";
import { go } from "../App";
import Upload from "../components/Upload";
import { StatusBadge } from "../components/ui";

const QUICK = [
  { id: "fusionner", label: "Fusionner", icon: Layers },
  { id: "diviser", label: "Diviser", icon: Scissors },
  { id: "compresser", label: "Compresser", icon: Minimize2 },
  { id: "office_pdf", label: "Word, Excel → PDF", icon: FileType },
  { id: "pdf_word", label: "PDF → Word", icon: FileText },
  { id: "ocr", label: "OCR d'un scan", icon: ScanText },
  { id: "proteger", label: "Protéger", icon: LockKeyhole },
  { id: "editer", label: "Éditer", icon: SquarePen },
];

export default function Home() {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [status, setStatus] = useState<Status | null>(null);

  useEffect(() => {
    api.get<Doc[]>("/api/documents").then(setDocs).catch(() => {});
    api.get<Status>("/api/status").then(setStatus).catch(() => {});
  }, []);

  const ai = status ? status.llm.ok && status.embeddings.ok : null;
  const officeOff = status ? !status.office?.ok : false;

  return (
    <div className="mx-auto max-w-6xl px-5 py-8 lg:px-10">
      <div className="mb-8 grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <div>
          <h1 className="text-[30px] font-bold leading-tight tracking-tight">Interrogez vos documents, sans qu'ils quittent ce poste.</h1>
          <p className="mt-2 max-w-xl text-muted">
            Déposez un PDF : DocVault l'analyse, prépare sa fiche d'identité et répond à vos questions en citant les pages.
            Tout fonctionne sur ce poste : ni vos fichiers ni vos questions ne sont envoyés sur Internet.
          </p>
          <div className="mt-5">
            <Upload
              analyze
              onDone={(res) => {
                const ok = res.filter((r) => r.id);
                if (ok.length === 1) go(`/document/${ok[0].id}`);
                else if (ok.length > 1) go("/documents");
              }}
            />
          </div>
        </div>
        <div className="card flex flex-col p-5">
          <div className="mb-3 text-sm font-semibold text-muted">En chiffres</div>
          <div className="grid grid-cols-3 gap-3">
            {[
              ["Documents", status?.statistiques.documents ?? "–"],
              ["Pages", status?.statistiques.pages ?? "–"],
              ["Analysés", status?.statistiques.analyses ?? "–"],
            ].map(([k, v]) => (
              <div key={k as string}>
                <div className="text-[28px] font-bold leading-none">{v}</div>
                <div className="mt-1 text-xs text-muted">{k}</div>
              </div>
            ))}
          </div>
          <div className="mt-auto border-t border-line pt-4 text-sm">
            <div className="flex items-center gap-2">
              <span className={`size-2.5 rounded-full ${ai === null ? "bg-gray-300" : ai ? "bg-emerald-500" : "bg-red-500"}`} />
              <span className="font-semibold">{ai === null ? "Vérification…" : ai ? "IA locale opérationnelle" : "IA locale indisponible"}</span>
            </div>
            {status && (
              <div className="mt-1 text-muted">
                {status.llm.modele || "Modèle inconnu"} · {status.gpu ? status.gpu : "sans GPU"}
              </div>
            )}
            <a href="#/etat" className="mt-2 inline-flex items-center gap-1 font-semibold text-brand">
              État du système <ArrowRight className="size-4" />
            </a>
          </div>
        </div>
      </div>

      <section className="mb-8 grid gap-4 md:grid-cols-3" aria-label="Comment ça marche">
        {[
          ["1", "Importez", "Déposez un PDF, même scanné. Il est copié dans le dossier de DocVault, sur ce poste uniquement."],
          ["2", "DocVault l'analyse", "Le texte est extrait (OCR si besoin), découpé et indexé, puis l'IA locale rédige une fiche : type, sujet, dates, montants."],
          ["3", "Interrogez-le", "Posez vos questions en français. Chaque réponse cite ses pages ; un clic affiche la page pour vérifier."],
        ].map(([n, t, d]) => (
          <div key={n} className="card flex gap-3 p-4">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-soft font-bold text-brand-dark">{n}</span>
            <div>
              <div className="font-bold">{t}</div>
              <p className="mt-0.5 text-sm text-muted">{d}</p>
            </div>
          </div>
        ))}
      </section>

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <section className="card">
          <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
            <h2 className="font-bold">Documents récents</h2>
            <a href="#/documents" className="text-sm font-semibold text-brand">
              Tout voir
            </a>
          </div>
          {docs.length === 0 ? (
            <p className="px-5 py-8 text-center text-sm text-muted">Aucun document pour l'instant.</p>
          ) : (
            <ul>
              {docs.slice(0, 6).map((d) => (
                <li key={d.id} className="border-b border-line last:border-0">
                  <a href={`#/document/${d.id}`} className="flex items-center gap-3 px-5 py-3 hover:bg-canvas">
                    <FileText className="size-5 shrink-0 text-muted" />
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium">{d.name}</div>
                      <div className="text-xs text-muted">
                        {d.pages} p. · {fmtDate(d.created_at)}
                        {d.conversations ? (
                          <>
                            {" · "}
                            <MessageSquare className="inline size-3" /> {d.conversations}
                          </>
                        ) : null}
                      </div>
                    </div>
                    <StatusBadge doc={d} />
                  </a>
                </li>
              ))}
            </ul>
          )}
        </section>
        <section className="card">
          <div className="border-b border-line px-5 py-3.5">
            <h2 className="font-bold">Outils PDF</h2>
            <p className="text-xs text-muted">Sans IA, instantanés, et l'original n'est jamais modifié.</p>
          </div>
          <div className="grid grid-cols-2 gap-2 p-4">
            {QUICK.map((t) => {
              const off = t.id === "office_pdf" && officeOff;
              return (
                <a key={t.id} href={t.id === "editer" ? "#/editeur" : `#/outils/${t.id}`}
                  title={off ? "Indisponible : LibreOffice n'est pas installé sur ce poste" : undefined}
                  className={`flex items-center gap-2.5 rounded-lg border border-line px-3 py-3 text-sm font-medium hover:border-brand hover:bg-brand-soft ${off ? "opacity-60" : ""}`}>
                  <t.icon className="size-[18px] text-brand" />
                  <span>{t.label}{off && <span className="block text-xs font-normal text-amber-800">LibreOffice absent</span>}</span>
                </a>
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
