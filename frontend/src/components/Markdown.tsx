import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const CITE = /\[\s*p(?:age)?\.?\s*(\d+)(?:\s*[-–]\s*(\d+))?\s*\]/gi;

/**
 * Affiche une réponse du modèle en Markdown, sans HTML brut ni image distante (protection contre
 * l'exfiltration), et transforme les citations [p. N] en boutons qui ouvrent la page.
 */
export default function Markdown({ text, onCite }: { text: string; onCite?: (page: number) => void }) {
  const withLinks = text.replace(CITE, (_m, a: string, b?: string) => (b ? `[p. ${a}-${b}](#cite-${a})` : `[p. ${a}](#cite-${a})`));
  return (
    <div className="prose-docvault">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        disallowedElements={["img"]}
        unwrapDisallowed
        components={{
          a: ({ href, children }) => {
            if (href?.startsWith("#cite-")) {
              const page = Number(href.slice(6));
              return (
                <button
                  type="button"
                  onClick={() => onCite?.(page)}
                  className="mx-0.5 inline-flex items-center rounded-md bg-brand-soft px-1.5 py-px align-baseline text-[12.5px] font-semibold text-brand-dark hover:bg-brand hover:text-white"
                  title={`Afficher la page ${page}`}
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
