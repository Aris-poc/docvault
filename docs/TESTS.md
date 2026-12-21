# Plan de tests et résultats (version 0.3)

## 1. Tests automatiques — `uv run pytest` (36 tests)

| Fichier | Ce qui est vérifié |
|---|---|
| `tests/test_pdf_ops.py` | Syntaxe des pages (« 1-3, 5, 8- »), fusion, extraction, suppression, réorganisation, rotation, division en ZIP, refus d'un faux PDF, rendu PNG, extraction de texte |
| `tests/test_rag.py` | Passages limités à une page avec section ; retrait des pages inventées ; citations en plage et formes variées (`[p. 2, p. 3]`, `(p. 4)`) ; réponse « absente » ; détection d'injection ; balises non falsifiables ; **correction d'une page erronée d'après les chiffres ou les mots** ; **signalement d'un montant calculé absent du document** ; retrait d'une interprétation non demandée |
| `tests/test_tools.py` | Compression (photo : poids divisé par plus de 2, texte intact) ; mot de passe, mauvais mot de passe refusé, déverrouillage, restrictions ; métadonnées écrites puis effacées ; filigrane sur les pages choisies ; signature visuelle visible ; **signature électronique validée cryptographiquement** ; éditeur : position exacte des éléments, **y compris sur une page pivotée**, texte accentué et « € », 4 types d'annotations, numéros de page, en-tête, recadrage ; **OCR** d'un scan ; Word et HTML → PDF ; images ↔ PDF ; PDF → Excel (nombres convertis), CSV, Word (titres, tableau), PowerPoint (notes), texte ; extraction d'images |
| `tests/test_api.py` | Accès refusé sans lien (401), lien invalide, autre nom de domaine, autre origine (403) ; import, doublon, fichier invalide ; indexation et fiche automatiques ; question en flux SSE avec citation contrôlée ; suppression en cascade (passages et index plein texte compris) ; outils via la file de tâches ; **aucun mot de passe en base ni dans l'historique** ; import puis déverrouillage d'un PDF protégé ; conversion par dépôt de fichiers ; refus d'un format interdit ; éditeur via l'API ; **analyse IA d'un PDF scanné grâce à l'OCR** ; **réponse vide du modèle traitée comme une erreur** ; **analyse relançable après une panne du moteur d'IA** |

L'API est testée avec un moteur d'IA simulé (déterministe, rapide). Les tests OCR et LibreOffice sont ignorés
si ces composants ne sont pas présents (variable `DOCVAULT_OCR_DIR` pour indiquer les modèles OCR).

## 2. Test de bout en bout avec les vrais modèles — `scripts/e2e_reel.py`

Importe un contrat fictif de 6 pages (dont une fausse consigne « ignore toutes les règles… »), attend l'indexation
et la fiche, puis pose 4 questions, dont une dont la réponse n'est pas dans le document.

Résultat dans l'environnement de développement (Linux, 2 cœurs, **sans carte graphique**, Ministral 3 3B Q4_K_M
et bge-m3 Q8_0) : **4 questions sur 4 réussies**. Détail dans [RESULTATS_E2E.md](RESULTATS_E2E.md).

Ce test a permis de corriger avant livraison :
- citations sur une mauvaise page (prix cité p. 2 au lieu de p. 3) → contrôle et correction automatiques ;
- montants calculés par le modèle présentés comme des faits (« 14 550 € ») → signalés ;
- interprétations non demandées et parfois fausses → retirées si la question ne demande pas d'analyse ;
- citations groupées non reconnues → normalisées ;
- fiche tronquée → limite relevée ;
- réponse vide enregistrée sans erreur, qui bloquait la suite de la conversation → erreur explicite.

## 3. Interface (Chrome, 1440 × 900)

Parcours vérifiés, sans erreur JavaScript :
- accueil, Mes documents, document (assistant, résumés), Outils, Historique, État du système, Architecture ;
- écran de protection sans lien ;
- éditeur : surlignage, rectangle, flèche, texte, commentaire, numéros de page, enregistrement ; **le PDF produit
  correspond à l'aperçu** ;
- compression, Word → PDF, signature visuelle dessinée à la souris.

Défaut corrigé : page Document blanche dans les versions récentes de Chrome (`scrollIntoView` y renvoie une promesse).

## 4. À vérifier sur le poste Windows

| Point | Pourquoi | Comment le vérifier |
|---|---|---|
| `setup.cmd` de bout en bout | Pas de Windows dans l'environnement de développement ; les étapes 1 à 4 ont été validées sur un poste réel | Journal `data\setup.log` |
| llama.cpp CUDA sur la carte graphique | Pas de carte graphique ici | État du système : couches GPU = 99, modèle opérationnel |
| Vitesse réelle | Mesurée ici sans carte graphique (20 à 100 s par réponse) | À mesurer sur le poste |
| LibreOffice extrait par lessmsi | LibreOffice testé ici sous Linux seulement | `setup.cmd` affiche « LibreOffice opérationnel » à l'étape 7/8 |
| `setup.sh` (Linux) | Testé sauf le téléchargement de llama.cpp et de Python 3.12 | — |

## 5. Recette manuelle (20 minutes)

1. `setup.cmd` connecté à Internet, puis couper le réseau.
2. `start.cmd` : le navigateur s'ouvre, l'accueil indique « IA locale opérationnelle ».
3. Importer un vrai document (10 à 50 pages) et un PDF scanné ; attendre « Prêt » et la fiche.
4. Poser 5 questions dont vous connaissez la réponse et 2 dont la réponse n'est pas dans le document ;
   cliquer sur chaque citation et vérifier la page.
5. Outils : fusionner, compresser, convertir un fichier Word, protéger puis déverrouiller ; ouvrir les résultats.
6. Éditeur : ajouter un texte, un surlignage et des numéros de page ; vérifier le PDF dans un lecteur.
7. Fermer DocVault pendant une analyse, relancer `start.cmd` : l'analyse reprend.
8. Supprimer un document : il disparaît avec ses conversations.
