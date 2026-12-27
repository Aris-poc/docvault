# Guide utilisateur

DocVault s'ouvre dans votre navigateur. Le menu de gauche donne accès à toutes les fonctions.
Tout ce que vous faites reste sur votre ordinateur.

## 1. Importer un document

- **Accueil** ou **Mes documents** : glissez un ou plusieurs PDF dans la zone de dépôt, ou cliquez pour les choisir
  (400 Mo et 4 000 pages au plus par fichier).
- DocVault vérifie que le fichier est un vrai PDF et repère les doublons.
- L'**analyse** démarre aussitôt, en arrière-plan, et plusieurs documents sont traités en même temps : un petit
  document n'attend pas la fin d'un gros. Elle se fait en trois temps :
  1. extraction du texte (lecture des pages scannées par OCR si besoin) : quelques secondes, après quoi le document est
     déjà **interrogeable** (badge bleu « Interrogeable ») ;
  2. index sémantique, qui affine les réponses : un bandeau dans l'assistant indique sa progression ;
  3. en parallèle, rédaction de la **fiche du document**. Pour un long document, elle s'appuie sur des extraits
     répartis dans tout le document, ce qu'elle précise ; le résumé détaillé lit tout.
- Vous pouvez continuer à travailler pendant ce temps ; une question posée dans l'assistant passe avant les résumés en
  cours. Si DocVault est fermé, l'analyse reprend au prochain démarrage. Supprimer un document en cours d'analyse
  arrête aussitôt son traitement.
- Un document protégé par mot de passe est importé mais pas analysé : déverrouillez-le d'abord avec
  **Outils PDF > Déverrouiller**.

## 2. Interroger un document

Ouvrez un document depuis **Mes documents**. La page s'affiche à gauche ; l'onglet **Assistant** est à droite.

- Posez votre question en langage naturel, ou cliquez sur une suggestion. La réponse s'écrit au fur et à mesure.
- Les références **[p. 12]** sont cliquables : elles affichent la page concernée pour vérifier.
- **Voir les passages consultés** montre les extraits que l'IA a lus pour répondre.
- **Copier**, **Régénérer** (nouvelle rédaction de la dernière réponse) et **Exporter** (fichier Markdown) sont disponibles.
- Plusieurs conversations peuvent coexister sur un même document ; elles sont conservées.
- **Changer de modèle** : sous la zone de question, cliquez sur le nom du modèle et choisissez-en un autre.
  La conversation continue avec le nouveau modèle, sans rien perdre ; chaque réponse indique le modèle qui l'a écrite.
  Pendant le chargement (quelques secondes à une minute), l'envoi de questions est suspendu.

Bonnes pratiques :
- Posez des questions précises : « Quel est le préavis de résiliation ? » plutôt que « Parle-moi du contrat ».
- Pour une vue d'ensemble, utilisez plutôt l'onglet **Résumés** : une question ne lit que les passages les plus pertinents.
- Quand l'information n'est pas dans le document, DocVault le dit au lieu d'inventer.

Les encadrés d'avertissement sous une réponse signifient :

| Encadré | Signification |
|---|---|
| Référence de page corrigée | L'IA avait cité une mauvaise page ; DocVault l'a corrigée d'après le texte réel. |
| Nombres absents du document | Un chiffre de la réponse n'apparaît pas tel quel dans le document : calcul ou erreur du modèle, à vérifier. |
| Référence non vérifiable retirée | L'IA a cité une page qu'elle n'avait pas lue ; la citation a été supprimée. |
| Réponse sans référence | Aucune page n'est citée : vérifiez dans le document. |
| Instruction adressée à l'IA | Le document contient un texte qui tente de donner des ordres à l'IA ; il a été ignoré. |

### Interroger plusieurs documents ensemble

Ouvrez **Croiser des documents** dans le menu, ou cochez plusieurs documents dans **Mes documents** puis cliquez sur
**Interroger ensemble**. Depuis un document, le bouton **Croiser avec d'autres** ouvre l'assistant avec ce document.

- Les documents choisis apparaissent comme des onglets de couleur au-dessus de la conversation, avec leur étiquette
  (D1, D2…). **Ajouter** en propose d'autres (20 au maximum) ; la croix retire un document de la conversation.
- Les citations indiquent le document et la page : **D2 · Devis travaux cuisine · p. 1**. Un clic affiche la page à
  droite ; **Ouvrir le document** l'ouvre en entier.
- Une étiquette ne change jamais dans une conversation : si vous retirez D1, les autres gardent la leur.
- Un document encore en analyse est interrogé dès que son texte est extrait ; sinon la réponse l'indique.
- « Résume-moi l'ensemble de ces documents » affiche le résumé de chacun.
- Exemple : PV d'assemblée, devis et contrat d'assurance d'un appartement : « Quels travaux sont prévus et quels
  montants sont indiqués ? ».

### Changer de langue

