import { localeTag, t } from "./i18n";
import { tb } from "./i18n/server";
// Client de l'API locale DocVault. Toutes les requêtes restent sur ce poste (même origine).

export type Doc = {
  id: string;
  name: string;
  size: number;
  pages: number;
  indexed: number;
  texte_pret?: number;
  status: "fichier" | "en_attente" | "indexation" | "pret" | "erreur";
  progress: number;
  message: string | null;
  text_pages: number | null;
  created_at: number;
  conversations?: number;
};

export type Job = {
  id: string;
  status: "en_attente" | "en_cours" | "termine" | "erreur";
  progress: number;
  message: string | null;
  result?: Record<string, unknown> | null;
};

export type SummaryItem = {
  kind: string;
  label: string;
  summary: { content: string; created_at: number; duration_s: number; model: string } | null;
  job?: Job;
};

export type Source = { page: number; section: string | null; extrait: string; similarite: number; doc?: string; doc_id?: string };

export type MessageMeta = {
  sources?: Source[];
  pages_citees?: number[];
  pages_invalides?: (number | string)[];
  corrections?: { de: number; vers: number; doc?: string }[];
  chiffres_non_trouves?: string[];
  absent?: boolean;
  flags?: string[];
  duree_s?: number;
  modele?: string;
  fournisseur?: string;
  mode?: string;
  multi?: boolean;
  langue?: string;
  langue_demandee?: string;
  citations?: { doc: string; page: number }[];
  documents_cites?: string[];
  documents_en_attente?: string[];
  index_partiel?: number;
};

export type Message = { id: string; role: "user" | "assistant"; content: string; meta: MessageMeta | null; created_at: number };
export type ConvDoc = { id: string; name: string; label: string; position: number; pages: number; status: Doc["status"]; indexed: number; texte_pret: number; progress: number };
export type Conversation = {
  id: string; doc_id: string | null; title: string; created_at: number; updated_at: number; messages?: Message[];
  multi?: boolean; documents?: ConvDoc[];
};

export type Operation = {
  id: string;
  tool: string;
  inputs: { doc_ids: string[]; params: Record<string, unknown> };
  output_name: string | null;
  status: string;
  message: string | null;
  duration_ms: number | null;
  created_at: number;
};

export type Status = {
  version: string;
  llm: { ok: boolean; modele: string; fournisseur?: string | null; etat?: string; contexte: number; couches_gpu: number | null };
  embeddings: { ok: boolean };
  profil: string;
  gpu: string | null;
  office?: { ok: boolean; note: string };
  taches: Record<string, number>;
  donnees_octets: number;
  dossier_donnees: string;
  statistiques: { documents: number; pages: number; analyses: number };
  reseau: string;
};

export type ActiveModel = {
  provider: string | null;
  provider_nom: string | null;
  model: string;
  nom: string;
  contexte: number;
  etat: "pret" | "chargement" | "erreur" | "arrete";
  message: string;
  cible: { provider: string; model: string; nom: string } | null;
};

export type InstalledModel = { id: string; nom: string; taille_go: number | null; catalogue?: string | null; details?: string; charge?: boolean };

export type ProviderInfo = {
  id: string;
  kind: "integre" | "ollama" | "lmstudio" | "openai";
  nom: string;
  url: string;
  disponible: boolean;
  installes: InstalledModel[];
  erreur: string | null;
  peut_telecharger: boolean;
  peut_supprimer: boolean;
  retirable: boolean;
};

export type CatalogEntry = {
  id: string;
  nom: string;
  editeur: string;
  fichier: string;
  taille_go: number;
  memoire_go: number;
  parametres_md: number;
  actifs_md: number;
  contexte: number;
  licence: string;
  description: string;
  points_forts: string;
  ollama?: string;
  moe?: boolean;
  installe: boolean;
  recommande: boolean;
  evaluation: { niveau: "rapide" | "correct" | "lent" | "trop_lourd"; texte: string };
};

