import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import {
  AlertTriangle, ChevronLeft, ChevronRight, ExternalLink, FileDown, Files, Loader2, MessageSquarePlus, Plus, Search, Send,
  Square, Trash2, X,
} from "lucide-react";
import { api, fmtDate, stream, type ActiveModel, type Conversation, type ConvDoc, type Doc, type Message, type Source } from "../api";
import { go } from "../App";
import ModelPicker from "../components/ModelPicker";
import Markdown from "../components/Markdown";
import { ConfirmDialog } from "../components/ui";
import { shortName, tabVar } from "../lib/tabs";
import { Bubble, Notice } from "./DocumentView";

const MAX_DOCS = 20;

const SUGGESTIONS = [
  "Compare les montants entre ces documents.",
  "Quelles dates importantes apparaissent dans chacun ?",
  "Y a-t-il des contradictions entre ces documents ?",
  "Quelles obligations s'imposent à moi, document par document ?",
];

/** Un document choisi, avant ou après la création de la conversation. */
type Picked = { id: string; name: string; label: string; pages: number };

function interrogeable(d: { status: string; indexed?: number; texte_pret?: number }) {
  return d.status === "pret" || !!d.indexed || !!d.texte_pret;
}

/**
 * Assistant multi-documents : une conversation porte sur plusieurs documents à la fois. Chaque document a une
 * étiquette stable (D1, D2…) et une couleur d'onglet ; les réponses citent « D2 · p. 4 » et un clic affiche la page.
 */
