# Installation et administration

## Prérequis

| | Minimum | Conseillé |
|---|---|---|
| Système | Windows 10 ou 11, 64 bits | Windows 11 |
| Mémoire vive | 8 Go (lent) | 16 Go ou plus |
| Disque | 12 Go libres, SSD | 20 Go libres, SSD NVMe |
| Carte graphique | aucune (calcul sur le processeur) | NVIDIA avec 4 Go ou plus, pilote à jour |
| Droits | compte utilisateur standard | — |
| Internet | pendant l'installation seulement | — |

Aucun logiciel n'est à installer au préalable : ni Python, ni Docker, ni Node.js.

## Installation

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
| 7/8 | Télécharge LibreOffice (environ 376 Mo) et l'extrait **sans l'installer**, puis teste une conversion |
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
setup.cmd -SansOffice          ne pas installer LibreOffice (conversions Office indisponibles, 376 Mo économisés)
setup.cmd -NoStart             installer sans démarrer
setup.cmd -LlamaTag b13565     utiliser une version précise de llama.cpp
```

### Profils

| Profil | Choisi si | Modèle | Taille | Contexte |
|---|---|---|---|---|
| `leger` | carte de 6 Go ou moins, ou pas de carte NVIDIA | Ministral 3 3B Instruct (Q4_K_M) | 2,2 Go | 8 192 jetons |
| `equilibre` | carte NVIDIA de 6 à 10 Go | Gemma 4 E4B Instruct (Q4_0) | 4,6 Go | 8 192 jetons |
| `qualite` | carte NVIDIA de 10 Go ou plus | Ministral 3 8B Instruct (Q4_K_M) | 5,2 Go | 16 384 jetons |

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
4. Lancez `setup.cmd` dans le nouveau dossier : il installe les nouvelles bibliothèques et remet les chemins à jour.
5. Une fois le fonctionnement vérifié, supprimez l'ancien dossier.

La base de données est conservée telle quelle d'une version à l'autre.

## Sauvegarde et restauration

- **Sauvegarder** : DocVault arrêté, copiez le dossier `data` (documents, base, conversations, résultats des outils).
  Les dossiers `runtime` et `models` se retéléchargent avec `setup.cmd`.
- **Restaurer** : DocVault arrêté, remplacez le dossier `data` par la copie, puis démarrez.

## Désinstallation

Supprimez le dossier du projet. Rien n'est installé ailleurs (ni registre, ni service, ni autre dossier).

## Fichiers utiles

| Fichier | Contenu |
|---|---|
| `data\setup.log` | Journal complet de la dernière installation |
| `data\logs\docvault.log` | Journal de l'application |
| `data\logs\llm.log` | Journal du modèle de langage (llama.cpp) |
| `data\logs\embeddings.log` | Journal de la recherche sémantique |
| `data\config.json` | Configuration écrite par `setup.cmd` (chemins, profil, moteur) |

## Dépannage

| Problème | Solution |
|---|---|
| « L'exécution de scripts est désactivée » | Lancez `setup.cmd` et non `setup.ps1` : il autorise ce seul script. |
| Windows SmartScreen bloque un fichier | Clic droit > Propriétés > cocher « Débloquer », ou « Informations complémentaires » > « Exécuter quand même ». |
| « IA locale indisponible » | Fermez puis relancez `start.cmd`. Consultez `data\logs\llm.log`. |
| Le GPU n'est pas utilisé (page État du système : 0 couche GPU) | Mettez à jour le pilote NVIDIA, puis relancez `setup.cmd`. Si la mémoire de la carte manque, DocVault réduit automatiquement la part du modèle chargée sur la carte. |
| Réponses très lentes | Sans carte compatible, comptez jusqu'à une minute par réponse. Fermez les applications gourmandes en mémoire. |
| Conversions Office grisées | LibreOffice n'a pas pu être installé : relancez `setup.cmd` et lisez l'étape 7/8. |
| OCR indisponible | Les modèles OCR manquent : relancez `setup.cmd` (étape 6/8). |
| Lien refusé (« Ouvrez DocVault depuis son lien ») | Utilisez le lien affiché dans la fenêtre de `start.cmd`. |
| Installation interrompue | Relancez `setup.cmd` : il reprend là où il s'était arrêté. |

## Configuration avancée

Toute valeur de `data\config.json` peut être remplacée par une variable d'environnement `DOCVAULT_<NOM>`
(par exemple `DOCVAULT_PORT=8800`, `DOCVAULT_LLM_CTX=16384`, `DOCVAULT_TOP_K=8`).
Les principales valeurs : `port`, `llm_ctx`, `llm_gpu_layers`, `max_upload_mb` (200), `max_pages` (2000),
`top_k` (6 passages par question), `min_similarity` (0,42 : seuil sous lequel un passage est jugé non pertinent).

## Linux et macOS (expérimental)

`./setup.sh` puis `./start.sh`. Installez LibreOffice avec le gestionnaire de paquets du système pour les conversions Office.
La variable `LLAMA_SERVER=/chemin/llama-server` permet d'utiliser un llama.cpp déjà installé.
