import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, ArrowDown, ArrowLeft, ArrowRight, ArrowUp, CheckCircle2, Download, FilePlus2, FileUp, Info, Loader2, X, ArrowUpRight } from "lucide-react";
import { api, fmtSize, type Doc, type Job } from "../api";
import { go } from "../App";
import Upload from "../components/Upload";
import SignaturePad from "../components/SignaturePad";
import { PageHeader, Progress } from "../components/ui";
import { CATEGORIES, findTool, type Field, type ToolDef } from "../toolDefs";
import { t, tk, tn } from "../i18n";
import { tj } from "../i18n/rich";
import { tb } from "../i18n/server";

export type Caps = { office: boolean; ocr: boolean; office_note?: string; systeme?: string };

export function setupCommand(systeme?: string) {
  return systeme === "windows" || !systeme ? "setup.cmd" : "./setup.sh";
}

/** Explique pourquoi les conversions Office sont indisponibles et ce qui reste utilisable. */
export function OfficeNotice({ caps, compact = false }: { caps: Caps; compact?: boolean }) {
  if (caps.office) return null;
  return (
    <div className="mb-6 flex gap-2.5 rounded-lg border border-amber-200 bg-amber-50 p-3.5 text-sm text-amber-900">
      <Info className="mt-0.5 size-4 shrink-0" />
      <div>
        <div className="font-semibold">{t("Conversions Word, Excel, PowerPoint et HTML vers PDF indisponibles")}</div>
        {!compact && <div className="mt-0.5">{caps.office_note}</div>}
        <div className="mt-0.5">
          {t("Elles nécessitent LibreOffice, qui n'est pas installé sur ce poste. Tout le reste fonctionne normalement, y compris les conversions depuis un PDF (vers Word, Excel, PowerPoint, images ou texte), l'IA, l'OCR et l'éditeur.")}
        </div>
        {!compact && (
          <div className="mt-1 text-amber-800">
            {tj("Pour les ajouter plus tard, relancez {cmd}, ou {cmd2} pour l'installer même si le poste est jugé trop juste. Vos documents sont conservés.", {
              cmd: <code>{setupCommand(caps.systeme)}</code>,
              cmd2: <code>{setupCommand(caps.systeme)} {caps.systeme === "windows" || !caps.systeme ? "-AvecOffice" : "--avec-office"}</code>,
            })}
          </div>
        )}
      </div>
    </div>
  );
}

export default function Tools({ tool }: { tool?: string }) {
  const [caps, setCaps] = useState<Caps | null>(null);
  useEffect(() => {
    api.get<Caps>("/api/capabilities").then(setCaps).catch(() => {});
  }, []);
  const def = findTool(tool);
  if (def?.source === "editor") {
    go("/editeur");
    return null;
  }
  if (!def)
    return (
      <div className="mx-auto max-w-6xl px-5 py-8 lg:px-10">
        <PageHeader title={t("Outils PDF")} subtitle={t("Tous les traitements s'exécutent sur ce poste, sans connexion. Le document d'origine n'est jamais modifié : un nouveau fichier est créé.")} />
        {caps && <OfficeNotice caps={caps} compact />}
        {CATEGORIES.map((c) => (
          <section key={c.id} className="mb-8">
            <h2 className="text-[17px] font-bold">{c.label}</h2>
            <p className="mb-3 text-sm text-muted">{c.desc}</p>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {c.tools.map((tl) => {
                const off = (tl.needs === "office" && caps && !caps.office) || (tl.needs === "ocr" && caps && !caps.ocr);
                return (
                  <a key={tl.id} href={tl.source === "editor" ? "#/editeur" : `#/outils/${tl.id}`} className={`tool-card card flex gap-3.5 p-4 ${off ? "is-off opacity-60" : ""}`}>
                    <span className="tool-icon grid size-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand">
                      <tl.icon className="size-5" />
                    </span>
                    {!off && <ArrowUpRight className="tool-go absolute end-3 top-3 size-4 text-brand rtl:-scale-x-100" aria-hidden />}
                    <div className="min-w-0 pe-4">
                      <div className="tool-title font-bold">{tl.label}</div>
                      <div className="mt-0.5 text-sm text-muted">{tl.desc}</div>
                      {off && <div className="mt-1 text-xs font-semibold text-amber-800">{tl.needs === "office" ? t("Indisponible : LibreOffice n'est pas installé") : t("Indisponible : modèles OCR absents (relancez {v})", { v: setupCommand(caps?.systeme) })}</div>}
                    </div>
                  </a>
                );
              })}
            </div>
          </section>
        ))}
      </div>
    );
  return <ToolRunner key={def.id} def={def} caps={caps} />;
}

