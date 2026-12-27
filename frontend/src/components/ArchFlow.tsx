import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw } from "lucide-react";
import { t } from "../i18n";

/**
 * Schéma animé de l'architecture : les briques de DocVault et le trajet d'une demande entre elles.
 * Trois scénarios (import, question, outil PDF) ; un point lumineux suit chaque échange, une légende l'explique.
 * Sans animation si le système le demande (prefers-reduced-motion) : on avance alors étape par étape.
 */

/** Texte SVG qui rétrécit pour tenir dans la brique (titres longs, traductions). */
function FitText({ max, size, children, ...rest }: { max: number; size: number; children: string } & React.SVGProps<SVGTextElement>) {
  const ref = useRef<SVGTextElement>(null);
  const [fs, setFs] = useState(size);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const fit = () => {
      el.style.fontSize = `${size}px`;
      const w = el.getComputedTextLength();
      setFs(w > max ? Math.max(9, Math.floor((size * max * 10) / w) / 10) : size);
    };
    fit();
    document.fonts?.ready.then(fit).catch(() => {});
  }, [children, max, size]);
  return (
    <text ref={ref} {...rest} style={{ fontSize: `${fs}px` }}>
      {children}
    </text>
  );
}

type NodeId = "nav" | "api" | "queue" | "llm" | "embed" | "ocr" | "office" | "pdf" | "sqlite" | "files";
type Node = { id: NodeId; x: number; y: number; w: number; title: string; sub: string; dark?: boolean };
type Step = { from: NodeId; to: NodeId; text: string; also?: NodeId[] };

const H = 62;
const ROWS = [64, 196, 336, 472];

const NODES: Node[] = [
  { id: "nav", x: 570, y: ROWS[0], w: 230, title: t("Interface DocVault"), sub: "React · 127.0.0.1" },
  { id: "api", x: 450, y: ROWS[1], w: 210, title: t("API DocVault"), sub: "Python · FastAPI", dark: true },
  { id: "queue", x: 720, y: ROWS[1], w: 210, title: t("File de tâches"), sub: "SQLite" },
  { id: "llm", x: 230, y: ROWS[2], w: 160, title: t("Modèle de langage"), sub: "llama.cpp", dark: true },
  { id: "embed", x: 400, y: ROWS[2], w: 160, title: t("Recherche sémantique"), sub: "bge-m3" },
  { id: "ocr", x: 570, y: ROWS[2], w: 160, title: "OCR", sub: "OnnxTR" },
  { id: "office", x: 740, y: ROWS[2], w: 160, title: t("Conversions"), sub: "LibreOffice" },
  { id: "pdf", x: 910, y: ROWS[2], w: 160, title: t("Outils PDF"), sub: "pypdf · PDFium" },
  { id: "sqlite", x: 450, y: ROWS[3], w: 210, title: t("Base SQLite"), sub: t("texte, index, conversations"), dark: true },
  { id: "files", x: 720, y: ROWS[3], w: 210, title: t("Dossier data"), sub: t("vos PDF et les fichiers produits") },
];
const LAYER_LABELS = [t("Votre navigateur"), t("Application"), t("Moteurs locaux"), t("Données")];

/** Liaisons dessinées en permanence (en gris), dans le sens de la flèche la plus courante. */
const LINKS: [NodeId, NodeId][] = [
  ["nav", "api"], ["api", "queue"], ["api", "llm"], ["api", "embed"], ["api", "sqlite"], ["api", "files"],
  ["queue", "llm"], ["queue", "embed"], ["queue", "ocr"], ["queue", "office"], ["queue", "pdf"], ["queue", "sqlite"],
  ["queue", "files"],
];

