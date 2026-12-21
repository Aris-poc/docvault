"""Test de bout en bout avec les VRAIS modèles (DocVault doit pouvoir joindre ses serveurs d'IA).

Usage :  python scripts/e2e_reel.py [rapport.md]
Importe un contrat fictif, attend l'indexation et la fiche, pose des questions, vérifie les réponses.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests")]
os.environ.setdefault("DOCVAULT_DATA_DIR", tempfile.mkdtemp(prefix="docvault-e2e-"))

from fastapi.testclient import TestClient  # noqa: E402

from docvault.app import create_app  # noqa: E402
from docvault.config import settings  # noqa: E402
from fixtures import make_pdf  # noqa: E402

QUESTIONS = [
    ("Quel est le prix forfaitaire de la prestation ?", {"attendu": ["48 500", "48500"], "page": 3}),
    ("Quel est le préavis pour résilier le contrat ?", {"attendu": ["trois mois", "3 mois"], "page": 6}),
    ("Quel est le nom du directeur général de Bêta Industrie ?", {"absent": True}),
    ("Que dit le document sur le paiement de la prestation ?", {"attendu": ["30", "45"], "page": 3}),
]


def main() -> int:
    report = []
    ok_all = True
    with TestClient(create_app(), base_url="http://127.0.0.1") as c:
        c.get(f"/auth?t={settings.secret()}")
        st = c.get("/api/status").json()
        report.append(f"Moteur : LLM ok={st['llm']['ok']} ({st['llm']['modele']}), embeddings ok={st['embeddings']['ok']}")
        pdf = make_pdf(Path(tempfile.mkdtemp()) / "contrat_fictif.pdf", injection=True)
        t0 = time.time()
        with open(pdf, "rb") as f:
            doc_id = c.post("/api/documents", files=[("files", (pdf.name, f, "application/pdf"))],
                            data={"analyze": "true"}).json()["results"][0]["id"]
        while (d := c.get(f"/api/documents/{doc_id}").json())["status"] not in ("pret", "erreur"):
            time.sleep(1)
        report.append(f"Indexation : {d['status']} en {time.time() - t0:.0f} s")
        t1 = time.time()
        while True:
            s = {x["kind"]: x for x in c.get(f"/api/documents/{doc_id}/summaries").json()}
            if s["fiche"]["summary"] or (s["fiche"].get("job") or {}).get("status") == "erreur":
                break
            time.sleep(2)
        report.append(f"\n## Fiche du document ({time.time() - t1:.0f} s)\n")
        report.append(s["fiche"]["summary"]["content"] if s["fiche"]["summary"] else f"ERREUR {s['fiche']}")

        conv = c.post(f"/api/documents/{doc_id}/conversations").json()
        for q, exp in QUESTIONS:
            t = time.time()
            with c.stream("POST", f"/api/conversations/{conv['id']}/ask", json={"question": q}) as r:
                body = "".join(r.iter_text())
            final = json.loads(body.split("event: final\ndata: ")[1].split("\n")[0])
            content, meta = final["content"], final["meta"]
            if exp.get("absent"):
                ok = bool(meta.get("absent"))
            else:
                ok = any(a in content.replace("\u202f", " ").replace("\u00a0", " ") for a in exp["attendu"]) \
                     and exp["page"] in meta.get("pages_citees", [])
            ok_all &= ok
            report.append(f"\n## {'OK' if ok else 'ÉCHEC'} — {q} ({time.time() - t:.0f} s)\n")
            report.append(content)
            report.append(f"\n_pages citées : {meta.get('pages_citees')} · invalides retirées : "
                          f"{meta.get('pages_invalides')} · signaux : {meta.get('flags')}_")
    text = "\n".join(report)
    print(text)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    print("\nRÉSULTAT :", "SUCCÈS" if ok_all else "AU MOINS UN ÉCHEC")
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