export default function Assistant({ id, arg }: { id?: string; arg?: string }) {
  const [convs, setConvs] = useState<Conversation[]>([]);
  const [conv, setConv] = useState<Conversation | null>(null);
  const [picked, setPicked] = useState<Picked[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(false);
  const [live, setLive] = useState<{ text: string; sources: Source[] } | null>(null);
  const [error, setError] = useState("");
  const [picker, setPicker] = useState(false);
  const [preview, setPreview] = useState<{ label: string; page: number } | null>(null);
  const [askDelete, setAskDelete] = useState(false);
  const [modelLoading, setModelLoading] = useState(false);
  const onModelState = useCallback((a: ActiveModel) => setModelLoading(a.etat === "chargement"), []);
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const loadConvs = useCallback(() => api.get<Conversation[]>("/api/conversations").then((l) => (setConvs(l), l)), []);

  const fromConv = (c: Conversation): Picked[] =>
    (c.documents ?? []).map((d: ConvDoc) => ({ id: d.id, name: d.name, label: d.label, pages: d.pages }));

  const open = useCallback(async (cid: string) => {
    try {
      const full = await api.get<Conversation>(`/api/conversations/${cid}`);
      setConv(full);
      setPicked(fromConv(full));
      setMessages(full.messages ?? []);
      setPending(full.messages?.[full.messages.length - 1]?.role === "user");
      setError("");
    } catch (e) {
      setError((e as Error).message);
      go("/assistant");
    }
  }, []);

  // route : #/assistant, #/assistant/<conversation>, #/assistant/nouveau/<id1,id2…>
  useEffect(() => {
    loadConvs();
    if (id === "nouveau") {
      abort.current?.abort();
      setConv(null);
      setMessages([]);
      setPreview(null);
      const ids = (arg ?? "").split(",").filter(Boolean);
      if (!ids.length) {
        setPicked([]);
        return;
      }
      api.get<Doc[]>("/api/documents").then((all) => {
        const chosen = ids.map((i) => all.find((d) => d.id === i)).filter(Boolean) as Doc[];
        setPicked(chosen.slice(0, MAX_DOCS).map((d, n) => ({ id: d.id, name: d.name, label: `D${n + 1}`, pages: d.pages })));
      });
    } else if (id) {
      open(id);
    } else {
      loadConvs().then((l) => (l.length ? go(`/assistant/${l[0].id}`) : go("/assistant/nouveau")));
    }
  }, [id, arg, loadConvs, open]);

  useEffect(() => {
    if (!pending || busy || !conv) return;
    const t = setInterval(() => open(conv.id), 3000);
    return () => clearInterval(t);
  }, [pending, busy, conv, open]);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [messages, live]);

  const names = useMemo(() => Object.fromEntries(picked.map((p) => [p.label, p.name])), [picked]);
  const byLabel = useMemo(() => Object.fromEntries(picked.map((p) => [p.label, p])), [picked]);

  async function applyDocs(next: string[]) {
    setPicker(false);
    if (!conv) {
      // conversation pas encore créée : étiquettes provisoires dans l'ordre du choix
      const all = await api.get<Doc[]>("/api/documents");
      setPicked(next.map((i, n) => {
        const d = all.find((x) => x.id === i)!;
        return { id: d.id, name: d.name, label: `D${n + 1}`, pages: d.pages };
      }));
      return;
    }
    try {
      const c = await api.put<Conversation>(`/api/conversations/${conv.id}/documents`, { doc_ids: next });
      setConv(c);
      setPicked(fromConv(c));
      loadConvs();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function ask(q: string) {
    const question = q.trim();
    if (!question || busy || !picked.length) return;
    setDraft("");
    setError("");
    let c = conv;
    if (!c) {
      try {
        c = await api.post<Conversation>("/api/conversations", { doc_ids: picked.map((p) => p.id) });
      } catch (e) {
        setError((e as Error).message);
        return;
      }
      setConv(c);
      setPicked(fromConv(c));
      window.history.replaceState(null, "", `#/assistant/${c.id}`);
    }
    setBusy(true);
    setLive({ text: "", sources: [] });
    setMessages((m) => [...m, { id: "tmp" + Date.now(), role: "user", content: question, meta: null, created_at: Date.now() / 1000 }]);
    abort.current = new AbortController();
    try {
      await stream(
        `/api/conversations/${c.id}/ask`,
        { question },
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

  async function regenerate() {
    if (!conv || busy) return;
    setMessages((m) => (m[m.length - 1]?.role === "assistant" ? m.slice(0, -1) : m));
    setBusy(true);
    setLive({ text: "", sources: [] });
    abort.current = new AbortController();
    try {
      await stream(`/api/conversations/${conv.id}/regenerate`, {}, {
        onSources: (s) => setLive((l) => ({ text: l?.text ?? "", sources: s })),
        onToken: (t) => setLive((l) => ({ text: (l?.text ?? "") + t, sources: l?.sources ?? [] })),
        onFinal: (m) => setMessages((ms) => [...ms, m]),
        onError: (d) => setError(d),
      }, abort.current.signal);
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
    } finally {
      setLive(null);
      setBusy(false);
    }
  }

  async function deleteConv() {
    if (!conv) return;
    await api.del(`/api/conversations/${conv.id}`);
    setAskDelete(false);
    const l = await loadConvs();
    go(l.length ? `/assistant/${l[0].id}` : "/assistant/nouveau");
  }

  const onCiteDoc = (label: string, page: number) => byLabel[label] && setPreview({ label, page });
  const lastSources = live?.sources ?? [];

  return (
    <div className="flex h-full min-h-0">
      {/* Conversations */}
      <aside className={`hidden w-72 shrink-0 flex-col border-r border-line bg-white ${preview ? "2xl:flex" : "xl:flex"}`} aria-label="Conversations multi-documents">
        <div className="px-4 pb-3 pt-6">
          <h1 className="text-[22px] font-bold leading-tight">Croiser des documents</h1>
          <p className="mt-1 text-[13px] leading-snug text-muted">Une question, plusieurs documents. Chaque réponse dit de quel document et de quelle page vient l'information.</p>
          <a href="#/assistant/nouveau" className="btn-primary mt-4 w-full">
            <MessageSquarePlus className="size-4" /> Nouvelle conversation
          </a>
        </div>
        <ul className="min-h-0 flex-1 overflow-y-auto px-2 pb-4">
          {convs.length === 0 && <li className="px-3 py-6 text-center text-[13px] text-muted">Vos conversations sur plusieurs documents apparaîtront ici.</li>}
          {convs.map((c) => (
            <li key={c.id}>
              <a
                href={`#/assistant/${c.id}`}
                className={`block rounded-xl px-3 py-2.5 ${conv?.id === c.id ? "bg-brand-soft" : "hover:bg-canvas"}`}
                aria-current={conv?.id === c.id ? "page" : undefined}
              >
                <div className="truncate text-[14px] font-semibold">{c.title}</div>
                <div className="mt-1.5 flex items-center gap-1">
                  {(c.documents ?? []).slice(0, 8).map((d) => (
                    <span key={d.id} title={`${d.label} : ${d.name}`} className="h-1.5 w-4 rounded-full" style={{ background: tabVar(d.label) }} />
                  ))}
                  <span className="ml-1 text-[11.5px] text-muted">
                    {(c.documents ?? []).length} doc. · {fmtDate(c.updated_at)}
                  </span>
                </div>
              </a>
            </li>
          ))}
        </ul>
      </aside>

      {/* Conversation courante */}
      <section className="flex min-w-0 flex-1 flex-col bg-canvas">
        <div className="flex items-end gap-1 overflow-x-auto px-4 pt-4 sm:px-6" role="list" aria-label="Documents interrogés">
          {picked.map((p) => (
            <div key={p.id} role="listitem" className="doc-tab shrink-0" style={{ background: tabVar(p.label) }} title={p.name}>
              <span className="font-bold opacity-80">{p.label}</span>
              <span className="max-w-[14rem] truncate">{shortName(p.name)}</span>
              <button
                className="-mr-1 rounded p-0.5 hover:bg-white/20 disabled:opacity-40"
                onClick={() => applyDocs(picked.filter((x) => x.id !== p.id).map((x) => x.id))}
                disabled={busy || (conv !== null && picked.length === 1)}
                aria-label={`Retirer ${p.name}`}
                title={conv !== null && picked.length === 1 ? "Une conversation garde au moins un document" : "Retirer de la conversation"}
              >
                <X className="size-3.5" />
              </button>
            </div>
          ))}
          <button
            onClick={() => setPicker(true)}
            disabled={busy || picked.length >= MAX_DOCS}
            className="flex shrink-0 items-center gap-1.5 rounded-t-[9px] border border-b-0 border-dashed border-ink/25 px-3 py-[5px] text-[12.5px] font-semibold text-ink-soft hover:border-ink/50 hover:bg-white disabled:opacity-50"
          >
            <Plus className="size-3.5" /> {picked.length ? "Ajouter" : "Choisir les documents"}
          </button>
          <div className="ml-auto flex shrink-0 items-center gap-1 pb-1">
            <a href="#/assistant/nouveau" className={`btn-ghost px-2 ${preview ? "2xl:hidden" : "xl:hidden"}`} title="Nouvelle conversation" aria-label="Nouvelle conversation">
              <MessageSquarePlus className="size-4" />
            </a>
            {conv && (
              <>
                <a className="btn-ghost px-2" href={`/api/conversations/${conv.id}/export`} title="Exporter (Markdown)" aria-label="Exporter">
                  <FileDown className="size-4" />
                </a>
                <button className="btn-ghost px-2" onClick={() => setAskDelete(true)} title="Supprimer la conversation" aria-label="Supprimer la conversation">
                  <Trash2 className="size-4" />
                </button>
              </>
            )}
          </div>
        </div>

        <div
          className="mx-4 flex min-h-0 flex-1 flex-col rounded-b-2xl rounded-tr-2xl border-t-[3px] bg-white shadow-card sm:mx-6"
          style={{ borderTopColor: picked.length ? tabVar(picked[0].label) : "var(--color-line)" }}
        >
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-8">
            {picked.length === 0 && <Welcome onPick={() => setPicker(true)} />}
            {picked.length > 0 && messages.length === 0 && !live && (
              <div className="pt-2">
                <p className="max-w-xl text-[15px] text-muted">
                  {picked.length === 1
                    ? "Ajoutez au moins un autre document pour les croiser, ou posez déjà votre question."
                    : `Vos questions porteront sur ces ${picked.length} documents à la fois. Les citations indiquent le document et la page.`}
                </p>
                <div className="mt-4 flex flex-wrap gap-2">
                  {["Résume-moi l'ensemble de ces documents", ...SUGGESTIONS].map((s) => (
                    <button key={s} onClick={() => ask(s)} className="rounded-full border border-line bg-white px-3 py-1.5 text-left text-sm hover:border-brand hover:bg-brand-soft">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={m.id}>
                <Bubble
                  m={m}
                  docs={names}
                  onCiteDoc={onCiteDoc}
                  onCite={() => {}}
                  canRegenerate={!busy && i === messages.length - 1 && m.role === "assistant"}
                  onRegenerate={regenerate}
                />
                {m.role === "assistant" && (m.meta?.documents_en_attente?.length ?? 0) > 0 && (
                  <div className="-mt-4 mb-6">
                    <Notice icon={<AlertTriangle className="size-4" />}>
                      Pas encore lisible{m.meta!.documents_en_attente!.length > 1 ? "s" : ""}, donc non consulté{m.meta!.documents_en_attente!.length > 1 ? "s" : ""} :{" "}
                      {m.meta!.documents_en_attente!.map((l) => names[l] ?? l).join(", ")}. Reposez la question une fois l'analyse avancée.
                    </Notice>
                  </div>
                )}
              </div>
            ))}
            {live && (
              <div className="mb-5">
                {lastSources.length > 0 && (
                  <div className="mb-2 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                    Passages consultés :
                    {[...new Set(lastSources.map((s) => s.doc ?? ""))].filter(Boolean).map((l) => (
                      <span key={l} className="rounded px-1.5 py-px font-semibold text-white" style={{ background: tabVar(l) }}>
                        {l} · {lastSources.filter((s) => s.doc === l).length}
                      </span>
                    ))}
                  </div>
                )}
                {live.text ? (
                  <Markdown text={live.text} docs={names} onCiteDoc={onCiteDoc} />
                ) : (
                  <div className="flex items-center gap-2 text-sm text-muted">
                    <Loader2 className="size-4 animate-spin" /> Recherche dans les {picked.length} documents, puis rédaction…
                  </div>
                )}
              </div>
            )}
            {pending && !live && (
              <div className="mb-4 flex items-center gap-2 text-sm text-muted">
                <Loader2 className="size-4 animate-spin" /> La réponse se termine en arrière-plan ; elle s'affichera ici.
              </div>
            )}
            {error && <p className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
            <div ref={bottom} />
          </div>

          <form
            className="border-t border-line p-3 sm:px-5"
            onSubmit={(e) => {
              e.preventDefault();
              ask(draft);
            }}
          >
            <div className="flex items-end gap-2 rounded-xl border border-line bg-white p-2 focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/15">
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
                disabled={!picked.length}
                placeholder={picked.length ? `Votre question sur ${picked.length > 1 ? `ces ${picked.length} documents` : "ce document"}…` : "Choisissez d'abord les documents à interroger"}
                className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-1 py-1 text-[15px] outline-none focus-visible:outline-none"
                aria-label="Question"
              />
              {busy ? (
                <button type="button" className="btn-outline" onClick={() => abort.current?.abort()} title="Arrêter l'affichage (la réponse sera quand même enregistrée)">
                  <Square className="size-4" />
                </button>
              ) : (
                <button type="submit" className="btn-primary" disabled={!draft.trim() || !picked.length || modelLoading} title={modelLoading ? "Modèle en cours de chargement" : "Envoyer (Entrée)"}>
                  <Send className="size-4" />
                </button>
              )}
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
              <ModelPicker onState={onModelState} />
              <p className="text-[11.5px] text-muted">L'IA peut se tromper : cliquez sur les citations pour vérifier. Rien ne quitte ce poste.</p>
            </div>
          </form>
        </div>
        <div className="h-4 shrink-0 sm:h-6" />
      </section>

      {preview && byLabel[preview.label] && (
        <PagePreview
          doc={byLabel[preview.label]}
          page={preview.page}
          onPage={(page) => setPreview({ ...preview, page })}
          onClose={() => setPreview(null)}
        />
      )}

      {picker && <DocPicker initial={picked.map((p) => p.id)} fixed={conv ? Object.fromEntries(picked.map((p) => [p.id, p.label])) : {}} onCancel={() => setPicker(false)} onApply={applyDocs} />}
      <ConfirmDialog open={askDelete} title="Supprimer cette conversation ?" onCancel={() => setAskDelete(false)} onConfirm={deleteConv}>
        « {conv?.title ?? "Conversation"} » et toutes ses questions et réponses seront supprimées. Les documents sont conservés.
      </ConfirmDialog>
    </div>
  );
}

function Welcome({ onPick }: { onPick: () => void }) {
  return (
    <div className="mx-auto flex max-w-lg flex-col items-center py-10 text-center">
      <div className="relative mb-6 h-24 w-40" aria-hidden>
        {[3, 2, 1].map((n, i) => (
          <div key={n} className="absolute bottom-0 h-20 w-28 rounded-t-lg rounded-br-lg border border-line bg-white shadow-card"
            style={{ left: `${i * 22}px`, bottom: `${i * 6}px` }}>
            <div className="absolute -top-3 left-2 h-3 w-10 rounded-t-md" style={{ background: tabVar(`D${n}`) }} />
            <div className="mx-3 mt-4 h-1.5 rounded bg-line" />
            <div className="mx-3 mt-2 h-1.5 w-2/3 rounded bg-line" />
          </div>
        ))}
      </div>
      <h2 className="text-[20px] font-bold">Croisez plusieurs documents en une question</h2>
      <p className="mt-2 text-[15px] text-muted">
        Par exemple le procès-verbal d'assemblée, le devis et le contrat d'assurance d'un appartement : « Quels travaux sont prévus et qui les paie ? »
        DocVault cherche dans chacun et cite le document et la page.
      </p>
      <button className="btn-primary mt-5" onClick={onPick}>
        <Files className="size-4" /> Choisir les documents
      </button>
    </div>
  );
}

function DocPicker({ initial, fixed, onCancel, onApply }: {
  initial: string[]; fixed: Record<string, string>; onCancel: () => void; onApply: (ids: string[]) => void;
}) {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [sel, setSel] = useState<string[]>(initial);
  const [q, setQ] = useState("");
  useEffect(() => {
    api.get<Doc[]>("/api/documents").then(setDocs).catch(() => setDocs([]));
  }, []);
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onCancel();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onCancel]);
  const shown = (docs ?? []).filter((d) => d.name.toLowerCase().includes(q.toLowerCase()));
  // étiquette affichée : celle déjà attribuée dans la conversation, sinon la suivante libre
  const base = Math.max(0, ...Object.values(fixed).map((l) => Number(l.slice(1))));
  const labelOf = (did: string) => fixed[did] ?? `D${base + sel.filter((x) => !fixed[x]).indexOf(did) + 1}`;
  const toggle = (did: string) => setSel((s) => (s.includes(did) ? s.filter((x) => x !== did) : s.length < MAX_DOCS ? [...s, did] : s));

  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-ink/40 p-4" onMouseDown={(e) => e.target === e.currentTarget && onCancel()}>
      <div role="dialog" aria-modal aria-labelledby="picker-title" className="flex max-h-[85vh] w-full max-w-xl flex-col rounded-2xl bg-white shadow-pop">
        <div className="px-5 pb-3 pt-5">
          <h2 id="picker-title" className="text-lg font-bold">Documents à interroger ensemble</h2>
          <p className="text-[13px] text-muted">Jusqu'à {MAX_DOCS} documents. Chaque document garde son étiquette (D1, D2…) pendant toute la conversation.</p>
          <label className="mt-3 flex items-center gap-2 rounded-lg border border-line px-3 focus-within:border-brand">
            <Search className="size-4 text-muted" />
            <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filtrer par nom" aria-label="Filtrer par nom" className="w-full bg-transparent py-2 text-[15px] outline-none" />
          </label>
        </div>
        <ul className="min-h-0 flex-1 overflow-y-auto border-y border-line px-2 py-2">
          {docs === null && <li className="p-4 text-center text-sm text-muted"><Loader2 className="inline size-4 animate-spin" /></li>}
          {docs && shown.length === 0 && (
            <li className="p-6 text-center text-sm text-muted">
              {docs.length ? "Aucun document ne correspond." : <>Aucun document importé. <a className="font-semibold text-brand" href="#/documents">Importer des PDF</a></>}
            </li>
          )}
          {shown.map((d) => {
            const ok = interrogeable(d);
            const pos = sel.indexOf(d.id);
            return (
              <li key={d.id}>
                <label className={`flex items-center gap-3 rounded-xl px-3 py-2.5 ${ok ? "cursor-pointer hover:bg-canvas" : "opacity-55"}`}>
                  <input type="checkbox" className="size-4 accent-[var(--color-brand)]" checked={pos >= 0} disabled={!ok && pos < 0} onChange={() => toggle(d.id)} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{d.name}</span>
                    <span className="text-xs text-muted">{d.pages} pages · {ok ? `importé le ${fmtDate(d.created_at)}` : "pas encore analysé"}</span>
                  </span>
                  {pos >= 0 && (
                    <span className="rounded-md px-1.5 py-0.5 text-[11.5px] font-bold text-white" style={{ background: tabVar(labelOf(d.id)) }}>
                      {labelOf(d.id)}
                    </span>
                  )}
                </label>
              </li>
            );
          })}
        </ul>
        <div className="flex items-center gap-2 px-5 py-3.5">
          <span className="text-sm text-muted">{sel.length} sélectionné{sel.length > 1 ? "s" : ""}</span>
          <button className="btn-ghost ml-auto" onClick={onCancel}>Annuler</button>
          <button className="btn-primary" disabled={!sel.length} onClick={() => onApply(sel)}>Valider la sélection</button>
        </div>
      </div>
    </div>
  );
}

function PagePreview({ doc, page, onPage, onClose }: { doc: Picked; page: number; onPage: (p: number) => void; onClose: () => void }) {
  return (
    <aside
      className="fixed inset-y-0 right-0 z-30 flex w-full max-w-[440px] flex-col border-l border-line bg-white shadow-pop lg:static lg:z-auto lg:shadow-none"
      aria-label="Page citée"
      style={{ "--tab": tabVar(doc.label) } as CSSProperties}
    >
      <div className="flex items-start gap-3 border-b border-line px-4 py-3" style={{ boxShadow: "inset 0 3px 0 var(--tab)" }}>
        <span className="mt-0.5 rounded-md px-1.5 py-0.5 text-[12px] font-bold text-white" style={{ background: "var(--tab)" }}>{doc.label}</span>
        <div className="min-w-0 flex-1">
          <div className="truncate font-semibold" title={doc.name}>{doc.name}</div>
          <div className="text-xs text-muted">Page {page} sur {doc.pages}</div>
        </div>
        <button className="btn-ghost p-1.5" onClick={onClose} aria-label="Fermer l'aperçu"><X className="size-4" /></button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto bg-canvas p-4">
        <img key={`${doc.id}-${page}`} src={`/api/documents/${doc.id}/pages/${page}.png?w=900`} alt={`${doc.name}, page ${page}`} className="mx-auto w-full bg-white shadow-md" />
      </div>
      <div className="flex items-center gap-2 border-t border-line px-4 py-3">
        <button className="btn-outline px-2" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-label="Page précédente"><ChevronLeft className="size-4" /></button>
        <button className="btn-outline px-2" disabled={page >= doc.pages} onClick={() => onPage(page + 1)} aria-label="Page suivante"><ChevronRight className="size-4" /></button>
        <a className="btn-ghost ml-auto" href={`#/document/${doc.id}`}><ExternalLink className="size-4" /> Ouvrir le document</a>
      </div>
    </aside>
  );
}
