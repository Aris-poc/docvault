# Installation et administration

## Prérequis

| | Minimum | Conseillé |
|---|---|---|
| Système | Windows 10/11 64 bits, Linux 64 bits (x86-64 ou ARM), macOS | Windows 11, Ubuntu 22.04 ou plus récent, Mac Apple Silicon |
| Mémoire vive | 8 Go (lent) | 16 Go ou plus |
| Disque | 10 Go libres (+ 3 Go pour LibreOffice), SSD | 20 Go libres, SSD NVMe |
| Carte graphique | aucune (calcul sur le processeur) | NVIDIA avec 4 Go ou plus et pilote à jour ; sous Linux, AMD ou Intel via Vulkan ; puce Apple Silicon |
| Droits | compte utilisateur standard | — |
| Internet | pendant l'installation seulement | — |

Aucun logiciel n'est à installer au préalable : ni Python, ni Docker, ni Node.js. Sous Linux et macOS, `curl` et `tar`
suffisent (présents par défaut).

| Système | État de la version 0.4 |
|---|---|
| Windows | Testé sur poste réel |
| Linux | Installation complète testée sur Ubuntu x86-64 sans carte graphique (moteur llama.cpp officiel, LibreOffice, question réelle au modèle). CUDA et Vulkan sous Linux : non testés sur matériel réel |
| macOS | Script écrit mais **non testé sur un Mac** : à valider avant d'annoncer la compatibilité |

## Installation sous Windows

1. Décompressez le dossier `docvault` à l'endroit de votre choix. Évitez si possible les chemins très longs.
2. Double-cliquez sur **`setup.cmd`** (ou, dans un terminal ouvert dans ce dossier : `.\setup.cmd`).

| Étape | Ce que fait le script |
|---|---|
| 1/8 | Vérifie Windows 64 bits, l'espace disque et la mémoire, détecte la carte graphique |
| 2/8 | Télécharge `uv`, installe Python 3.12 et les bibliothèques dans le dossier du projet |
| 3/8 | Choisit le profil (modèle d'IA) selon la mémoire de la carte graphique |
| 4/8 | Télécharge llama.cpp en version CUDA (NVIDIA), Vulkan (AMD/Intel) ou processeur, et vérifie qu'il voit la carte |
| 5/8 | Télécharge les modèles d'IA et vérifie leur empreinte SHA-256 |
| 6/8 | Télécharge les modèles OCR (34 Mo) |
| 7/8 | Télécharge LibreOffice (environ 350 Mo), vérifie sa somme SHA-256, l'extrait **sans l'installer** et teste une conversion. Ignoré sur un poste trop juste (voir plus bas) |
| 8/8 | Écrit `data\config.json`, démarre DocVault et ouvre le navigateur |

Tout est placé dans le dossier du projet :

```
docvault\
  .venv\        environnement Python
  runtime\      uv, Python, llama.cpp, LibreOffice
  models\       modèles d'IA et d'OCR
  data\         vos documents, la base, les journaux, la configuration
```

Relancer `setup.cmd` est sans risque : ce qui est déjà présent et vérifié n'est pas retéléchargé.

### Options

```
setup.cmd -Profil leger        forcer un profil : leger | equilibre | qualite
setup.cmd -Backend vulkan      forcer le moteur : cuda | vulkan | cpu
setup.cmd -SansOffice          ne pas installer LibreOffice (conversions Office indisponibles)
setup.cmd -AvecOffice          installer LibreOffice même sur un poste jugé trop juste
setup.cmd -NoStart             installer sans démarrer
setup.cmd -LlamaTag b13565     utiliser une version précise de llama.cpp
```

### LibreOffice, un composant facultatif

LibreOffice ne sert qu'à une fonction : convertir Word, Excel, PowerPoint, OpenDocument, RTF, TXT ou HTML **vers** PDF.
Il pèse environ 350 Mo à télécharger et 1,5 Go une fois extrait, et consomme de la mémoire pendant une conversion.

L'installation l'ignore automatiquement dans ces cas, et l'écrit dans le journal :

| Situation | Message dans le journal et dans l'application |
|---|---|
| Moins de 8 Go de mémoire vive (7,5 Go déclarés, pour tenir compte de la mémoire réservée à la carte graphique) | « Non installé : ce poste a 6,8 Go de mémoire vive… » |
| Moins de 3 Go d'espace libre après le téléchargement des modèles | « Non installé : il ne restait que 2,1 Go d'espace libre… » |
| Option `-SansOffice` / `--sans-office` | « Non installé à la demande de l'utilisateur » |
| Téléchargement, extraction ou conversion de test en échec | la cause, et l'invitation à relancer l'installation |

Si LibreOffice est déjà installé sur le poste, il est utilisé tel quel, sans rien télécharger.

Dans l'application, l'absence de LibreOffice est signalée là où c'est utile : bandeau en tête des **Outils PDF**,
carte « Office et HTML vers PDF » grisée avec sa raison, explication complète sur la page de l'outil (avec ce qui reste
disponible et la commande pour l'ajouter plus tard), mention sur l'accueil et ligne dédiée dans **État du système**.
Les conversions **depuis** un PDF (vers Word, Excel, PowerPoint, images, texte), l'IA, l'OCR et l'éditeur n'en dépendent pas.

### Profils

| Profil | Choisi si | Modèle | Taille | Contexte |
|---|---|---|---|---|
| `leger` | carte de 6 Go ou moins, carte AMD/Intel, pas de carte, ou Mac de moins de 16 Go | Ministral 3 3B Instruct (Q4_K_M) | 2,2 Go | 8 192 jetons |
| `equilibre` | carte NVIDIA de 6 à 10 Go, ou Mac Apple Silicon de 16 à 31 Go | Gemma 4 E4B Instruct (Q4_0) | 4,6 Go | 8 192 jetons |
| `qualite` | carte NVIDIA de 10 Go ou plus, ou Mac Apple Silicon de 32 Go ou plus | Ministral 3 8B Instruct (Q4_K_M) | 5,2 Go | 16 384 jetons |

Dans tous les profils : bge-m3 (recherche sémantique, 0,6 Go) et les modèles OCR OnnxTR (34 Mo).
Les modèles sont définis dans `scripts\models.json`.

## Utilisation quotidienne

- **Démarrer** : double-cliquez sur `start.cmd`. Le navigateur s'ouvre sur DocVault ; sinon, copiez le lien affiché
  (`http://127.0.0.1:8765/auth?t=…`). Si le port 8765 est occupé, DocVault prend le suivant : le lien affiché est toujours le bon.
- **Arrêter** : fermez la fenêtre de `start.cmd` ou appuyez sur `Ctrl+C`.
- Le lien contient une clé personnelle, conservée dans `data\secret.key`. Ne le partagez pas.

## Mise à jour vers une nouvelle version

1. Arrêtez DocVault.
2. Décompressez la nouvelle version dans un **nouveau** dossier.
3. Déplacez les dossiers `runtime`, `models` et `data` de l'ancien dossier vers le nouveau (pour ne pas tout retélécharger
   et garder vos documents).
