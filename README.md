# DocVault — IA documentaire on-premise (version 0.3)

DocVault permet d'importer des PDF, de les interroger en langage naturel avec des réponses **citant les pages**,
d'en obtenir des résumés, et d'utiliser des outils PDF de base. Tout fonctionne **sur ce poste** :
aucun document, aucune question et aucune réponse n'est envoyé sur Internet.

DocVault est un outil personnel : chacun l'installe sur son poste pour analyser, résumer et manipuler ses propres PDF.
Le fonctionnement et les raisons des choix techniques sont expliqués dans l'application (menu **Architecture**)
et dans `docs/ARCHITECTURE.md`.

## Installation (Windows 10/11, une seule commande)

1. Décompressez le dossier `docvault` où vous voulez (par exemple `C:\DocVault`), **dans un chemin sans caractères spéciaux** si possible.
2. Ouvrez le dossier, puis double-cliquez sur **`setup.cmd`**
   (ou, dans un terminal ouvert dans ce dossier : `.\setup.cmd`).

C'est tout. Le script :

| Étape | Ce qu'il fait |
|---|---|
| 1 | Vérifie Windows 64 bits, l'espace disque (10 Go) et la RAM, détecte la carte graphique |
| 2 | Télécharge `uv`, installe Python 3.12 et les bibliothèques **dans le dossier du projet** |
| 3 | Choisit le modèle d'IA selon la mémoire de la carte graphique |
| 4 | Télécharge llama.cpp : version CUDA (NVIDIA), Vulkan (AMD/Intel) ou CPU, et vérifie qu'elle voit la carte |
| 5 | Télécharge les modèles d'IA depuis Hugging Face et vérifie leur empreinte SHA-256 |
| 6 | Télécharge les modèles OCR (34 Mo) |
| 7 | Télécharge LibreOffice (376 Mo) et l'extrait **sans l'installer** (outil lessmsi), puis teste une conversion |
| 8 | Écrit `data\config.json`, puis démarre DocVault et ouvre le navigateur |

Rien n'est installé ailleurs que dans ce dossier, et **aucun droit administrateur n'est nécessaire**.
Pour désinstaller : supprimez le dossier.

> **Internet n'est nécessaire que pendant `setup.cmd`** (environ 4 Go à télécharger pour le profil léger, LibreOffice compris).
> Ensuite, DocVault fonctionne câble débranché.

### Démarrer DocVault ensuite

Double-cliquez sur **`start.cmd`**. Le navigateur s'ouvre ; sinon, copiez le lien affiché dans la fenêtre
(`http://127.0.0.1:8765/auth?t=…`). Gardez la fenêtre ouverte tant que vous utilisez DocVault ; fermez-la (ou `Ctrl+C`) pour l'arrêter.

### Options de `setup.cmd`

```
setup.cmd -Profil leger        forcer un profil : leger | equilibre | qualite
setup.cmd -Backend vulkan      forcer le moteur : cuda | vulkan | cpu
setup.cmd -NoStart             installer sans démarrer
setup.cmd -LlamaTag b12359     utiliser une version précise de llama.cpp
setup.cmd -SansOffice          ne pas installer LibreOffice (conversions Office indisponibles)
```

Relancer `setup.cmd` est sans risque : ce qui est déjà installé et vérifié n'est pas retéléchargé.

### Profils et modèles (tous sous licence Apache 2.0 ou MIT)

| Profil | Choisi si | Modèle de langage | Taille |
|---|---|---|---|
| `leger` | GPU ≤ 6 Go ou sans GPU | Ministral 3 3B Instruct (Q4_K_M) | 2,2 Go |
| `equilibre` | GPU NVIDIA 6 à 10 Go | Gemma 4 E4B Instruct (Q4_0) | 4,6 Go |
| `qualite` | GPU NVIDIA ≥ 10 Go | Ministral 3 8B Instruct (Q4_K_M) | 5,2 Go |
| tous | — | bge-m3 (recherche sémantique multilingue) | 0,6 Go |

Pour un PC avec **RTX 3050 Laptop (4 Go) et 16 Go de RAM**, le profil `leger` est sélectionné : le modèle tient entièrement
dans la mémoire de la carte graphique, la recherche sémantique tourne sur le processeur.

## Ce que fait le MVP

**Documents** : import par glisser-déposer (plusieurs fichiers), contrôle du format réel, détection des doublons,
aperçu page par page, téléchargement de l'original, suppression complète (fichier, index, résumés, conversations).

**Analyse IA** (en tâche de fond, reprise automatique si DocVault est fermé pendant le traitement) :
extraction du texte, découpage par page et section, index plein texte français + index sémantique, puis **fiche du document**
(type, sujet, langue, parties, dates, montants).

**Assistant** : questions en langage naturel, réponse mot à mot, **citations [p. N] cliquables** qui affichent la page,
passages consultés visibles, copie, régénération, historique des conversations, export Markdown.

**Résumés** : fiche, court, détaillé, points clés. Les documents longs sont lus par groupes de pages
(stratégie « map-reduce »), en conservant les pages sources.

**Outils PDF** (sans IA, tous locaux) :

