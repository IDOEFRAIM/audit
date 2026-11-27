"""Produit un rapport de démonstration (diagnostic + investigation du résultat + observation) sur le dossier B
déjà présent dans la base pilote. Ajoute une analyse et un rapport au dossier fictif ; rien n'est supprimé."""

import sys
from pathlib import Path

import httpx

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001"
out = Path(sys.argv[2] if len(sys.argv) > 2 else "pilot/out")
out.mkdir(parents=True, exist_ok=True)
with httpx.Client(base_url=base + "/api", timeout=120) as c:
    org = next(o["id"] for o in c.get("/organizations").json() if "Atelier" in o["name"])
    dg = c.post(f"/organizations/{org}/diagnostics", json={}).json()
    inv = c.post(f"/organizations/{org}/investigations",
                 json={"aggregate": "result", "period_a": "2024-01", "period_b": "2024-02"}).json()
    c.post(f"/organizations/{org}/runs/{dg['run_id']}/notes",
           json={"text": "Observation de démonstration : la pièce ERR1 de février est à corriger avant toute conclusion."})
    d = c.post(f"/organizations/{org}/report-drafts", json={
        "title": "Rapport de démonstration — diagnostic et investigation du résultat",
        "diagnostic_run_ids": [dg["run_id"]], "investigation_run_ids": [inv["run_id"]]}).json()
    f = c.post(f"/organizations/{org}/report-drafts/{d['id']}/finalize",
               json={"expected_revision": d["revision"]}).json()
    pdf = c.get(f"/organizations/{org}/reports/{f['report_id']}/pdf").content
    (out / "rapport_B_diagnostic_investigation.pdf").write_bytes(pdf)
    print("PDF", len(pdf), "octets ; données V", d["data_version"]["number"])