4. Lancez `setup.cmd` (ou `./setup.sh`) dans le nouveau dossier : il installe les nouvelles bibliothèques et remet les chemins à jour.
5. Une fois le fonctionnement vérifié, supprimez l'ancien dossier.

La base de données est conservée telle quelle d'une version à l'autre.

## Sauvegarde et restauration

- **Sauvegarder** : DocVault arrêté, copiez le dossier `data` (documents, base, conversations, résultats des outils).
  Les dossiers `runtime` et `models` se retéléchargent avec `setup.cmd` ou `./setup.sh`.
- **Restaurer** : DocVault arrêté, remplacez le dossier `data` par la copie, puis démarrez.

## Désinstallation

Supprimez le dossier du projet. Rien n'est installé ailleurs (ni registre, ni service, ni autre dossier).

## Fichiers utiles

| Fichier | Contenu |
|---|---|
| `data\setup.log` (Windows), `data/logs/setup.log` (Linux, macOS) | Journal complet des installations, horodaté : heure de chaque ligne, durée de chaque étape et récapitulatif final |
| `data\logs\docvault.log` | Journal de l'application |
| `data\logs\llm.log` | Journal du modèle de langage (llama.cpp) |
| `data\logs\embeddings.log` | Journal de la recherche sémantique |
| `data\config.json` | Configuration écrite par l'installation (chemins, profil, moteur, raison de l'absence de LibreOffice) |

## Dépannage

| Problème | Solution |
|---|---|
| « L'exécution de scripts est désactivée » | Lancez `setup.cmd` et non `setup.ps1` : il autorise ce seul script. |
| Windows SmartScreen bloque un fichier | Clic droit > Propriétés > cocher « Débloquer », ou « Informations complémentaires » > « Exécuter quand même ». |
| « IA locale indisponible » | Fermez puis relancez `start.cmd`. Consultez `data\logs\llm.log`. |
| Le GPU n'est pas utilisé (page État du système : 0 couche GPU) | Mettez à jour le pilote NVIDIA, puis relancez `setup.cmd`. Si la mémoire de la carte manque, DocVault réduit automatiquement la part du modèle chargée sur la carte. |
| Réponses très lentes | Sans carte compatible, comptez jusqu'à une minute par réponse. Fermez les applications gourmandes en mémoire. |
| Conversions Office grisées | La raison s'affiche sur la page de l'outil et dans État du système. Relancez l'installation (étape 7/8 sous Windows, 6/7 sous Linux et macOS), avec `-AvecOffice` / `--avec-office` pour forcer l'installation sur un poste jugé trop juste. |
| OCR indisponible | Les modèles OCR manquent : relancez `setup.cmd` (étape 6/8). |
| Lien refusé (« Ouvrez DocVault depuis son lien ») | Utilisez le lien affiché dans la fenêtre de `start.cmd`. |
| Installation interrompue | Relancez `setup.cmd` : il reprend là où il s'était arrêté. |

