"""Prépare l'environnement de DÉMONSTRATION (isolé, données fictives) : trois organisations « [DÉMO] … ».
Refuse de s'exécuter si le serveur n'est pas en mode démonstration (FINPILOT_DEMO_MODE=true).
Usage (WSL, depuis finpilot-ai/) : ~/.venvs/finpilot/bin/python demo/seed_demo.py --base http://127.0.0.1:8021 [--mode quick|empty]
 quick : A planifiée et validée (v1) ; B préconfigurée jusqu'aux propositions de risques ; C planifiée et validée (v1) à réviser.
 empty : aucune donnée (parcours complet : l'auditeur crée l'entreprise, importe les fichiers de fixtures/demo/, crée la mission)."""

import argparse
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from tests.conftest import Importer  # noqa: E402
from tests.test_planning import ok  # noqa: E402
from tests.test_planning_qualification import A, run_planning  # noqa: E402

FIX = ROOT / "fixtures" / "demo"
DOSSIERS = [("A_commerciale", "[DÉMO] Sahel Négoce Distribution"), ("B_industrielle", "[DÉMO] Atelier Industriel du Fleuve"),
            ("C_revision", "[DÉMO] Comptoir du Golfe")]


def load(c: httpx.Client, org: str, folder: Path) -> None:
    imp = Importer(c, org)
    for kind, name in (("trial_balance", "balance_n1_2023.csv"), ("trial_balance", "balance_n_2024.csv"), ("journal", "journal_2024.csv")):
        staged, opts, rep = imp.run(kind, name, (folder / name).read_bytes())
        assert rep["can_commit"], (name, rep)
        assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200


def mission(c: httpx.Client, org: str, title: str) -> str:
    r = c.post(f"/api/organizations/{org}/audits", json={
        "title": title, "date_from": "2024-01-01", "date_to": "2024-12-31", "currency": "XOF", "materiality": "5000000",
        "created_by": A, "materiality_basis": "Seuil provisoire de démonstration (fictif)."})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8021")
    ap.add_argument("--mode", default="quick", choices=["quick", "empty"])
    a = ap.parse_args()
    c = httpx.Client(base_url=a.base, timeout=600)
    h = c.get("/api/health").json()
    if not h.get("demo_mode"):
        sys.exit("REFUS : ce serveur n'est pas en mode démonstration (FINPILOT_DEMO_MODE=true) — aucune donnée écrite.")
    if a.mode == "empty":
        print("Environnement de démonstration vide : suivre le parcours complet (PLANNING_DEMO_GUIDE.md).")
        return
    existing = {o["name"] for o in c.get("/api/organizations").json()}
    for folder, name in DOSSIERS:
        if name in existing:
            print("déjà présent :", name)
            continue
        org = c.post("/api/organizations", json={"name": name}).json()["id"]
        c.patch(f"/api/organizations/{org}", json={"chart_of_accounts": "SYSCOHADA"})
        load(c, org, FIX / folder)
        aid = mission(c, org, f"Audit des états financiers 2024 — {name[7:]} (démonstration)")
        b = f"/api/organizations/{org}/audits/{aid}/plan"
        if folder == "B_industrielle":  # préconfigurée jusqu'aux propositions : l'auditeur poursuit (équipe, calendrier…)
            ok(c.post(f"{b}/cycles/seed", json={"author": A}), 201)
            for cy in ok(c.get(f"{b}/mapping"))["cycles"]:
                if cy["accounts_count"]:
                    ok(c.patch(f"{b}/cycles/{cy['key']}", json={"author": A, "status": "included"}))
            ok(c.post(f"{b}/objectives/generate", json={"author": A}), 201)
            ids = [o["id"] for o in ok(c.get(f"{b}/objectives"))["objectives"] if o["status"] == "proposed"]
            ok(c.post(f"{b}/objectives/bulk-decision", json={"author": A, "status": "validated", "ids": ids}))
            ok(c.post(f"{b}/analysis/run", json={"author": A}))
            run = ok(c.post(f"{b}/agent/run", json={"author": A}))
            for p in run["proposals"]:
                if p["kind"] == "risks":
                    ok(c.post(f"{b}/proposals/{p['id']}/decision", json={"author": A, "action": "accept"}))
            ok(c.post(f"{b}/tasks/generate", json={"author": A}), 201)
        else:
            run_planning(c, b, org)
            ok(c.post(f"{b}/submit-review", json={"author": A}))
            ok(c.post(f"{b}/validate", json={"author": A, "note": "Version de démonstration (fictive)."}), 201)
        print("préparé :", name, "| mission", aid)


if __name__ == "__main__":
    main()
