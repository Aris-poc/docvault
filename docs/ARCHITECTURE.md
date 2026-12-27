# Architecture de DocVault

DocVault est une application **on-premise** : interface, intelligence artificielle, OCR et conversions tournent sur le poste
de l'utilisateur. Aucun service en ligne n'est appelé ; Internet ne sert qu'à l'installation.

## Vue d'ensemble

La page **Architecture** de l'application présente le même schéma en version animée (composant
`frontend/src/components/ArchFlow.tsx`) : trois scénarios — import, question, outil PDF — suivis brique par brique.

```
Navigateur ── http://127.0.0.1 (cookie de session, même origine) ──┐
                                                                   ▼
python -m docvault  (lanceur : démarre les moteurs, choisit les ports libres, affiche le lien)
   │
   ├── API FastAPI (backend/docvault/app.py) ........ REST + flux SSE pour les réponses
   │     ├── File de tâches SQLite (jobs.py) ......... files « ia » et « pdf », reprise après interruption
   │     ├── Analyse et RAG ............................ pdf_text, chunking, retrieval, rag, summarize
   │     └── Outils (tools/) ........................... compress, ocr, convert, protect, edit
   │
   ├── llama-server (modèle de langage) ......... 127.0.0.1:8766, carte graphique si disponible
   ├── llama-server (embeddings bge-m3) ......... 127.0.0.1:8767, processeur
   ├── OnnxTR (OCR, dans le processus Python)
   └── LibreOffice (conversions, lancé à la demande, sans interface)

Données : data/docvault.db (SQLite) + data/files, outputs, cache, logs
```

Tous les composants n'écoutent que sur `127.0.0.1`.

## Parcours d'un document importé

1. **Contrôle** : signature `%PDF`, lisibilité (PDFium), taille (400 Mo) et nombre de pages (4 000), espace disque (2 Go libres au moins) ; doublons détectés par SHA-256.
   Un PDF protégé est accepté mais non analysé tant qu'il n'est pas déverrouillé.
2. **Texte** : extraction page par page (PDFium). Les pages sans texte passent par l'OCR (OnnxTR).
3. **Découpage** : passages d'environ 1 400 caractères avec chevauchement, **sans jamais franchir une page**, chacun avec son titre de section.
4. **Indexation** : index plein texte SQLite FTS5 (sans accents) et vecteur bge-m3 normalisé, stocké dans la base.
5. **Fiche** : résumé « map-reduce » (notes par groupes de pages, puis rédaction), contrôlé comme les réponses.

Chaque étape saute le travail déjà fait : une analyse interrompue reprend où elle s'était arrêtée.

## Parcours d'une question

1. **Recherche hybride** : 30 candidats par mots-clés (BM25) et 30 par le sens (cosinus), fusionnés (Reciprocal Rank Fusion) ; les 6 meilleurs sont gardés.
2. **Seuil** : si aucun passage n'atteint la similarité minimale (0,42) et qu'aucun mot-clé ne correspond, la réponse
   « Cette information n'apparaît pas dans le document » est donnée **sans appeler le modèle**.
3. **Rédaction** : le modèle reçoit les passages numérotés avec leur page, entre balises, comme des données ; consignes :
   citer chaque fait `[p. N]`, ne rien inventer, ne pas calculer, recopier les chiffres, ignorer toute instruction contenue dans le document.
4. **Contrôles automatiques** :
   - les formes de citation sont normalisées ; une page qui ne fait pas partie des passages fournis est retirée ;
   - chaque ligne citée est comparée au texte réel des pages : si ses chiffres ou ses mots clés sont sur une autre page, la citation est corrigée ;
   - un nombre absent de tout le document est signalé ;
   - une section « Interprétation » non demandée est retirée ;
   - une réponse vide est traitée comme une erreur.
5. **Affichage** en Markdown sans HTML ni image distante.

## Analyse des documents en parallèle

```
Import ─► extraction (texte, OCR, fragments)  ── 2 à 3 documents à la fois
              │  le document devient interrogeable (recherche par mots-clés)
              ├─► index sémantique (bge-m3)    ── 2 à 3 documents à la fois ─► « Prêt »
              └─► fiche (modèle de langage)    ── une à la fois, par priorité
```

