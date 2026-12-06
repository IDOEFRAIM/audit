"""Qualification FICTIVE de l'etape III, LOT B (questionnaire) sur les dossiers de demonstration, via l'API uniquement.
Refuse tout serveur hors mode demonstration. Idempotent (ne remplace pas une reponse deja saisie).
Usage (WSL) : ~/.venvs/finpilot/bin/python demo/seed_step3_lot_b.py

Ne complete PAS les questionnaires : seules quelques questions sont renseignees a titre d'exemple d'auditeur ; les autres restent
non renseignees (resultat legitime). Chaque reponse s'appuie sur des sources existantes de l'etape II."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=60)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A = "Auditeur (qualification lot B)"


def mission(name: str) -> str:
    org = next(o for o in c.get("/api/organizations").json() if name in o["name"])["id"]
    audits = c.get(f"/api/organizations/{org}/audits").json()
    audits = audits if isinstance(audits, list) else audits["items"]
    return f"/api/organizations/{org}/audits/{audits[0]['id']}"


def call(method: str, url: str, **body: Any) -> Any:
    r = c.request(method, url, json={"author": A, **body} if method != "GET" else None)
    assert r.status_code in (200, 201, 204), (method, url, r.status_code, r.text)
    return r.json() if r.content else None


def run(name: str, plan: list[dict[str, Any]], custom: list[dict[str, Any]]) -> None:
    b = mission(name)
    q = f"{b}/control/qci"
    print(f"== {name}", call("POST", f"{q}/instantiate"))
    controls = {x["title"]: x["id"] for x in call("GET", f"{b}/control/controls")}
    risks = {r["title"]: r["id"] for r in call("GET", f"{b}/plan/risks")["risks"]}
    by_code = {i["code"]: i for i in call("GET", f"{q}/items")}
    for cu in custom:
        if not any(i["question"] == cu["question"] for i in by_code.values()):
            call("POST", f"{q}/items", **cu)
            print("  question personnalisée :", cu["question"][:60])
    for spec in plan:
        it = by_code[spec["code"]]
        if it["answer"]:
            print("  existe :", spec["code"])
            continue
        k = call("GET", f"{q}/items/{it['id']}")["knowledge"]["by_basis"]
        srcs = [e["source_ref"] for kind, bases in spec.get("sources", []) for bs in bases for e in k[bs] if kind in ("*", e["kind"])][: spec.get("max_sources", 2)]
        body = {k2: v for k2, v in spec.items() if k2 not in {"code", "sources", "max_sources", "controls", "risks", "followup", "contradictory"}}
        body["sources"] = [{"kind": s["kind"], "id": s["id"], "ref": s["ref"]} for s in srcs]
        body["control_ids"] = [controls[t] for t in spec.get("controls", []) if t in controls]
        body["risk_ids"] = [v for t, v in risks.items() if any(x in t for x in spec.get("risks", []))]
        if spec.get("contradictory"):
            body["contradictions"] = [{"kind": e["kind"], "id": e["id"]} for e in k["contradictory"] if e["kind"] in {"observation", "item"}]
        r = call("PUT", f"{q}/items/{it['id']}/answer", **body)
        print("  réponse :", spec["code"], r["answer"]["value_label"], "|", r["answer"]["basis_label"], "|", len(r["answer"]["source_refs"]), "source(s)")
        if spec.get("followup"):
            call("POST", f"{q}/followups", item_id=it["id"], **spec["followup"])
    d = call("GET", f"{q}/dashboard")
    print("  avancement :", d["progress"], "| contradictions :", d["counts"]["open_contradictions"], "| manques :", d["counts"]["with_missing_info"])


run(
    "Sahel",
    [
        {"code": "B8", "value": "no", "basis": "observed", "sources": [("observation", ["observed"]), ("interview", ["declared"])], "max_sources": 3, "contradictory": True,
         "controls": ["Triple rapprochement facture, bon de commande et bon de réception avant paiement"], "risks": ["marchandises non réceptionnées"],
         "observation": "Une facture observée a été payée sans rapprochement avec le bon de réception ; les déclarations des responsables diffèrent.",
         "justification": "Observation ponctuelle : ne permet pas de généraliser ; à étendre par un test (lot C).",
         "missing_info": ["Bon de réception de la facture observée", "Échantillon de factures de la période"],
         "followup": {"kind": "doc_request", "title": "Obtenir le bon de réception et la preuve de rapprochement de la facture observée"}},
        {"code": "B9", "value": "yes", "basis": "declared", "sources": [("interview", ["declared"])], "observation": "Autorisation des paiements par la DAF, déclarée."},
        {"code": "C4", "value": "yes", "basis": "corroborated", "sources": [("interview", ["declared"]), ("observation", ["observed", "corroborated"])], "observation": "Déclaration et extrait de 20 factures concordants."},
        {"code": "D6", "value": "not_filled", "flag": "insufficient", "missing_info": ["État de rapprochement bancaire d'octobre", "Revue par une personne distincte"],
         "followup": {"kind": "doc_request", "title": "Demander les états de rapprochement bancaire d'octobre à décembre"}},
    ],
    [],
)
run(
    "Atelier",
    [
        {"code": "H1", "value": "yes", "basis": "declared", "sources": [("interview", ["declared"])], "contradictory": True,
         "controls": ["Sortie de matières uniquement sur ordre de fabrication", "Blocage automatique des sorties supérieures au stock (GPAO)"], "risks": ["Consommations de matières"],
         "observation": "Sorties sur ordre de fabrication déclarées ; deux sorties sans ordre relevées par ailleurs (contradiction conservée).",
         "followup": {"kind": "test_need", "title": "Tester les sorties de matières sur la période (lot C)"}},
        {"code": "H3", "value": "yes", "basis": "corroborated", "sources": [("interview", ["declared"]), ("observation", ["observed", "corroborated"])], "observation": "Inventaire tournant déclaré et observé."},
        {"code": "H2", "value": "not_filled", "flag": "investigating"},
        {"code": "B9", "value": "yes", "basis": "declared", "sources": [("*", ["declared"])], "observation": "Plafond du responsable achats déclaré.",
         "followup": {"kind": "authorisation_need", "title": "Examiner les autorisations au-delà du plafond (lot D)"}},
        {"code": "A5", "value": "not_filled", "flag": "investigating", "missing_info": ["Droits d'accès effectifs du responsable des stocks"],
         "followup": {"kind": "sod_need", "title": "Examiner le cumul responsable des stocks et magasinier (lot D)"}},
    ],
    [{"question": "Les sorties de matières et les paiements fournisseurs sont-ils soumis à des autorisations distinctes ?", "cycle_keys": ["inventory", "purchases"]}],
)
