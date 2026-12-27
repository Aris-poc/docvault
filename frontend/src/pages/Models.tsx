import { useCallback, useEffect, useState } from "react";
import {
  Check, ChevronDown, Cpu, Download, HardDrive, Loader2, MemoryStick, Plus, Server, ShieldCheck, Star, Trash2, TriangleAlert, X,
} from "lucide-react";
import { api, type CatalogEntry, type Download as Dl, type ModelsInfo, type ProviderInfo } from "../api";
import { useModels } from "../modelsStore";
import { ConfirmDialog, PageHeader, Progress } from "../components/ui";
import { localeTag, t } from "../i18n";
import { tb } from "../i18n/server";

const LEVEL: Record<CatalogEntry["evaluation"]["niveau"], [string, string]> = {
  rapide: [t("Rapide sur ce poste"), "bg-emerald-50 text-emerald-800"],
  correct: [t("Fonctionne bien"), "bg-sky-50 text-sky-800"],
  lent: [t("Fonctionne, mais lent"), "bg-amber-50 text-amber-800"],
  trop_lourd: [t("Trop lourd pour ce poste"), "bg-red-50 text-red-800"],
};
const ORDER = { rapide: 0, correct: 1, lent: 2, trop_lourd: 3 };
const fr = (n: number) => n.toLocaleString(localeTag(), { maximumFractionDigits: 1 });