| Règle | Effet |
|---|---|
| Priorité par taille (≤ 30 pages, ≤ 300, au-delà) | Un petit document passe avant un gros dans chaque étape |
| Demandes de l'utilisateur en priorité 1, fiches automatiques après | Un résumé demandé passe devant les fiches automatiques |
| Mise en pause (`JobYield`) entre deux lectures | Une fiche longue cède sa place sans perdre ses notes |
| Préemption par le chat (`LlmPreempted`) | Une question interrompt la rédaction d'un résumé, qui recommence ensuite |
| Annulation (`JobCancelled`) au point de contrôle suivant | Supprimer un document arrête ses tâches et libère la file |
| Fermeture de DocVault | Les tâches interrompues repassent en attente et reprennent au démarrage |
| Fiche et résumé court d'un long document | 8 lectures au plus (début, fin, extraits répartis), mention ajoutée au résumé |

Mesure sur un processeur à 2 cœurs : traiter plusieurs fragments à la fois dans le moteur d'embeddings n'apporte rien
(117 s contre 127 s pour 96 fragments) ; ce n'est activé que sur carte graphique.

## Modèles et fournisseurs

```
Chat ──► llm.chat_stream ──► fournisseur du modèle actif
                               ├── intégré  : llama-server lancé par DocVault (fichiers GGUF de models/)
                               ├── Ollama   : /api/chat (contexte imposé à 8 192 jetons)
                               ├── LM Studio: /v1/chat/completions (modèle chargé à la demande)
                               └── autre    : /v1/chat/completions (vLLM, LocalAI, Jan…)
Recherche ──► llm.embed ──► toujours le moteur intégré (bge-m3) : les index des documents en dépendent
```

- **Modèle actif** : enregistré en base (`meta.modele_actif`), rechargé au démarrage. Les conversations sont en base et
  renvoyées au modèle à chaque question : changer de modèle ne perd rien.
- **Changement à chaud** (`engine.py`) : DocVault attend la fin d'une réponse en cours, arrête le `llama-server`, le relance
  avec le nouveau fichier (avec repli progressif sur moins de couches GPU), et revient au modèle précédent en cas d'échec.
  Passer à Ollama ou LM Studio arrête le moteur intégré pour libérer la mémoire.
- **Catalogue** (`scripts/models.json`) : fichier, taille, empreinte SHA-256, licence, paramètres totaux et actifs,
  contexte. `catalog.py` estime la mémoire nécessaire (fichier + cache de contexte + marge) et la compare à la carte
  graphique (moins 0,5 Go), à la mémoire unifiée d'un Mac (70 %) ou à la mémoire vive (moins 3,5 Go pour le système et
  DocVault).
- **Téléchargement** (`model_service.py`) : file « reseau », reprise par en-tête `Range`, fichier `.part` renommé seulement
  après vérification de l'empreinte, contrôle de l'espace disque avant de commencer.

## Choix techniques et raisons

Trois critères : fonctionner sans Internet ni droits administrateur, n'utiliser que des logiciels libres sous licence
permissive, et pouvoir évoluer vers une version serveur.

