# Plan de tests et résultats (version 0.8)

## 1. Tests automatiques — `uv run pytest` (69 tests)

| Fichier | Ce qui est vérifié |
|---|---|
| `tests/test_pdf_ops.py` | Syntaxe des pages (« 1-3, 5, 8- »), fusion, extraction, suppression, réorganisation, rotation, division en ZIP, refus d'un faux PDF, rendu PNG, extraction de texte |
| `tests/test_rag.py` | Passages limités à une page avec section ; retrait des pages inventées ; citations en plage et formes variées (`[p. 2, p. 3]`, `(p. 4)`) ; réponse « absente » ; détection d'injection ; balises non falsifiables ; **correction d'une page erronée d'après les chiffres ou les mots** ; **signalement d'un montant calculé absent du document** ; retrait d'une interprétation non demandée |
| `tests/test_tools.py` | Compression (photo : poids divisé par plus de 2, texte intact) ; mot de passe, mauvais mot de passe refusé, déverrouillage, restrictions ; métadonnées écrites puis effacées ; filigrane sur les pages choisies ; signature visuelle visible ; **signature électronique validée cryptographiquement** ; éditeur : position exacte des éléments, **y compris sur une page pivotée**, texte accentué et « € », 4 types d'annotations, numéros de page, en-tête, recadrage ; **OCR** d'un scan ; Word et HTML → PDF ; images ↔ PDF ; PDF → Excel (nombres convertis), CSV, Word (titres, tableau), PowerPoint (notes), texte ; extraction d'images |
| `tests/test_api.py` | Accès refusé sans lien (401), lien invalide, autre nom de domaine, autre origine (403) ; import, doublon, fichier invalide ; indexation et fiche automatiques ; question en flux SSE avec citation contrôlée ; suppression en cascade (passages et index plein texte compris) ; outils via la file de tâches ; **aucun mot de passe en base ni dans l'historique** ; import puis déverrouillage d'un PDF protégé ; conversion par dépôt de fichiers ; refus d'un format interdit ; éditeur via l'API ; **analyse IA d'un PDF scanné grâce à l'OCR** ; **réponse vide du modèle traitée comme une erreur** ; **analyse relançable après une panne du moteur d'IA** |
| `tests/test_multi.py` | Conversation sur deux documents : passages et citations de chacun, citation d'un document inexistant retirée, montant calculé signalé ; liste et export (noms des fichiers) ; étiquettes stables après retrait et ajout ; refus d'une liste vide ou d'un document inconnu ; suppression des documents (conversation conservée puis supprimée) ; résumé de chaque document ; normalisation, rattachement et correction des citations |
| `tests/test_i18n.py` | Fichiers de langue : 17 langues présentes, variables `{…}` conservées dans chaque traduction, anglais couvrant toute l'interface, langues complètes sans texte manquant ; règles de langue de l'IA (langues rédigées, repli en français, consigne ajoutée), « absent » reconnu en anglais et en arabe, détection d'une réponse restée en français, séparateur anglais des milliers ; question en espagnol (consigne transmise) puis en wolof (réponse française signalée) |
| `tests/test_setup_unix.py` | Aide à `setup.sh` : choix de l'archive llama.cpp (CUDA, Vulkan, processeur, Mac) en sautant une release sans binaires ; archive introuvable ; extraction des paquets `.deb` de LibreOffice sans `dpkg` (liens hors du dossier ignorés) ; écriture de la raison de l'absence de LibreOffice dans `config.json` |
| `tests/test_models.py` | Estimation de compatibilité selon le matériel (processeur 8 Go, carte de 4 Go, Mac 32 Go) et modèle recommandé ; catalogue complet (empreintes, licences) ; page Modèles (fournisseurs, installés, catalogue) ; **changement Ollama → serveur compatible OpenAI dans la même conversation, historique conservé**, modèle noté par réponse, choix conservé pour le démarrage suivant ; refus d'une adresse non locale, d'un modèle absent, d'un fournisseur éteint ; téléchargement Ollama et suppression ; **téléchargement intégré avec reprise** (`Range`), empreinte vérifiée, fichier corrompu rejeté ; suppression d'un modèle (pas du modèle actif) ; **génération abandonnée qui rend le modèle** |
| `tests/test_parallel.py` | Un petit document prêt pendant qu'un gros s'indexe ; gros document interrogeable avant la fin de son index ; suppression de documents en cours d'analyse (tâches annulées, file libérée) ; fiche d'un long document limitée à 8 lectures, lecture complète pour le détaillé ; priorité d'un résumé demandé ; mise en pause d'une tâche longue au profit d'une urgente ; reprise après fermeture ; question du chat qui interrompt un résumé |

