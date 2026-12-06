"""Qualification FICTIVE de l'etape III, LOT A sur les dossiers de demonstration (via l'API uniquement).
Refuse tout serveur hors mode demonstration. Idempotent. Usage (WSL) : ~/.venvs/finpilot/bin/python demo/seed_step3_lot_a.py

Ce script prepare des DECISIONS d'auditeur fictives (confirmation et rapprochement de candidats, objectifs, rattachement aux risques) :
il ne conclut sur aucune conception, mise en oeuvre ni efficacite. Rien n'est valide : les controles restent en brouillon et plusieurs
candidats sont volontairement laisses a l'auditeur (rapprochements delicats, verifies depuis l'interface)."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=60)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A = "Auditeur (qualification lot A)"


def mission(name: str) -> str:
    org = next(o for o in c.get("/api/organizations").json() if name in o["name"])["id"]
    audits = c.get(f"/api/organizations/{org}/audits").json()
    audits = audits if isinstance(audits, list) else audits["items"]
    return f"/api/organizations/{org}/audits/{audits[0]['id']}"


def call(method: str, url: str, **body: Any) -> Any:
    r = c.request(method, url, json={"author": A, **body} if method != "GET" else None)
    assert r.status_code in (200, 201, 204), (method, url, r.status_code, r.text)
    return r.json() if r.content else None


def run(name: str, plan: dict[str, Any]) -> None:
    b = mission(name)
    k = f"{b}/control"
    print(f"== {name}: sync", call("POST", f"{k}/sync"))
    risks = {r["title"]: r for r in call("GET", f"{b}/plan/risks")["risks"]}
    risk = next(r for t, r in risks.items() if plan["risk_contains"] in t)
    objectives = {o["title"]: o for o in call("GET", f"{k}/objectives")}
    obj = objectives.get(plan["objective"]) or call("POST", f"{k}/objectives", title=plan["objective"], risk_ids=[risk["id"]], assertions=plan["assertions"], cycle_keys=[risk["cycle_key"]])
    controls = {x["title"]: x for x in call("GET", f"{k}/controls")}
    cands = call("GET", f"{k}/candidates")
    systems = {s["name"]: s["id"] for s in call("GET", f"{b}/knowledge/systems")["systems"]}
    for spec in plan["controls"]:
        if spec["title"] in controls:
            print("  existe :", spec["title"])
            continue
        picked = [x for x in cands if any(x["kind"] == kd and x["text"].startswith(tx) for kd, tx in spec["origins"]) and x["state"] == "candidate"]
        assert picked, spec["title"]
        extra: dict[str, Any] = {"title": spec["title"], "risk_ids": [risk["id"]], "objective_ids": [obj["id"]]}
        if spec.get("mode"):
            extra["execution_mode"] = spec["mode"]
        if spec.get("system"):
            extra["system_ids"] = [systems[spec["system"]]]
        ctl = call("POST", f"{k}/candidates/{picked[0]['id']}/confirm", **extra)
        for other in picked[1:]:
            ctl = call("POST", f"{k}/candidates/{other['id']}/link", control_id=ctl["id"])
        print("  contrôle :", ctl["title"], "| origines :", [o["kind"] for o in ctl["origins"]])
    m = call("GET", f"{k}/matrix")
    print("  lacunes documentaires :", m["gap_counts"])


run(
    "Sahel",
    {
        "risk_contains": "marchandises non réceptionnées", "assertions": ["occurrence"],
        "objective": "Tout paiement fournisseur correspond à une réception constatée",
        "controls": [
            {"title": "Triple rapprochement facture, bon de commande et bon de réception avant paiement", "origins": [("procedure_step", "Triple rapprochement"), ("interview", "Rapprochement facture / bon de commande / bon de réception")]},
        ],
    },
)
run(
    "Atelier",
    {
        "risk_contains": "Consommations de matières", "assertions": ["occurrence", "completeness"],
        "objective": "Toute sortie de matières correspond à un ordre de fabrication et est enregistrée au stock",
        "controls": [
            {"title": "Sortie de matières uniquement sur ordre de fabrication", "origins": [("procedure_step", "Sortie de matières uniquement"), ("interview", "Sortie sur ordre de fabrication")]},
            {"title": "Blocage automatique des sorties supérieures au stock (GPAO)", "origins": [("process_node", "Blocage automatique des sorties"), ("procedure_step", "Blocage automatique si stock"), ("interview", "Blocage automatique des sorties"), ("system", "Blocage d'une sortie")], "mode": "automatic", "system": "GPAO Stockflow (fictif)"},
        ],
    },
)