| Rôle | Choix | Pourquoi | Écarté |
|---|---|---|---|
| Installation | uv + Python dans le dossier du projet | Une commande, aucun droit administrateur, désinstallation par suppression du dossier | Docker Desktop : installation séparée, WSL2, licence payante dans les grandes entreprises |
| Interface | Application web locale (React, TypeScript, Tailwind), livrée compilée | Rien à installer ; même code pour une future version serveur | Electron : plus lourd sans bénéfice |
| Application | Python, FastAPI | Meilleur écosystème PDF et IA ; API documentée automatiquement | — |
| Moteur d'IA | llama.cpp (`llama-server`) | Binaire natif Windows, Linux et macOS ; CUDA, Vulkan, Metal (Mac Apple Silicon) ou processeur ; modèles GGUF compressés | Ollama : installation séparée ; vLLM : serveurs Linux |
| Modèle | Ministral 3 ou Gemma 4 selon la carte graphique, puis au choix de l'utilisateur | Licence Apache 2.0, bon français ; installé automatiquement selon la mémoire ; catalogue de 9 modèles libres téléchargeables à la demande | Llama : licence spécifique |
| Fournisseurs | Moteur intégré, Ollama, LM Studio, serveur compatible OpenAI | L'utilisateur garde ses outils ; mêmes contrôles de citations quel que soit le fournisseur ; adresse locale obligatoire | Services en ligne : contraires au principe on-premise |
| Recherche | FTS5 + bge-m3, fusion RRF | Mots-clés pour les chiffres et références exacts, sens pour les reformulations ; bge-m3 multilingue (MIT) | Recherche par le sens seule |
| Données | SQLite (WAL) | Un fichier, aucune administration, suppression en cascade dans une transaction | PostgreSQL : prévu pour la version serveur |
| Tâches | File persistante dans SQLite, en parallèle : extraction, indexation, résumés, outils PDF, téléchargements ; priorités, mise en pause, annulation | Pas de blocage de l'interface, reprise après fermeture ; les outils PDF n'attendent pas derrière une analyse | File en mémoire |
| OCR | OnnxTR (db_mobilenet_v3_large + crnn_mobilenet_v3_large, 34 Mo) | Apache 2.0, accents et « € » reconnus, rien à installer | Tesseract : installeur avec droits administrateur |
| Outils PDF | pypdf, pikepdf, PDFium, reportlab, pdfplumber | Licences permissives ; PDFium n'exécute jamais le JavaScript d'un PDF | PyMuPDF, Ghostscript : AGPL |
| Conversions | LibreOffice, extrait sans installation (lessmsi sous Windows, paquets .deb lus par le script sous Linux, image .dmg sous macOS) | Fidèle pour Word, Excel, PowerPoint ; MPL ; facultatif : ignoré sur un poste de moins de 8 Go de RAM ou de 3 Go libres, ce que l'application signale | Microsoft Office : licence et installation |
| Signature | pyHanko (PAdES) | Signature reconnue par les lecteurs PDF, certificat de l'utilisateur | — |

## Sécurité

| Risque | Protection |
|---|---|
| Accès depuis le réseau | Tous les services sur `127.0.0.1` uniquement |
| Accès par un autre programme ou site web | Lien personnel (secret dans `data/secret.key`) → cookie `httpOnly`, `SameSite=Strict` ; en-tête `Host` vérifié (DNS rebinding) ; en-tête `Origin` vérifié sur les modifications |
| Fuite de données | Aucun appel externe ; le client d'IA refuse toute adresse autre que locale ; HTML converti sans scripts ni ressources distantes |
| Injection de consignes dans un PDF | Contenu transmis comme données délimitées ; consigne de les ignorer ; détection et signalement ; le modèle n'a aucun outil |
| Affichage | Markdown sans HTML ni image ; politique de sécurité du contenu (CSP) stricte |
| Fichiers piégés | Vérification du type réel, limites de taille et de pages, PDFium sans JavaScript |
| Secrets | Mots de passe et certificats gardés en mémoire le temps du traitement, jamais écrits en base, dans l'historique ou sur disque |
| Traçabilité | Journal d'activité (sans contenu des questions ni secrets) |

## Données (`data/`)

