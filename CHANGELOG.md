# Historique des versions

## 0.8.2 — 27 décembre 2026

- **Journal d'installation horodaté** (Windows, Linux, macOS) : la date de lancement en tête, l'heure devant chaque
  ligne, la durée de chaque étape à sa fin (« Étape 5/8 terminée après 2 min 14 s », ou « interrompue » en cas
  d'erreur) et un récapitulatif final : heure de début, durée et nom de chaque étape, durée totale. Le récapitulatif
  s'affiche aussi quand l'installation échoue, pour voir où elle s'est arrêtée.
- Page Architecture : les titres des briques ne débordent plus (« Recherche sémantique ») ; un texte trop long
  rétrécit automatiquement pour tenir dans sa brique, y compris dans les autres langues.

## 0.8.1 — 27 décembre 2026

- **Page Architecture animée** : la vue d'ensemble devient un schéma interactif des briques (interface, API, file de
  tâches, modèle de langage, recherche sémantique, OCR, conversions, outils PDF, base SQLite, dossier data). Trois
  scénarios à suivre étape par étape : importer un document, poser une question, utiliser un outil PDF. Un point
  lumineux parcourt chaque échange et une légende explique ce qui se passe.
- Lecture automatique quand le schéma est visible (pause hors de l'écran), boutons étape précédente / lecture-pause /
  étape suivante / recommencer. Sur téléphone, le schéma défile tout seul vers l'échange en cours.
- Si le système demande de réduire les animations, rien ne bouge seul : on avance avec les boutons.
- **Page Outils** : effet au survol (et au clavier) sur chaque carte — elle se soulève, l'icône se colore et une flèche
  apparaît. Les outils indisponibles restent sans effet.
- Le schéma est traduit en anglais ; les autres langues l'affichent en français pour l'instant.

## 0.8.0 — 25 décembre 2026

- **Interface en 18 langues**, au choix dans le menu (bouton de langue en bas à gauche) : français, anglais, espagnol,
  portugais, allemand, italien, arabe, chinois simplifié, hindi, et **9 langues africaines** : kiswahili, haoussa,
  yoruba, amharique, zoulou, bambara, wolof, songhay (koyraboro senni), lingala. Le choix est mémorisé.
- Les langues traduites sans relecture par un locuteur sont signalées « à relire » (point orange) ; le songhay n'est
  que partiellement traduit, ce que le sélecteur indique (pourcentage). Les fichiers de traduction sont de simples
  fichiers texte, faciles à corriger : voir docs/TRADUCTIONS.md.
- Arabe affiché de droite à gauche (menu, mise en page, onglets) ; dates et nombres au format de la langue.
- Messages du serveur (progression des analyses, erreurs) traduits dans l'interface.
- **Réponses de l'IA dans la langue choisie** quand le modèle la maîtrise : anglais, espagnol, portugais, allemand,
  italien, arabe, chinois, hindi, kiswahili (vérifié avec Gemma 4 E2B). Pour les autres langues, et quand un modèle
  ignore la consigne (constaté avec Ministral 3 3B), la réponse reste en français et un encadré le dit.
- Les citations, la vérification des pages et le contrôle des chiffres fonctionnent quelle que soit la langue
  (séparateur des milliers à l'anglaise « 11,033 » reconnu) ; « information absente » reconnue dans chaque langue.
- Le bouton « Résume-moi… » fonctionne dans toutes les langues de l'interface (les résumés restent rédigés en
  français pour l'instant, ce qui est indiqué).
- Tests : 69 tests automatiques (3 nouveaux : fichiers de langue, règles de langue, question dans une autre langue) ;
  essais réels avec les deux modèles installés ; parcours de l'interface en 6 langues dont l'arabe.

## 0.7.0 — 25 décembre 2026

- **Questions sur plusieurs documents à la fois** (lot 2). Nouvelle page **Croiser des documents** : choisissez jusqu'à
  20 documents, posez une question ; DocVault cherche dans chacun et répond en citant le document et la page, par
  exemple « D2 · Devis travaux cuisine · p. 1 ». Un clic sur une citation affiche la page à côté de la réponse.
- Chaque document garde son étiquette (D1, D2…) et sa couleur pendant toute la conversation, même si l'on en retire ou
  en ajoute. Les vérifications de la version simple s'appliquent document par document : citations inventées retirées,
  page corrigée d'après le texte du bon document, nombres absents de tous les documents signalés.
- La recherche prend des passages dans chaque document pertinent (et pas seulement dans le plus bavard) ; un document
  encore en cours d'analyse est interrogé dès que son texte est extrait, et un document illisible est signalé.
- « Résume-moi l'ensemble de ces documents » renvoie le résumé de chacun.
- Depuis **Mes documents**, cochez plusieurs documents puis **Interroger ensemble** ; depuis un document, **Croiser avec
  d'autres**. L'accueil propose de commencer avec les documents les plus récents.
- Conversations multi-documents exportables (les étiquettes sont remplacées par les noms des fichiers). Supprimer un
  document le retire des conversations ; une conversation sans document est supprimée.
- **Interface redessinée** : police Instrument Sans incluse dans l'application (aucun appel à Internet), menu regroupé
  (vos documents / ce poste), accueil revu, titres et cartes plus lisibles, intitulés de section sans majuscules.
- Base de données migrée automatiquement au premier démarrage (conversations existantes conservées).
- Tests : 66 tests automatiques (4 nouveaux) ; essai réel avec trois documents immobiliers et le vrai modèle ; parcours
  de l'interface dans Chrome, sans erreur JavaScript.

## 0.6.3 — 23 décembre 2026

- **Confirmations dans DocVault** : la fenêtre du navigateur « 127.0.0.1 indique… » est remplacée partout par une boîte
  de confirmation de DocVault, comme pour les documents : suppression d'un modèle, retrait d'un serveur local, suppression
  d'un document et (nouveau) suppression d'une conversation, qui n'était pas confirmée. Échap ou clic à côté annule ;
  la boîte patiente pendant l'action et affiche l'erreur si elle échoue ; elle ne se ferme qu'une fois la liste à jour.
- Listes toujours à jour : une réponse partie avant une suppression ne réaffiche plus l'élément supprimé ; les réponses
  de l'API ne sont jamais mises en cache par le navigateur.
- Le changement de modèle n'attend plus la fin d'une rédaction de résumé en arrière-plan (plus de 2 minutes dans un essai
  sur processeur) : celle-ci s'interrompt et reprend avec le nouveau modèle.
- La version exacte installée s'affiche en bas du menu (par exemple « DocVault 0.6.3 »).
- Vérifié dans le navigateur : 21 contrôles (suppressions, téléchargement et annulation, serveur ajouté et retiré,
  changement de modèle), aucune fenêtre native du navigateur, aucune erreur JavaScript.

## 0.6.2 — 23 décembre 2026

- Correction : après un clic sur « Télécharger », la progression ne s'affichait qu'en rechargeant la page. La liste des
  modèles gardait indéfiniment sa première réponse (requête « en cours » jamais libérée), ce qui bloquait aussi la mise
  à jour automatique de la page et du sélecteur du chat. La progression apparaît maintenant en 0,3 s et avance en direct ;
  l'annulation s'affiche aussitôt.

## 0.6.1 — 23 décembre 2026

- Limites par défaut relevées : **400 Mo** et **4 000 pages** par fichier (au lieu de 200 Mo et 2 000 pages).
  La zone de dépôt affiche les limites réellement configurées.
- Import refusé clairement s'il reste moins de 2 Go d'espace disque (fichier, index et images de pages).
- Résumé détaillé et points clés : lecture complète jusqu'à 60 lectures (environ 400 pages de texte dense) ; au-delà,
  60 lectures réparties dans tout le document, ce que le résumé indique. Sans cette borne, un document de 4 000 pages
  aurait demandé plus d'un millier d'appels au modèle.
- Estimation du temps restant pendant l'indexation des gros documents.
- Miniatures des pages réservées à leur taille avant chargement : à l'ouverture d'un document de 4 000 pages, seules
  les miniatures visibles sont chargées (14 dans l'essai).

## 0.6.0 — 23 décembre 2026

- **Analyses en parallèle** : l'analyse est découpée en étapes, chacune avec ses propres fils de travail —
  extraction du texte et OCR (2 à 3 documents à la fois), index sémantique (2 à 3 à la fois), résumés (un à la fois,
  le modèle ne rédigeant qu'une chose à la fois). Un petit document n'attend plus derrière un gros : dans l'essai réel,
  deux documents d'une page importés juste après un rapport de 400 pages étaient prêts en 7 à 12 secondes.
- **Document interrogeable plus tôt** : dès que le texte est extrait (quelques secondes), l'assistant répond en
  s'appuyant sur la recherche par mots-clés et sur la partie déjà indexée ; un bandeau indique la progression de
  l'index sémantique. La fiche est rédigée en parallèle, sans attendre la fin de l'indexation.
- **Résumés plus rapides** : pour un long document, la fiche et le résumé court sont établis à partir d'extraits répartis
  dans tout le document (début, fin et 4 passages intermédiaires, 8 lectures au plus) au lieu de toutes les pages, ce que
  le résumé indique ; le résumé détaillé et les points clés lisent tout. Les notes de lecture sont partagées entre
  résumés. Lectures deux fois plus grandes avec un modèle à grand contexte.
- **Priorités** : demandes de l'utilisateur avant les traitements automatiques, petits documents avant les gros. Une fiche
  longue cède sa place à une plus urgente sans perdre ses notes. Une question du chat interrompt la rédaction d'un
  résumé, qui reprend juste après ; sur processeur, l'indexation se met en pause pendant une réponse et n'occupe
  qu'une partie des cœurs.
- **Index sémantique sur la carte graphique** quand elle a de la place (Vulkan, Metal, ou NVIDIA de 6 Go et plus), avec
  4 fragments traités à la fois ; sur processeur, lots plus petits pour partager équitablement entre documents.
- Correction : supprimer un document en cours d'analyse arrête ses traitements immédiatement (au plus tard au fragment
  suivant) ; les autres documents en attente reprennent aussitôt.
- Correction : fermer DocVault pendant une analyse ne la met plus en erreur ; elle reprend au démarrage suivant.
- Extraction du texte page par page : l'affichage des pages reste fluide pendant l'analyse d'un très gros document.
- 62 tests automatiques (7 nouveaux).

## 0.5.2 — 22 décembre 2026

- Page « Modèles d'IA » et sélecteur du chat instantanés. Ollama et LM Studio étaient interrogés l'un après l'autre à
  chaque affichage ; quand ils ne tournent pas, Windows met environ 2 secondes à le constater pour chacun. Désormais :
  interrogation en parallèle avec un délai court, inventaire préparé dès le démarrage, gardé en cache et rafraîchi en
  arrière-plan, liste préchargée dans l'interface dès l'ouverture de DocVault.
- Les modèles installés s'affichent automatiquement dans le sélecteur du chat, sans attente à l'ouverture ; la page
  Modèles se met à jour seule toutes les 20 secondes (modèle ajouté entre-temps dans Ollama ou LM Studio).
- Nouveau test : un serveur figé ne bloque ni ne ralentit la page (55 tests).

## 0.5.1 — 22 décembre 2026

- Correction : la page « Modèles d'IA » est centrée comme les autres pages.

## 0.5.0 — 22 décembre 2026

- **Changer de modèle en un clic depuis le chat** : un sélecteur sous la zone de question liste les modèles installés,
  regroupés par logiciel. La conversation continue avec le modèle choisi ; l'historique est conservé et chaque réponse
  indique le modèle qui l'a rédigée. Le choix est gardé au prochain démarrage.
- **Plusieurs fournisseurs** : moteur llama.cpp intégré, **Ollama**, **LM Studio**, ou tout serveur local compatible
  avec l'API OpenAI (vLLM, LocalAI, Jan…), ajouté par son adresse. Ollama et LM Studio sont détectés automatiquement.
  Seules les adresses de ce poste sont acceptées. La recherche dans les documents reste assurée par DocVault (bge-m3).
- **Nouvelle page « Modèles d'IA »** : mémoire vive, carte graphique et espace disque du poste ; modèles installés
  (utiliser, supprimer) ; catalogue de 9 modèles libres (Apache 2.0) de 2 à 19 Go, classés selon ce que le poste peut
  faire tourner (« rapide », « fonctionne bien », « lent », « trop lourd »), avec un modèle recommandé.
- **Téléchargement à la demande** : le modèle n'est téléchargé que lorsque l'utilisateur le choisit, en arrière-plan,
  avec progression, annulation, reprise après coupure et vérification de l'empreinte SHA-256. Les modèles restent dans
  le dossier `models/`. Ollama : téléchargement par son registre, suivi dans DocVault.
- Changement de modèle sûr : attend la fin d'une réponse en cours, et revient au modèle précédent si le nouveau ne
  démarre pas (mémoire insuffisante).
- Les modèles d'un autre logiciel reçoivent moins d'extraits si leur contexte est petit (4 096 jetons), pour ne pas
  déborder ; Ollama est appelé avec un contexte de 8 192 jetons.
- Correction : une réponse abandonnée (onglet fermé, bouton Arrêter) ne bloque plus les questions suivantes ; la
  génération se fait dans un fil séparé qui rend le modèle dès que plus personne ne lit la réponse.
- Correction : quitter la page pendant une réponse ne la perd plus. Elle se termine et s'enregistre en arrière-plan,
  et la conversation l'affiche dès qu'elle est prête ; la question ne reste jamais sans réponse.
- Lanceur réorganisé : le pilotage des moteurs passe dans `engine.py`.
- 54 tests automatiques (9 nouveaux, avec de faux serveurs Ollama, OpenAI et Hugging Face).

## 0.4.0 — 22 décembre 2026

- **Linux et macOS** : nouveau `setup.sh` au niveau de celui de Windows. Il installe uv et Python dans le dossier,
  détecte la carte graphique (NVIDIA, AMD/Intel via Vulkan, puce Apple Silicon), essaie llama.cpp en CUDA, Vulkan,
  Metal ou processeur et garde la première version qui voit la carte, choisit le profil (selon la mémoire unifiée sur
  Mac), télécharge les modèles vérifiés par SHA-256 et installe LibreOffice sans droits administrateur (paquets `.deb`
  extraits sous Linux, image `.dmg` sous macOS). Journal dans `data/logs/setup.log`. Linux testé ; macOS non testé.
- Correction : `setup.sh` cherchait llama.cpp dans la seule « dernière » release GitHub, qui peut ne contenir aucun
  binaire (même défaut que celui corrigé sous Windows en 0.1.1).
- **LibreOffice facultatif** (Windows, Linux, macOS) : ignoré sur un poste de moins de 8 Go de mémoire vive ou s'il reste
  moins de 3 Go d'espace libre, avec la raison dans le journal et dans `config.json`. Options `-AvecOffice` /
  `--avec-office` pour forcer, `-SansOffice` / `--sans-office` pour l'exclure. Un LibreOffice déjà installé est réutilisé.
  L'espace disque exigé passe de 12 à 10 Go. La somme SHA-256 de LibreOffice est désormais vérifiée.
- **Messages dans l'application** quand LibreOffice est absent : bandeau sur Outils PDF, carte grisée avec sa raison,
  explication complète sur la page de l'outil (ce qui reste disponible, commande pour l'ajouter), mention sur l'accueil,
  ligne dans État du système, message clair si la conversion est quand même demandée.
- Correction : une citation juste n'est plus déplacée vers une autre page à cause d'un chiffre de contexte
  (« le lot n° 12 », « en 2026 ») ; les chiffres sont comparés en nombres entiers (2026 ne correspond plus à 12026).
- Lanceur : bibliothèques de llama.cpp trouvées sous Linux (`LD_LIBRARY_PATH`), arrêt des moteurs orphelins sous macOS.
- 45 tests automatiques (9 nouveaux).

## 0.3.2 — 21 décembre 2026

- Correction : si le moteur d'IA s'arrête ou ne répond pas pendant l'analyse d'un document, le document
  ne reste plus bloqué en « indexation ». Il passe en « erreur » avec un message explicite
  (« Relancez l'analyse ») et le bouton d'analyse permet de le relancer.
- Nouveau test automatisé couvrant ce cas (36 tests).

## 0.3.1 — 21 décembre 2026

- Documentation mise à jour : README réécrit comme page d'accueil du dépôt, nouveau guide utilisateur
  (`docs/GUIDE_UTILISATEUR.md`), nouveau guide d'installation et d'administration (`docs/INSTALLATION.md`),
  architecture réécrite, plan de tests actualisé, historique des versions. Aucun changement de fonctionnement.

## 0.3.0 — 21 décembre 2026

- Nouveau nom : **DocVault** (anciennement DocIA), positionné « IA documentaire on-premise ». Module Python `docvault`,
  variables de configuration `DOCVAULT_*`.
- Nouveau logo et nouvelles couleurs (bleu nuit et vert d'eau).
- Textes explicatifs dans l'interface : « Comment ça marche » sur l'accueil, description de chaque famille d'outils et de
  chaque résumé, aide sur les pages Mes documents, Historique et État du système.
- Nouvelle page **Architecture** : fonctionnement, choix techniques et leurs raisons, sécurité, limites, configuration du poste.
- Suppression de la « Synthèse pour la direction » : DocVault est un outil personnel.
- Documentation réorganisée : guide utilisateur, installation et administration, architecture.

Mise à jour depuis 0.2 : voir « Mise à jour vers une nouvelle version » dans `docs/INSTALLATION.md`.
Il faut se reconnecter avec le nouveau lien affiché au démarrage.

## 0.2.0 — 21 décembre 2026

- **Conversions** : Office et HTML vers PDF (LibreOffice extrait sans installation), images vers PDF,
  PDF vers Word, Excel, PowerPoint et images.
- **Compression** en trois niveaux.
- **OCR** (OnnxTR) : rendre un scan interrogeable ; les PDF scannés importés sont lus automatiquement avant l'analyse IA.
- **Protection** : mot de passe AES-256, restriction des droits, déverrouillage, filigrane, signature visuelle,
  signature électronique PAdES, métadonnées. Les PDF protégés peuvent être importés pour être déverrouillés.
- **Éditeur PDF** : texte, images, signature, formes, masquage, surlignage, soulignement, barré, commentaires,
  numéros de page, en-têtes et pieds de page, recadrage.
- **Extraction** : tableaux vers Excel ou CSV, texte, images.
- Mots de passe et certificats jamais enregistrés.

## 0.1.1 — 21 décembre 2026

- Installation : recherche de la bonne version de llama.cpp (la dernière version officielle ne contient pas toujours les binaires).
- Installation : correction d'une collision de variables PowerShell qui bloquait le téléchargement des bibliothèques CUDA ;
  détection d'une installation CUDA incomplète.
- Prise en charge du binaire unique `llama.exe serve`.

## 0.1.0 — 21 décembre 2026

- Première version (MVP, lots 0 et 1) : installation en une commande, import de PDF, analyse et fiche automatique,
  assistant avec citations de pages vérifiées, résumés, outils PDF de base (fusionner, diviser, extraire, supprimer,
  pivoter, réorganiser), historique, état du système.
