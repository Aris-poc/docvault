# Architecture de DocVault

DocVault est une application **on-premise** : interface, intelligence artificielle, OCR et conversions tournent sur le poste
de l'utilisateur. Aucun service en ligne n'est appelé ; Internet ne sert qu'à l'installation.

## Vue d'ensemble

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

1. **Contrôle** : signature `%PDF`, lisibilité (PDFium), taille (200 Mo) et nombre de pages (2 000) ; doublons détectés par SHA-256.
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

## Choix techniques et raisons

Trois critères : fonctionner sans Internet ni droits administrateur, n'utiliser que des logiciels libres sous licence
permissive, et pouvoir évoluer vers une version serveur.

| Rôle | Choix | Pourquoi | Écarté |
|---|---|---|---|
| Installation | uv + Python dans le dossier du projet | Une commande, aucun droit administrateur, désinstallation par suppression du dossier | Docker Desktop : installation séparée, WSL2, licence payante dans les grandes entreprises |
| Interface | Application web locale (React, TypeScript, Tailwind), livrée compilée | Rien à installer ; même code pour une future version serveur | Electron : plus lourd sans bénéfice |
| Application | Python, FastAPI | Meilleur écosystème PDF et IA ; API documentée automatiquement | — |
| Moteur d'IA | llama.cpp (`llama-server`) | Binaire natif Windows ; CUDA, Vulkan ou processeur ; modèles GGUF compressés | Ollama : installation séparée ; vLLM : serveurs Linux |
| Modèle | Ministral 3 ou Gemma 4 selon la carte graphique | Licence Apache 2.0, bon français ; choix automatique du plus grand modèle qui tient en mémoire | Llama : licence spécifique |
| Recherche | FTS5 + bge-m3, fusion RRF | Mots-clés pour les chiffres et références exacts, sens pour les reformulations ; bge-m3 multilingue (MIT) | Recherche par le sens seule |
| Données | SQLite (WAL) | Un fichier, aucune administration, suppression en cascade dans une transaction | PostgreSQL : prévu pour la version serveur |
| Tâches | File persistante dans SQLite, deux files | Pas de blocage de l'interface, reprise après fermeture ; les outils PDF n'attendent pas derrière une analyse | File en mémoire |
| OCR | OnnxTR (db_mobilenet_v3_large + crnn_mobilenet_v3_large, 34 Mo) | Apache 2.0, accents et « € » reconnus, rien à installer | Tesseract : installeur avec droits administrateur |
| Outils PDF | pypdf, pikepdf, PDFium, reportlab, pdfplumber | Licences permissives ; PDFium n'exécute jamais le JavaScript d'un PDF | PyMuPDF, Ghostscript : AGPL |
| Conversions | LibreOffice extrait avec lessmsi | Fidèle pour Word, Excel, PowerPoint ; MPL ; sans installation | Microsoft Office : licence et installation |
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
| `config.json` | Configuration écrite par `setup.cmd` |
| `secret.key` | Clé du lien d'accès |

Tables principales : `documents`, `pages`, `chunks` (+ `chunks_fts`), `summary_parts`, `summaries`, `conversations`,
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
| POST | `/pdf/{outil}` | Outils sur des documents (`doc_ids`, `params`) |
| POST | `/convert/{office_pdf, images_pdf}` | Conversion de fichiers déposés |
| POST | `/pdf-signature` | Signature électronique (certificat en multipart) |
| GET | `/operations`, `/operations/{id}/download` | Historique, résultat |
| POST | `/operations/{id}/import` | Ajouter un résultat aux documents |
| GET | `/jobs/{id}`, `/status`, `/capabilities`, `/journal` | Suivi |

Outils de `/pdf/{outil}` : `fusionner`, `diviser`, `extraire`, `supprimer`, `pivoter`, `reorganiser`, `compresser`, `ocr`,
`pdf_word`, `pdf_excel`, `pdf_powerpoint`, `pdf_images`, `tableaux_excel`, `tableaux_csv`, `extraire_texte`,
`extraire_images`, `proteger`, `permissions`, `deverrouiller`, `metadonnees`, `effacer_metadonnees`, `filigrane`,
`signature_visuelle`, `editer`.

## Évolution vers une version serveur

Les points d'extension sont isolés : `db.py` (SQLite → PostgreSQL + pgvector), `jobs.py` (→ Celery), `llm.py`
(llama-server → vLLM, même API compatible OpenAI), `app.py` (lien local → comptes, rôles et espaces ; le filtrage par
espace s'ajoutera dans `retrieval.search`, avant la recherche).
