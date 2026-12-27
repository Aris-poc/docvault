import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowLeft, ArrowUpRight, ChevronLeft, ChevronRight, Circle, Crop, Download, EyeOff, FilePlus2, Highlighter, ImagePlus,
  Loader2, MessageSquare, Minus, MousePointer2, PenLine, Save, Square, Strikethrough, Trash2, Type, Underline, Undo2, X, CheckCircle2,
} from "lucide-react";
import { api, type Doc, type Job } from "../api";
import { go } from "../App";
import SignaturePad from "../components/SignaturePad";
import { PageHeader } from "../components/ui";
import { t } from "../i18n";
import { tj } from "../i18n/rich";
import { tb } from "../i18n/server";

type Tool = "select" | "text" | "rect" | "ellipse" | "line" | "arrow" | "highlight" | "underline" | "strike" | "whiteout" | "comment" | "crop";
type El = {
  id: string; page: number; type: Exclude<Tool, "select" | "crop"> | "image";
  x?: number; y?: number; w?: number; h?: number; x1?: number; y1?: number; x2?: number; y2?: number;
  text?: string; size?: number; bold?: boolean; color?: string; stroke?: string; fill?: string | null; width?: number; opacity?: number; data?: string;
};
type PageInfo = { w: number; h: number };

const TOOLS: { id: Tool; label: string; icon: typeof Type }[] = [
  { id: "select", label: t("Sélectionner / déplacer"), icon: MousePointer2 },
  { id: "text", label: t("Texte"), icon: Type },
  { id: "rect", label: t("Rectangle"), icon: Square },
  { id: "ellipse", label: t("Ellipse"), icon: Circle },
  { id: "line", label: t("Ligne"), icon: Minus },
  { id: "arrow", label: t("Flèche"), icon: ArrowUpRight },
  { id: "highlight", label: t("Surligner"), icon: Highlighter },
  { id: "underline", label: t("Souligner"), icon: Underline },
  { id: "strike", label: t("Barrer"), icon: Strikethrough },
  { id: "whiteout", label: t("Masquer (blanc)"), icon: EyeOff },
  { id: "comment", label: t("Commentaire"), icon: MessageSquare },
  { id: "crop", label: t("Recadrer"), icon: Crop },
];
const BOX = new Set(["rect", "ellipse", "highlight", "underline", "strike", "whiteout", "image"]);
const DEFAULT_COLOR: Record<string, string> = { text: "#111111", rect: "#c8102e", ellipse: "#c8102e", line: "#c8102e", arrow: "#c8102e", highlight: "#ffe14d", underline: "#1f6feb", strike: "#c8102e", comment: "#f5c400" };
const uid = () => Math.random().toString(36).slice(2, 10);
const clamp = (v: number) => Math.max(0, Math.min(1, v));

export default function Editor({ id }: { id?: string }) {
  const [docs, setDocs] = useState<Doc[]>([]);
  useEffect(() => {
    if (!id) api.get<Doc[]>("/api/documents").then((d) => setDocs(d.filter((x) => x.pages > 0)));
  }, [id]);
  if (!id)
    return (
      <div className="mx-auto max-w-4xl px-5 py-8 lg:px-10">
        <PageHeader title={t("Éditeur PDF")} subtitle={t("Choisissez le document à modifier. Une copie modifiée sera créée ; l'original reste intact.")} />
        <ul className="card">
          {docs.map((d) => (
            <li key={d.id} className="border-b border-line last:border-0">
              <a href={`#/editeur/${d.id}`} className="flex items-center justify-between px-4 py-3 hover:bg-canvas">
                <span className="truncate">{d.name}</span>
                <span className="text-xs text-muted">{d.pages} p.</span>
              </a>
            </li>
          ))}
          {docs.length === 0 && <li className="px-4 py-8 text-center text-sm text-muted">{t("Aucun document. Importez un PDF depuis « Mes documents ».")}</li>}
        </ul>
      </div>
    );
  return <EditorView key={id} id={id} />;
}

