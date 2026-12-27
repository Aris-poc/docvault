/** Couleur d'onglet d'un document dans une conversation multi-documents (D1 → tab-1 …, cycle de 8). */
export function tabVar(label: string): string {
  const n = Number(label.replace(/\D/g, "")) || 1;
  return `var(--color-tab-${((n - 1) % 8) + 1})`;
}

/** Nom court pour un onglet : sans extension, coupé proprement. */
export function shortName(name: string, max = 26): string {
  const base = name.replace(/\.pdf$/i, "").replace(/[_]+/g, " ");
  return base.length > max ? base.slice(0, max - 1).trimEnd() + "…" : base;
}