const SCENARIOS: { id: string; label: string; steps: Step[] }[] = [
  {
    id: "import",
    label: t("Importer un document"),
    steps: [
      { from: "nav", to: "api", text: t("Vous déposez un PDF : l'interface l'envoie à l'API, sans quitter ce poste.") },
      { from: "api", to: "files", text: t("Le fichier est contrôlé (vrai PDF, taille, pages) puis rangé dans le dossier data.") },
      { from: "api", to: "queue", text: t("L'analyse est confiée à la file de tâches : vous pouvez continuer à travailler.") },
      { from: "queue", to: "ocr", text: t("Le texte de chaque page est extrait ; les pages scannées passent par l'OCR.") },
      { from: "queue", to: "embed", text: t("Le texte est découpé en passages, puis bge-m3 calcule le « vecteur » qui représente le sens de chacun.") },
      { from: "queue", to: "sqlite", text: t("Passages, index par mots-clés et vecteurs sont enregistrés dans la base SQLite.") },
      { from: "queue", to: "llm", text: t("Le modèle de langage lit le document par groupes de pages et rédige sa fiche d'identité.") },
      { from: "api", to: "nav", text: t("L'interface affiche « Prêt » : le document peut être interrogé.") },
    ],
  },
  {
    id: "question",
    label: t("Poser une question"),
    steps: [
      { from: "nav", to: "api", text: t("Votre question part vers l'API.") },
      { from: "api", to: "embed", text: t("La question est transformée en vecteur, pour chercher aussi par le sens.") },
      { from: "api", to: "sqlite", text: t("Recherche par mots-clés et par le sens dans l'index : les meilleurs passages sont retenus, avec leur page.") },
      { from: "api", to: "llm", text: t("Seuls ces passages sont confiés au modèle de langage, avec la consigne de tout citer et de ne rien inventer.") },
      { from: "llm", to: "api", text: t("La réponse revient mot à mot ; chaque citation est contrôlée contre le texte réel de la page.") },
      { from: "api", to: "nav", text: t("La réponse s'affiche avec ses citations : un clic montre la page.") },
    ],
  },
  {
    id: "tool",
    label: t("Utiliser un outil PDF"),
    steps: [
      { from: "nav", to: "api", text: t("Vous choisissez un outil : fusion, compression, OCR, signature, conversion…") },
      { from: "api", to: "queue", text: t("Le travail passe par la file de tâches, qui suit sa progression.") },
      { from: "queue", to: "pdf", also: ["office"], text: t("Les bibliothèques PDF traitent le fichier ; LibreOffice prend le relais pour Word, Excel et PowerPoint.") },
      { from: "queue", to: "files", text: t("Un nouveau fichier est créé dans le dossier data : l'original n'est jamais modifié.") },
      { from: "api", to: "nav", text: t("Le résultat est prêt à télécharger, et reste dans l'historique.") },
    ],
  },
];

const TRAVEL = 1100;   // ms : trajet du point
const HOLD = 2600;     // ms : temps de lecture de la légende

const byId = Object.fromEntries(NODES.map((n) => [n.id, n])) as Record<NodeId, Node>;

/** Courbe entre deux briques : du bas de l'une au haut de l'autre (ou l'inverse si l'on remonte). */
function pathBetween(a: NodeId, b: NodeId): string {
  const A = byId[a], B = byId[b];
  if (A.y === B.y) {
    const dir = B.x > A.x ? 1 : -1;
    const x1 = A.x + (dir * A.w) / 2, x2 = B.x - (dir * B.w) / 2;
    return `M ${x1} ${A.y} L ${x2} ${B.y}`;
  }
  const down = B.y > A.y;
  const y1 = A.y + (down ? H / 2 : -H / 2), y2 = B.y + (down ? -H / 2 : H / 2);
  const my = (y1 + y2) / 2;
  return `M ${A.x} ${y1} C ${A.x} ${my}, ${B.x} ${my}, ${B.x} ${y2}`;
}

function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(() => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false);
  useEffect(() => {
    const m = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!m) return;
    const f = () => setReduced(m.matches);
    m.addEventListener("change", f);
    return () => m.removeEventListener("change", f);
  }, []);
  return reduced;
}

