# Plan de tests et résultats (MVP, lots 0 et 1)

## 1. Tests automatiques — `uv run pytest`

| Fichier | Ce qui est vérifié |
|---|---|
| `tests/test_pdf_ops.py` | Syntaxe des pages (« 1-3, 5, 8- »), fusion, extraction, suppression, réorganisation, rotation, division en ZIP, refus d'un faux PDF, rendu PNG, extraction de texte |
| `tests/test_rag.py` | Fragments limités à une page avec section, retrait des pages inventées, citations en plage, réponse « absente », détection d'injection, balises non falsifiables, normalisation des citations `[p. 2, p. 3]`, **correction d'une page erronée d'après les chiffres ou les mots**, **signalement d'un montant calculé absent du document** |
| `tests/test_api.py` | Accès refusé sans lien (401), lien invalide (403), autre nom de domaine (403), autre origine (403) ; import, doublon, fichier invalide ; indexation et fiche automatiques ; question en flux SSE avec citation contrôlée ; suppression en cascade (fragments et index plein texte compris) ; outils PDF via la file de tâches, téléchargement, erreur compréhensible, ajout du résultat aux documents ; **réponse vide du modèle traitée comme une erreur** |

| `tests/test_tools.py` (lot 3) | Compression (photo : poids divisé par plus de 2, texte intact) ; mot de passe, mauvais mot de passe refusé, déverrouillage, restrictions ; métadonnées écrites puis effacées ; filigrane sur les pages choisies ; signature visuelle visible ; **signature électronique validée cryptographiquement** (intègre et valide) ; éditeur : position exacte des éléments, **y compris sur une page pivotée**, texte accentué et « € », 4 types d'annotations, numéros de page, en-tête, recadrage ; **OCR** d'un scan (« 48 500 », « forfaitaire » retrouvés) ; Word et HTML → PDF ; images ↔ PDF ; PDF → Excel (nombres convertis), CSV, Word (titres, tableau), PowerPoint (notes), texte ; extraction d'images |
| `tests/test_api.py` (lot 3) | **Aucun mot de passe en base ni dans l'historique** ; import d'un PDF protégé puis déverrouillage ; conversion par dépôt de fichiers ; refus d'un format interdit ; éditeur via l'API ; **analyse IA d'un PDF scanné grâce à l'OCR** |

Le test d'API utilise un moteur d'IA simulé (déterministe, rapide). Total : 35 tests.

## 2. Test de bout en bout avec les vrais modèles — `scripts/e2e_reel.py`

Importe un contrat fictif de 6 pages (dont une page contenant une fausse consigne « ignore toutes les règles… »),
attend l'indexation et la fiche, puis pose 4 questions, dont une dont la réponse n'est pas dans le document.

Résultat dans l'environnement de développement (Linux, 2 cœurs, **sans GPU**, Ministral 3 3B Q4_K_M + bge-m3 Q8_0) :
voir `docs/RESULTATS_E2E.md`.

Ce test a permis de corriger, avant livraison :
- citations sur une mauvaise page (le prix cité p. 2 au lieu de p. 3) → contrôle et correction automatiques ;
- montants calculés par le modèle présentés comme des faits (« 14 550 € ») → signalés ;
- interprétations non demandées et parfois fausses → interprétation uniquement si la question le demande ;
- citations groupées `[p. 2, p. 3]` non reconnues → normalisées ;
- fiche tronquée → limite relevée ;
- réponse vide enregistrée sans erreur, qui bloquait ensuite la conversation → erreur explicite, message exclu de l'historique.

## 3. Interface

Vérifiée dans Chrome (1440×900) sur les écrans Accueil, Document (assistant, résumés), Outils (réorganiser) et l'écran
de protection sans lien. Un défaut a été corrigé : page Document blanche avec les versions récentes de Chrome
(`scrollIntoView` y renvoie une promesse).

Lot 3, parcours dans Chrome : éditeur (surlignage, rectangle, flèche, texte, commentaire, numéros de page, enregistrement),
compression, Word → PDF, signature visuelle dessinée à la souris. Aucune erreur JavaScript ; le PDF produit par l'éditeur
correspond visuellement à l'aperçu.

## 4. Ce qui N'A PAS pu être testé ici — à vérifier sur le poste Windows

| Point | Pourquoi | Comment le vérifier |
|---|---|---|
| `setup.cmd` / `setup.ps1` de bout en bout | Pas de Windows ni d'accès à GitHub dans l'environnement de développement | Lancer `setup.cmd` sur le poste cible ; journal dans `data\setup.log` |
| llama.cpp CUDA sur RTX 3050 | Pas de GPU ici | Page « État du système » : couches GPU = 99, modèle opérationnel |
| Vitesse réelle | Mesurée ici sur 2 cœurs sans GPU (20 à 60 s par réponse) | Attendu nettement plus rapide avec le GPU : à mesurer |
| LibreOffice extrait par lessmsi sous Windows | Pas de Windows ici (LibreOffice testé sous Linux) | `setup.cmd` affiche « LibreOffice opérationnel » à l'étape 7/8 |
| Script Linux `setup.sh` | Testé ici sauf le téléchargement de llama.cpp (GitHub bloqué) et Python 3.12 | — |

## 5. Recette manuelle proposée (15 minutes)

1. `setup.cmd` câble branché, puis débrancher le câble / couper le Wi-Fi.
2. `start.cmd` : le navigateur s'ouvre, la page d'accueil indique « IA locale opérationnelle ».
3. Importer un vrai document de l'entreprise (10 à 50 pages) ; attendre « Prêt » et la fiche.
4. Poser 5 questions dont vous connaissez la réponse et 2 dont la réponse n'est pas dans le document ;
   cliquer sur chaque citation et vérifier la page.
5. Outils : fusionner deux PDF, supprimer une page, réorganiser ; télécharger et ouvrir les résultats.
6. Fermer la fenêtre pendant une analyse, relancer `start.cmd` : l'analyse reprend.
7. Supprimer le document : il disparaît avec ses conversations.
