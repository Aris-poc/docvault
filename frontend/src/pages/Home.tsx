import { useEffect, useState } from "react";
import { FileText, Layers, LockKeyhole, MessageSquare, MessagesSquare, Minimize2, ScanText, Scissors, SquarePen, FileType } from "lucide-react";
import { shortName, tabVar } from "../lib/tabs";
import { api, fmtDate, type Doc, type Status } from "../api";
import { go } from "../App";
import Upload from "../components/Upload";
import { StatusBadge } from "../components/ui";
import { localeTag, t } from "../i18n";

const QUICK = [
  { id: "fusionner", label: t("Fusionner"), icon: Layers },
  { id: "diviser", label: t("Diviser"), icon: Scissors },
  { id: "compresser", label: t("Compresser"), icon: Minimize2 },
  { id: "office_pdf", label: t("Word, Excel → PDF"), icon: FileType },
  { id: "pdf_word", label: t("PDF → Word"), icon: FileText },
  { id: "ocr", label: t("OCR d'un scan"), icon: ScanText },
  { id: "proteger", label: t("Protéger"), icon: LockKeyhole },
  { id: "editer", label: t("Éditer"), icon: SquarePen },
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

  const ready = docs.filter((d) => d.status === "pret" || d.indexed || d.texte_pret);

  return (
    <div className="mx-auto max-w-6xl px-5 py-8 lg:px-10 lg:py-10">
      <div className="mb-10 grid items-start gap-8 lg:grid-cols-[1.25fr_1fr]">
        <div>
          <h1 className="max-w-[18ch] text-[34px] font-bold leading-[1.08] tracking-[-0.025em] sm:text-[40px]">
            {t("Interrogez vos documents, sans qu'ils quittent ce poste.")}
          </h1>
          <p className="mt-4 max-w-[60ch] text-[16px] leading-relaxed text-muted">
            {t("Déposez un PDF : DocVault l'analyse, prépare sa fiche d'identité et répond à vos questions en citant les pages. Posez aussi une question à plusieurs documents à la fois. Ni vos fichiers ni vos questions ne sont envoyés sur Internet.")}
          </p>
          <div className="mt-6">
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

        <section className="pt-4" aria-label={t("Votre coffre")}>
          <div className="flex items-end gap-1 ps-3" aria-hidden>
            {(docs.length ? docs.slice(0, 4) : [null, null, null]).map((d, i) => (
              <span key={d?.id ?? i} className="doc-tab max-w-[9.5rem]" style={{ background: tabVar(`D${i + 1}`), opacity: d ? 1 : 0.35 }}>
                <span className="truncate">{d ? shortName(d.name, 16) : " "}</span>
              </span>
            ))}
          </div>
          <div className="card rounded-ss-md border-t-[3px] p-5" style={{ borderTopColor: tabVar("D1") }}>
            <div className="flex items-baseline gap-5">
              {[
                [t("documents"), status?.statistiques.documents],
                [t("pages"), status?.statistiques.pages],
                [t("analysés"), status?.statistiques.analyses],
              ].map(([k, v]) => (
                <div key={k as string}>
                  <span className="text-[26px] font-bold leading-none tracking-tight">{(v as number | undefined)?.toLocaleString(localeTag()) ?? "–"}</span>
                  <span className="ms-1.5 text-sm text-muted">{k}</span>
                </div>
              ))}
            </div>
            <a
              href={ready.length > 1 ? `#/assistant/nouveau/${ready.slice(0, 4).map((d) => d.id).join(",")}` : "#/assistant"}
              className="mt-5 flex items-center gap-3 rounded-xl border border-line px-4 py-3 hover:border-brand hover:bg-brand-soft"
            >
              <MessagesSquare className="size-5 shrink-0 text-brand" />
              <span className="min-w-0">
                <span className="block font-semibold">{t("Interroger plusieurs documents ensemble")}</span>
                <span className="block text-[13px] text-muted">
                  {ready.length > 1 ? t("Commencer avec les {v} plus récents, modifiables ensuite", { v: Math.min(4, ready.length) }) : t("Importez au moins deux documents pour les croiser")}
                </span>
              </span>
            </a>
            <div className="mt-4 flex flex-wrap items-center gap-x-2 gap-y-1 border-t border-line pt-4 text-sm">
              <span className={`size-2.5 rounded-full ${ai === null ? "bg-gray-300" : ai ? "bg-emerald-500" : "bg-red-500"}`} />
              <span className="font-semibold">{ai === null ? t("Vérification…") : ai ? t("IA locale opérationnelle") : t("IA locale indisponible")}</span>
              {status && <span className="text-muted">{status.llm.modele || t("Modèle inconnu")}, {status.gpu ? status.gpu : t("sans GPU")}</span>}
              <a href="#/etat" className="ms-auto font-semibold text-brand">{t("État du système")}</a>
            </div>
          </div>
        </section>
      </div>

      <section className="mb-10 grid overflow-hidden rounded-2xl border border-line bg-white md:grid-cols-3" aria-label={t("Comment ça marche")}>
        {[
          ["1", t("Importez"), t("Déposez un PDF, même scanné. Il est copié dans le dossier de DocVault, sur ce poste uniquement.")],
          ["2", t("DocVault l'analyse"), t("Le texte est extrait (OCR si besoin), découpé et indexé, puis l'IA locale rédige une fiche : type, sujet, dates, montants.")],
          ["3", t("Interrogez"), t("Un document ou plusieurs à la fois. Chaque réponse cite le document et la page ; un clic affiche la page pour vérifier.")],
        ].map(([n, t, d]) => (
          <div key={n} className="flex gap-3 border-line p-5 max-md:border-b md:border-e md:last:border-e-0 max-md:last:border-b-0">
            <span className="text-[28px] font-bold leading-none text-brand/30 tabular-nums">{n}</span>
            <div>
              <div className="font-bold">{t}</div>
              <p className="mt-1 text-sm leading-relaxed text-muted">{d}</p>
            </div>
          </div>
        ))}
      </section>

      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <section className="card">
          <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
            <h2 className="font-bold">{t("Documents récents")}</h2>
            <a href="#/documents" className="text-sm font-semibold text-brand">
              {t("Tout voir")}
            </a>
          </div>
          {docs.length === 0 ? (
            <p className="px-5 py-8 text-center text-sm text-muted">{t("Aucun document pour l'instant.")}</p>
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
            <h2 className="font-bold">{t("Outils PDF")}</h2>
            <p className="text-xs text-muted">{t("Sans IA, instantanés, et l'original n'est jamais modifié.")}</p>
          </div>
          <div className="grid grid-cols-2 gap-2 p-4">
            {QUICK.map((tl) => {
              const off = tl.id === "office_pdf" && officeOff;
              return (
                <a key={tl.id} href={tl.id === "editer" ? "#/editeur" : `#/outils/${tl.id}`}
                  title={off ? t("Indisponible : LibreOffice n'est pas installé sur ce poste") : undefined}
                  className={`flex items-center gap-2.5 rounded-lg border border-line px-3 py-3 text-sm font-medium hover:border-brand hover:bg-brand-soft ${off ? "opacity-60" : ""}`}>
                  <tl.icon className="size-[18px] text-brand" />
                  <span>{tl.label}{off && <span className="block text-xs font-normal text-amber-800">{t("LibreOffice absent")}</span>}</span>
                </a>
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