export default function ArchFlow() {
  const reduced = usePrefersReducedMotion();
  const [scenario, setScenario] = useState(0);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(!reduced);
  const [visible, setVisible] = useState(false);
  const [dot, setDot] = useState<{ x: number; y: number } | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const activePath = useRef<SVGPathElement>(null);
  const scroller = useRef<HTMLDivElement>(null);

  const steps = SCENARIOS[scenario].steps;
  const cur = steps[step];

  // ne joue que lorsque le schéma est à l'écran
  useEffect(() => {
    const el = box.current;
    if (!el || !("IntersectionObserver" in window)) return setVisible(true);
    const o = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { threshold: 0.35 });
    o.observe(el);
    return () => o.disconnect();
  }, []);

  // déplacement du point le long du trajet actif
  useEffect(() => {
    const p = activePath.current;
    if (!p) return;
    const len = p.getTotalLength();
    const end = p.getPointAtLength(len);
    if (reduced || !visible) {
      setDot({ x: end.x, y: end.y });
      return;
    }
    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      const k = Math.min(1, (now - t0) / TRAVEL);
      const e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;   // accélère puis ralentit
      const pt = p.getPointAtLength(e * len);
      setDot({ x: pt.x, y: pt.y });
      if (k < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [scenario, step, reduced, visible]);

  // petit écran : le schéma défile pour garder l'échange en cours au centre
  useEffect(() => {
    const el = scroller.current;
    if (!el || el.scrollWidth <= el.clientWidth) return;
    const mid = (byId[cur.from].x + byId[cur.to].x) / 2;
    el.scrollTo({ left: (mid / 1000) * el.scrollWidth - el.clientWidth / 2, behavior: reduced ? "auto" : "smooth" });
  }, [cur, reduced]);

  // passage automatique à l'étape suivante, puis au scénario suivant
  useEffect(() => {
    if (!playing || !visible || reduced) return;
    const id = setTimeout(() => {
      if (step < steps.length - 1) setStep(step + 1);
      else {
        setScenario((scenario + 1) % SCENARIOS.length);
        setStep(0);
      }
    }, TRAVEL + HOLD);
    return () => clearTimeout(id);
  }, [playing, visible, reduced, step, steps.length, scenario]);

  const go = useCallback((s: number) => {
    setStep(Math.max(0, Math.min(steps.length - 1, s)));
  }, [steps.length]);

  const lit = useMemo(() => new Set<NodeId>([cur.from, cur.to, ...(cur.also ?? [])]), [cur]);
  const done = useMemo(() => {
    const s = new Set<NodeId>();
    steps.slice(0, step).forEach((st) => [st.from, st.to, ...(st.also ?? [])].forEach((n) => s.add(n)));
    return s;
  }, [steps, step]);

  return (
    <div ref={box} className="card overflow-hidden">
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3" role="tablist" aria-label={t("Scénarios")}>
        {SCENARIOS.map((sc, i) => (
          <button
            key={sc.id}
            role="tab"
            aria-selected={i === scenario}
            onClick={() => {
              setScenario(i);
              setStep(0);
            }}
            className={`rounded-full px-3.5 py-1.5 text-sm font-semibold transition-colors ${
              i === scenario ? "bg-ink text-white" : "text-ink-soft hover:bg-canvas"
            }`}
          >
            {sc.label}
          </button>
        ))}
        <div className="ms-auto flex items-center gap-1">
          <button className="btn-ghost px-2" onClick={() => go(step - 1)} disabled={step === 0} aria-label={t("Étape précédente")} title={t("Étape précédente")}>
            <ChevronLeft className="size-4 rtl:rotate-180" />
          </button>
          {!reduced && (
            <button className="btn-ghost px-2" onClick={() => setPlaying((p) => !p)} aria-label={playing ? t("Pause") : t("Lecture")} title={playing ? t("Pause") : t("Lecture")}>
              {playing ? <Pause className="size-4" /> : <Play className="size-4" />}
            </button>
          )}
          <button className="btn-ghost px-2" onClick={() => go(step + 1)} disabled={step === steps.length - 1} aria-label={t("Étape suivante")} title={t("Étape suivante")}>
            <ChevronRight className="size-4 rtl:rotate-180" />
          </button>
          <button className="btn-ghost px-2" onClick={() => go(0)} aria-label={t("Recommencer")} title={t("Recommencer")}>
            <RotateCcw className="size-4" />
          </button>
        </div>
      </div>

      <div ref={scroller} className="overflow-x-auto bg-[radial-gradient(circle_at_1px_1px,rgb(19_40_74/0.07)_1px,transparent_0)] [background-size:18px_18px]" dir="ltr">
        <svg viewBox="0 0 1000 520" className="block w-full min-w-[720px]" role="img" aria-label={t("Schéma des briques de DocVault")}>
          <defs>
            <filter id="arch-glow" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="5" result="b" />
              <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
            <marker id="arch-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" fill="var(--color-brand)" />
            </marker>
          </defs>

          {LAYER_LABELS.map((l, i) => (
            <text key={l} x={18} y={ROWS[i] + 5} className="fill-[var(--color-muted)] text-[13px] font-semibold">{l}</text>
          ))}
          {[1, 2, 3].map((i) => (
            <line key={i} x1={18} x2={990} y1={(ROWS[i - 1] + ROWS[i]) / 2} y2={(ROWS[i - 1] + ROWS[i]) / 2} stroke="var(--color-line)" strokeDasharray="2 6" />
          ))}

          {LINKS.map(([a, b]) => (
            <path key={a + b} d={pathBetween(a, b)} fill="none" stroke="rgb(19 40 74 / 0.13)" strokeWidth={1.5} />
          ))}

          <path
            key={`${scenario}-${step}`}
            ref={activePath}
            d={pathBetween(cur.from, cur.to)}
            fill="none"
            stroke="var(--color-brand)"
            strokeWidth={2.5}
            markerEnd="url(#arch-arrow)"
            className={reduced ? "" : "arch-flow"}
          />
          {cur.also?.map((n) => (
            <path key={n} d={pathBetween(cur.from, n)} fill="none" stroke="var(--color-brand)" strokeWidth={2} strokeOpacity={0.55} markerEnd="url(#arch-arrow)" className={reduced ? "" : "arch-flow"} />
          ))}

          {NODES.map((n) => {
            const on = lit.has(n.id);
            const was = !on && done.has(n.id);
            return (
              <g key={n.id} transform={`translate(${n.x - n.w / 2} ${n.y - H / 2})`} className="arch-node" style={{ opacity: on || was ? 1 : 0.62 }}>
                <rect
                  width={n.w}
                  height={H}
                  rx={12}
                  fill={on ? "var(--color-brand-soft)" : n.dark ? "var(--color-ink)" : "white"}
                  stroke={on ? "var(--color-brand)" : n.dark ? "var(--color-ink)" : "var(--color-line)"}
                  strokeWidth={on ? 2.5 : 1}
                />
                <FitText max={n.w - 20} size={14.5} x={n.w / 2} y={26} textAnchor="middle" className="font-bold" fill={on ? "var(--color-brand-dark)" : n.dark ? "white" : "var(--color-ink)"}>
                  {n.title}
                </FitText>
                <FitText max={n.w - 20} size={11.5} x={n.w / 2} y={45} textAnchor="middle" fill={on ? "var(--color-brand-dark)" : n.dark ? "rgb(255 255 255 / 0.65)" : "var(--color-muted)"}>
                  {n.sub}
                </FitText>
              </g>
            );
          })}

          {dot && (
            <g filter="url(#arch-glow)">
              <circle cx={dot.x} cy={dot.y} r={7} fill="var(--color-brand)" />
              <circle cx={dot.x} cy={dot.y} r={3} fill="white" />
            </g>
          )}
        </svg>
      </div>

      <div className="flex items-start gap-4 border-t border-line px-5 py-4" aria-live="polite">
        <span className="mt-0.5 shrink-0 rounded-md bg-brand px-2 py-0.5 text-[12.5px] font-bold text-white tabular-nums">
          {step + 1}/{steps.length}
        </span>
        <p key={`${scenario}-${step}`} className="arch-caption min-h-[3em] max-w-[70ch] text-[15px] leading-relaxed">{cur.text}</p>
        <div className="ms-auto hidden shrink-0 gap-1.5 pt-2 sm:flex" aria-hidden>
          {steps.map((_, i) => (
            <button
              key={i}
              tabIndex={-1}
              onClick={() => go(i)}
              className={`h-1.5 rounded-full transition-all ${i === step ? "w-6 bg-brand" : i < step ? "w-1.5 bg-brand/45" : "w-1.5 bg-line"}`}
            />
          ))}
        </div>
      </div>
    </div>
  );
}