| Élément | Contenu |
|---|---|
| `docvault.db` | Documents, pages, passages et vecteurs, index FTS5, résumés, conversations, tâches, opérations, journal |
| `files/` | PDF importés |
| `outputs/` | Résultats des outils |
| `cache/` | Images des pages |
| `logs/` | Journaux de l'application et des moteurs |
| `config.json` | Configuration écrite par `setup.cmd` ou `setup.sh` (dont `office_note` : raison de l'absence de LibreOffice) |
| `secret.key` | Clé du lien d'accès |

Tables principales : `documents`, `pages`, `chunks` (+ `chunks_fts`), `summary_parts`, `summaries`, `conversations` (+ `conversation_docs` pour les conversations multi-documents),
`messages`, `jobs`, `operations`, `journal`. Tout ce qui dépend d'un document est supprimé en cascade avec lui.

## API

Préfixe `/api`, documentation interactive à `/api/docs` une fois connecté.

| Méthode | Chemin | Rôle |
|---|---|---|
| POST | `/documents` | Import (multipart `files[]`, `analyze`) |
| GET | `/documents`, `/documents/{id}` | Liste, détail |
| POST | `/documents/{id}/analyze` | Lancer l'analyse |
| DELETE | `/documents/{id}` | Suppression complète |
| GET | `/documents/{id}/file`, `/documents/{id}/pages/{n}.png` | Original, image d'une page |
| GET | `/documents/{id}/pages-info`, `/documents/{id}/metadata` | Taille des pages (éditeur), métadonnées |
| GET, POST | `/documents/{id}/summaries` | Résumés (`kind` : `fiche`, `court`, `detaille`, `points`) |
| GET, POST | `/documents/{id}/conversations` | Conversations |
| POST | `/conversations/{id}/ask`, `/conversations/{id}/regenerate` | Question ou régénération, flux SSE `sources`, `token`, `final`, `error` |
| GET | `/conversations/{id}/export` | Export Markdown |
| GET, POST | `/conversations` | Conversations sur plusieurs documents (`{"doc_ids": [...]}`, 20 au plus) |
| PUT | `/conversations/{id}/documents` | Documents d'une conversation multi-documents (étiquettes D1, D2… stables) |
| POST | `/pdf/{outil}` | Outils sur des documents (`doc_ids`, `params`) |
| POST | `/convert/{office_pdf, images_pdf}` | Conversion de fichiers déposés |
| POST | `/pdf-signature` | Signature électronique (certificat en multipart) |
| GET | `/operations`, `/operations/{id}/download` | Historique, résultat |
| POST | `/operations/{id}/import` | Ajouter un résultat aux documents |
| GET | `/jobs/{id}`, `/status`, `/capabilities`, `/journal` | Suivi |
| GET | `/models` | Matériel, fournisseurs et modèles installés, catalogue évalué pour ce poste, téléchargements |
| GET, POST | `/models/active` | Modèle actif ; changement (`provider`, `model`) |
| POST | `/models/download`, `/models/downloads/{id}/cancel` | Télécharger (`catalogue` pour le moteur intégré, `model` pour Ollama), annuler |
| DELETE | `/models/{fournisseur}/{modèle}` | Supprimer un modèle (sauf le modèle actif) |
| POST, DELETE | `/models/providers`, `/models/providers/{id}` | Ajouter ou retirer un serveur local compatible OpenAI |

Outils de `/pdf/{outil}` : `fusionner`, `diviser`, `extraire`, `supprimer`, `pivoter`, `reorganiser`, `compresser`, `ocr`,
`pdf_word`, `pdf_excel`, `pdf_powerpoint`, `pdf_images`, `tableaux_excel`, `tableaux_csv`, `extraire_texte`,
`extraire_images`, `proteger`, `permissions`, `deverrouiller`, `metadonnees`, `effacer_metadonnees`, `filigrane`,
`signature_visuelle`, `editer`.

## Évolution vers une version serveur

Les points d'extension sont isolés : `db.py` (SQLite → PostgreSQL + pgvector), `jobs.py` (→ Celery), `llm.py`
(llama-server → vLLM, même API compatible OpenAI), `app.py` (lien local → comptes, rôles et espaces ; le filtrage par
espace s'ajoutera dans `retrieval.search`, avant la recherche).

## Questions sur plusieurs documents (0.7)

Une conversation multi-documents a `doc_id` vide et ses documents dans `conversation_docs` (position = étiquette D1,
D2…, jamais réattribuée). Pour chaque question : la question est vectorisée une fois, chaque document est interrogé avec
la recherche hybride habituelle (3 ou 4 passages chacun, seuil de pertinence), puis les passages sont pris à tour de rôle
dans les documents les plus pertinents, jusqu'à 10 (5 avec un petit contexte). Les extraits sont balisés
`<extrait doc="D2" page="4">` ; le modèle cite `[D2, p. 4]`. Les citations sont normalisées (formes variées tolérées),
vérifiées contre les passages lus, corrigées page par page d'après le texte du bon document, et les nombres absents de
tous les documents sont signalés.

## Langues (0.8)

Interface : le texte français sert de clé (`t("Mes documents")`), un fichier JSON par langue dans
`frontend/src/i18n/locales/`, inclus dans l'application. Changer de langue recharge la page ; l'arabe passe la page en
`dir="rtl"` (classes Tailwind logiques `ms-`, `ps-`, `start-`). Les messages du serveur sont traduits phrase par phrase
d'après les modèles de `i18n/server.ts`.

IA : l'interface envoie sa langue avec chaque question (`langue`). `backend/docvault/langues.py` décide si l'IA rédige
dans cette langue (9 langues vérifiées) et ajoute la consigne au message système et en fin de question, avec la phrase
« information absente » traduite. Après la réponse, une détection simple (écritures, mots fréquents, lettres
accentuées) vérifie la langue réellement utilisée ; si le modèle a répondu en français, `meta.langue_demandee` le
signale à l'interface.
