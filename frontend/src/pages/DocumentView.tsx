import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle, ArrowLeft, Check, ChevronLeft, ChevronRight, Copy, Download, FileDown, Languages, Loader2, MessageSquarePlus, MessagesSquare,
  RefreshCw, Send, ShieldAlert, Sparkles, Square, SquarePen, Trash2,
} from "lucide-react";
import { api, fmtDate, fmtSize, stream, type ActiveModel, type Conversation, type Doc, type Message, type Source, type SummaryItem } from "../api";
import { go } from "../App";
import ModelPicker from "../components/ModelPicker";
import Markdown from "../components/Markdown";
import { ConfirmDialog, Progress, StatusBadge } from "../components/ui";
import { shortName, tabVar } from "../lib/tabs";
import { localeTag, t, tn, getLang, LANGS } from "../i18n";
import { tb } from "../i18n/server";

const SUMMARY_HELP: Record<string, string> = {
  fiche: t("La carte d'identité du document : type, sujet, langue, personnes citées, dates, montants. Rédigée automatiquement après l'analyse."),
  court: t("L'essentiel en un paragraphe, pour savoir en un coup d'œil de quoi parle le document."),
  detaille: t("Un résumé structuré partie par partie, pour les documents longs ou techniques."),
  points: t("Les points les plus importants sous forme de liste, du plus au moins important."),
};

const SUGGESTIONS = [
  t("Quels sont les points les plus importants ?"),
  t("Quelles sont les obligations mentionnées ?"),
  t("Extrais toutes les dates importantes."),
  t("Quels montants sont mentionnés ?"),
  t("Identifie les risques."),
];

export default function DocumentView({ id, initialTab }: { id: string; initialTab?: string }) {
  const [doc, setDoc] = useState<Doc | null>(null);
  const [error, setError] = useState("");
  const [page, setPage] = useState(1);
  const [tab, setTab] = useState<"chat" | "resumes" | "infos">(initialTab === "resumes" ? "resumes" : "chat");

  const load = useCallback(() => api.get<Doc>(`/api/documents/${id}`).then(setDoc).catch((e) => setError(e.message)), [id]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!doc || (doc.status !== "en_attente" && doc.status !== "indexation")) return;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [doc, load]);

  if (error) return <div className="p-10 text-brand-dark">{error}</div>;
  if (!doc) return <div className="p-10 text-muted">{t("Chargement…")}</div>;

  const cite = (p: number) => setPage(Math.min(Math.max(1, p), doc.pages));

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-line bg-white px-4 py-3 lg:px-6">
        <button className="btn-ghost -ms-2 px-2" onClick={() => go("/documents")} aria-label={t("Retour aux documents")}>
          <ArrowLeft className="size-5" />
        </button>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-[17px] font-bold">{doc.name}</h1>
          <div className="text-xs text-muted">
            {t("{pages} pages · {v}", { pages: doc.pages, v: fmtSize(doc.size) })}
          </div>
        </div>
        {(doc.status === "pret" || !!doc.indexed || !!doc.texte_pret) && (
          <a className="btn-outline" href={`#/assistant/nouveau/${doc.id}`} title={t("Poser une question à ce document et à d'autres en même temps")}>
            <MessagesSquare className="size-4" /> {" "}{t("Croiser avec d'autres")}
          </a>
        )}
        {doc.pages > 0 && (
          <a className="btn-outline" href={`#/editeur/${doc.id}`}>
            <SquarePen className="size-4" /> {" "}{t("Éditer")}
          </a>
        )}
        <StatusBadge doc={doc} />
      </header>
      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(380px,520px)]">
        <PageViewer doc={doc} page={page} setPage={cite} />
        <section className="flex min-h-[70vh] flex-col border-s border-line bg-white lg:min-h-0">
          <div className="flex border-b border-line px-2" role="tablist">
            {(
              [
                ["chat", t("Assistant")],
                ["resumes", t("Résumés")],
                ["infos", t("Informations")],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                role="tab"
                aria-selected={tab === k}
                onClick={() => setTab(k)}
                className={`border-b-2 px-4 py-3 text-sm font-semibold ${tab === k ? "border-brand text-ink" : "border-transparent text-muted hover:text-ink"}`}
              >
                {label}
              </button>
            ))}
          </div>
          {doc.status === "indexation" && doc.texte_pret && tab !== "infos" ? (
            <div className="flex items-center gap-2 border-b border-sky-100 bg-sky-50 px-4 py-2 text-[12.5px] text-sky-900">
              <Loader2 className="size-3.5 shrink-0 animate-spin" />
              <span>{t("Index sémantique en construction ({p} %) : vous pouvez déjà poser vos questions ; les réponses s'affineront une fois l'index terminé.", { p: Math.round(doc.progress * 100) })}</span>
            </div>
          ) : null}
          {doc.status !== "pret" && !(doc.status === "indexation" && doc.texte_pret) && tab !== "infos" ? (
            <NotReady doc={doc} onAnalyze={load} />
          ) : tab === "chat" ? (
            <Chat doc={doc} onCite={cite} />
          ) : tab === "resumes" ? (
            <Summaries doc={doc} onCite={cite} />
          ) : (
            <Infos doc={doc} />
          )}
        </section>
      </div>
    </div>
  );
}

