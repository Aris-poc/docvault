import type { CSSProperties } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { shortName, tabVar } from "../lib/tabs";
import { t } from "../i18n";

const CITE = /\[\s*p(?:age)?\.?\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*\]/gi;
const CITE_DOC = /\[\s*D(\d+)\s*,\s*p\.\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*\]/g;

type Props = {
  text: string;
  onCite?: (page: number) => void;
  /** conversations multi-documents : étiquette (D1…) -> nom du document */
  docs?: Record<string, string>;
  onCiteDoc?: (label: string, page: number) => void;
};

/**
 * Affiche une réponse du modèle en Markdown, sans HTML brut ni image distante (protection contre
 * l'exfiltration). Les citations [p. N] et [D1, p. N] deviennent des boutons qui ouvrent la page ;
 * celles d'une conversation multi-documents prennent la couleur de l'onglet du document.
 */
export default function Markdown({ text, onCite, docs, onCiteDoc }: Props) {
  const withLinks = text
    .replace(CITE_DOC, (_m, d: string, a: string, b?: string) => `[D${d}|${b ? `${a}-${b}` : a}](#citedoc-D${d}-${a})`)
    .replace(CITE, (_m, a: string, b?: string) => (b ? `[p. ${a}-${b}](#cite-${a})` : `[p. ${a}](#cite-${a})`));
  return (
    <div className="prose-docvault">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        disallowedElements={["img"]}
        unwrapDisallowed
        components={{
          a: ({ href, children }) => {
            if (href?.startsWith("#citedoc-")) {
              const [, label, page] = href.match(/^#citedoc-(D\d+)-(\d+)$/) ?? [];
              const pages = String(Array.isArray(children) ? children.join("") : children).split("|")[1] ?? page;
              const name = docs?.[label];
              return (
                <button
                  type="button"
                  onClick={() => onCiteDoc?.(label, Number(page))}
                  className="doc-cite"
                  style={{ "--tab": tabVar(label) } as CSSProperties}
                  title={name ? t("{name} — page {pages}", { name, pages }) : t("{label} (document retiré de la conversation)", { label })}
                >
                  <b>{label}</b>
                  {name ? `${shortName(name, 18)} · p. ${pages}` : `p. ${pages}`}
                </button>
              );
            }
            if (href?.startsWith("#cite-")) {
              const page = Number(href.slice(6));
              return (
                <button
                  type="button"
                  onClick={() => onCite?.(page)}
                  className="mx-0.5 inline-flex items-center rounded-md bg-brand-soft px-1.5 py-px align-baseline text-[12.5px] font-semibold text-brand-dark hover:bg-brand hover:text-white"
                  title={t("Afficher la page {page}", { page })}
                >
                  {children}
                </button>
              );
            }
            // Liens externes : affichés comme texte, jamais suivis automatiquement.
            return <span className="underline decoration-dotted">{children}</span>;
          },
        }}
      >
        {withLinks}
      </ReactMarkdown>
    </div>
  );
}