Les fournisseurs sont testés avec de faux serveurs locaux (`tests/fake_servers.py`) : Ollama (`/api/tags`, `/api/chat`,
`/api/pull`, `/api/delete`), serveur compatible OpenAI, Hugging Face (avec reprise).

Ajouts de la version 0.4 dans `test_api.py` : LibreOffice absent expliqué (`/api/capabilities`, `/api/status`, message de refus
de la conversion) ; dans `test_rag.py` : un chiffre de contexte (« lot n° 12 », « en 2026 ») ne déplace plus une citation juste.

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

## 3. Installation Linux réelle (version 0.4)

Dans un dossier vierge, sur Ubuntu x86-64 (2 cœurs, 7,8 Go de RAM, sans carte graphique), LibreOffice du système masqué :

| Vérification | Résultat |
|---|---|
| `./setup.sh` sans `uv` préinstallé | uv 0.14.0 téléchargé, Python 3.12.3 installé dans le dossier |
| Moteur llama.cpp | archive officielle `b9537-bin-ubuntu-x64` téléchargée, `--list-devices` réussi, moteur retenu |
| Modèles | déjà présents : empreintes SHA-256 vérifiées, rien retéléchargé |
| LibreOffice | 26.8.3 téléchargé (221 Mo), somme SHA-256 vérifiée, 42 paquets `.deb` extraits sans droits root, conversion de test réussie |
| `./start.sh` | deux moteurs `llama-server` démarrés (bibliothèques trouvées grâce à `LD_LIBRARY_PATH`), lien affiché |
| Application | import et analyse d'un PV d'assemblée générale, conversion TXT → PDF par LibreOffice, question réelle au modèle |
| Poste « modeste » simulé (`DOCVAULT_RAM_GO=6.8`) | LibreOffice ignoré avec la raison dans le journal et `config.json` ; bandeau sur Outils PDF, carte grisée, explication sur la page de l'outil, mention sur l'accueil, ligne dans État du système |
| `--sans-office` | ignoré avec la raison « à la demande de l'utilisateur » |

La question réelle (« quelles sommes prévoir pour le lot n° 12, points de vigilance ? », 7 minutes sans carte graphique)
a donné les bons montants et échéances, et signalé un montant calculé par le modèle (« ~10 878 € ») comme absent du
document. Elle a aussi révélé un défaut, corrigé : deux citations justes (p. 4) avaient été « corrigées » à tort à cause
d'un chiffre de contexte présent sur une autre page.

Non vérifié : téléchargement de llama.cpp via l'API GitHub (inaccessible depuis l'environnement de test, l'archive a été
indiquée avec `LLAMA_URL` ; la recherche de l'archive est couverte par les tests automatiques), CUDA et Vulkan sous Linux
sur matériel réel, **tout macOS**.

## 4. Changement de modèle réel (version 0.5)

Sur l'installation Linux de test (processeur seul, 7,8 Go de RAM), avec le vrai `llama-server` :

| Vérification | Résultat |
|---|---|
| Page Modèles | poste détecté (7,8 Go, processeur) ; Ministral 3 3B installé et « recommandé » ; Gemma 4 E2B « fonctionne bien », Qwen3 4B « lent », 6 modèles « trop lourds » |
| Téléchargement depuis l'interface | Gemma 4 E2B (2,84 Go) téléchargé depuis Hugging Face à environ 70 Mo/s, empreinte SHA-256 vérifiée, ajouté aux modèles installés |
| Question avec Ministral 3 3B | « Quel est le montant du ravalement voté ? » → 126 000 € TTC [p. 3], 81 s |
| Changement dans le chat | un clic dans le sélecteur ; moteur relancé avec Gemma 4 E2B en quelques secondes |
| Question de suivi avec Gemma 4 E2B | « Et quand faut-il payer cette quote-part ? » → 3 125 €, trois appels de fonds aux bonnes dates [p. 3], 83 s ; la question, qui ne nomme pas la quote-part, a été comprise grâce à l'historique |
| Historique | les 4 messages conservés, chaque réponse indique son modèle |
| Redémarrage de DocVault | Gemma 4 E2B rechargé automatiquement (dernier choix) |

Défauts trouvés et corrigés pendant ce test (présents depuis la version 0.1) :
- une réponse abandonnée (onglet fermé, bouton Arrêter) gardait le verrou du modèle : les questions suivantes restaient
  bloquées plusieurs minutes ;
- une réponse en cours était perdue si l'on quittait la page : la question restait sans réponse dans l'historique.
  Désormais la réponse se termine et s'enregistre en arrière-plan, et la conversation l'affiche dès qu'elle est prête.

Non vérifié sur un vrai logiciel : **Ollama et LM Studio** (l'exécution d'Ollama a été bloquée dans l'environnement de
test ; leur prise en charge est couverte par les tests avec serveurs simulés, fondés sur leurs API documentées).

## 5. Analyses en parallèle, essai réel (version 0.6)