function EditorView({ id }: { id: string }) {
  const [doc, setDoc] = useState<Doc | null>(null);
  const [pages, setPages] = useState<PageInfo[]>([]);
  const [page, setPage] = useState(1);
  const [tool, setTool] = useState<Tool>("select");
  const [els, setEls] = useState<El[]>([]);
  const [history, setHistory] = useState<El[][]>([]);
  const [sel, setSel] = useState<string | null>(null);
  const [crop, setCrop] = useState<{ page: number; x: number; y: number; w: number; h: number; all: boolean } | null>(null);
  const [pn, setPn] = useState({ on: false, format: t("Page {page} sur {total}"), position: "bas-centre", size: 10, start: 1 });
  const [hf, setHf] = useState({ on: false, header: "", footer: "", align: "centre", size: 9 });
  const [panel, setPanel] = useState<"element" | "document">("element");
  const [sigOpen, setSigOpen] = useState(false);
  const [sig, setSig] = useState<string | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [opId, setOpId] = useState("");
  const [added, setAdded] = useState<string | null>(null);
  const [error, setError] = useState("");
  const overlay = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  const action = useRef<{ kind: "draw" | "move" | "resize"; id: string; sx: number; sy: number; orig: El } | null>(null);
  const imgInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.get<Doc>(`/api/documents/${id}`).then(setDoc).catch((e) => setError(e.message));
    api.get<PageInfo[]>(`/api/documents/${id}/pages-info`).then(setPages).catch((e) => setError(e.message));
  }, [id]);
  const info = pages[page - 1];

  // échelle écran : pixels par point PDF (pour afficher les tailles de texte et d'épaisseur fidèlement)
  useEffect(() => {
    const o = overlay.current;
    if (!o || !info) return;
    const ro = new ResizeObserver(() => setScale(o.clientWidth / info.w));
    ro.observe(o);
    return () => ro.disconnect();
  }, [info]);

  const commit = useCallback((next: El[] | ((e: El[]) => El[])) => {
    setEls((cur) => {
      setHistory((h) => [...h.slice(-50), cur]);
      return typeof next === "function" ? next(cur) : next;
    });
  }, []);
  const undo = () =>
    setHistory((h) => {
      if (!h.length) return h;
      setEls(h[h.length - 1]);
      setSel(null);
      return h.slice(0, -1);
    });
  const update = (eid: string, patch: Partial<El>) => setEls((cur) => cur.map((e) => (e.id === eid ? { ...e, ...patch } : e)));
  const selected = els.find((e) => e.id === sel) ?? null;

  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.closest("input,textarea,select")) return;
      if ((e.key === "Delete" || e.key === "Backspace") && sel) {
        commit((c) => c.filter((x) => x.id !== sel));
        setSel(null);
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") undo();
      if (e.key === "Escape") setTool("select");
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  });

  const point = (e: React.PointerEvent) => {
    const r = overlay.current!.getBoundingClientRect();
    return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)];
  };

  function onDown(e: React.PointerEvent) {
    if (e.button !== 0 || !info) return;
    const [x, y] = point(e);
    if (tool === "select") {
      setSel(null);
      return;
    }
    overlay.current!.setPointerCapture(e.pointerId);
    if (tool === "text") {
      const el: El = { id: uid(), page, type: "text", x, y, text: t("Votre texte"), size: 14, color: DEFAULT_COLOR.text, bold: false, opacity: 1 };
      commit((c) => [...c, el]);
      setSel(el.id);
      setPanel("element");
      setTool("select");
      return;
    }
    if (tool === "comment") {
      const el: El = { id: uid(), page, type: "comment", x, y, text: "", color: DEFAULT_COLOR.comment };
      commit((c) => [...c, el]);
      setSel(el.id);
      setPanel("element");
      setTool("select");
      return;
    }
    if (tool === "crop") {
      setCrop({ page, x, y, w: 0, h: 0, all: crop?.all ?? true });
      action.current = { kind: "draw", id: "crop", sx: x, sy: y, orig: {} as El };
      return;
    }
    const el: El =
      tool === "line" || tool === "arrow"
        ? { id: uid(), page, type: tool, x1: x, y1: y, x2: x, y2: y, stroke: DEFAULT_COLOR[tool], width: 2, opacity: 1 }
        : { id: uid(), page, type: tool, x, y, w: 0, h: 0, stroke: DEFAULT_COLOR[tool] ?? "#c8102e", color: DEFAULT_COLOR[tool], fill: null, width: 2, opacity: 1 };
    commit((c) => [...c, el]);
    setSel(el.id);
    action.current = { kind: "draw", id: el.id, sx: x, sy: y, orig: el };
  }

  function onMove(e: React.PointerEvent) {
    const a = action.current;
    if (!a) return;
    const [x, y] = point(e);
    if (a.id === "crop") {
      setCrop((c) => c && { ...c, x: Math.min(a.sx, x), y: Math.min(a.sy, y), w: Math.abs(x - a.sx), h: Math.abs(y - a.sy) });
      return;
    }
    const o = a.orig;
    if (a.kind === "draw") {
      if (o.type === "line" || o.type === "arrow") update(a.id, { x2: x, y2: y });
      else update(a.id, { x: Math.min(a.sx, x), y: Math.min(a.sy, y), w: Math.abs(x - a.sx), h: Math.abs(y - a.sy) });
    } else if (a.kind === "move") {
      const dx = x - a.sx, dy = y - a.sy;
      if (o.type === "line" || o.type === "arrow") update(a.id, { x1: o.x1! + dx, y1: o.y1! + dy, x2: o.x2! + dx, y2: o.y2! + dy });
      else update(a.id, { x: clamp(o.x! + dx), y: clamp(o.y! + dy) });
    } else if (a.kind === "resize") {
      const w = Math.max(0.01, o.w! + (x - a.sx));
      const h = o.type === "image" ? (w * o.h!) / o.w! : Math.max(0.005, o.h! + (y - a.sy));
      update(a.id, { w, h });
    }
  }

  function onUp() {
    const a = action.current;
    action.current = null;
    if (!a) return;
    if (a.id === "crop") {
      setCrop((c) => (c && c.w > 0.05 && c.h > 0.05 ? c : null));
      setTool("select");
      return;
    }
    if (a.kind === "draw") {
      const el = els.find((x) => x.id === a.id);
      const tiny = el && (el.type === "line" || el.type === "arrow" ? Math.hypot(el.x2! - el.x1!, el.y2! - el.y1!) < 0.01 : (el.w ?? 0) < 0.005 || (el.h ?? 0) < 0.004);
      if (tiny) {
        setEls((c) => c.filter((x) => x.id !== a.id));
        setSel(null);
      }
    }
  }

  function startMove(e: React.PointerEvent, el: El, kind: "move" | "resize") {
    if (tool !== "select") return;
    e.stopPropagation();
    overlay.current!.setPointerCapture(e.pointerId);
    setSel(el.id);
    setPanel("element");
    const [x, y] = point(e);
    setHistory((h) => [...h.slice(-50), els]);
    action.current = { kind, id: el.id, sx: x, sy: y, orig: el };
  }

  function addImage(dataUrl: string) {
    const img = new Image();
    img.onload = () => {
      // réduction côté navigateur : image légère dans le PDF
      const max = 1600;
      const s = Math.min(1, max / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * s);
      c.height = Math.round(img.height * s);
      c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
      const data = dataUrl.startsWith("data:image/png") ? c.toDataURL("image/png") : c.toDataURL("image/jpeg", 0.9);
      const w = 0.3;
      const h = (w * (img.height / img.width) * info.w) / info.h;
      const el: El = { id: uid(), page, type: "image", x: 0.35, y: 0.4, w, h, data, opacity: 1 };
      commit((cur) => [...cur, el]);
      setSel(el.id);
      setTool("select");
    };
    img.src = dataUrl;
  }

  async function save() {
    setError("");
    setAdded(null);
    const elements = els.map(({ id: _id, ...rest }) => rest);
    const params: Record<string, unknown> = { elements };
    if (pn.on) params.page_numbers = { format: pn.format, position: pn.position, size: pn.size, start: pn.start };
    if (hf.on && (hf.header || hf.footer)) params.header_footer = { header: hf.header, footer: hf.footer, align: hf.align, size: hf.size };
    if (crop) params.crop = { x: crop.x, y: crop.y, w: crop.w, h: crop.h, pages: crop.all ? "" : String(crop.page) };
    if (!elements.length && !params.page_numbers && !params.header_footer && !params.crop) {
      setError(t("Aucune modification à enregistrer."));
      return;
    }
    try {
      const r = await api.post<{ op_id: string; job_id: string }>("/api/pdf/editer", { doc_ids: [id], params });
      setOpId(r.op_id);
      setJob({ id: r.job_id, status: "en_attente", progress: 0, message: null });
    } catch (e) {
      setError((e as Error).message);
    }
  }
  useEffect(() => {
    if (!job || job.status === "termine" || job.status === "erreur") return;
    const timer = setInterval(() => api.get<Job>(`/api/jobs/${job.id}`).then(setJob), 600);
    return () => clearInterval(timer);
  }, [job]);

  if (error && !doc) return <div className="p-10 text-brand-dark">{error}</div>;
  if (!doc || !info) return <div className="p-10 text-muted">{t("Chargement…")}</div>;
  const onPage = els.filter((e) => e.page === page);
  const busy = job !== null && job.status !== "termine" && job.status !== "erreur";

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-2 border-b border-line bg-white px-4 py-2.5">
        <button className="btn-ghost -ms-2 px-2" onClick={() => go("/outils")} aria-label={t("Retour")}><ArrowLeft className="size-5" /></button>
        <div className="min-w-0 flex-1">
          <div className="truncate font-bold">{t("Éditer : {name}", { name: doc.name })}</div>
          <div className="text-xs text-muted">{t("{length} élément(s) ajouté(s) · l'original n'est pas modifié", { length: els.length })}</div>
        </div>
        <button className="btn-ghost" onClick={undo} disabled={!history.length} title={t("Annuler (Ctrl+Z)")}><Undo2 className="size-4" /> {" "}{t("Annuler")}</button>
        <button className="btn-primary" onClick={save} disabled={busy}>{busy ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />} {" "}{t("Enregistrer une copie")}</button>
      </header>

      <div className="flex flex-wrap items-center gap-1 border-b border-line bg-white px-3 py-1.5" role="toolbar" aria-label={t("Outils d'édition")}>
        {TOOLS.map((tl) => (
          <button key={tl.id} title={tl.label} aria-label={tl.label} aria-pressed={tool === tl.id} onClick={() => setTool(tl.id)}
            className={`grid size-9 place-items-center rounded-lg ${tool === tl.id ? "bg-ink text-white" : "hover:bg-black/5"}`}>
            <tl.icon className="size-[18px]" />
          </button>
        ))}
        <span className="mx-1 h-6 w-px bg-line" />
        <button title={t("Image")} aria-label={t("Insérer une image")} className="grid size-9 place-items-center rounded-lg hover:bg-black/5" onClick={() => imgInput.current?.click()}><ImagePlus className="size-[18px]" /></button>
        <button title={t("Signature")} aria-label={t("Insérer une signature")} className="grid size-9 place-items-center rounded-lg hover:bg-black/5" onClick={() => setSigOpen(true)}><PenLine className="size-[18px]" /></button>
        <input ref={imgInput} type="file" accept="image/png,image/jpeg" hidden onChange={(e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          const r = new FileReader();
          r.onload = () => addImage(String(r.result));
          r.readAsDataURL(f);
          e.target.value = "";
        }} />
        <span className="ms-auto text-xs text-muted">{TOOLS.find((x) => x.id === tool)?.label}{tool !== "select" ? t(" : cliquez ou faites glisser sur la page") : ""}</span>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[110px_minmax(0,1fr)_320px]">
        <div className="hidden overflow-y-auto border-e border-line bg-white/60 p-2 lg:block">
          {pages.map((_, i) => (
            <button key={i} onClick={() => { setPage(i + 1); setSel(null); }} className={`mb-2 block w-full rounded-md p-1 text-center text-xs ${page === i + 1 ? "bg-brand-soft ring-2 ring-brand" : "hover:bg-white"}`}>
              <img src={`/api/documents/${id}/pages/${i + 1}.png?w=200`} loading="lazy" alt={t("Page {v}", { v: i + 1 })} className="mb-1 aspect-[1/1.414] w-full bg-white object-contain shadow-sm" />
              {i + 1}{els.some((e) => e.page === i + 1) ? " •" : ""}
            </button>
          ))}
        </div>

        <div className="min-w-0 overflow-auto bg-[#e9eaee] p-4">
          <div className="mb-2 flex items-center justify-center gap-2 text-sm">
            <button className="btn-ghost px-2" disabled={page <= 1} onClick={() => setPage(page - 1)} aria-label={t("Page précédente")}><ChevronLeft className="size-5" /></button>
            {t("Page {page} sur {length}", { page, length: pages.length })}
            <button className="btn-ghost px-2" disabled={page >= pages.length} onClick={() => setPage(page + 1)} aria-label={t("Page suivante")}><ChevronRight className="size-5" /></button>
          </div>
          <div className="relative mx-auto w-full max-w-[900px] select-none bg-white shadow-md" style={{ aspectRatio: `${info.w} / ${info.h}` }}>
            <img src={`/api/documents/${id}/pages/${page}.png?w=1400`} alt={t("Page {page}", { page })} className="absolute inset-0 h-full w-full" draggable={false} />
            <div ref={overlay} className={`absolute inset-0 ${tool === "select" ? "" : "cursor-crosshair"}`} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp}>
              <svg className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden>
                <defs>
                  {onPage.filter((e) => e.type === "arrow").map((e) => (
                    <marker key={e.id} id={`m-${e.id}`} markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto" markerUnits="strokeWidth">
                      <path d="M0,0 L8,4 L0,8 z" fill={e.stroke} />
                    </marker>
                  ))}
                </defs>
                {onPage.filter((e) => e.type === "line" || e.type === "arrow").map((e) => (
                  <line key={e.id} x1={`${e.x1! * 100}%`} y1={`${e.y1! * 100}%`} x2={`${e.x2! * 100}%`} y2={`${e.y2! * 100}%`}
                    stroke={e.stroke} strokeWidth={Math.max(1, (e.width ?? 2) * scale)} strokeLinecap="round" opacity={e.opacity}
                    markerEnd={e.type === "arrow" ? `url(#m-${e.id})` : undefined} />
                ))}
              </svg>
              {onPage.map((e) => <ElView key={e.id} e={e} scale={scale} selected={sel === e.id} onPointerDown={(ev, k) => startMove(ev, e, k)} />)}
              {onPage.filter((e) => (e.type === "line" || e.type === "arrow") && tool === "select").map((e) => (
                <div key={`h-${e.id}`} onPointerDown={(ev) => startMove(ev, e, "move")} title={t("Déplacer")}
                  className={`absolute size-3 -translate-x-1/2 -translate-y-1/2 cursor-move rounded-full border-2 border-white ${sel === e.id ? "bg-brand" : "bg-brand/40"}`}
                  style={{ left: `${((e.x1! + e.x2!) / 2) * 100}%`, top: `${((e.y1! + e.y2!) / 2) * 100}%` }} />
              ))}
              {crop && (crop.all || crop.page === page) && (
                <div className="pointer-events-none absolute border-2 border-dashed border-brand bg-brand/5" style={{ left: `${crop.x * 100}%`, top: `${crop.y * 100}%`, width: `${crop.w * 100}%`, height: `${crop.h * 100}%` }} />
              )}
            </div>
          </div>
        </div>

        <aside className="overflow-y-auto border-s border-line bg-white">
          <div className="flex border-b border-line" role="tablist">
            {([["element", t("Élément")], ["document", t("Document")]] as const).map(([k, l]) => (
              <button key={k} role="tab" aria-selected={panel === k} onClick={() => setPanel(k)} className={`flex-1 border-b-2 py-2.5 text-sm font-semibold ${panel === k ? "border-brand" : "border-transparent text-muted"}`}>{l}</button>
            ))}
          </div>
          <div className="space-y-4 p-4 text-sm">
            {panel === "element" ? (
              selected ? (
                <ElementPanel e={selected} onChange={(p) => update(selected.id, p)} onDelete={() => { commit((c) => c.filter((x) => x.id !== selected.id)); setSel(null); }} />
              ) : (
                <div className="text-muted">
                  <p className="mb-2">{t("Choisissez un outil dans la barre, puis cliquez ou faites glisser sur la page.")}</p>
                  <ul className="list-disc space-y-1 ps-4">
                    <li>{t("Surligner, souligner, barrer et commenter créent des annotations PDF standard, modifiables dans tout lecteur.")}</li>
                    <li>{t("Texte, images, formes et masquage sont intégrés à la page.")}</li>
                    <li>{t("« Masquer » couvre une zone en blanc : le texte d'origine reste présent dans le fichier ; ce n'est pas une anonymisation.")}</li>
                    <li>{t("Suppr : effacer l'élément sélectionné · Ctrl+Z : annuler.")}</li>
                  </ul>
                </div>
              )
            ) : (
              <>
                <fieldset className="space-y-2">
                  <label className="flex items-center gap-2 font-semibold"><input type="checkbox" checked={pn.on} onChange={(e) => setPn({ ...pn, on: e.target.checked })} className="accent-[#0f7a70]" /> {" "}{t("Numéros de page")}</label>
                  {pn.on && (
                    <>
                      <input className="input" value={pn.format} onChange={(e) => setPn({ ...pn, format: e.target.value })} aria-label={t("Format")} />
                      <p className="text-xs text-muted">{tj("{a} : numéro · {b} : nombre de pages", { a: <code>{"{page}"}</code>, b: <code>{"{total}"}</code> })}</p>
                      <div className="grid grid-cols-2 gap-2">
                        <select className="input" value={pn.position} onChange={(e) => setPn({ ...pn, position: e.target.value })} aria-label={t("Position")}>
                          {([["bas-centre", t("En bas au centre")], ["bas-droite", t("En bas à droite")], ["bas-gauche", t("En bas à gauche")], ["haut-centre", t("En haut au centre")], ["haut-droite", t("En haut à droite")], ["haut-gauche", t("En haut à gauche")]] as const).map(([p, l]) => <option key={p} value={p}>{l}</option>)}
                        </select>
                        <input type="number" className="input" min={1} value={pn.start} onChange={(e) => setPn({ ...pn, start: Number(e.target.value) })} aria-label={t("Premier numéro")} title={t("Premier numéro")} />
                      </div>
                    </>
                  )}
                </fieldset>
                <fieldset className="space-y-2 border-t border-line pt-4">
                  <label className="flex items-center gap-2 font-semibold"><input type="checkbox" checked={hf.on} onChange={(e) => setHf({ ...hf, on: e.target.checked })} className="accent-[#0f7a70]" /> {" "}{t("En-tête et pied de page")}</label>
                  {hf.on && (
                    <>
                      <input className="input" placeholder={t("En-tête, ex. : Confidentiel – {titre}")} value={hf.header} onChange={(e) => setHf({ ...hf, header: e.target.value })} aria-label={t("En-tête")} />
                      <input className="input" placeholder={t("Pied de page, ex. : Édité le {date}")} value={hf.footer} onChange={(e) => setHf({ ...hf, footer: e.target.value })} aria-label={t("Pied de page")} />
                      <select className="input" value={hf.align} onChange={(e) => setHf({ ...hf, align: e.target.value })} aria-label={t("Alignement")}>
                        <option value="gauche">{t("À gauche")}</option><option value="centre">{t("Centré")}</option><option value="droite">{t("À droite")}</option>
                      </select>
                      <p className="text-xs text-muted">{tj("{a}, {b}, {c}, {d} sont remplacés automatiquement.", { a: <code>{"{titre}"}</code>, b: <code>{"{date}"}</code>, c: <code>{"{page}"}</code>, d: <code>{"{total}"}</code> })}</p>
                    </>
                  )}
                </fieldset>
                <fieldset className="space-y-2 border-t border-line pt-4">
                  <div className="font-semibold">{t("Recadrage")}</div>
                  {crop ? (
                    <>
                      <p className="text-muted">{t("Zone définie sur la page {page}.", { page: crop.page })}</p>
                      <label className="flex items-center gap-2"><input type="checkbox" checked={crop.all} onChange={(e) => setCrop({ ...crop, all: e.target.checked })} className="accent-[#0f7a70]" /> {" "}{t("Appliquer à toutes les pages")}</label>
                      <button className="btn-outline" onClick={() => setCrop(null)}><X className="size-4" /> {" "}{t("Retirer le recadrage")}</button>
                    </>
                  ) : (
                    <button className="btn-outline" onClick={() => setTool("crop")}><Crop className="size-4" /> {" "}{t("Dessiner la zone à garder")}</button>
                  )}
                </fieldset>
              </>
            )}
            {error && <p className="rounded-lg bg-red-50 p-3 text-red-800">{error}</p>}
            {job && (
              <div className="border-t border-line pt-4">
                {job.status === "erreur" ? <p className="rounded-lg bg-red-50 p-3 text-red-800">{tb(job.message)}</p>
                  : job.status !== "termine" ? <p className="flex items-center gap-2"><Loader2 className="size-4 animate-spin text-brand" /> {" "}{t("Enregistrement…")}</p>
                  : (
                    <div className="space-y-2">
                      <p className="flex items-center gap-2 font-semibold text-emerald-800"><CheckCircle2 className="size-5" /> {" "}{t("Copie enregistrée")}</p>
                      <a className="btn-primary w-full justify-center" href={`/api/operations/${opId}/download`}><Download className="size-4" /> {" "}{t("Télécharger")}</a>
                      {added ? <a className="btn-outline w-full justify-center" href={`#/document/${added}`}>{t("Ouvrir dans mes documents")}</a>
                        : <button className="btn-outline w-full justify-center" onClick={() => api.post<{ id: string }>(`/api/operations/${opId}/import`).then((r) => setAdded(r.id))}><FilePlus2 className="size-4" /> {" "}{t("Ajouter à mes documents")}</button>}
                    </div>
                  )}
              </div>
            )}
          </div>
        </aside>
      </div>

      {sigOpen && (
        <div className="fixed inset-0 z-40 grid place-items-center bg-black/40 p-4" role="dialog" aria-modal="true">
          <div className="card w-full max-w-lg p-5">
            <h2 className="mb-3 text-lg font-bold">{t("Votre signature")}</h2>
            <SignaturePad onChange={setSig} />
            <div className="mt-4 flex justify-end gap-2">
              <button className="btn-outline" onClick={() => setSigOpen(false)}>{t("Annuler")}</button>
              <button className="btn-primary" disabled={!sig} onClick={() => { if (sig) addImage(sig); setSigOpen(false); setSig(null); }}>{t("Insérer")}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function ElView({ e, scale, selected, onPointerDown }: { e: El; scale: number; selected: boolean; onPointerDown: (ev: React.PointerEvent, k: "move" | "resize") => void }) {
  if (e.type === "line" || e.type === "arrow") return null;
  const ring = selected ? "outline outline-2 outline-offset-2 outline-brand" : "";
  const base = { left: `${e.x! * 100}%`, top: `${e.y! * 100}%` } as React.CSSProperties;
  const box = { ...base, width: `${(e.w ?? 0) * 100}%`, height: `${(e.h ?? 0) * 100}%` };
  const handle = selected && BOX.has(e.type) && (
    <span onPointerDown={(ev) => onPointerDown(ev, "resize")} className="absolute -bottom-1.5 -right-1.5 size-3 cursor-nwse-resize rounded-sm border-2 border-white bg-brand" title={t("Redimensionner")} />
  );
  const common = { onPointerDown: (ev: React.PointerEvent) => onPointerDown(ev, "move"), className: `absolute cursor-move ${ring}` };
  switch (e.type) {
    case "text":
      return (
        <div {...common} style={{ ...base, color: e.color, fontSize: (e.size ?? 12) * scale, fontWeight: e.bold ? 700 : 400, opacity: e.opacity, lineHeight: 1.2, whiteSpace: "pre", fontFamily: "Verdana, 'DejaVu Sans', sans-serif" }}>
          {e.text || " "}
        </div>
      );
    case "image":
      return <div {...common} style={box}><img src={e.data} alt="" className="h-full w-full" style={{ opacity: e.opacity }} draggable={false} />{handle}</div>;
    case "comment":
      return (
        <div {...common} style={{ ...base, width: 22 * Math.max(scale, 0.6), height: 22 * Math.max(scale, 0.6) }} title={e.text || t("Commentaire")}>
          <MessageSquare className="h-full w-full" fill={e.color} stroke="#7a5d00" />
        </div>
      );
    case "highlight":
      return <div {...common} style={{ ...box, background: e.color, opacity: 0.45 }}>{handle}</div>;
    case "underline":
      return <div {...common} style={{ ...box, borderBottom: `${Math.max(1.5, scale)}px solid ${e.color}` }}>{handle}</div>;
    case "strike":
      return <div {...common} style={box}><div className="absolute inset-x-0 top-1/2" style={{ borderTop: `${Math.max(1.5, scale)}px solid ${e.color}` }} />{handle}</div>;
    case "whiteout":
      return <div {...common} style={{ ...box, background: "#fff", boxShadow: "0 0 0 1px #e4e6eb inset" }}>{handle}</div>;
    default:
      return (
        <div {...common} style={{ ...box, border: `${Math.max(1, (e.width ?? 2) * scale)}px solid ${e.stroke}`, background: e.fill ?? "transparent", opacity: e.opacity, borderRadius: e.type === "ellipse" ? "50%" : 0 }}>
          {handle}
        </div>
      );
  }
}

function ElementPanel({ e, onChange, onDelete }: { e: El; onChange: (p: Partial<El>) => void; onDelete: () => void }) {
  const label = { text: t("Texte"), image: t("Image"), rect: t("Rectangle"), ellipse: t("Ellipse"), line: t("Ligne"), arrow: t("Flèche"), highlight: t("Surlignage"), underline: t("Soulignement"), strike: t("Texte barré"), whiteout: t("Masquage"), comment: t("Commentaire") }[e.type];
  const colorKey: keyof El = ["rect", "ellipse", "line", "arrow"].includes(e.type) ? "stroke" : "color";
  return (
    <>
      <div className="flex items-center justify-between">
        <span className="font-bold">{label}</span>
        <button className="btn-ghost px-2 py-1 text-red-700" onClick={onDelete}><Trash2 className="size-4" /> {" "}{t("Supprimer")}</button>
      </div>
      {(e.type === "text" || e.type === "comment") && (
        <div>
          <label className="label" htmlFor="el-text">{e.type === "comment" ? t("Commentaire") : t("Texte")}</label>
          <textarea id="el-text" autoFocus rows={4} className="input" value={e.text ?? ""} onChange={(ev) => onChange({ text: ev.target.value })} />
        </div>
      )}
      {e.type === "highlight" || e.type === "underline" || e.type === "strike" ? (
        <div>
          <label className="label" htmlFor="el-note">{t("Note associée (facultatif)")}</label>
          <input id="el-note" className="input" value={e.text ?? ""} onChange={(ev) => onChange({ text: ev.target.value })} />
        </div>
      ) : null}
      {e.type !== "image" && e.type !== "whiteout" && (
        <div className="flex items-center gap-3">
          <label className="label mb-0" htmlFor="el-color">{t("Couleur")}</label>
          <input id="el-color" type="color" className="h-9 w-14 rounded border border-line" value={String(e[colorKey] ?? "#000000")} onChange={(ev) => onChange({ [colorKey]: ev.target.value } as Partial<El>)} />
        </div>
      )}
      {e.type === "text" && (
        <div className="flex items-center gap-3">
          <label className="label mb-0" htmlFor="el-size">{t("Taille")}</label>
          <input id="el-size" type="number" min={4} max={200} className="input w-24" value={e.size ?? 12} onChange={(ev) => onChange({ size: Number(ev.target.value) })} />
          <label className="flex items-center gap-1"><input type="checkbox" checked={!!e.bold} onChange={(ev) => onChange({ bold: ev.target.checked })} className="accent-[#0f7a70]" /> {" "}{t("Gras")}</label>
        </div>
      )}
      {["rect", "ellipse", "line", "arrow"].includes(e.type) && (
        <div className="flex items-center gap-3">
          <label className="label mb-0" htmlFor="el-w">{t("Épaisseur")}</label>
          <input id="el-w" type="number" min={0.5} max={20} step={0.5} className="input w-24" value={e.width ?? 2} onChange={(ev) => onChange({ width: Number(ev.target.value) })} />
        </div>
      )}
      {["rect", "ellipse"].includes(e.type) && (
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={!!e.fill} onChange={(ev) => onChange({ fill: ev.target.checked ? e.stroke ?? "#c8102e" : null })} className="accent-[#0f7a70]" /> {" "}{t("Remplir")}
        </label>
      )}
      {["text", "image", "rect", "ellipse", "line", "arrow"].includes(e.type) && (
        <div className="flex items-center gap-3">
          <label className="label mb-0" htmlFor="el-op">{t("Opacité")}</label>
          <input id="el-op" type="range" min={0.1} max={1} step={0.05} value={e.opacity ?? 1} onChange={(ev) => onChange({ opacity: Number(ev.target.value) })} className="flex-1 accent-[#0f7a70]" />
        </div>
      )}
    </>
  );
}