function NotReady({ doc, onAnalyze }: { doc: Doc; onAnalyze: () => void }) {
  if (doc.status === "en_attente" || doc.status === "indexation")
    return (
      <div className="p-6">
        <div className="mb-2 flex items-center gap-2 font-semibold">
          <Loader2 className="size-4 animate-spin text-brand" /> {" "}{t("Analyse du document en cours")}
        </div>
        <Progress value={doc.progress} />
        <p className="mt-2 text-sm text-muted">{tb(doc.message) || t("En attente")}. {t("Vous pouvez déjà parcourir les pages. L'assistant sera disponible dès que le texte sera extrait, sans attendre la fin de l'indexation.")}</p>
      </div>
    );
  return (
    <div className="p-6">
      {doc.status === "erreur" && (
        <p className="mb-3 flex gap-2 text-sm text-red-800">
          <AlertTriangle className="size-4 shrink-0" /> {tb(doc.message)}
        </p>
      )}
      <p className="mb-4 text-sm text-muted">{t("Ce document n'est pas encore analysé par l'IA. L'analyse le découpe et l'indexe localement, puis prépare sa fiche.")}</p>
      <button className="btn-primary" onClick={() => api.post(`/api/documents/${doc.id}/analyze`).then(onAnalyze)}>
        <Sparkles className="size-4" /> {" "}{t("Analyser avec l'IA")}
      </button>
    </div>
  );
}

