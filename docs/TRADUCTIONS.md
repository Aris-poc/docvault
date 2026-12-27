# Traductions de DocVault

L'interface existe en 18 langues. Le français est la langue d'origine : chaque texte français sert de clé, et chaque
langue a un fichier qui associe ce texte à sa traduction.

```
frontend/src/i18n/locales/
  en.json  es.json  pt.json  de.json  it.json  ar.json  zh.json  hi.json
  sw.json  ha.json  yo.json  am.json  zu.json  bm.json  wo.json  son.json  ln.json
```

Extrait de `bm.json` :

```json
{
 "Mes documents": "N ka sɛbɛnw",
 "{n} documents sélectionnés": "Sɛbɛn {n} sugandira"
}
```

## État des langues

| Langue | Fichier | État |
|---|---|---|
| Anglais | `en.json` | Complet, y compris la page Architecture |
| Espagnol, portugais, allemand, italien, arabe, chinois simplifié, hindi | `es` `pt` `de` `it` `ar` `zh` `hi` | Complet (la page technique Architecture s'affiche en anglais) |
| Kiswahili | `sw.json` | Complet |
| Haoussa, yoruba, amharique, zoulou, bambara, wolof, lingala | `ha` `yo` `am` `zu` `bm` `wo` `ln` | Complet, **à relire** : traduit sans relecture par un locuteur |
| Songhay (koyraboro senni) | `son.json` | **Partiel** (une vingtaine de libellés) : le reste s'affiche en français |

Dans le sélecteur de langue, un point orange signale une traduction à relire, et un pourcentage une traduction
partielle. Un texte absent d'un fichier s'affiche en anglais (ou en français pour le bambara, le wolof, le songhay et
le lingala), jamais vide.

## Corriger ou compléter une traduction

1. Ouvrez le fichier de la langue dans un éditeur de texte (Bloc-notes suffit, enregistrez en UTF-8).
2. Modifiez le texte **à droite** des deux-points. Ne touchez pas au texte français de gauche.
3. Gardez à l'identique les parties entre accolades, par exemple `{n}`, `{nom}`, `{liste}` : elles sont remplacées
   par un nombre ou un nom. Leur place dans la phrase peut changer.
4. Pour compléter le songhay, copiez des lignes de `en.json` ou d'un autre fichier dans `son.json` et traduisez-les.
5. Relancez `npm run build` dans `frontend/` (ou demandez la reconstruction), puis rechargez la page.

Un test automatique (`tests/test_i18n.py`) vérifie que les variables `{…}` sont conservées et que chaque langue
complète couvre toute l'interface.

## Messages du serveur

Les messages de progression et d'erreur envoyés par le serveur (« Indexation sémantique 120/400 »…) sont traduits
dans l'interface d'après la liste de `frontend/src/i18n/server.ts` ; leurs traductions sont dans les mêmes fichiers.

## Langue des réponses de l'IA

Les réponses de l'IA sont rédigées dans la langue de l'interface pour l'anglais, l'espagnol, le portugais, l'allemand,
l'italien, l'arabe, le chinois, le hindi et le kiswahili. Pour les autres langues, les petits modèles locaux testés ne
rédigent pas de façon fiable : la réponse reste en français et l'interface le signale. La liste se règle dans
`backend/docvault/langues.py` (dernière valeur de chaque ligne de `LANGUES`).
