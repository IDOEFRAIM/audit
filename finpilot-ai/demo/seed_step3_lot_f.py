"""Qualification FICTIVE de l'etape III, LOT F (constats, consolidation, rapports) sur les dossiers de demonstration.
PARCOURS PILOTE PAR SCRIPT (API). Refuse tout serveur hors mode demonstration. Idempotent.
Usage (WSL) :  ~/.venvs/finpilot/bin/python demo/seed_step3_lot_f.py

Aucune faiblesse n'est confirmee ici (qualification, revue et communication restent a l'auditeur, dans le navigateur) ; les constats
crees sont POTENTIELS, une limitation et un constat ecarte sont distincts ; aucune cause n'est inventee, aucun montant n'est estime."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=120)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A = "Auditeur (qualification lot F)"


def mission(name: str) -> str:
    org = next(o for o in c.get("/api/organizations").json() if name in o["name"])["id"]
    audits = c.get(f"/api/organizations/{org}/audits").json()
    audits = audits if isinstance(audits, list) else audits["items"]
    return f"/api/organizations/{org}/audits/{audits[0]['id']}"


def call(verb: str, url: str, **body: Any) -> Any:
    r = c.request(verb, url, json={"author": A, **body} if verb not in {"GET", "DELETE"} else None)
    assert r.status_code in (200, 201, 204), (verb, url, r.status_code, r.text[:400])
    return r.json() if r.content else None


def finding(b: str, title: str, **f: Any) -> dict[str, Any]:
    ex = next((x for x in call("GET", f"{b}/control/lotf/findings") if x["title"] == title), None)
    return ex or call("POST", f"{b}/control/lotf/findings", title=title, **f)  # type: ignore[no-any-return]


def sahel() -> None:
    b = mission("Sahel")
    print("== Sahel")
    items = call("GET", f"{b}/control/lotf/consolidation/items")
    print("  éléments à consolider :", {k: sum(1 for i in items if i["category"] == k) for k in sorted({i["category"] for i in items})})
    exc = [i for i in items if i["category"] == "exception"]
    ev = next((e for e in call("GET", f"{b}/knowledge/evidence") if e["title"].startswith("Qualification F")), None) or call("POST", f"{b}/knowledge/evidence", source_type="accounting_document", title="Qualification F — extrait du journal des paiements (fictif)")
    if exc:
        f = finding(b, "Paiements sans preuve du triple rapprochement", categories=["functioning", "documentation"], cycle_keys=["purchases"], evidence_ids=[ev["id"]],
                    criterion={"text": "La procédure interne exige un rapprochement facture / bon de commande / bon de réception avant paiement.", "source": "Procédure d'achat (étape II)"},
                    condition={"text": "Certaines factures examinées ne comportent pas tous les éléments attendus.", "tested": 12}, scope_text="Factures fournisseurs de l'exercice", period_from="2024-01-01", period_to="2024-09-30",
                    limits="Échantillon de 12 factures ; pièces non toutes communiquées.", from_sources=[{"source_kind": "exception", "source_id": exc[0]["source_id"], "reason": "Exception établie sur le test du triple rapprochement."}])
        if not f.get("recommendations"):
            call("POST", f"{b}/control/lotf/findings/{f['id']}/recommendations", text="Formaliser la preuve du rapprochement et traiter les exceptions avant paiement.", priority="high", service="Comptabilité fournisseurs")
        print("  constat potentiel :", f["ref"], f["qualification_label"], "— cause :", f["cause_label"])
    lim = next((i for i in items if i["category"] == "limitation"), None)
    if lim:
        call("POST", f"{b}/control/lotf/consolidation/decide", source_kind=lim["source_kind"], source_id=lim["source_id"], decision="limitation", note="Complétude de la population non établie : classée en limitation des travaux (pas une faiblesse).") if not lim["decision"] else None
    print("  synthèse par cycle :", [(s["cycle_key"], s["controls"], s["confirmed_weaknesses"]) for s in call("GET", f"{b}/control/lotf/cycles")])


def atelier() -> None:
    b = mission("Atelier")
    print("== Atelier")
    items = call("GET", f"{b}/control/lotf/consolidation/items")
    print("  éléments à consolider :", {k: sum(1 for i in items if i["category"] == k) for k in sorted({i["category"] for i in items})})
    lim = next((i for i in items if i["category"] == "limitation" and i["source_kind"] in {"assessment", "it_record"}), None)
    if lim:
        f = finding(b, "Paramétrage du blocage GPAO non inspectable", categories=["itgc", "application"], cycle_keys=["inventory"], limits="Paramétrage accessible seulement via le prestataire : inspection impossible à ce stade.",
                    from_sources=[{"source_kind": lim["source_kind"], "source_id": lim["source_id"], "reason": "Limitation informatique : le paramétrage n'a pas pu être inspecté."}])
        call("POST", f"{b}/control/lotf/findings/{f['id']}/qualify", note="Requalifié en limitation des travaux : ce n'est pas une faiblesse établie.", qualification="limitation") if f["qualification"] == "potential" else None
        print("  limitation informatique :", f["ref"], "distincte d'une faiblesse")
    r = call("POST", f"{b}/control/lotf/reports/preview", level="management", finding_ids=[])
    print("  prévisualisation :", r["state_label"], "— faiblesses confirmées :", len(r["weaknesses"]), "— limitations :", len(r["limitations"]))


if __name__ == "__main__":
    sahel()
    atelier()
    print("OK : qualification lot F (script). Confirmation, revue, communication et rapport à l'auditeur (navigateur).")