function PageViewer({ doc, page, setPage }: { doc: Doc; page: number; setPage: (p: number) => void }) {
  const strip = useRef<HTMLDivElement>(null);
  const [input, setInput] = useState(String(page));
  useEffect(() => {
    setInput(String(page));
    strip.current?.querySelector(`[data-p="${page}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [page]);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest("input,textarea")) return;
      if (e.key === "ArrowRight" || e.key === "PageDown") setPage(page + 1);
      if (e.key === "ArrowLeft" || e.key === "PageUp") setPage(page - 1);
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [page, setPage]);

  return (
    <div className="flex min-h-[60vh] flex-col bg-[#e9eaee] lg:min-h-0">
      <div className="flex items-center justify-center gap-2 border-b border-line bg-white/70 px-3 py-2">
        <button className="btn-ghost px-2" onClick={() => setPage(page - 1)} disabled={page <= 1} aria-label={t("Page précédente")}>
          <ChevronLeft className="size-5" />
        </button>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setPage(Number(input) || 1);
          }}
          className="flex items-center gap-1.5 text-sm"
        >
          {t("Page")}
          <input value={input} onChange={(e) => setInput(e.target.value)} className="w-14 rounded-md border border-line px-2 py-1 text-center" aria-label={t("Numéro de page")} />
          {t("sur {pages}", { pages: doc.pages })}
        </form>
        <button className="btn-ghost px-2" onClick={() => setPage(page + 1)} disabled={page >= doc.pages} aria-label={t("Page suivante")}>
          <ChevronRight className="size-5" />
        </button>
      </div>
      <div className="flex min-h-0 flex-1">
        <div ref={strip} className="hidden w-28 shrink-0 overflow-y-auto border-e border-line bg-white/50 p-2 xl:block">
          {Array.from({ length: doc.pages }, (_, i) => i + 1).map((p) => (
            <button key={p} data-p={p} onClick={() => setPage(p)} className={`mb-2 block w-full rounded-md p-1 text-center text-xs ${p === page ? "bg-brand-soft ring-2 ring-brand" : "hover:bg-white"}`}>
              <img src={`/api/documents/${doc.id}/pages/${p}.png?w=200`} loading="lazy" alt={t("Miniature page {p}", { p })} className="mx-auto mb-1 aspect-[1/1.414] w-full bg-white object-contain shadow-sm" />
              {p}
            </button>
          ))}
        </div>
        <div className="min-w-0 flex-1 overflow-auto p-4">
          <img key={page} src={`/api/documents/${doc.id}/pages/${page}.png?w=900`} alt={t("Page {page}", { page })} className="mx-auto w-full max-w-[900px] bg-white shadow-md" />
        </div>
      </div>
    </div>
  );
}

function Chat({ doc, onCite }: { doc: Doc; onCite: (p: number) => void }) {
  const [convs, setConvs] = useState<Conversation[]>([]);
  const [conv, setConv] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [modelLoading, setModelLoading] = useState(false);
  const onModelState = useCallback((a: ActiveModel) => setModelLoading(a.etat === "chargement"), []);
  const [live, setLive] = useState<{ text: string; sources: Source[] } | null>(null);
  const [error, setError] = useState("");
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const loadConvs = useCallback(async () => {
    const list = await api.get<Conversation[]>(`/api/documents/${doc.id}/conversations`);
    setConvs(list);
    return list;
  }, [doc.id]);

  const [pending, setPending] = useState(false);
  const open = useCallback(async (c: Conversation) => {
    const full = await api.get<Conversation>(`/api/conversations/${c.id}`);
    setConv(full);
    setMessages(full.messages ?? []);
    // dernière question sans réponse : la réponse est encore en cours de rédaction (page quittée, bouton Arrêter)
    setPending(full.messages?.[full.messages.length - 1]?.role === "user");
  }, []);
  useEffect(() => {
    if (!pending || busy || !conv) return;
    const timer = setInterval(() => open(conv), 3000);
    return () => clearInterval(timer);
  }, [pending, busy, conv, open]);

  useEffect(() => {
    loadConvs().then((list) => (list.length ? open(list[0]) : null));
  }, [loadConvs, open]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [messages, live]);

  async function ensureConv(): Promise<Conversation> {
    if (conv) return conv;
    const c = await api.post<Conversation>(`/api/documents/${doc.id}/conversations`);
    setConv(c);
    return c;
  }

  async function run(url: string, body: unknown, optimistic?: Message) {
    setBusy(true);
    setError("");
    setLive({ text: "", sources: [] });
    if (optimistic) setMessages((m) => [...m, optimistic]);
    abort.current = new AbortController();
    try {
      await stream(
        url,
        body,
        {
          onSources: (s) => setLive((l) => ({ text: l?.text ?? "", sources: s })),
          onToken: (t) => setLive((l) => ({ text: (l?.text ?? "") + t, sources: l?.sources ?? [] })),
          onFinal: (m) => setMessages((ms) => [...ms, m]),
          onError: (d) => setError(d),
        },
        abort.current.signal,
      );
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
      else setPending(true);
    } finally {
      setLive(null);
      setBusy(false);
      loadConvs();
    }
  }

  async function ask(q: string, mode?: "resume") {
    const question = q.trim();
    if (!question || busy) return;
    setDraft("");
    const c = await ensureConv();
    await run(`/api/conversations/${c.id}/ask`, { question, langue: getLang(), mode }, { id: "tmp" + Date.now(), role: "user", content: question, meta: null, created_at: Date.now() / 1000 });
  }

  async function regenerate() {
    if (!conv || busy) return;
    setMessages((m) => (m[m.length - 1]?.role === "assistant" ? m.slice(0, -1) : m));
    await run(`/api/conversations/${conv.id}/regenerate`, { langue: getLang() });
  }

  async function newConv() {
    abort.current?.abort();
    setConv(null);
    setMessages([]);
  }

  const [askDelete, setAskDelete] = useState(false);
  async function deleteConv() {
    if (!conv) return;
    await api.del(`/api/conversations/${conv.id}`);
    setAskDelete(false);
    const list = await loadConvs();
    if (list.length) open(list[0]);
    else newConv();
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <ConfirmDialog open={askDelete} title={t("Supprimer cette conversation ?")} onCancel={() => setAskDelete(false)} onConfirm={deleteConv}>
        {t("« {titre} » et toutes ses questions et réponses seront supprimées. Le document et ses résumés sont conservés.", { titre: conv?.title ?? t("Conversation") })}
      </ConfirmDialog>
      <div className="flex items-center gap-2 border-b border-line px-3 py-2">
        <select
          className="min-w-0 flex-1 rounded-md border border-line bg-white px-2 py-1.5 text-sm"
          value={conv?.id ?? ""}
          onChange={(e) => {
            const c = convs.find((x) => x.id === e.target.value);
            if (c) open(c);
            else newConv();
          }}
          aria-label={t("Conversation")}
        >
          <option value="">{t("Nouvelle conversation")}</option>
          {convs.map((c) => (
            <option key={c.id} value={c.id}>
              {t(c.title)} · {fmtDate(c.updated_at)}
            </option>
          ))}
        </select>
        <button className="btn-ghost px-2" onClick={newConv} title={t("Nouvelle conversation")} aria-label={t("Nouvelle conversation")}>
          <MessageSquarePlus className="size-4" />
        </button>
        {conv && (
          <>
            <a className="btn-ghost px-2" href={`/api/conversations/${conv.id}/export`} title={t("Exporter (Markdown)")} aria-label={t("Exporter")}>
              <FileDown className="size-4" />
            </a>
            <button className="btn-ghost px-2" onClick={() => setAskDelete(true)} title={t("Supprimer la conversation")} aria-label={t("Supprimer la conversation")}>
              <Trash2 className="size-4" />
            </button>
          </>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
        {messages.length === 0 && !live && (
          <div className="pt-4">
            <p className="mb-3 text-sm text-muted">{t("Posez une question sur ce document. Chaque réponse cite les pages utilisées ; cliquez sur une citation pour afficher la page.")}</p>
            <div className="flex flex-wrap gap-2">
              {[t("Résume-moi ce document"), ...SUGGESTIONS].map((s, i) => (
                <button key={s} onClick={() => ask(s, i === 0 ? "resume" : undefined)} className="rounded-full border border-line px-3 py-1.5 text-start text-sm hover:border-brand hover:bg-brand-soft">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <Bubble key={m.id} m={m} onCite={onCite} canRegenerate={!busy && i === messages.length - 1 && m.role === "assistant"} onRegenerate={regenerate} />
        ))}
        {live && (
          <div className="mb-5">
            {live.sources.length > 0 && <div className="mb-1 text-xs text-muted">{t("Passages consultés : pages")}{" "} {[...new Set(live.sources.map((s) => s.page))].sort((a, b) => a - b).join(", ")}</div>}
            {live.text ? (
              <Markdown text={live.text} onCite={onCite} />
            ) : (
              <div className="flex items-center gap-2 text-sm text-muted">
                <Loader2 className="size-4 animate-spin" /> {" "}{t("Recherche dans le document puis rédaction…")}
              </div>
            )}
          </div>
        )}
        {pending && !live && (
          <div className="mb-4 flex items-center gap-2 text-sm text-muted">
            <Loader2 className="size-4 animate-spin" /> {" "}{t("La réponse se termine en arrière-plan ; elle s'affichera ici et restera dans l'historique.")}
          </div>
        )}
        {error && <p className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
        <div ref={bottom} />
      </div>

      <form
        className="border-t border-line p-3"
        onSubmit={(e) => {
          e.preventDefault();
          ask(draft);
        }}
      >
        <div className="flex items-end gap-2 rounded-xl border border-line bg-white p-2 focus-within:border-brand">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                ask(draft);
              }
            }}
            rows={2}
            maxLength={4000}
            placeholder={t("Votre question sur le document…")}
            className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-1 py-1 text-[15px] outline-none focus-visible:outline-none"
            aria-label={t("Question")}
          />
          {busy ? (
            <button type="button" className="btn-outline" onClick={() => abort.current?.abort()} title={t("Arrêter l'affichage (la réponse sera quand même enregistrée)")}>
              <Square className="size-4" />
            </button>
          ) : (
            <button type="submit" className="btn-primary" disabled={!draft.trim() || modelLoading} title={modelLoading ? t("Modèle en cours de chargement") : t("Envoyer (Entrée)")}>
              <Send className="size-4" />
            </button>
          )}
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
          <ModelPicker onState={onModelState} />
          <p className="text-[11.5px] text-muted">{t("L'IA peut se tromper : vérifiez les pages citées. Rien ne quitte ce poste.")}</p>
        </div>
      </form>
    </div>
  );
}

export function Bubble({ m, onCite, canRegenerate, onRegenerate, docs, onCiteDoc }: {
  m: Message; onCite: (p: number) => void; canRegenerate: boolean; onRegenerate: () => void;
  docs?: Record<string, string>; onCiteDoc?: (label: string, page: number) => void;
}) {
  const [copied, setCopied] = useState(false);
  const [showSources, setShowSources] = useState(false);
  if (m.role === "user")
    return (
      <div className="mb-4 flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-ee-md bg-ink px-4 py-2.5 text-[15px] text-white">{m.content}</div>
      </div>
    );
  const meta = m.meta ?? {};
  const flags = meta.flags ?? [];
  return (
    <div className="mb-6">
      <Markdown text={m.content} onCite={onCite} docs={docs} onCiteDoc={onCiteDoc} />
      {meta.langue_demandee && (
        <Notice icon={<Languages className="size-4" />}>
          {t("Réponse en français : le modèle local ne rédige pas encore de façon fiable en {langue}.", { langue: LANGS.find((l) => l.code === meta.langue_demandee)?.name ?? meta.langue_demandee })}
        </Notice>
      )}
      {meta.mode === "resume" && getLang() !== "fr" && (
        <Notice icon={<Languages className="size-4" />}>{t("Les résumés sont rédigés en français pour l'instant.")}</Notice>
      )}
      {flags.includes("injection_suspectee") && (
        <Notice icon={<ShieldAlert className="size-4" />}>{t("Un passage du document contient une instruction adressée à l'IA. Elle a été traitée comme du texte et ignorée.")}</Notice>
      )}
      {(meta.pages_invalides?.length ?? 0) > 0 && (
        <Notice icon={<AlertTriangle className="size-4" />}>
          {tn(meta.pages_invalides!.length, "Une référence non vérifiable a été retirée de la réponse : {liste}.", "{n} références non vérifiables ont été retirées de la réponse : {liste}.", { liste: meta.pages_invalides!.map((x) => (typeof x === "number" ? `p. ${x}` : x)).join(", ") })}
        </Notice>
      )}
      {(meta.corrections?.length ?? 0) > 0 && (
        <Notice icon={<AlertTriangle className="size-4" />}>
          {tn(meta.corrections!.length, "Contrôle automatique : une référence de page corrigée d'après le texte du document ({liste}).", "Contrôle automatique : {n} références de page corrigées d'après le texte du document ({liste}).", { liste: meta.corrections!.map((c) => `${c.doc ? c.doc + " " : ""}p. ${c.de} → p. ${c.vers}`).join(", ") })}
        </Notice>
      )}
      {(meta.chiffres_non_trouves?.length ?? 0) > 0 && (
        <Notice icon={<AlertTriangle className="size-4" />}>
          {meta.multi
            ? t("Ces nombres n'apparaissent pas tels quels dans les documents (calcul ou erreur possible du modèle) : {liste}.", { liste: meta.chiffres_non_trouves!.join(", ") })
            : t("Ces nombres n'apparaissent pas tels quels dans le document (calcul ou erreur possible du modèle) : {liste}.", { liste: meta.chiffres_non_trouves!.join(", ") })}
        </Notice>
      )}
      {flags.includes("sans_citation") && <Notice icon={<AlertTriangle className="size-4" />}>{t("Cette réponse ne cite aucune page : vérifiez-la dans le document.")}</Notice>}
      <div className="mt-2 flex flex-wrap items-center gap-1 text-xs text-muted">
        <button
          className="btn-ghost px-2 py-1 text-xs"
          onClick={() =>
            navigator.clipboard.writeText(m.content).then(() => {
              setCopied(true);
              setTimeout(() => setCopied(false), 1500);
            })
          }
        >
          {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />} {copied ? t("Copié") : t("Copier")}
        </button>
        {canRegenerate && (
          <button className="btn-ghost px-2 py-1 text-xs" onClick={onRegenerate}>
            <RefreshCw className="size-3.5" /> {" "}{t("Régénérer")}
          </button>
        )}
        {(meta.sources?.length ?? 0) > 0 && (
          <button className="btn-ghost px-2 py-1 text-xs" onClick={() => setShowSources(!showSources)} aria-expanded={showSources}>
            {showSources ? t("Masquer les passages consultés ({n})", { n: meta.sources!.length }) : t("Voir les passages consultés ({n})", { n: meta.sources!.length })}
          </button>
        )}
        {(meta.duree_s !== undefined || meta.modele) && (
          <span className="ms-auto" title={meta.fournisseur ? t("Fournisseur : {fournisseur}", { fournisseur: meta.fournisseur }) : undefined}>
            {[meta.modele, meta.duree_s !== undefined ? `${meta.duree_s.toLocaleString(localeTag())} s` : null].filter(Boolean).join(" · ")}
          </span>
        )}
      </div>
      {showSources && (
        <ul className="mt-2 space-y-2">
          {meta.sources!.map((s, i) => (
            <li key={i} className="rounded-lg border border-line bg-canvas p-2.5 text-[13px]">
              <button className="mb-1 font-semibold text-brand-dark hover:underline"
                onClick={() => (s.doc && onCiteDoc ? onCiteDoc(s.doc, s.page) : onCite(s.page))}>
                {s.doc && <span className="me-1.5 rounded px-1.5 py-px text-[11.5px] text-white" style={{ background: tabVar(s.doc) }}>{s.doc}</span>}
                {s.doc && docs?.[s.doc] ? `${shortName(docs[s.doc], 30)} · ` : ""}{t("Page {page}", { page: s.page })}
                {s.section ? ` · ${s.section}` : ""}
              </button>
              <div className="line-clamp-4 text-muted">{s.extrait}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function Notice({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return <div className="mt-2 flex gap-2 rounded-lg bg-amber-50 px-3 py-2 text-[13px] text-amber-900">{icon}<span>{children}</span></div>;
}

function Summaries({ doc, onCite }: { doc: Doc; onCite: (p: number) => void }) {
  const [items, setItems] = useState<SummaryItem[]>([]);
  const [sel, setSel] = useState("fiche");
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(() => api.get<SummaryItem[]>(`/api/documents/${doc.id}/summaries`).then(setItems), [doc.id]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!items.some((i) => i.job && i.job.status !== "erreur")) return;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [items, load]);

  const cur = items.find((i) => i.kind === sel);
  async function make(force = false) {
    setError("");
    await api.post(`/api/documents/${doc.id}/summaries`, { kind: sel, force }).catch((e) => setError(e.message));
    load();
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap gap-1.5 border-b border-line p-3">
        {items.map((i) => (
          <button
            key={i.kind}
            onClick={() => setSel(i.kind)}
            className={`rounded-full px-3 py-1.5 text-sm font-medium ${sel === i.kind ? "bg-ink text-white" : "border border-line hover:bg-canvas"}`}
          >
            {i.label}
            {i.summary && sel !== i.kind && <span className="ms-1.5 inline-block size-1.5 rounded-full bg-emerald-500 align-middle" />}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {error && <p className="mb-3 text-sm text-red-800">{error}</p>}
        {!cur ? null : cur.job && cur.job.status !== "erreur" ? (
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-semibold">
              <Loader2 className="size-4 animate-spin text-brand" /> {cur.job.status === "en_attente" ? t("En file d'attente") : t("Rédaction en cours")}
            </div>
            <Progress value={cur.job.progress} />
            <p className="mt-2 text-xs text-muted">{tb(cur.job.message) || ""} {" "}{t("· les documents longs sont lus par groupes de pages.")}</p>
          </div>
        ) : cur.summary ? (
          <div>
            <Markdown text={cur.summary.content} onCite={onCite} />
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3 text-xs text-muted">
              <button
                className="btn-ghost px-2 py-1 text-xs"
                onClick={() => navigator.clipboard.writeText(cur.summary!.content).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); })}
              >
                {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />} {copied ? t("Copié") : t("Copier")}
              </button>
              <button className="btn-ghost px-2 py-1 text-xs" onClick={() => make(true)}>
                <RefreshCw className="size-3.5" /> {" "}{t("Régénérer")}
              </button>
              <span className="ms-auto">
                {fmtDate(cur.summary.created_at)} · {cur.summary.duration_s} s
              </span>
            </div>
          </div>
        ) : (
          <div className="pt-2">
            {cur.job?.status === "erreur" && <p className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">{t("Échec : {message}", { message: tb(cur.job.message) })}</p>}
            <p className="mb-2 text-sm text-muted">{SUMMARY_HELP[cur.kind] ?? ""}</p>
            <p className="mb-4 text-sm text-muted">{t("Ce résumé n'a pas encore été rédigé. Il sera produit localement à partir de tout le document, avec les pages sources.")}</p>
            <button className="btn-primary" onClick={() => make(false)}>
              <Sparkles className="size-4" /> {" "}{t("Rédiger : {label}", { label: cur.label.toLowerCase() })}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function Infos({ doc }: { doc: Doc }) {
  const rows: [string, string][] = [
    [t("Nom"), doc.name],
    [t("Pages"), String(doc.pages)],
    [t("Taille"), fmtSize(doc.size)],
    [t("Importé le"), fmtDate(doc.created_at)],
    [t("Pages avec texte"), doc.text_pages === null ? t("Non analysé") : t("{text_pages} sur {pages}", { text_pages: doc.text_pages, pages: doc.pages })],
  ];
  return (
    <div className="p-4">
      <dl className="grid grid-cols-[minmax(0,140px)_minmax(0,1fr)] gap-x-3 gap-y-2 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted">{k}</dt>
            <dd className="break-words font-medium">{v}</dd>
          </div>
        ))}
      </dl>
      {doc.message && <p className="mt-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{tb(doc.message)}</p>}
      <a className="btn-outline mt-5" href={`/api/documents/${doc.id}/file`}>
        <Download className="size-4" /> {" "}{t("Télécharger l'original")}
      </a>
    </div>
  );
}
