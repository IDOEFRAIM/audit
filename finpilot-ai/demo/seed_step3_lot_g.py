"""Qualification FICTIVE de l'etape III, LOT G : continuite metier (constat relie au risque, a l'objectif et au controle) et pieces
fictives contenant reellement les informations de demonstration. PARCOURS PAR SCRIPT (API). Refuse tout serveur hors demonstration.
Idempotent. Usage (WSL) :  ~/.venvs/finpilot/bin/python demo/seed_step3_lot_g.py

Les pieces sont ENTIEREMENT FICTIVES (societe, montants, references). Aucune conclusion professionnelle n'est posee ici."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=120)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A = "Auditeur (qualification lot G)"
FICHE = """FICHE DE RAPPROCHEMENT — DOCUMENT FICTIF DE DEMONSTRATION
Société : Sahel Négoce Distribution (fictive)
Facture fournisseur : F-2024-007 du 2024-07-10 — montant 1 000 070,00 XOF
Bon de commande : BC-007 — montant 1 180 070,00 XOF (écart constaté de 180 000,00 XOF)
Bon de réception : non retrouvé dans le dossier d'archivage au 2024-11-15
Paiement : 2024-07-25 (avant toute réception documentée)
Visa du comptable : absent
Commentaire de l'auditeur (fictif) : la preuve du rapprochement des trois documents n'est pas établie pour cette facture.
"""


def fiche_pdf() -> bytes:
    import io

    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in FICHE.splitlines():
        cv.drawString(50, y, line.encode("latin-1", "replace").decode("latin-1"))
        y -= 18
    cv.save()
    return buf.getvalue()


def org_base(name: str) -> tuple[str, str]:
    org = next(o for o in c.get("/api/organizations").json() if name in o["name"])["id"]
    audits = c.get(f"/api/organizations/{org}/audits").json()
    audits = audits if isinstance(audits, list) else audits["items"]
    return org, f"/api/organizations/{org}/audits/{audits[0]['id']}"


def call(verb: str, url: str, **body: Any) -> Any:
    r = c.request(verb, url, json={"author": A, **body} if verb not in {"GET", "DELETE"} else None)
    assert r.status_code in (200, 201, 204), (verb, url, r.status_code, r.text[:400])
    return r.json() if r.content else None


def sahel() -> None:
    org, b = org_base("Sahel")
    print("== Sahel : continuité métier")
    docs = call("GET", f"/api/organizations/{org}/documents")
    doc = next((d for d in docs if d["original_name"] == "fiche_rapprochement_F-2024-007_fictive.pdf"), None)
    if doc is None:
        r = c.post(f"/api/organizations/{org}/documents", files={"file": ("fiche_rapprochement_F-2024-007_fictive.pdf", fiche_pdf(), "application/pdf")}, data={"doc_type": "other", "uploaded_by": A})
        assert r.status_code in (200, 201), r.text[:300]
        doc = r.json()
    ev = next((e for e in call("GET", f"{b}/knowledge/evidence") if e["title"].startswith("Fiche de rapprochement F-2024-007")), None)
    if ev is None:
        ev = call("POST", f"{b}/knowledge/evidence", source_type="accounting_document", title="Fiche de rapprochement F-2024-007 (pièce fictive)", document_id=doc["id"], description="Facture, bon de commande et paiement ; bon de réception non retrouvé.")
    ctl = next(x for x in call("GET", f"{b}/control/controls") if x["title"].startswith("Triple rapprochement"))
    f = call("GET", f"{b}/control/lotf/findings")[0]
    changes: dict[str, Any] = {}
    if ctl["id"] not in f["control_ids"]:
        changes.update(control_ids=[ctl["id"]], risk_ids=ctl["risk_ids"], objective_ids=ctl.get("objective_ids", []))
    if ev["id"] not in f["evidence_ids"]:
        changes["evidence_ids"] = [ev["id"]]
    if changes:
        call("PATCH", f"{b}/control/lotf/findings/{f['id']}", reason="Relations métier justifiées : contrôle concerné, risque associé et pièce probante fictive.", **changes)
    d = call("GET", f"{b}/control/lotf/findings/{f['id']}")
    print("  constat", d["ref"], "→ contrôles", len(d["control_ids"]), "risques", len(d["risk_ids"]), "objectifs", len(d["objective_ids"]), "preuves", len(d["evidence_ids"]), "résultats associés", len(d["links"]), "| fraîcheur :", d["freshness"]["label"])
    m = call("GET", f"{b}/control/lotf/matrix", view="control")
    row = next(r for r in m["by_control"] if (r.get("control_id") or r.get("id")) == ctl["id"])
    print("  matrice → constats du contrôle :", [x["ref"] for x in row["findings"]])


if __name__ == "__main__":
    sahel()
