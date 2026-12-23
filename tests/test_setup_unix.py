"""Tests des fonctions d'aide de setup.sh (Linux / macOS), sans accès réseau."""
import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("setup_unix", ROOT / "scripts" / "setup_unix.py")
su = importlib.util.module_from_spec(spec)
spec.loader.exec_module(su)

RELEASES = [
    {"tag_name": "v1.2.0", "draft": False, "prerelease": False, "assets": [{"name": "nightly-tag.txt", "browser_download_url": "u0"}]},
    {"tag_name": "b9000", "draft": False, "prerelease": False, "assets": [
        {"name": "llama-b9000-bin-ubuntu-x64.tar.gz", "browser_download_url": "u-cpu"},
        {"name": "llama-b9000-bin-ubuntu-vulkan-x64.tar.gz", "browser_download_url": "u-vk"},
        {"name": "llama-b9000-bin-ubuntu-cuda-12.8-x64.tar.gz", "browser_download_url": "u-cuda"},
        {"name": "llama-b9000-bin-macos-arm64.tar.gz", "browser_download_url": "u-mac"},
    ]},
]
PATTERNS = {  # mêmes motifs que pattern_for() dans setup.sh
    "cuda": r"-bin-ubuntu-[^/]*cuda[^/]*12[^/]*-x64\.(tar\.gz|zip)$",
    "vulkan": r"-bin-ubuntu-vulkan-x64\.(tar\.gz|zip)$",
    "cpu": r"-bin-ubuntu-x64\.(tar\.gz|zip)$",
    "metal": r"-bin-macos-arm64\.(tar\.gz|zip)$",
}


@pytest.mark.parametrize("backend,url", [("cuda", "u-cuda"), ("vulkan", "u-vk"), ("cpu", "u-cpu"), ("metal", "u-mac")])
def test_llama_url_skips_release_without_binaries(monkeypatch, capsys, backend, url):
    monkeypatch.setattr(su, "_get", lambda u, timeout=60: json.dumps(RELEASES).encode())
    monkeypatch.delenv("LLAMA_TAG", raising=False)
    su.llama_url([PATTERNS[backend]])
    assert capsys.readouterr().out.strip() == f"b9000\t{url}"


def test_llama_url_not_found(monkeypatch):
    monkeypatch.setattr(su, "_get", lambda u, timeout=60: json.dumps(RELEASES[:1]).encode())
    with pytest.raises(SystemExit):
        su.llama_url([PATTERNS["cpu"]])


def _deb(files: dict[str, bytes]) -> bytes:
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:xz") as t:
        for name, content in files.items():
            info = tarfile.TarInfo("./" + name)
            info.size = len(content)
            info.mode = 0o755
            t.addfile(info, io.BytesIO(content))
        link = tarfile.TarInfo("./usr/bin/libreoffice")  # lien absolu hors du dossier : doit être ignoré
        link.type, link.linkname = tarfile.SYMTYPE, "/opt/libreoffice/program/soffice"
        t.addfile(link)
    payload = data.getvalue()

    def member(name: str, content: bytes) -> bytes:
        h = f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(content):<10}`\n".encode()
        return h + content + (b"\n" if len(content) % 2 else b"")
    return b"!<arch>\n" + member("debian-binary", b"2.0\n") + member("control.tar.xz", b"") + member("data.tar.xz", payload)


def test_extract_debs_without_dpkg(tmp_path):
    arc = tmp_path / "LibreOffice_Linux_x86-64_deb.tar.gz"
    with tarfile.open(arc, "w:gz") as t:
        for i, files in enumerate([{"opt/libreoffice/program/soffice": b"#!/bin/sh\n"},
                                   {"opt/libreoffice/program/libmerged.so": b"x" * 33}]):
            d = _deb(files)
            info = tarfile.TarInfo(f"LibreOffice/DEBS/p{i}.deb")
            info.size = len(d)
            t.addfile(info, io.BytesIO(d))
    out = tmp_path / "lo"
    su.extract_debs(str(arc), str(out))
    soffice = out / "opt/libreoffice/program/soffice"
    assert soffice.read_bytes() == b"#!/bin/sh\n" and soffice.stat().st_mode & 0o111
    assert (out / "opt/libreoffice/program/libmerged.so").stat().st_size == 33


def test_write_config_records_office_note(tmp_path, monkeypatch):
    models, data = tmp_path / "models", tmp_path / "data"
    models.mkdir(), data.mkdir()
    (models / "chemins.json").write_text(json.dumps({"llm_model": "m.gguf", "llm_name": "M", "llm_ctx": 8192,
                                                     "embed_model": "e.gguf", "ocr_dir": "ocr"}))
    for k, v in {"DV_LLAMA": "/x/llama-server", "DV_PROFIL": "leger", "DV_BACKEND": "vulkan", "DV_SOFFICE": "",
                 "DV_OFFICE_NOTE": "Non installé : 6 Go de RAM"}.items():
        monkeypatch.setenv(k, v)
    su.write_config(str(data), str(models))
    conf = json.loads((data / "config.json").read_text())
    assert conf["llm_gpu_layers"] == 99 and conf["office_note"] == "Non installé : 6 Go de RAM" and conf["soffice"] == ""