| Famille | Outils |
|---|---|
| Organiser | Fusionner, diviser, extraire, supprimer, pivoter, réorganiser par glisser-déposer |
| Convertir | Word, Excel, PowerPoint, OpenDocument, RTF, TXT, HTML → PDF (LibreOffice) · images → PDF · PDF → Word, Excel, PowerPoint, images |
| Optimiser | Compression en 3 niveaux · **OCR** des PDF scannés (couche de texte invisible : recherche, copier-coller, analyse IA) |
| Sécurité | Mot de passe AES-256, restriction des droits, déverrouillage (avec le mot de passe), filigrane, signature visuelle (dessinée ou importée), **signature électronique PAdES** avec votre certificat .p12/.pfx, modification et suppression des métadonnées |
| Éditer | Éditeur visuel : texte, images, signature, rectangles, ellipses, lignes, flèches, masquage, **surlignage, soulignement, texte barré et commentaires** (annotations PDF standard), numéros de page, en-têtes et pieds de page, recadrage |
| Extraire | Tableaux vers Excel ou CSV, texte, images contenues |

Les PDF scannés importés dans « Mes documents » passent automatiquement par l'OCR avant l'analyse IA.

Ce qu'il faut savoir :
- **PDF → Word** reprend le texte, les titres, les tableaux et les images, mais **pas la mise en page exacte** ;
  **PDF → PowerPoint** produit une diapositive-image par page (texte en notes).
- **Masquer** couvre une zone en blanc : le texte d'origine reste dans le fichier. Ce n'est **pas** une anonymisation.
- Les **mots de passe** et **certificats** ne sont jamais enregistrés (ni en base, ni dans l'historique, ni sur disque) ;
  si DocVault est fermé pendant le traitement, il faut relancer l'opération.
- Une signature **qualifiée** eIDAS exige un certificat délivré par un prestataire qualifié.
- Les conversions HTML retirent scripts et ressources Internet : rien ne sort du poste.

### Garde-fous contre les erreurs de l'IA

- Recherche hybride (mots-clés + sens) ; si aucun passage n'est assez proche, la réponse est
  « Cette information n'apparaît pas dans le document », **sans appeler le modèle**.
- Toute page citée qui ne fait pas partie des passages fournis au modèle est **retirée** et signalée.
- Chaque ligne citée est **vérifiée contre le texte réel** de la page : si un chiffre ou les mots clés se trouvent sur une autre page,
  la citation est **corrigée** et signalée ; un nombre absent de tout le document (calcul du modèle) est **signalé**.
- Le texte des PDF est transmis comme donnée délimitée ; une consigne cachée du type « ignore tes règles » est ignorée et **signalée**.
  Le modèle n'a accès à aucun outil capable d'agir.
- Les réponses sont affichées sans HTML ni image distante (pas d'exfiltration possible par l'affichage).

### Sécurité du poste

- DocVault n'écoute que sur `127.0.0.1` : aucun autre ordinateur du réseau ne peut s'y connecter.
- L'accès demande le lien personnel affiché au démarrage (cookie protégé, 90 jours). Les requêtes venant d'un autre nom
  de domaine ou d'une autre origine sont refusées (protection contre le « DNS rebinding » et les requêtes intersites).
- Les serveurs d'IA (llama.cpp) n'écoutent eux aussi que sur `127.0.0.1`. Le code refuse d'appeler un serveur d'IA distant.
- Journal d'activité consultable dans **Historique**.

## Ce qui n'est PAS encore fait (lots suivants)

Lot 2 : bibliothèque multi-documents et questions sur plusieurs PDF · Lot 4 : comparaison de versions ·
Lot 5 : génération de documents · Lot 6 : mises à jour hors ligne, rétention RGPD · Lot 7 : édition serveur multi-utilisateur.
Non prévus à ce stade : édition du texte d'origine d'un PDF (on peut le masquer et écrire par-dessus), formulaires PDF, PDF/A.

## Dépannage

| Problème | Solution |
|---|---|
| « L'exécution de scripts est désactivée » | Utilisez `setup.cmd` (et non `setup.ps1`) : il lance PowerShell avec l'autorisation pour ce seul script. |
| Windows SmartScreen bloque | Clic droit sur le fichier > Propriétés > cocher « Débloquer », ou « Informations complémentaires » > « Exécuter quand même ». |
| L'IA est indisponible (page État du système) | Fermez puis relancez `start.cmd`. Journaux : `data\logs\llm.log` et `data\logs\docvault.log`. |
| Le GPU n'est pas utilisé | Mettez à jour le pilote NVIDIA, puis relancez `setup.cmd`. DocVault réduit automatiquement les couches sur le GPU si la mémoire manque. |
| Le port 8765 est occupé | DocVault prend automatiquement le port libre suivant ; le lien affiché est le bon. |
| Les conversions Office sont grisées | LibreOffice n'a pas pu être installé : relancez `setup.cmd` et lisez l'étape 7/8. |
| Journal d'installation | `data\setup.log` |

## Pour les développeurs

```
backend/docvault/        API FastAPI, file de tâches SQLite, RAG, outils PDF, lanceur (python -m docvault)
frontend/src/         interface React + TypeScript + Tailwind ; frontend/dist/ est déjà compilé
scripts/setup.ps1     installation Windows ; scripts/models.json : modèles par profil
scripts/e2e_reel.py   test de bout en bout avec les vrais modèles
tests/                tests automatiques (pytest)
docs/                 architecture, API, plan de tests
```

Tests : `uv sync` puis `uv run pytest`. Interface en développement : `cd frontend && npm install && npm run dev`
(Node.js n'est **pas** nécessaire pour utiliser DocVault : l'interface est livrée compilée).
API documentée (OpenAPI) : `http://127.0.0.1:8765/api/docs` une fois connecté.