export default function Models() {
  const { info, error: loadError, refresh } = useModels();
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showHeavy, setShowHeavy] = useState(false);

  const load = useCallback(() => refresh(), [refresh]);
  const reloadAfterAction = useCallback(() => refresh(false, true), [refresh]);
  // modèles ajoutés entre-temps dans Ollama ou LM Studio : la page se met à jour d'elle-même
  useEffect(() => {
    const timer = setInterval(load, 20000);
    return () => clearInterval(timer);
  }, [load]);

  const busy = info?.telechargements.some((d) => d.statut === "en_cours" || d.statut === "en_attente") || info?.actif.etat === "chargement";
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(load, 1500);
    return () => clearInterval(timer);
  }, [busy, load]);

  const act = async (fn: () => Promise<unknown>, ok?: string) => {
    setError(null);
    setNotice(null);
    try {
      await fn();
      if (ok) setNotice(ok);
    } catch (e) {
      setError((e as Error).message);
    }
    reloadAfterAction();
  };
  const use = (provider: string, model: string) => act(() => api.post("/api/models/active", { provider, model }));
  const download = (body: object) => act(() => api.post("/api/models/download", body));
  const cancel = (id: string) => act(() => api.post(`/api/models/downloads/${id}/cancel`));
  // confirmation dans une boîte DocVault (et non la fenêtre du navigateur)
  const [pending, setPending] = useState<
    { kind: "modele"; p: ProviderInfo; model: string; nom: string } | { kind: "serveur"; p: ProviderInfo } | null
  >(null);
  const remove = (p: ProviderInfo, model: string, nom: string) => setPending({ kind: "modele", p, model, nom });
  const confirmRemove = async () => {
    if (!pending) return;
    setError(null);
    setNotice(null);
    if (pending.kind === "modele") {
      await api.del(`/api/models/${encodeURIComponent(pending.p.id)}/${encodeURIComponent(pending.model)}`);
      setNotice(t("« {nom} » a été supprimé.", { nom: pending.nom }));
    } else {
      await api.del(`/api/models/providers/${pending.p.id}`);
      setNotice(t("{nom} a été retiré.", { nom: pending.p.nom }));
    }
    await reloadAfterAction();          // la liste est à jour avant que la boîte se ferme
    setPending(null);
  };

  if (!info)
    return (
      <div className="mx-auto flex max-w-6xl items-center gap-2 px-5 py-8 text-muted lg:px-10">
        {loadError ? <span className="text-red-700">{loadError}</span> : <><Loader2 className="size-4 animate-spin" /> {" "}{t("Recherche du matériel et des modèles…")}</>}
      </div>
    );

  const a = info.actif;
  const hw = info.materiel;
  const dlFor = (pred: (d: Dl) => boolean) => info.telechargements.find((d) => pred(d) && (d.statut === "en_cours" || d.statut === "en_attente"));
  const lastFor = (pred: (d: Dl) => boolean) => info.telechargements.find(pred);
  const builtin = info.fournisseurs.find((p) => p.kind === "integre")!;
  const toDownload = info.catalogue
    .filter((e) => !e.installe)
    .sort((x, y) => Number(y.recommande) - Number(x.recommande) || ORDER[x.evaluation.niveau] - ORDER[y.evaluation.niveau] || y.parametres_md - x.parametres_md);
  const fitting = toDownload.filter((e) => e.evaluation.niveau !== "trop_lourd");
  const heavy = toDownload.filter((e) => e.evaluation.niveau === "trop_lourd");
  const others = info.fournisseurs.filter((p) => p.kind !== "integre");
  const recommendedId = info.catalogue.find((e) => e.recommande)?.id;

  return (
    <div className="mx-auto max-w-6xl px-5 py-8 lg:px-10">
      <PageHeader
        title={t("Modèles d'IA")}
        subtitle={t("Choisissez le modèle qui lit vos documents et répond à vos questions. Les modèles téléchargés restent sur ce poste ; vos conversations sont conservées quand vous changez de modèle.")}
      />

      <div className="mb-6 grid gap-4 md:grid-cols-2">
        <section className="card p-5">
          <h2 className="mb-2 text-sm font-semibold text-muted">{t("Modèle utilisé")}</h2>
          <div className="flex items-center gap-2 text-lg font-semibold">
            {a.etat === "chargement" ? <Loader2 className="size-5 animate-spin text-brand" /> : a.etat === "erreur" ? <TriangleAlert className="size-5 text-amber-600" /> : <Cpu className="size-5 text-brand" />}
            {a.etat === "chargement" ? t("Chargement de {v}", { v: a.cible?.nom ?? "…" }) : a.nom || t("Aucun")}
          </div>
          <p className="mt-1 text-sm text-muted">
            {t("{provider_nom} · contexte de {v} jetons", { provider_nom: a.provider_nom, v: fr(a.contexte) })}
          </p>
          {a.etat === "chargement" && <p className="mt-2 text-sm text-muted">{t("Le modèle se charge en mémoire (quelques secondes à une minute).")}</p>}
          {a.etat === "erreur" && a.message && <p className="mt-2 rounded-lg bg-amber-50 p-2.5 text-sm text-amber-900">{tb(a.message)}</p>}
        </section>
        <section className="card p-5">
          <h2 className="mb-2 text-sm font-semibold text-muted">{t("Votre poste")}</h2>
          <ul className="space-y-1.5 text-sm">
            <li className="flex items-center gap-2"><MemoryStick className="size-4 text-muted" /> {" "}{t("{v} Go de mémoire vive", { v: fr(hw.ram_go) })}</li>
            <li className="flex items-center gap-2">
              <Cpu className="size-4 text-muted" />
              {hw.type === "nvidia" ? `${hw.gpu} (${fr(hw.vram_go)} Go)` : hw.type === "apple" ? `${hw.gpu}` : hw.type === "vulkan" ? `${hw.gpu ?? t("Carte graphique")} (Vulkan)` : t("Calcul sur le processeur")}
            </li>
            <li className="flex items-center gap-2"><HardDrive className="size-4 text-muted" /> {" "}{t("{v} Go libres pour les modèles", { v: fr(info.disque_libre_go) })}</li>
          </ul>
          <p className="mt-2 text-xs text-muted">{t("Les indications « rapide », « lent »… sont des estimations d'après la mémoire de ce poste.")}</p>
        </section>
      </div>

      {error && <p className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {notice && <p className="mb-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}

      {/* ------------------------------------------------ installés */}
      <h2 className="mb-3 text-lg font-semibold">{t("Installés sur ce poste")}</h2>
      <div className="mb-8 space-y-4">
        {[builtin, ...others.filter((p) => p.installes.length > 0)].map((p) => (
          <section key={p.id} className="card overflow-hidden">
            <div className="flex items-center gap-2 border-b border-line bg-slate-50/60 px-5 py-2.5 text-sm font-semibold">
              <Server className="size-4 text-muted" /> {p.nom}
              {p.kind !== "integre" && <span className="font-normal text-muted">· {p.url}</span>}
            </div>
            {p.installes.length === 0 && <p className="px-5 py-4 text-sm text-muted">{t("Aucun modèle de langage dans ce dossier.")}</p>}
            <ul className="divide-y divide-line">
              {p.installes.map((m) => {
                const current = a.provider === p.id && a.model === m.id;
                const loadingThis = a.etat === "chargement" && a.cible?.provider === p.id && a.cible?.model === m.id;
                return (
                  <li key={m.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2 font-medium">
                        {m.nom}
                        {m.catalogue && m.catalogue === recommendedId && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-brand px-2 py-0.5 text-[11px] font-semibold text-white"><Star className="size-3" /> {" "}{t("Recommandé pour ce poste")}</span>
                        )}
                      </div>
                      <div className="text-xs text-muted">
                        {[m.taille_go ? `${fr(m.taille_go)} Go` : null, m.details, p.kind === "integre" ? m.id : null].filter(Boolean).join(" · ")}
                      </div>
                    </div>
                    {current ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2.5 py-1 text-xs font-semibold text-brand-dark"><Check className="size-3.5" /> {" "}{t("Utilisé")}</span>
                    ) : loadingThis ? (
                      <span className="inline-flex items-center gap-1.5 text-sm text-muted"><Loader2 className="size-4 animate-spin" /> {" "}{t("Chargement…")}</span>
                    ) : (
                      <button className="btn-outline" disabled={a.etat === "chargement"} onClick={() => use(p.id, m.id)}>{t("Utiliser")}</button>
                    )}
                    {p.peut_supprimer && !current && (
                      <button className="btn-ghost px-2" title={t("Supprimer ce modèle")} aria-label={t("Supprimer {nom}", { nom: m.nom })} onClick={() => remove(p, m.id, m.nom)}>
                        <Trash2 className="size-4" />
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>

      {/* ------------------------------------------------ à télécharger */}
      <h2 className="mb-1 text-lg font-semibold">{t("À télécharger pour DocVault")}</h2>
      <p className="mb-3 text-sm text-muted">
        {t("Classés selon ce que ce poste peut faire tourner. Tous sont sous licence Apache 2.0 ; chaque fichier est vérifié par son empreinte SHA-256.")}
      </p>
      <div className="mb-3 grid gap-3 md:grid-cols-2">
        {fitting.map((e) => (
          <CatalogCard key={e.id} e={e} dl={dlFor((d) => d.catalogue === e.id)} last={lastFor((d) => d.catalogue === e.id)}
            onDownload={() => download({ provider: "integre", catalogue: e.id })} onCancel={cancel} />
        ))}
        {fitting.length === 0 && <p className="text-sm text-muted">{t("Tous les modèles adaptés à ce poste sont déjà installés.")}</p>}
      </div>
      {heavy.length > 0 && (
        <div className="mb-8">
          <button className="btn-ghost px-1 text-sm" onClick={() => setShowHeavy(!showHeavy)} aria-expanded={showHeavy}>
            <ChevronDown className={`size-4 transition-transform ${showHeavy ? "rotate-180" : ""}`} /> {" "}{t("Modèles trop lourds pour ce poste ({length})", { length: heavy.length })}
          </button>
          {showHeavy && (
            <div className="mt-3 grid gap-3 md:grid-cols-2">
              {heavy.map((e) => <CatalogCard key={e.id} e={e} onDownload={() => undefined} onCancel={cancel} disabled />)}
            </div>
          )}
        </div>
      )}
      <p className="mb-8 flex gap-2 rounded-lg border border-line bg-white p-3 text-sm text-muted">
        <ShieldCheck className="mt-0.5 size-4 shrink-0 text-brand" />
        {t("Le téléchargement d'un modèle est la seule connexion à Internet que DocVault peut faire, et seulement à votre demande. Il récupère un fichier public (Hugging Face) ; aucun document ni aucune question n'est envoyé.")}
      </p>

      {/* ------------------------------------------------ autres logiciels */}
      <h2 className="mb-1 text-lg font-semibold">{t("Autres logiciels d'IA sur ce poste")}</h2>
      <p className="mb-3 text-sm text-muted">
        {t("DocVault peut aussi utiliser les modèles d'Ollama, de LM Studio ou de tout serveur local compatible avec l'API OpenAI (vLLM, LocalAI, Jan…). La recherche dans les documents reste assurée par DocVault.")}
      </p>
      <div className="space-y-4">
        {others.map((p) => (
          <ProviderCard key={p.id} p={p} info={info} onDownload={download} onCancel={cancel}
            onRemove={() => setPending({ kind: "serveur", p })} />
        ))}
        <AddServer onAdd={(nom, url) => act(() => api.post("/api/models/providers", { nom, url }), t("Serveur ajouté."))} />
      </div>
      <ConfirmDialog
        open={!!pending}
        title={pending?.kind === "serveur" ? t("Retirer ce serveur ?") : t("Supprimer ce modèle ?")}
        confirmLabel={pending?.kind === "serveur" ? t("Retirer") : t("Supprimer")}
        onCancel={() => setPending(null)}
        onConfirm={confirmRemove}
      >
        {pending?.kind === "modele" ? (
          pending.p.kind === "integre"
            ? <>{t("« {nom} » sera effacé de ce poste ({model}). Vous pourrez le retélécharger depuis cette page. Vos conversations sont conservées.", { nom: pending.nom, model: pending.model })}</>
            : <>{t("« {nom} » sera supprimé de {nom2}. Vous pourrez le retélécharger. Vos conversations sont conservées.", { nom: pending.nom, nom2: pending.p.nom })}</>
        ) : pending?.kind === "serveur" ? (
          <>{t("« {nom} » ({url}) ne sera plus utilisé par DocVault. Le serveur lui-même et ses modèles ne sont pas modifiés.", { nom: pending.p.nom, url: pending.p.url })}</>
        ) : null}
      </ConfirmDialog>
    </div>
  );
}

function CatalogCard({ e, dl, last, onDownload, onCancel, disabled }: {
  e: CatalogEntry; dl?: Dl; last?: Dl; onDownload: () => void; onCancel: (id: string) => void; disabled?: boolean;
}) {
  const [label, cls] = LEVEL[e.evaluation.niveau];
  return (
    <article className={`card flex flex-col p-4 ${e.recommande ? "ring-2 ring-brand/40" : ""}`}>
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">{e.nom}</h3>
        {e.recommande && <span className="inline-flex items-center gap-1 rounded-full bg-brand px-2 py-0.5 text-[11px] font-semibold text-white"><Star className="size-3" /> {" "}{t("Recommandé pour ce poste")}</span>}
      </div>
      <div className="mb-2 text-xs text-muted">{t("{editeur} · {v} Go à télécharger · environ {v2} Go de mémoire", { editeur: e.editeur, v: fr(e.taille_go), v2: fr(e.memoire_go) })}{e.moe ? t(" · modèle à experts") : ""}</div>
      <p className="mb-2 text-sm">{e.description}</p>
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
        <span className={`rounded-full px-2 py-0.5 font-semibold ${cls}`}>{label}</span>
        <span className="text-muted">{e.evaluation.texte}</span>
      </div>
      <div className="mt-auto">
        {dl ? (
          <div>
            <div className="mb-1 flex items-center justify-between text-xs text-muted">
              <span>{dl.statut === "en_attente" ? t("En attente…") : tb(dl.message)}</span>
              <button className="btn-ghost px-1.5 py-0.5 text-xs" onClick={() => onCancel(dl.id)}><X className="size-3.5" /> {" "}{t("Annuler")}</button>
            </div>
            <Progress value={dl.progression} />
          </div>
        ) : (
          <>
            {last?.statut === "erreur" && <p className="mb-2 text-xs text-red-700">{tb(last.message)}</p>}
            <button className="btn-primary" disabled={disabled} onClick={onDownload}>
              <Download className="size-4" /> {" "}{t("Télécharger ({v} Go)", { v: fr(e.taille_go) })}
            </button>
          </>
        )}
      </div>
    </article>
  );
}

function ProviderCard({ p, info, onDownload, onCancel, onRemove }: {
  p: ProviderInfo; info: ModelsInfo; onDownload: (b: object) => void; onCancel: (id: string) => void; onRemove: () => void;
}) {
  const [name, setName] = useState("");
  const installed = new Set(p.installes.map((m) => m.id));
  const running = info.telechargements.filter((d) => d.provider === p.id && (d.statut === "en_cours" || d.statut === "en_attente"));
  const failed = info.telechargements.find((d) => d.provider === p.id && d.statut === "erreur");
  const suggestions = info.catalogue.filter((e) => e.ollama && !installed.has(e.ollama) && e.evaluation.niveau !== "trop_lourd");
  return (
    <section className="card p-5">
      <div className="mb-1 flex flex-wrap items-center gap-2">
        <h3 className="font-semibold">{p.nom}</h3>
        <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${p.disponible ? "bg-emerald-50 text-emerald-800" : "bg-gray-100 text-gray-700"}`}>
          {p.disponible ? t("Détecté · {length} modèle(s)", { length: p.installes.length }) : t("Non détecté")}
        </span>
        <span className="text-xs text-muted">{p.url}</span>
        {p.retirable && <button className="btn-ghost ms-auto px-2 text-xs" onClick={onRemove}>{t("Retirer")}</button>}
      </div>
      {!p.disponible && (
        <p className="text-sm text-muted">
          {p.kind === "ollama" && t("Installez Ollama (ollama.com) puis lancez-le : ses modèles apparaîtront ici et vous pourrez en télécharger depuis cette page.")}
          {p.kind === "lmstudio" && t("Dans LM Studio, activez le serveur local (onglet Developer, « Start server ») : ses modèles apparaîtront ici.")}
          {p.kind === "openai" && t("Ce serveur ne répond pas. Vérifiez qu'il est lancé.")}
        </p>
      )}
      {p.disponible && p.kind === "lmstudio" && <p className="text-sm text-muted">{t("Les modèles se téléchargent dans LM Studio ; ils apparaissent ensuite dans « Installés sur ce poste » et dans le sélecteur du chat.")}</p>}
      {p.disponible && p.kind === "ollama" && (
        <div className="mt-2">
          {running.map((d) => (
            <div key={d.id} className="mb-2">
              <div className="mb-1 flex items-center justify-between text-xs text-muted">
                <span><b>{d.nom}</b> — {d.statut === "en_attente" ? t("en attente…") : tb(d.message)}</span>
                <button className="btn-ghost px-1.5 py-0.5 text-xs" onClick={() => onCancel(d.id)}><X className="size-3.5" /> {" "}{t("Annuler")}</button>
              </div>
              <Progress value={d.progression} />
            </div>
          ))}
          {failed && running.length === 0 && <p className="mb-2 text-xs text-red-700">{failed.nom} : {tb(failed.message)}</p>}
          {suggestions.length > 0 && (
            <>
              <div className="mb-1.5 text-sm text-muted">{t("Suggestions adaptées à ce poste :")}</div>
              <div className="mb-3 flex flex-wrap gap-2">
                {suggestions.map((e) => (
                  <button key={e.id} className="rounded-full border border-line px-3 py-1 text-sm hover:border-brand hover:bg-brand-soft" title={e.evaluation.texte}
                    onClick={() => onDownload({ provider: p.id, model: e.ollama })}>
                    <Download className="me-1 inline size-3.5" />{e.nom} <span className="text-muted">({e.ollama})</span>
                  </button>
                ))}
              </div>
            </>
          )}
          <form className="flex gap-2" onSubmit={(ev) => { ev.preventDefault(); if (name.trim()) { onDownload({ provider: p.id, model: name.trim() }); setName(""); } }}>
            <input className="input max-w-xs" value={name} onChange={(ev) => setName(ev.target.value)} placeholder={t("Autre modèle, ex. : mistral-small3.2")} aria-label={t("Nom du modèle Ollama")} />
            <button className="btn-outline" disabled={!name.trim()}><Download className="size-4" /> {" "}{t("Télécharger via Ollama")}</button>
          </form>
          <p className="mt-1.5 text-xs text-muted">{t("Ollama télécharge depuis son propre registre ; DocVault suit la progression.")}</p>
        </div>
      )}
    </section>
  );
}

function AddServer({ onAdd }: { onAdd: (nom: string, url: string) => void }) {
  const [open, setOpen] = useState(false);
  const [nom, setNom] = useState("");
  const [url, setUrl] = useState("http://127.0.0.1:8000");
  if (!open)
    return (
      <button className="btn-outline" onClick={() => setOpen(true)}><Plus className="size-4" /> {" "}{t("Ajouter un autre serveur local")}</button>
    );
  return (
    <form className="card flex flex-wrap items-end gap-3 p-5" onSubmit={(e) => { e.preventDefault(); onAdd(nom, url); setOpen(false); }}>
      <label className="text-sm">
        <span className="mb-1 block font-medium">{t("Nom")}</span>
        <input className="input" value={nom} onChange={(e) => setNom(e.target.value)} placeholder={t("ex. : vLLM")} />
      </label>
      <label className="min-w-[260px] flex-1 text-sm">
        <span className="mb-1 block font-medium">{t("Adresse (sur ce poste)")}</span>
        <input className="input" value={url} onChange={(e) => setUrl(e.target.value)} />
      </label>
      <button className="btn-primary" type="submit">{t("Ajouter")}</button>
      <button className="btn-ghost" type="button" onClick={() => setOpen(false)}>{t("Annuler")}</button>
      <p className="w-full text-xs text-muted">{t("Serveur compatible avec l'API OpenAI (/v1/chat/completions). Seules les adresses de ce poste (127.0.0.1, localhost) sont acceptées.")}</p>
    </form>
  );
}
