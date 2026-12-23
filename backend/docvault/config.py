"""Configuration de DocVault.

Sources, par ordre de priorité :
1. variables d'environnement DOCVAULT_* ;
2. data/config.json, écrit par le script setup ;
3. valeurs par défaut ci-dessous.
"""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _data_dir() -> Path:
    return Path(os.environ.get("DOCVAULT_DATA_DIR", ROOT / "data")).resolve()


@dataclass
class Settings:
    data_dir: Path = field(default_factory=_data_dir)
    host: str = "127.0.0.1"
    port: int = 8765

    # Moteur d'IA (serveurs llama.cpp compatibles API OpenAI)
    llama_server: str = ""          # chemin de llama-server(.exe) ; vide = non géré par DocVault
    llama_args: str = ""            # sous-commande éventuelle (« serve » pour le binaire unique llama.exe)
    llm_model: str = ""             # chemin du fichier GGUF du LLM
    llm_name: str = ""              # nom lisible du modèle
    llm_ctx: int = 8192
    llm_gpu_layers: int = 99
    llm_port: int = 8766
    embed_model: str = ""           # chemin du GGUF d'embeddings (bge-m3)
    embed_port: int = 8767
    llm_url: str = ""               # si renseigné : serveur LLM externe, non lancé par DocVault
    embed_url: str = ""             # si renseigné : serveur d'embeddings externe
    profile: str = "leger"
    gpu_name: str = ""
    ocr_dir: str = ""               # modèles OCR (défaut : models/ocr)
    soffice: str = ""               # LibreOffice (soffice) pour les conversions Office et HTML
    office_note: str = ""           # raison de l'absence de LibreOffice, écrite par le script setup
    backend: str = ""               # moteur de calcul de llama.cpp : cuda | vulkan | metal | cpu
    models_dir: str = ""            # dossier des modèles (défaut : celui du modèle installé, sinon models/)
    ollama_url: str = "http://127.0.0.1:11434"   # Ollama, s'il est installé sur le poste
    lmstudio_url: str = "http://127.0.0.1:1234"  # serveur local de LM Studio, s'il est activé

    # Limites et réglages
    max_upload_mb: int = 400
    max_pages: int = 4000
    chunk_chars: int = 1400
    chunk_overlap: int = 200
    top_k: int = 6
    # Seuil de similarité cosinus sous lequel un extrait est jugé non pertinent.
    # Hypothèse à calibrer avec le banc d'essai (lot 0).
    min_similarity: float = 0.42
    max_answer_tokens: int = 900

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def outputs_dir(self) -> Path:
        return self.data_dir / "outputs"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "docvault.db"

    @property
    def llm_base(self) -> str:
        return (self.llm_url or f"http://127.0.0.1:{self.llm_port}").rstrip("/")

    @property
    def embed_base(self) -> str:
        return (self.embed_url or f"http://127.0.0.1:{self.embed_port}").rstrip("/")

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.files_dir, self.outputs_dir, self.cache_dir, self.logs_dir):
            d.mkdir(parents=True, exist_ok=True)

    def secret(self) -> str:
        """Secret local : protège l'accès à l'interface (lien affiché au démarrage)."""
        self.ensure_dirs()
        p = self.data_dir / "secret.key"
        if not p.exists():
            p.write_text(secrets.token_urlsafe(24), encoding="utf-8")
        return p.read_text(encoding="utf-8").strip()


_INT = {"port", "llm_ctx", "llm_gpu_layers", "llm_port", "embed_port", "max_upload_mb",
        "max_pages", "chunk_chars", "chunk_overlap", "top_k", "max_answer_tokens"}
_FLOAT = {"min_similarity"}


def load_settings() -> Settings:
    s = Settings()
    cfg = s.data_dir / "config.json"
    values: dict = {}
    if cfg.exists():
        values.update(json.loads(cfg.read_text(encoding="utf-8-sig")))
    for name in Settings.__dataclass_fields__:
        env = os.environ.get("DOCVAULT_" + name.upper())
        if env is not None:
            values[name] = env
    for k, v in values.items():
        if k not in Settings.__dataclass_fields__ or k == "data_dir":
            continue
        if k in _INT:
            v = int(v)
        elif k in _FLOAT:
            v = float(v)
        setattr(s, k, v)
    s.ensure_dirs()
    return s


settings = load_settings()
