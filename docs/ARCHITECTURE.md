# Architecture de DocVault (édition poste, MVP)

```
Navigateur (127.0.0.1)
   │  HTTP, cookie de session, même origine
   ▼
python -m docvault  ── lanceur : démarre les moteurs, choisit les ports libres, affiche le lien
   │
   ├── FastAPI (backend/docvault/app.py)            API REST + flux SSE pour les réponses
   │      ├── File de tâches SQLite (jobs.py)    files « ia » et « pdf », reprise après interruption
   │      ├── Outils PDF (pdf_ops.py)            pypdf
   │      ├── Texte et rendu (pdf_text.py)       pypdfium2 (n'exécute jamais le JavaScript des PDF)
   │      ├── Découpage (chunking.py)            par page et par section
   │      ├── Recherche (retrieval.py)           FTS5/BM25 + cosinus, fusion RRF
   │      ├── RAG (rag.py)                       consignes, contrôle et correction des citations
   │      └── Résumés (summarize.py)             map-reduce avec pages sources
   │
   ├── llama-server  (LLM)          127.0.0.1:8766   GPU si disponible
   └── llama-server  (embeddings)   127.0.0.1:8767   bge-m3, CPU
```

## Données (`data/`)

| Élément | Contenu |
|---|---|
| `docvault.db` | SQLite (WAL) : documents, pages, fragments + vecteurs, index FTS5, résumés, conversations, tâches, opérations, journal |
| `files/` | PDF originaux, nommés par identifiant |
| `outputs/` | Résultats des outils PDF |
| `cache/` | Images des pages |
| `logs/` | Journaux de DocVault et des moteurs |
| `config.json` | Écrit par setup : modèles, moteur, profil |
| `secret.key` | Secret du lien d'accès local |

Sauvegarde : copier le dossier `data/` DocVault arrêté.

## Schéma de la base

- `documents(id, name, sha256, size, pages, indexed, status, progress, message, text_pages, created_at)`
- `pages(doc_id, page_no, text)`
- `chunks(id, doc_id, page_no, seq, section, text, embedding)` + `chunks_fts` (FTS5, sans accents)
- `summary_parts(doc_id, idx, page_start, page_end, content)` — notes intermédiaires réutilisées
- `summaries(doc_id, kind, content, model, duration_s, created_at)`
- `conversations(id, doc_id, title, …)`, `messages(id, conversation_id, role, content, meta, created_at)`
- `jobs(id, queue, kind, payload, status, progress, message, result, attempts, …)`
- `operations(id, tool, inputs, output_name, output_path, status, message, duration_ms, created_at)`
- `journal(id, ts, action, detail)`

Toutes les tables dépendant d'un document sont en `ON DELETE CASCADE` : supprimer un document efface tout ce qui en dérive.

## API (préfixe `/api`, documentation interactive : `/api/docs`)

| Méthode | Chemin | Rôle |
|---|---|---|
| POST | `/documents` | Import (multipart `files[]`, `analyze`) |
| GET | `/documents`, `/documents/{id}` | Liste, détail |
| POST | `/documents/{id}/analyze` | Lancer l'analyse IA |
| DELETE | `/documents/{id}` | Suppression complète |
| GET | `/documents/{id}/file`, `/documents/{id}/pages/{n}.png?w=` | Original, image d'une page |
| GET/POST | `/documents/{id}/summaries` | Résumés ; `{kind, force}` |
| GET/POST | `/documents/{id}/conversations` | Conversations |
| GET/DELETE | `/conversations/{id}` | Messages, suppression |
| POST | `/conversations/{id}/ask` | Question → flux SSE `sources`, `token`, `final`, `error` |
| POST | `/conversations/{id}/regenerate` | Régénérer la dernière réponse (SSE) |
| GET | `/conversations/{id}/export` | Export Markdown |
| POST | `/pdf/{outil}` | `fusionner`, `diviser`, `extraire`, `supprimer`, `pivoter`, `reorganiser` |
| GET | `/operations`, `/operations/{id}/download` | Historique, résultat |
| POST | `/operations/{id}/import` | Ajouter le résultat à « Mes documents » |
| GET | `/jobs/{id}`, `/status`, `/journal` | Suivi |

## Passage à l'édition serveur (lot 7)

Les points d'extension sont isolés : `db.py` (SQLite → PostgreSQL + pgvector), `jobs.py` (→ Celery/Valkey),
`llm.py` (llama-server → vLLM, même API compatible OpenAI), `app.py` (cookie local → comptes, rôles, espaces ;
le filtrage par espace s'ajoutera dans `retrieval.search` avant la recherche).
