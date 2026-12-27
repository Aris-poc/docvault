import { useEffect, useRef, useState } from "react";
import { Check, Languages } from "lucide-react";
import { coverage, getLang, LANGS, langInfo, setLang, t, type Lang } from "../i18n";

/**
 * Choix de la langue de l'interface. Le changement recharge la page : tous les textes, y compris ceux définis
 * hors des composants, passent dans la nouvelle langue (rien n'est perdu : tout est enregistré côté serveur).
 */
export default function LangMenu() {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const cur = langInfo();

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const choose = (l: Lang) => {
    setOpen(false);
    if (l.code === getLang()) return;
    setLang(l.code);
    window.location.reload();
  };

  const item = (l: Lang) => {
    const on = l.code === cur.code;
    return (
      <li key={l.code}>
        <button
          type="button"
          lang={l.code}
          dir={l.rtl ? "rtl" : "ltr"}
          onClick={() => choose(l)}
          aria-current={on ? "true" : undefined}
          title={l.review ? `${t(l.fr)} — ${t("traduction à relire par un locuteur")}` : t(l.fr)}
          className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-start text-[14px] ${on ? "font-semibold text-brand-dark" : "text-ink hover:bg-canvas"}`}
        >
          <span className="w-4 shrink-0">{on && <Check className="size-4 text-brand" aria-hidden />}</span>
          <span className="truncate">{l.name}</span>
          {coverage(l.code) < 0.9 && (
            <span className="ms-auto shrink-0 text-[11.5px] text-muted" title={t("Part de l'interface traduite")}>{Math.round(coverage(l.code) * 100)} %</span>
          )}
          {l.review && <span className={`${coverage(l.code) < 0.9 ? "" : "ms-auto"} size-1.5 shrink-0 rounded-full bg-amber-500`} aria-label={t("à relire")} />}
        </button>
      </li>
    );
  };

  return (
    <div ref={box} className="relative mx-3 mb-2">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="dialog"
        className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-[14px] font-medium text-white/80 hover:bg-white/5 hover:text-white"
      >
        <Languages className="size-[17px] text-white/60" />
        <span lang={cur.code}>{cur.name}</span>
        <span className="ms-auto text-[11.5px] text-white/40">{t("Langue")}</span>
      </button>
      {open && (
        <div
          role="dialog"
          aria-label={t("Langue de l'interface")}
          className="fixed inset-x-3 bottom-3 z-50 max-h-[80vh] overflow-y-auto rounded-2xl bg-white p-4 text-ink shadow-pop sm:absolute sm:inset-x-auto sm:bottom-0 sm:start-full sm:ms-3 sm:w-[560px]"
        >
          <div className="grid gap-x-4 gap-y-3 sm:grid-cols-[1fr_1fr]">
            <section>
              <h2 className="mb-1 px-2.5 text-[12.5px] font-semibold text-muted">{t("Langues du monde")}</h2>
              <ul>{LANGS.filter((l) => l.group === "monde").map(item)}</ul>
            </section>
            <section>
              <h2 className="mb-1 px-2.5 text-[12.5px] font-semibold text-muted">{t("Langues africaines")}</h2>
              <ul>{LANGS.filter((l) => l.group === "afrique").map(item)}</ul>
            </section>
          </div>
          <p className="mt-3 flex items-start gap-2 border-t border-line px-2.5 pt-3 text-[12.5px] leading-snug text-muted">
            <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-amber-500" aria-hidden />
            {t("Traduction à relire : faite sans relecture par un locuteur. Les corrections se font dans un simple fichier texte (voir docs/TRADUCTIONS.md).")}{" "}
            {t("Un pourcentage indique une traduction partielle : le reste s'affiche en français.")}
          </p>
          <p className="mt-1.5 px-2.5 text-[12.5px] leading-snug text-muted">
            {t("Les réponses de l'IA suivent cette langue quand le modèle la maîtrise ; sinon elles restent en français.")}
          </p>
        </div>
      )}
    </div>
  );
}
