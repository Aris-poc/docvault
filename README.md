# DocVault

**IA documentaire on-premise pour vos PDF.** DocVault s'installe sur votre poste Windows et vous permet d'interroger vos
documents en français, d'en obtenir des résumés et de les transformer avec une trentaine d'outils PDF.
Tout fonctionne **sur votre ordinateur** : aucun document, aucune question et aucune réponse n'est envoyé sur Internet.

DocVault est un outil personnel : chacun l'installe sur son poste pour ses propres besoins.

## En bref

| | |
|---|---|
| **Assistant IA** | Questions en langage naturel sur un PDF ; chaque réponse **cite ses pages**, un clic affiche la page |
| **Résumés** | Fiche d'identité automatique (type, sujet, dates, montants), résumé court, détaillé, points clés |
| **Documents scannés** | Lus automatiquement par reconnaissance de caractères (OCR) |
| **Outils PDF** | Fusionner, diviser, compresser, convertir (Word, Excel, PowerPoint, images), protéger, signer, éditer, extraire des tableaux |
| **Confidentialité** | 100 % local, accessible uniquement depuis ce poste, mots de passe jamais enregistrés |
| **Installation** | Une commande, sans droits administrateur, sans Docker ; tout reste dans le dossier du projet |

## Installation rapide (Windows 10/11, 64 bits)

1. Décompressez le dossier `docvault` à l'endroit de votre choix (par exemple `C:\DocVault`).
2. Double-cliquez sur **`setup.cmd`**.

Le script installe Python, le moteur d'IA, les modèles, l'OCR et LibreOffice **dans ce dossier**, puis ouvre DocVault
dans votre navigateur. Comptez environ 4 Go de téléchargement et 12 Go d'espace disque.
Internet n'est nécessaire que pendant l'installation.

Ensuite, démarrez DocVault avec **`start.cmd`**.

Détails, options, mise à jour, sauvegarde et dépannage : [docs/INSTALLATION.md](docs/INSTALLATION.md).

## Documentation

| Document | Contenu |
|---|---|
| [Guide utilisateur](docs/GUIDE_UTILISATEUR.md) | Utiliser l'assistant, les résumés, les outils PDF et l'éditeur |
| [Installation et administration](docs/INSTALLATION.md) | Prérequis, options de `setup.cmd`, profils matériels, mise à jour, sauvegarde, dépannage |
| [Architecture](docs/ARCHITECTURE.md) | Fonctionnement, choix techniques et leurs raisons, sécurité, données, API |
| [Tests](docs/TESTS.md) | Tests automatiques, tests avec les vrais modèles, recette manuelle |
| [Résultats du test réel](docs/RESULTATS_E2E.md) | Réponses obtenues avec le modèle Ministral 3 3B |
| [Licences](docs/LICENCES.md) | Composants tiers et licences |
| [Historique des versions](CHANGELOG.md) | Ce qui a changé d'une version à l'autre |

La page **Architecture** de l'application explique aussi le fonctionnement et affiche la configuration réelle du poste.

## Matériel

| Profil | Choisi automatiquement si | Modèle de langage |
|---|---|---|
| `leger` | carte graphique de 6 Go ou moins, ou pas de carte compatible | Ministral 3 3B Instruct |
| `equilibre` | carte NVIDIA de 6 à 10 Go | Gemma 4 E4B Instruct |
| `qualite` | carte NVIDIA de 10 Go ou plus | Ministral 3 8B Instruct |

Minimum conseillé : 16 Go de mémoire vive et un SSD. Une carte graphique accélère nettement les réponses.

## Limites à connaître

- Un petit modèle peut se tromper sur un chiffre ou une page. DocVault le signale le plus souvent, mais **vérifiez toujours les pages citées**.
- Les questions portent sur un document à la fois.
- PDF → Word reprend le texte et la structure, pas la mise en page exacte.
- L'outil « Masquer » couvre une zone en blanc ; le texte d'origine reste dans le fichier : ce n'est pas une anonymisation.

## Feuille de route

| Lot | Contenu | État |
|---|---|---|
| 0 et 1 | Installation, assistant IA cité, résumés, outils PDF de base | Livré |
| 3 | Conversions, compression, OCR, protection, signature, éditeur | Livré |
| 2 | Bibliothèque et questions sur plusieurs documents | À venir |
| 4 | Comparaison de documents et de versions | À venir |
| 5 | Génération de documents (comptes rendus, QCM, fiches) | À venir |
| 6 | Mises à jour hors ligne, rétention des données | À venir |
| 7 | Version serveur multi-utilisateur | À venir |

## Pour les développeurs

```
backend/docvault/        API FastAPI, file de tâches, RAG, lanceur (python -m docvault)
backend/docvault/tools/  conversions, compression, OCR, protection, édition
frontend/src/            interface React + TypeScript + Tailwind (frontend/dist/ est livré compilé)
scripts/                 installation Windows (setup.ps1), modèles (models.json), test réel (e2e_reel.py)
tests/                   tests automatiques (pytest)
docs/                    documentation
```

```
uv sync                      # dépendances, dont celles de test
uv run pytest                # 35 tests
cd frontend && npm install && npm run dev    # interface en développement (Node.js requis seulement ici)
```

Licence des composants : voir [docs/LICENCES.md](docs/LICENCES.md). Aucun composant AGPL n'est utilisé.