## Modèles d'IA

Le modèle installé par l'installation peut être complété depuis la page **Modèles d'IA** de l'application : les modèles
téléchargés vont dans `models/` et y restent. Un fichier GGUF copié à la main dans ce dossier apparaît aussi dans la liste.
Pour une mise à jour de DocVault, déplacez `models/` avec `data/` pour ne rien retélécharger.

Ollama et LM Studio sont cherchés à leurs adresses habituelles (`http://127.0.0.1:11434` et `http://127.0.0.1:1234`).
Si vous les avez configurés autrement, renseignez `ollama_url` ou `lmstudio_url` dans `data/config.json`.

## Configuration avancée

Toute valeur de `data\config.json` peut être remplacée par une variable d'environnement `DOCVAULT_<NOM>`
(par exemple `DOCVAULT_PORT=8800`, `DOCVAULT_LLM_CTX=16384`, `DOCVAULT_TOP_K=8`).
Les principales valeurs : `port`, `llm_ctx`, `llm_gpu_layers`, `max_upload_mb` (400), `max_pages` (4000),
`top_k` (6 passages par question), `min_similarity` (0,42 : seuil sous lequel un passage est jugé non pertinent).

## Linux et macOS

Dans un terminal ouvert dans le dossier `docvault` :

```
./setup.sh        installation (une seule fois)
./start.sh        démarrage, les fois suivantes
```

| Étape | Ce que fait le script |
|---|---|
| 1/7 | Vérifie le système, la mémoire et l'espace disque |
| 2/7 | Télécharge `uv`, installe Python 3.12 et les bibliothèques dans le dossier du projet |
| 3/7 | Détecte la carte graphique (NVIDIA, AMD/Intel via Vulkan, puce Apple Silicon) et choisit le profil |
| 4/7 | Télécharge llama.cpp (CUDA, Vulkan, Metal ou processeur) et vérifie qu'il voit la carte ; sinon essaie la version suivante, jusqu'au processeur |
| 5/7 | Télécharge les modèles d'IA et d'OCR et vérifie leur empreinte SHA-256 |
| 6/7 | LibreOffice : utilise celui du poste s'il existe, sinon le télécharge (somme SHA-256 vérifiée) et l'extrait dans le dossier, sans droits administrateur ; ignoré sur un poste trop juste |
| 7/7 | Écrit `data/config.json` et démarre DocVault |

Options :

```
./setup.sh --profil leger       forcer un profil : leger | equilibre | qualite
./setup.sh --backend vulkan     forcer le moteur : cuda | vulkan | metal | cpu
./setup.sh --sans-office        ne pas installer LibreOffice
./setup.sh --avec-office        installer LibreOffice même sur un poste jugé trop juste
./setup.sh --no-start           installer sans démarrer
LLAMA_TAG=b13565 ./setup.sh     version précise de llama.cpp
LLAMA_SERVER=/chemin/llama-server ./setup.sh   utiliser un llama.cpp déjà installé
```

Le journal complet de l'installation est dans `data/logs/setup.log`.

Particularités :

- **Linux, carte NVIDIA** : la version CUDA de llama.cpp embarque ses bibliothèques ; seul le pilote NVIDIA est nécessaire
  (`nvidia-smi` doit répondre). Sans pilote, le script se rabat sur Vulkan puis sur le processeur.
- **Linux, carte AMD ou Intel** : la version Vulkan est utilisée si le pilote Vulkan est présent (paquet `mesa-vulkan-drivers`
  sur Ubuntu, en général déjà installé).
- **Linux, LibreOffice** : extrait des paquets officiels `.deb` sans les installer ; il s'appuie sur les bibliothèques
  graphiques habituelles d'un poste de bureau. Sur un système minimal, la conversion de test peut échouer : c'est signalé.
- **macOS** : sur Apple Silicon, le modèle utilise la puce graphique (Metal) et la mémoire unifiée ; le profil dépend
  donc de la mémoire totale du Mac. LibreOffice est copié depuis son image officielle `.dmg` dans le dossier du projet.
  Le support macOS n'a pas encore été testé sur un vrai Mac.
