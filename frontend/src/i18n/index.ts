/**
 * Traductions de l'interface. Le texte français sert de clé (style gettext) : t("Mes documents").
 * Chaque langue a un fichier locales/<code>.json { "texte français": "traduction" } ; une clé absente
 * se replie sur la langue de repli (français ou anglais), puis sur le français.
 * Tout est inclus dans l'application : aucun fichier n'est téléchargé.
 */
export type LangCode =
  | "fr" | "en" | "es" | "pt" | "de" | "it" | "ar" | "zh" | "hi"
  | "sw" | "ha" | "yo" | "am" | "zu" | "bm" | "wo" | "son" | "ln";

export type Lang = {
  code: LangCode;
  /** nom dans la langue elle-même */
  name: string;
  /** nom en français, pour les infobulles */
  fr: string;
  group: "monde" | "afrique";
  rtl?: boolean;
  /** traduction faite sans relecture par un locuteur : signalée dans le sélecteur */
  review?: boolean;
  fallback: "fr" | "en";
};

export const LANGS: Lang[] = [
  { code: "fr", name: "Français", fr: "Français", group: "monde", fallback: "fr" },
  { code: "en", name: "English", fr: "Anglais", group: "monde", fallback: "fr" },
  { code: "es", name: "Español", fr: "Espagnol", group: "monde", fallback: "en" },
  { code: "pt", name: "Português", fr: "Portugais", group: "monde", fallback: "en" },
  { code: "de", name: "Deutsch", fr: "Allemand", group: "monde", fallback: "en" },
  { code: "it", name: "Italiano", fr: "Italien", group: "monde", fallback: "en" },
  { code: "ar", name: "العربية", fr: "Arabe", group: "monde", rtl: true, fallback: "en" },
  { code: "zh", name: "中文 (简体)", fr: "Chinois simplifié", group: "monde", fallback: "en" },
  { code: "hi", name: "हिन्दी", fr: "Hindi", group: "monde", fallback: "en" },
  { code: "sw", name: "Kiswahili", fr: "Swahili", group: "afrique", fallback: "en" },
  { code: "ha", name: "Hausa", fr: "Haoussa", group: "afrique", review: true, fallback: "en" },
  { code: "yo", name: "Yorùbá", fr: "Yoruba", group: "afrique", review: true, fallback: "en" },
  { code: "am", name: "አማርኛ", fr: "Amharique", group: "afrique", review: true, fallback: "en" },
  { code: "zu", name: "isiZulu", fr: "Zoulou", group: "afrique", review: true, fallback: "en" },
  { code: "bm", name: "Bamanankan", fr: "Bambara", group: "afrique", review: true, fallback: "fr" },
  { code: "wo", name: "Wolof", fr: "Wolof", group: "afrique", review: true, fallback: "fr" },
  { code: "son", name: "Koyraboro senni", fr: "Songhay", group: "afrique", review: true, fallback: "fr" },
  { code: "ln", name: "Lingála", fr: "Lingala", group: "afrique", review: true, fallback: "fr" },
];

const files = import.meta.glob("./locales/*.json", { eager: true, import: "default" }) as Record<string, Record<string, string>>;
const DICTS: Partial<Record<LangCode, Record<string, string>>> = {};
for (const [path, dict] of Object.entries(files)) DICTS[path.match(/(\w+)\.json$/)![1] as LangCode] = dict;

/** Part de l'interface traduite (0 à 1), par rapport aux langues complètes (la page Architecture n'est qu'en anglais). */
export function coverage(code: LangCode): number {
  if (code === "fr") return 1;
  const ref = Math.max(...Object.entries(DICTS).filter(([c]) => c !== "en").map(([, d]) => Object.keys(d!).length), 1);
  return Math.min(1, Object.keys(DICTS[code] ?? {}).length / ref);
}

const KEY = "docvault.langue";

function initial(): LangCode {
  try {
    const saved = localStorage.getItem(KEY) as LangCode | null;
    if (saved && LANGS.some((l) => l.code === saved)) return saved;
  } catch {
    /* stockage indisponible */
  }
  return "fr";
}

let current: LangCode = initial();
const listeners = new Set<() => void>();

export function getLang(): LangCode {
  return current;
}
export function langInfo(code: LangCode = current): Lang {
  return LANGS.find((l) => l.code === code)!;
}

export function setLang(code: LangCode) {
  current = code;
  try {
    localStorage.setItem(KEY, code);
  } catch {
    /* stockage indisponible : le choix vaut pour la session */
  }
  applyDocument();
  listeners.forEach((f) => f());
}
export function onLangChange(f: () => void): () => void {
  listeners.add(f);
  return () => listeners.delete(f);
}

/** Sens d'écriture et langue du document (lecteurs d'écran, césure, polices). */
export function applyDocument() {
  const l = langInfo();
  document.documentElement.lang = l.code;
  document.documentElement.dir = l.rtl ? "rtl" : "ltr";
}

function lookup(key: string): string {
  const l = langInfo();
  return DICTS[l.code]?.[key] ?? (l.fallback === "en" ? DICTS.en?.[key] : undefined) ?? key;
}

/**
 * Traduit un texte français. Les variables s'écrivent {nom} : t("{n} pages", { n: 12 }).
 * Pour les pluriels, utilisez tn().
 */
export function t(key: string, vars?: Record<string, unknown>): string {
  const s = lookup(key);
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? fmt(vars[k]) : m)) : s;
}

/** Singulier ou pluriel selon n (le français sert de clé pour les deux formes). */
export function tn(n: number, one: string, many: string, vars?: Record<string, unknown>): string {
  return t(n <= 1 ? one : many, { n, ...vars });
}

/** Marque un texte à traduire sans le traduire tout de suite (données définies hors des composants). */
export function tk(key: string): string {
  return key;
}

function fmt(v: unknown): string {
  return typeof v === "number" ? v.toLocaleString(localeTag()) : v == null ? "" : String(v);
}

/** Étiquette de langue pour Intl (dates, nombres). */
export function localeTag(): string {
  const c = current;
  // pas de données de dates pour ces langues dans les navigateurs : formats de l'Afrique francophone
  return c === "zh" ? "zh-CN" : c === "son" || c === "bm" || c === "wo" || c === "ln" ? "fr-FR" : c;
}
