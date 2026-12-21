# Historique des versions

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