function initial(fields: Field[] = []) {
  const v: Record<string, unknown> = {};
  for (const f of fields) if ("default" in f && f.default !== undefined) v[f.key] = f.default;
  return v;
}

function ToolRunner({ def, caps }: { def: ToolDef; caps: Caps | null }) {
  const [docs, setDocs] = useState<Doc[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [files, setFiles] = useState<File[]>([]);
  const [values, setValues] = useState<Record<string, unknown>>(initial(def.fields));
  const [job, setJob] = useState<Job | null>(null);
  const [opId, setOpId] = useState("");
  const [error, setError] = useState("");
  const [added, setAdded] = useState<string | null>(null);
  // outils particuliers
  const [order, setOrder] = useState<number[]>([]);
  const [drag, setDrag] = useState<number | null>(null);
  const [splitMode, setSplitMode] = useState<"every" | "ranges">("every");
  const [signature, setSignature] = useState<string | null>(null);
  const [cert, setCert] = useState<File | null>(null);

  const loadDocs = useCallback(() => api.get<Doc[]>("/api/documents").then(setDocs), []);
  useEffect(() => {
    loadDocs();
  }, [loadDocs]);
  const first = docs.find((d) => d.id === selected[0]);
  const fileMode = def.source === "office" || def.source === "images";
  const multi = def.source === "docs";
  const unavailable = (def.needs === "office" && caps && !caps.office) || (def.needs === "ocr" && caps && !caps.ocr);

  useEffect(() => {
    if (def.id === "reorganiser" && first) setOrder(Array.from({ length: first.pages }, (_, i) => i + 1));
    if (def.id === "metadonnees" && first)
      api.get<Record<string, string>>(`/api/documents/${first.id}/metadata`).then((m) => setValues((v) => ({ ...v, ...m }))).catch(() => {});
  }, [def.id, first]);

  useEffect(() => {
    if (!job || job.status === "termine" || job.status === "erreur") return;
    const timer = setInterval(() => api.get<Job>(`/api/jobs/${job.id}`).then(setJob), 700);
    return () => clearInterval(timer);
  }, [job]);

  const usableDocs = useMemo(() => docs.filter((d) => def.id === "deverrouiller" || d.pages > 0), [docs, def.id]);
  const set = (k: string, v: unknown) => setValues((s) => ({ ...s, [k]: v }));

  function toggle(id: string) {
    setJob(null);
    setAdded(null);
    if (multi) setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
    else setSelected([id]);
  }

  const missing = (def.fields ?? []).filter((f) => "required" in f && f.required && !String(values[f.key] ?? "").trim());
  const ready = fileMode ? files.length > 0 : multi ? selected.length >= 2 : selected.length === 1;
  const busy = job !== null && job.status !== "termine" && job.status !== "erreur";
  const blocked =
    !ready || busy || missing.length > 0 || !!unavailable ||
    (def.id === "signature_visuelle" && !signature) || (def.id === "signature_electronique" && !cert);

  async function run() {
    setError("");
    setAdded(null);
    const params: Record<string, unknown> = { ...values };
    if (def.id === "filigrane") params.opacity = Number(values.opacity ?? 18) / 100;
    if (def.id === "pivoter") Object.assign(params, { angle: values.angle ?? 90 });
    if (def.id === "diviser") {
      delete params.every;
      delete params.ranges;
      if (splitMode === "every") params.every = Number(values.every ?? 1);
      else params.ranges = values.ranges ?? "";
    }
    if (def.id === "reorganiser") params.order = order;
    if (def.id === "signature_visuelle") params.image = signature;
    if (def.id === "metadonnees") params.fields = { title: values.title, author: values.author, subject: values.subject, keywords: values.keywords };
    try {
      let r: { op_id: string; job_id: string };
      if (fileMode) {
        const fd = new FormData();
        files.forEach((f) => fd.append("files", f));
        fd.append("params", JSON.stringify(params));
        r = await postForm(`/api/convert/${def.id}`, fd);
      } else if (def.id === "signature_electronique") {
        const fd = new FormData();
        fd.append("doc_id", selected[0]);
        fd.append("certificat", cert!);
        for (const k of ["password", "reason", "location", "name"]) fd.append(k, String(values[k] ?? ""));
        r = await postForm("/api/pdf-signature", fd);
      } else {
        r = await api.post(`/api/pdf/${def.id}`, { doc_ids: selected, params });
      }
      setOpId(r.op_id);
      setJob({ id: r.job_id, status: "en_attente", progress: 0, message: null });
      // les mots de passe saisis sont effacés de l'écran dès l'envoi
      setValues((v) => Object.fromEntries(Object.entries(v).filter(([k]) => !/password/.test(k))));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const move = (i: number, d: number) =>
    setOrder((o) => {
      const j = i + d;
      if (j < 0 || j >= o.length) return o;
      const n = [...o];
      [n[i], n[j]] = [n[j], n[i]];
      return n;
    });

  const accept = def.source === "office" ? ".doc,.docx,.odt,.rtf,.txt,.xls,.xlsx,.ods,.csv,.ppt,.pptx,.odp,.html,.htm" : "image/*,.tif,.tiff";

  return (
    <div className="mx-auto max-w-6xl px-5 py-8 lg:px-10">
      <button className="btn-ghost -ms-2 mb-3" onClick={() => go("/outils")}>
        <ArrowLeft className="size-4" /> {" "}{t("Tous les outils")}
      </button>
      <PageHeader title={def.label} subtitle={def.desc} />
      {unavailable && caps && def.needs === "office" && <OfficeNotice caps={caps} />}
      {unavailable && caps && def.needs === "ocr" && (
        <p className="mb-4 flex gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          <AlertTriangle className="size-4 shrink-0" />
          {t("Les modèles OCR ne sont pas installés sur ce poste. Relancez {v}.", { v: setupCommand(caps.systeme) })}
        </p>
      )}
      {def.note && (
        <p className="mb-4 flex gap-2 rounded-lg bg-canvas p-3 text-sm text-muted">
          <Info className="size-4 shrink-0" /> {def.note}
        </p>
      )}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <section className="card p-5">
          {fileMode ? (
            <>
              <h2 className="mb-3 font-bold">{t("1. Déposez vos fichiers")}</h2>
              <FileDrop accept={accept} onFiles={(fs) => { setFiles((f) => [...f, ...fs]); setJob(null); }} label={def.source === "office" ? t("Word, Excel, PowerPoint, OpenDocument, RTF, TXT, HTML") : t("JPG, PNG, TIFF, BMP, GIF, WebP")} />
              {files.length > 0 && (
                <ol className="mt-3 space-y-1">
                  {files.map((f, i) => (
                    <li key={i} className="flex items-center gap-2 rounded-md bg-canvas px-2 py-1.5 text-sm">
                      <span className="w-5 text-muted">{i + 1}.</span>
                      <span className="min-w-0 flex-1 truncate">{f.name}</span>
                      <span className="text-xs text-muted">{fmtSize(f.size)}</span>
                      <button aria-label={t("Monter")} className="p-1" disabled={i === 0} onClick={() => setFiles((s) => { const n = [...s]; [n[i - 1], n[i]] = [n[i], n[i - 1]]; return n; })}><ArrowUp className="size-4" /></button>
                      <button aria-label={t("Retirer")} className="p-1" onClick={() => setFiles((s) => s.filter((_, k) => k !== i))}><X className="size-4" /></button>
                    </li>
                  ))}
                </ol>
              )}
            </>
          ) : (
            <>
              <h2 className="mb-1 font-bold">1. {multi ? t("Choisissez les documents, dans l'ordre") : t("Choisissez un document")}</h2>
              <p className="mb-3 text-sm text-muted">{t("Depuis vos documents, ou déposez un nouveau PDF (il ne sera pas analysé par l'IA).")}</p>
              <Upload
                analyze={false}
                compact
                multiple={multi}
                onDone={async (res) => {
                  await loadDocs();
                  const ids = res.filter((r) => r.id).map((r) => r.id!);
                  if (ids.length) setSelected((s) => (multi ? [...s, ...ids.filter((x) => !s.includes(x))] : [ids[0]]));
                }}
              />
              <ul className="mt-4 max-h-80 overflow-y-auto rounded-lg border border-line">
                {usableDocs.map((d) => {
                  const idx = selected.indexOf(d.id);
                  return (
                    <li key={d.id} className="border-b border-line last:border-0">
                      <label className="flex cursor-pointer items-center gap-3 px-3 py-2.5 hover:bg-canvas">
                        <input type={multi ? "checkbox" : "radio"} name="doc" checked={idx >= 0} onChange={() => toggle(d.id)} className="size-4 accent-[#0f7a70]" />
                        <span className="min-w-0 flex-1 truncate text-sm">{d.name}</span>
                        <span className="text-xs text-muted">{d.pages ? `${d.pages} p.` : t("protégé")}</span>
                        {multi && idx >= 0 && <span className="grid size-5 place-items-center rounded-full bg-brand text-[11px] font-bold text-white">{idx + 1}</span>}
                      </label>
                    </li>
                  );
                })}
                {usableDocs.length === 0 && <li className="px-3 py-6 text-center text-sm text-muted">{t("Aucun document : déposez un PDF ci-dessus.")}</li>}
              </ul>
              {multi && selected.length > 1 && (
                <ol className="mt-3 space-y-1">
                  {selected.map((id, i) => (
                    <li key={id} className="flex items-center gap-2 rounded-md bg-canvas px-2 py-1 text-sm">
                      <span className="w-5 text-muted">{i + 1}.</span>
                      <span className="min-w-0 flex-1 truncate">{docs.find((d) => d.id === id)?.name}</span>
                      <button aria-label={t("Monter")} className="p-1" disabled={i === 0} onClick={() => setSelected((s) => { const n = [...s]; [n[i - 1], n[i]] = [n[i], n[i - 1]]; return n; })}><ArrowUp className="size-4" /></button>
                      <button aria-label={t("Descendre")} className="p-1" disabled={i === selected.length - 1} onClick={() => setSelected((s) => { const n = [...s]; [n[i + 1], n[i]] = [n[i], n[i + 1]]; return n; })}><ArrowDown className="size-4" /></button>
                    </li>
                  ))}
                </ol>
              )}
            </>
          )}
        </section>

        <section className="card p-5">
          <h2 className="mb-3 font-bold">{t("2. Réglages")}</h2>
          {!ready ? (
            <p className="text-sm text-muted">{fileMode ? t("Déposez au moins un fichier.") : multi ? t("Sélectionnez au moins deux documents.") : t("Sélectionnez un document.")}</p>
          ) : (
            <div className="space-y-4">
              {(def.fields ?? []).map((f) => (
                <FieldInput key={f.key} f={f} value={values[f.key]} onChange={(v) => set(f.key, v)} pages={first?.pages} />
              ))}
              {def.id === "pivoter" && (
                <>
                  <FieldInput f={{ key: "pages", label: tk("Pages (vide = toutes)"), type: "pages" }} value={values.pages} onChange={(v) => set("pages", v)} pages={first?.pages} />
                  <div>
                    <span className="label">{t("Angle")}</span>
                    <div className="flex gap-2">
                      {[90, 180, 270].map((a) => (
                        <button key={a} type="button" onClick={() => set("angle", a)} className={`rounded-lg border px-4 py-2 text-sm font-semibold ${(values.angle ?? 90) === a ? "border-brand bg-brand-soft" : "border-line"}`}>{a}°</button>
                      ))}
                    </div>
                  </div>
                </>
              )}
              {def.id === "diviser" && (
                <div className="space-y-3">
                  <label className="flex items-center gap-2 text-sm">
                    <input type="radio" checked={splitMode === "every"} onChange={() => setSplitMode("every")} className="accent-[#0f7a70]" /> {" "}{t("Un fichier toutes les")}
                    <input type="number" min={1} value={String(values.every ?? 1)} onChange={(e) => set("every", e.target.value)} className="input w-20 py-1" aria-label={t("Pages par fichier")} /> {" "}{t("page(s)")}
                  </label>
                  <label className="flex items-start gap-2 text-sm">
                    <input type="radio" checked={splitMode === "ranges"} onChange={() => setSplitMode("ranges")} className="mt-2 accent-[#0f7a70]" />
                    <span className="flex-1">{t("Par plages, séparées par des virgules")}
                      <input className="input mt-1" value={String(values.ranges ?? "")} onFocus={() => setSplitMode("ranges")} onChange={(e) => set("ranges", e.target.value)} placeholder={t("ex. : 1-3, 4-10, 11-")} />
                    </span>
                  </label>
                </div>
              )}
              {def.id === "reorganiser" && first && (
                <div>
                  <p className="mb-2 text-sm text-muted">{t("Glissez les pages, ou utilisez les flèches.")}</p>
                  <div className="grid max-h-[420px] grid-cols-3 gap-2 overflow-y-auto sm:grid-cols-4">
                    {order.map((p, i) => (
                      <div key={p} draggable onDragStart={() => setDrag(i)} onDragOver={(e) => e.preventDefault()}
                        onDrop={() => { if (drag === null) return; setOrder((o) => { const n = [...o]; const [x] = n.splice(drag, 1); n.splice(i, 0, x); return n; }); setDrag(null); }}
                        className={`cursor-grab rounded-md border bg-white p-1 text-center text-xs ${drag === i ? "opacity-40" : "border-line"}`}>
                        <img src={`/api/documents/${first.id}/pages/${p}.png?w=200`} alt={t("Page {p}", { p })} loading="lazy" className="mb-1 w-full" draggable={false} />
                        <div className="flex items-center justify-between">
                          <button aria-label={t("Avancer")} onClick={() => move(i, -1)} className="p-0.5"><ArrowLeft className="size-3.5" /></button>
                          <span>{i + 1} <span className="text-muted">(p. {p})</span></span>
                          <button aria-label={t("Reculer")} onClick={() => move(i, 1)} className="p-0.5"><ArrowRight className="size-3.5" /></button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {def.id === "signature_visuelle" && (
                <>
                  <SignaturePad onChange={setSignature} />
                  <FieldInput f={{ key: "label", label: tk("Mention sous la signature (facultatif)"), type: "text", placeholder: tk("ex. : Fady D., Product Owner") }} value={values.label} onChange={(v) => set("label", v)} />
                  <div className="grid grid-cols-2 gap-3">
                    <FieldInput f={{ key: "position", label: tk("Position"), type: "select", options: [["bas-droite", tk("En bas à droite")], ["bas-gauche", tk("En bas à gauche")], ["bas-centre", tk("En bas au centre")], ["haut-droite", tk("En haut à droite")], ["haut-gauche", tk("En haut à gauche")]], default: "bas-droite" }} value={values.position ?? "bas-droite"} onChange={(v) => set("position", v)} />
                    <FieldInput f={{ key: "page", label: tk("Page"), type: "text", placeholder: "derniere" }} value={values.page ?? "derniere"} onChange={(v) => set("page", v)} />
                  </div>
                  <p className="text-xs text-muted">{t("Pour placer la signature librement, utilisez l'Éditeur PDF (outil Image).")}</p>
                </>
              )}
              {def.id === "signature_electronique" && (
                <>
                  <div>
                    <span className="label">{t("Certificat (.p12 ou .pfx)")}</span>
                    <label className="btn-outline cursor-pointer">
                      <FileUp className="size-4" /> {cert ? cert.name : t("Choisir le fichier")}
                      <input type="file" accept=".p12,.pfx" hidden onChange={(e) => setCert(e.target.files?.[0] ?? null)} />
                    </label>
                  </div>
                  <FieldInput f={{ key: "password", label: tk("Mot de passe du certificat"), type: "password" }} value={values.password} onChange={(v) => set("password", v)} />
                  <FieldInput f={{ key: "name", label: tk("Nom du signataire (facultatif)"), type: "text" }} value={values.name} onChange={(v) => set("name", v)} />
                  <FieldInput f={{ key: "reason", label: tk("Motif (facultatif)"), type: "text", placeholder: tk("ex. : Approbation du contrat") }} value={values.reason} onChange={(v) => set("reason", v)} />
                  <FieldInput f={{ key: "location", label: tk("Lieu (facultatif)"), type: "text" }} value={values.location} onChange={(v) => set("location", v)} />
                </>
              )}
              {def.id === "metadonnees" && (
                <>
                  {([["title", t("Titre")], ["author", t("Auteur")], ["subject", t("Sujet")], ["keywords", t("Mots-clés")]] as const).map(([k, l]) => (
                    <FieldInput key={k} f={{ key: k, label: l, type: "text" }} value={values[k]} onChange={(v) => set(k, v)} />
                  ))}
                  <p className="text-xs text-muted">{t("Laisser un champ vide le supprime.")}</p>
                </>
              )}
              {def.id === "fusionner" && <p className="text-sm text-muted">{t("{length} documents seront fusionnés dans l'ordre indiqué.", { length: selected.length })}</p>}
              <button className="btn-primary" onClick={run} disabled={blocked}>
                <def.icon className="size-4" /> {" "}{t("Lancer")}
              </button>
              {missing.length > 0 && <p className="text-xs text-muted">{t("À renseigner :")}{" "} {missing.map((m) => m.label.toLowerCase()).join(", ")}.</p>}
            </div>
          )}
          {error && <p className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
          {job && <JobResult job={job} opId={opId} added={added} setAdded={setAdded} />}
        </section>
      </div>
    </div>
  );
}

async function postForm<T>(url: string, fd: FormData): Promise<T> {
  const r = await fetch(url, { method: "POST", body: fd, credentials: "same-origin" });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : t("Erreur {status}", { status: r.status }));
  return j as T;
}

function FieldInput({ f, value, onChange, pages }: { f: Field; value: unknown; onChange: (v: unknown) => void; pages?: number }) {
  const id = `f-${f.key}`;
  if (f.type === "checkbox")
    return (
      <label className="flex items-center gap-2 text-sm">
        <input id={id} type="checkbox" checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} className="size-4 accent-[#0f7a70]" /> {t(f.label)}
      </label>
    );
  return (
    <div>
      <label className="label" htmlFor={id}>{t(f.label)}</label>
      {f.type === "select" ? (
        <select id={id} className="input" value={String(value ?? f.default ?? "")} onChange={(e) => onChange(e.target.value)}>
          {f.options.map(([v, l]) => <option key={v} value={v}>{t(l)}</option>)}
        </select>
      ) : f.type === "color" ? (
        <input id={id} type="color" className="h-10 w-20 rounded-lg border border-line" value={String(value ?? f.default ?? "#000000")} onChange={(e) => onChange(e.target.value)} />
      ) : f.type === "number" ? (
        <input id={id} type="number" className="input w-32" min={f.min} max={f.max} value={String(value ?? f.default ?? "")} onChange={(e) => onChange(Number(e.target.value))} />
      ) : (
        <input id={id} type={f.type === "password" ? "password" : "text"} autoComplete={f.type === "password" ? "new-password" : "off"} className="input" value={String(value ?? "")}
          placeholder={"placeholder" in f && f.placeholder ? t(f.placeholder) : f.type === "pages" ? t("ex. : 1-3, 5, 8-") : ""} onChange={(e) => onChange(e.target.value)} />
      )}
      {"help" in f && f.help && <p className="mt-1 text-xs text-muted">{t(f.help)}</p>}
      {f.type === "pages" && pages ? <p className="mt-1 text-xs text-muted">{t("Le document a {pages} pages. « 8- » : de la page 8 à la fin.", { pages })}</p> : null}
    </div>
  );
}

function FileDrop({ accept, onFiles, label }: { accept: string; onFiles: (f: File[]) => void; label: string }) {
  const [over, setOver] = useState(false);
  return (
    <label
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); onFiles(Array.from(e.dataTransfer.files)); }}
      className={`flex cursor-pointer flex-col items-center gap-1 rounded-xl border-2 border-dashed px-4 py-6 text-center ${over ? "border-brand bg-brand-soft" : "border-line hover:border-brand/50"}`}
    >
      <FileUp className="size-7 text-brand" />
      <span className="font-semibold">{t("Déposez vos fichiers ici")}</span>
      <span className="text-sm text-muted">{label}</span>
      <input type="file" multiple accept={accept} hidden onChange={(e) => { onFiles(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
    </label>
  );
}

const INFO_LABELS: Record<string, (v: unknown) => string> = {
  gain_pct: (v) => t("Poids réduit de {v} %", { v }),
  avant_octets: (v) => t("Avant : {v}", { v: fmtSize(Number(v)) }),
  apres_octets: (v) => t("Après : {v}", { v: fmtSize(Number(v)) }),
  original_conserve: (v) => (v ? t("Le fichier était déjà optimisé : l'original est conservé") : ""),
  pages_traitees: (v) => tn(Number(v), "{n} page reconnue", "{n} pages reconnues"),
  mots: (v) => tn(Number(v), "{n} mot", "{n} mots"),
  tableaux: (v) => tn(Number(v), "{n} tableau détecté", "{n} tableaux détectés"),
  diapositives: (v) => tn(Number(v), "{n} diapositive", "{n} diapositives"),
  certificat: (v) => t("Certificat : {v}", { v }),
  chiffrement: (v) => t("Chiffrement {v}", { v }),
  fichiers: (v) => tn(Number(v), "{n} fichier converti", "{n} fichiers convertis"),
  titres: (v) => tn(Number(v), "{n} titre", "{n} titres"),
  paragraphes: (v) => tn(Number(v), "{n} paragraphe", "{n} paragraphes"),
  images: (v) => tn(Number(v), "{n} image", "{n} images"),
};

function JobResult({ job, opId, added, setAdded }: { job: Job; opId: string; added: string | null; setAdded: (s: string) => void }) {
  if (job.status === "erreur") return <p className="mt-5 rounded-lg bg-red-50 p-3 text-sm text-red-800">{tb(job.message)}</p>;
  if (job.status !== "termine")
    return (
      <div className="mt-5 border-t border-line pt-4">
        <div className="mb-2 flex items-center gap-2 text-sm font-semibold"><Loader2 className="size-4 animate-spin text-brand" /> {tb(job.message) || t("Traitement…")}</div>
        <Progress value={job.progress} />
      </div>
    );
  const res = (job.result ?? {}) as { output_name?: string; duration_ms?: number; info?: Record<string, unknown> };
  const name = String(res.output_name ?? "");
  const lines = Object.entries(res.info ?? {}).map(([k, v]) => INFO_LABELS[k]?.(v)).filter(Boolean);
  return (
    <div className="mt-5 border-t border-line pt-4">
      <div className="mb-2 flex items-center gap-2 font-semibold text-emerald-800">
        <CheckCircle2 className="size-5" /> {" "}{t("Terminé en {v} s", { v: ((res.duration_ms ?? 0) / 1000).toFixed(1) })}
      </div>
      {lines.length > 0 && <p className="mb-3 text-sm text-muted">{lines.join(" · ")}</p>}
      <div className="flex flex-wrap gap-2">
        <a className="btn-primary" href={`/api/operations/${opId}/download`}><Download className="size-4" /> {" "}{t("Télécharger {name}", { name })}</a>
        {name.endsWith(".pdf") &&
          (added ? (
            <a className="btn-outline" href={`#/document/${added}`}>{t("Ouvrir dans mes documents")}</a>
          ) : (
            <button className="btn-outline" onClick={() => api.post<{ id: string }>(`/api/operations/${opId}/import`).then((r) => setAdded(r.id))}>
              <FilePlus2 className="size-4" /> {" "}{t("Ajouter à mes documents")}
            </button>
          ))}
      </div>
    </div>
  );
}