Installation Linux de test (2 cœurs, sans carte graphique, Gemma 4 E2B), base créée par la version 0.5 (migration
vérifiée) :

| Vérification | Résultat |
|---|---|
| Rapport de 400 pages puis deux documents d'une page importés ensemble | les petits documents **prêts en 7 et 12 s** ; le gros interrogeable en 3 s, son index continue (1 290 fragments, environ 1 s par fragment sur ce processeur) |
| Suppression du gros document en cours d'analyse | ses tâches arrêtées en 0,1 s ; plus aucune tâche active pour lui |
| Question sur un petit document pendant l'indexation du gros et la rédaction d'une fiche | réponse juste avec la page citée, en 114 s (183 s avant la préemption) ; l'indexation s'est mise en pause pendant la réponse |
| Fiche d'un document d'une page pendant l'indexation du gros | 513 s sur ce processeur à 2 cœurs partagé |

Document de 4 000 pages (version 0.6.1) : import et contrôle en 0,2 s, **interrogeable en 12 s**, 9 389 fragments à
indexer (estimation affichée : environ 9 h sur ce processeur à 2 cœurs) ; à l'ouverture, 14 miniatures chargées.

Sur cette machine, le facteur limitant reste le processeur (2 cœurs pour le modèle de langage et l'indexation). Sur un
poste avec carte graphique, l'indexation peut désormais y passer, ce qui n'a pas pu être mesuré ici.

## 6. Parcours de l'interface (version 0.6.3)

Parcours automatisé dans Chrome sur l'installation de test, en comptant toute fenêtre native du navigateur :

| Contrôle | Résultat |
|---|---|
| Suppression d'un modèle : boîte DocVault, Échap annule, confirmation | liste à jour en 0,9 s, message affiché |
| Téléchargement (correctif 0.6.2) | progression visible en 0,3 s, avance en direct ; annulation visible aussitôt ; reprise jusqu'au bout, modèle ajouté aux installés sans recharger |
| Serveur local ajouté puis retiré (avec confirmation) | listes à jour sans recharger |
| Changement de modèle depuis la page | « Utilisé » affiché sur le nouveau modèle |
| Suppression d'un document | liste à jour, ne réapparaît pas au rafraîchissement automatique |
| Suppression d'une conversation (confirmation nouvelle) | sélecteur à jour, conversation supprimée en base |
| Fenêtres natives du navigateur / erreurs JavaScript | aucune / aucune |

## 6 bis. Plusieurs documents, essai réel (version 0.7)

Installation de test Linux, Gemma 4 E2B sur processeur à 2 cœurs, trois documents fictifs d'un achat immobilier
(PV d'assemblée de 4 pages encore en cours d'indexation, devis, contrat d'assurance) :

| Question | Résultat vérifié dans les PDF |
|---|---|
| « Quels travaux sont prévus et quels montants sont indiqués ? » (270 s) | ravalement 126 000 € TTC, ascenseur 85 000 € reporté, diagnostic 4 800 € [D1, p. 3] ; postes du devis et total 11 033 € TTC [D2, p. 1] ; aucune citation retirée ni nombre non trouvé |
| « Les dégâts des eaux sont-ils couverts, y a-t-il des travaux de plomberie ? » (108 s) | garantie dégâts des eaux [D3, p. 1] ; plomberie : « n'apparaît pas dans les documents » (exact) |
| Depuis l'interface : prix de l'offre et prime d'assurance (56 s) | prix non renseigné dans l'offre (exact : champ à compléter) [D2, p. 1] ; prime 312 € TTC [D1, p. 1] |

Parcours dans Chrome : sélection de deux documents puis « Interroger ensemble », onglets D1/D2, citations cliquables
(11) ouvrant la bonne page, ajout d'un document (D4) puis retrait, nouvelle conversation créée à la première question,
réponse en direct, affichage mobile (390 px) ; aucune erreur JavaScript.

## 6 ter. Langues, essais réels (version 0.8)

Même question sur le devis (« montant TTC et acompte »), consigne de langue envoyée, installation de test sur processeur :

| Langue demandée | Gemma 4 E2B | Ministral 3 3B |
|---|---|---|
| Anglais | réponse correcte en anglais | en anglais avec la consigne en fin de question, mais calcule un acompte (signalé : nombre absent du document) |
| Espagnol, portugais, allemand, italien | correctes dans la langue | espagnol : reste en français |
| Arabe, chinois, hindi | correctes dans la langue | arabe, chinois : dans la langue |
| Kiswahili | correcte, vocabulaire simple | reste en français |
| Haoussa | compréhensible, approximative | réponse mêlée, fausse mention « absent » |
| Yoruba, zoulou, amharique | formulations incorrectes ou mélange de langues | reste en français |
| Bambara, wolof, songhay, lingala | répond en français (ou quelques mots de lingala) | reste en français |

Décision : l'IA rédige dans les 9 langues de la première ligne à la cinquième ; pour les autres, réponse en français
annoncée. Un contrôle après chaque réponse détecte un modèle qui a ignoré la consigne et l'indique. Vérifié dans
l'interface : question en espagnol → réponse en espagnol ; interface en wolof → réponse en français avec l'encadré
« Tontu ci tubaab… ».

Parcours de l'interface en anglais, arabe, kiswahili, bambara, chinois et songhay sur 6 pages : aucun texte français
restant (sauf en songhay, partiel, comme prévu), arabe de droite à gauche avec le menu à droite, aucune erreur
JavaScript.

## 6 quater. Schéma animé et survol des outils (version 0.8.1)

Vérifié dans Chrome : le schéma avance seul quand il est visible ; onglets de scénario, étape suivante et pause
fonctionnent ; avec « réduire les animations », aucune avance automatique et pas de bouton lecture ; à 390 px de large
le schéma défile vers l'échange en cours ; au survol d'une carte de la page Outils, elle se soulève (translation de
3 px) et l'icône se colore. Aucune erreur JavaScript.

## 7. Interface (Chrome, 1440 × 900)

Parcours vérifiés, sans erreur JavaScript :
- accueil, Mes documents, document (assistant, résumés), Outils, Historique, État du système, Architecture ;
- écran de protection sans lien ;
- éditeur : surlignage, rectangle, flèche, texte, commentaire, numéros de page, enregistrement ; **le PDF produit
  correspond à l'aperçu** ;
- compression, Word → PDF, signature visuelle dessinée à la souris.

Défaut corrigé : page Document blanche dans les versions récentes de Chrome (`scrollIntoView` y renvoie une promesse).

## 8. À vérifier sur poste réel

| Point | Pourquoi | Comment le vérifier |
|---|---|---|
| `setup.cmd` de bout en bout | Pas de Windows dans l'environnement de développement ; les étapes 1 à 4 ont été validées sur un poste réel | Journal `data\setup.log` |
| llama.cpp CUDA sur la carte graphique | Pas de carte graphique ici | État du système : couches GPU = 99, modèle opérationnel |
| Vitesse réelle | Mesurée ici sans carte graphique (20 à 100 s par réponse) | À mesurer sur le poste |
| LibreOffice extrait par lessmsi | LibreOffice testé ici sous Linux seulement | `setup.cmd` affiche « LibreOffice opérationnel » à l'étape 7/8 |
| LibreOffice ignoré sur un poste juste (Windows) | Logique identique à Linux, mais `setup.ps1` n'a pas pu être exécuté ici | Lancer `setup.cmd` sur un poste de 8 Go ou moins : message à l'étape 7/8 |
| Index sémantique sur la carte graphique | Pas de carte ici | Importer un gros PDF : `data/logs/docvault.log` doit indiquer « embeddings : démarrage (couches GPU : 99) » et l'indexation doit être nettement plus rapide |
| Ollama et LM Studio réels | Non exécutables dans l'environnement de test | Lancer Ollama ou le serveur de LM Studio : leurs modèles apparaissent dans le sélecteur du chat ; poser une question |
| Changement de modèle avec carte NVIDIA | Pas de carte graphique ici | Changer de modèle dans le chat : État du système indique les couches GPU |
| `setup.sh` sur un Mac | Aucun Mac disponible | Étapes 4/7 (Metal) et 6/7 (LibreOffice depuis le .dmg) |
| `setup.sh` avec carte NVIDIA ou AMD sous Linux | Pas de carte graphique ici | État du système : couches GPU = 99 |

## 9. Recette manuelle (20 minutes)

1. `setup.cmd` connecté à Internet, puis couper le réseau.
2. `start.cmd` : le navigateur s'ouvre, l'accueil indique « IA locale opérationnelle ».
3. Importer un vrai document (10 à 50 pages) et un PDF scanné ; attendre « Prêt » et la fiche.
4. Poser 5 questions dont vous connaissez la réponse et 2 dont la réponse n'est pas dans le document ;
   cliquer sur chaque citation et vérifier la page.
5. Outils : fusionner, compresser, convertir un fichier Word, protéger puis déverrouiller ; ouvrir les résultats.
6. Éditeur : ajouter un texte, un surlignage et des numéros de page ; vérifier le PDF dans un lecteur.
7. Fermer DocVault pendant une analyse, relancer `start.cmd` : l'analyse reprend.
8. Supprimer un document : il disparaît avec ses conversations.
9. Modèles d'IA : télécharger un modèle proposé, puis en changer depuis le chat au milieu d'une conversation ; vérifier
   que la conversation continue et que chaque réponse indique son modèle ; relancer DocVault : le dernier choix est gardé.
