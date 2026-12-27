import { Fragment, type ReactNode } from "react";
import { t } from "./index";

/**
 * Comme t(), mais les variables peuvent être des éléments (lien, code, gras) :
 * tj("Relancez {cmd} pour l'installer.", { cmd: <code>setup.cmd</code> }).
 * La phrase reste entière dans les fichiers de langue, l'ordre des mots peut donc changer.
 */
export function tj(key: string, nodes: Record<string, ReactNode>): ReactNode {
  const s = t(key);
  return s.split(/(\{\w+\})/).map((part, i) => {
    const m = part.match(/^\{(\w+)\}$/);
    return <Fragment key={i}>{m && m[1] in nodes ? nodes[m[1]] : part}</Fragment>;
  });
}