export type Download = {
  id: string;
  provider: string;
  catalogue: string | null;
  model: string | null;
  nom: string;
  statut: Job["status"];
  progression: number;
  message: string | null;
};

export type ModelsInfo = {
  actif: ActiveModel;
  materiel: { ram_go: number; gpu: string | null; vram_go: number; type: "cpu" | "nvidia" | "apple" | "vulkan"; systeme: string };
  fournisseurs: ProviderInfo[];
  catalogue: CatalogEntry[];
  telechargements: Download[];
  disque_libre_go: number;
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function handle<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let detail = t("Erreur {code}", { code: r.status });
    try {
      const j = await r.json();
      detail = typeof j.detail === "string" ? j.detail : detail;
    } catch {
      /* réponse non JSON */
    }
    if (r.status === 401) window.dispatchEvent(new Event("docvault:unauthorized"));
    throw new ApiError(r.status, tb(detail));
  }
  return r.json() as Promise<T>;
}

export const api = {
  get: <T>(url: string) => fetch(url, { credentials: "same-origin" }).then((r) => handle<T>(r)),
  post: <T>(url: string, body?: unknown) =>
    fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    }).then((r) => handle<T>(r)),
  put: <T>(url: string, body: unknown) =>
    fetch(url, {
      method: "PUT",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => handle<T>(r)),
  del: <T>(url: string) => fetch(url, { method: "DELETE", credentials: "same-origin" }).then((r) => handle<T>(r)),
};

export type UploadResult = { name: string; id?: string; pages?: number; error?: string; doublon?: boolean };

export function upload(files: File[], analyze: boolean, onProgress?: (p: number) => void): Promise<UploadResult[]> {
  return new Promise((resolve, reject) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    fd.append("analyze", analyze ? "true" : "false");
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/documents");
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress?.(e.loaded / e.total);
    xhr.onload = () => {
      if (xhr.status === 200) resolve(JSON.parse(xhr.responseText).results);
      else {
        let msg = t("Erreur {code}", { code: xhr.status });
        try {
          msg = JSON.parse(xhr.responseText).detail ?? msg;
        } catch {
          /* ignore */
        }
        reject(new ApiError(xhr.status, tb(msg)));
      }
    };
    xhr.onerror = () => reject(new ApiError(0, t("Impossible de joindre DocVault.")));
    xhr.send(fd);
  });
}

export type StreamHandlers = {
  onSources?: (s: Source[]) => void;
  onToken?: (t: string) => void;
  onFinal?: (m: Message) => void;
  onError?: (detail: string) => void;
};

/** Lit un flux SSE renvoyé par un POST (réponse du modèle mot à mot). */
export async function stream(url: string, body: unknown, h: StreamHandlers, signal?: AbortSignal) {
  const r = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
    signal,
  });
  if (!r.ok || !r.body) {
    await handle(r);
    return;
  }
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i: number;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, i);
      buf = buf.slice(i + 2);
      const ev = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (!ev || data === undefined) continue;
      const payload = JSON.parse(data);
      if (ev === "sources") h.onSources?.(payload);
      else if (ev === "token") h.onToken?.(payload.t);
      else if (ev === "final") h.onFinal?.({ id: payload.id, role: "assistant", content: payload.content, meta: payload.meta, created_at: Date.now() / 1000 });
      else if (ev === "error") h.onError?.(tb(payload.detail));
    }
  }
}

export const fmtSize = (n: number) =>
  n < 1024 ? `${n} o` : n < 1024 ** 2 ? `${(n / 1024).toFixed(0)} Ko` : n < 1024 ** 3 ? `${(n / 1024 ** 2).toFixed(1)} Mo` : `${(n / 1024 ** 3).toFixed(2)} Go`;

export const fmtDate = (ts: number) =>
  new Date(ts * 1000).toLocaleString(localeTag(), { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