Cliquez sur la langue en bas du menu (par exemple « Français ») et choisissez-en une autre : la page se recharge dans
la nouvelle langue ; rien n'est perdu. Un point orange signale une traduction à relire, un pourcentage une traduction
partielle (le reste s'affiche en français).

L'IA répond dans la langue choisie pour l'anglais, l'espagnol, le portugais, l'allemand, l'italien, l'arabe, le
chinois, le hindi et le kiswahili. Pour les autres langues, ou si le modèle n'a pas suivi la consigne, la réponse est
en français et un encadré l'indique. Les résumés sont rédigés en français.

## 3. Résumés

Onglet **Résumés** d'un document :

| Type | Usage |
|---|---|
| Fiche du document | Type, sujet, langue, personnes citées, dates, montants. Rédigée automatiquement. |
| Résumé court | L'essentiel en un paragraphe. |
| Résumé détaillé | Partie par partie, pour les documents longs. |
| Points clés | Liste des points les plus importants. |

Les résumés gardent les références de pages. **Régénérer** produit une nouvelle version.

## 4. Outils PDF

**Outils PDF** regroupe les outils par famille. Chaque outil suit le même déroulé :
1. choisir le document (ou déposer un fichier) ;
2. régler les options ;
3. **Lancer**, puis **Télécharger** le résultat ou **Ajouter à mes documents**.

Le document d'origine n'est jamais modifié. Les résultats restent disponibles dans **Historique**.

| Famille | Outils |
|---|---|
| Organiser | Fusionner, diviser, extraire des pages, supprimer des pages, pivoter, réorganiser |
| Convertir | Office et HTML vers PDF, images vers PDF, PDF vers Word, Excel, PowerPoint ou images |
| Optimiser | Compresser (3 niveaux), OCR pour rendre un scan interrogeable |
| Sécurité | Protéger par mot de passe, restreindre les droits, déverrouiller, filigrane, signature visuelle, signature électronique, métadonnées |
| Éditer | Éditeur PDF |
| Extraire | Tableaux vers Excel ou CSV, texte, images |

Pages à indiquer : `1-3, 5, 8-` signifie les pages 1 à 3, la page 5, et de la page 8 à la fin.

Points d'attention :
- **PDF vers Word** reprend le texte, les titres, les tableaux et les images, mais pas la mise en page exacte.
- **PDF vers PowerPoint** crée une diapositive-image par page, avec le texte de la page dans les notes.
- **Mot de passe** : notez-le, il ne peut pas être retrouvé. Les mots de passe ne sont jamais enregistrés par DocVault.
- **Signature électronique** : utilisez votre certificat (.p12 ou .pfx) et son mot de passe. Une signature « qualifiée »
  au sens eIDAS exige un certificat délivré par un prestataire qualifié.

## 5. Éditeur PDF

**Éditeur PDF** (ou bouton **Éditer** sur un document). Choisissez un outil dans la barre, puis cliquez ou faites glisser sur la page.

| Outil | Effet |
|---|---|
| Sélectionner | Déplacer un élément ; la poignée en bas à droite le redimensionne |
| Texte | Ajouter du texte (taille, couleur, gras dans le panneau de droite) |
| Rectangle, ellipse, ligne, flèche | Formes ; épaisseur, couleur, remplissage, opacité réglables |
| Surligner, souligner, barrer | Annotations PDF standard, modifiables dans tout lecteur PDF |
| Commentaire | Note repliable, visible dans les lecteurs PDF |
| Masquer | Couvre une zone en blanc (le texte d'origine reste dans le fichier) |
| Image, signature | Insérer une image ou une signature dessinée |
| Recadrer | Dessiner la zone à garder, sur une page ou toutes |

Onglet **Document** : numéros de page (`Page {page} sur {total}`), en-tête et pied de page
(`{titre}`, `{date}`, `{page}`, `{total}` sont remplacés automatiquement).

Raccourcis : **Suppr** efface l'élément sélectionné, **Ctrl+Z** annule, **Échap** revient à la sélection.
**Enregistrer une copie** crée le nouveau PDF.

## 6. Modèles d'IA

La page **Modèles d'IA** permet de choisir, télécharger et supprimer les modèles qui rédigent les réponses.

- **Votre poste** : mémoire vive, carte graphique et espace libre, qui déterminent les modèles utilisables.
- **Installés sur ce poste** : les modèles déjà présents, regroupés par logiciel. **Utiliser** en fait le modèle actif ;
  la corbeille supprime le fichier (le modèle utilisé ne peut pas être supprimé).
- **À télécharger** : les modèles du catalogue, classés pour ce poste :

| Indication | Signification |
|---|---|
| Recommandé pour ce poste | Le modèle le plus capable qui reste confortable sur votre matériel |
| Rapide sur ce poste | Tient entièrement dans la carte graphique (ou la puce d'un Mac) |
| Fonctionne bien | Tourne sur le processeur ou en partie sur la carte, à vitesse correcte |
| Fonctionne, mais lent | Utilisable, mais une réponse peut prendre une minute ou plus |
| Trop lourd pour ce poste | Mémoire insuffisante : le téléchargement est désactivé |

Le téléchargement démarre quand vous cliquez sur **Télécharger** : il se fait en arrière-plan (vous pouvez continuer à
travailler), peut être annulé, reprend où il s'était arrêté en cas de coupure, et le fichier est vérifié avant d'être
utilisable. C'est la seule connexion à Internet de DocVault ; elle ne transmet aucun document.

**Ollama, LM Studio et autres logiciels** : s'ils sont lancés sur ce poste, DocVault les détecte et affiche leurs modèles,
utilisables comme les autres. Avec Ollama, vous pouvez aussi télécharger des modèles depuis cette page (suggestions
adaptées au poste, ou nom libre). Pour LM Studio, activez son serveur local (onglet *Developer*) et téléchargez les
modèles dans LM Studio. Tout autre serveur local compatible avec l'API OpenAI s'ajoute par son adresse.

## 7. Historique et état du système

- **Historique** : résultats des outils (téléchargeables) et journal d'activité. Le journal ne contient ni le texte de vos
  questions ni aucun mot de passe.
- **État du système** : modèle utilisé, carte graphique, part du modèle chargée sur la carte, tâches en cours, espace occupé.
- **Architecture** : comment DocVault fonctionne et pourquoi, avec un schéma animé à suivre étape par étape (importer un document, poser une question, utiliser un outil PDF).
