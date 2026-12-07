"""Qualification FICTIVE de l'etape III, LOT D (separation des taches, autorisations) sur les dossiers de demonstration.
PARCOURS PILOTE PAR SCRIPT (API) : ce n'est pas une qualification ergonomique. Refuse tout serveur hors mode demonstration. Idempotent.
Usage (WSL) :  ~/.venvs/finpilot/bin/python demo/seed_step3_lot_d.py

Seuils, personnes, delegations : ENTIEREMENT FICTIFS (donnees de qualification, jamais des regles proposees par FinPilot). Aucune decision
professionnelle n'est posee ici : decisions, revue et conclusions restent au navigateur."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=120)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A = "Auditeur (qualification lot D)"


def mission(name: str) -> str:
    org = next(o for o in c.get("/api/organizations").json() if name in o["name"])["id"]
    audits = c.get(f"/api/organizations/{org}/audits").json()
    audits = audits if isinstance(audits, list) else audits["items"]
    return f"/api/organizations/{org}/audits/{audits[0]['id']}"


def call(verb: str, url: str, **body: Any) -> Any:
    r = c.request(verb, url, json={"author": A, **body} if verb not in {"GET", "DELETE"} else None)
    assert r.status_code in (200, 201, 204), (verb, url, r.status_code, r.text[:400])
    return r.json() if r.content else None


def actor(b: str, name: str, kind: str, **f: Any) -> dict[str, Any]:
    ex = next((a for a in call("GET", f"{b}/knowledge/actors")["actors"] if a["name"] == name), None)
    return ex or call("POST", f"{b}/knowledge/actors", kind=kind, name=name, **f)  # type: ignore[no-any-return]


def resp(b: str, a: dict[str, Any], cat: str, activity: str, pid: str | None, **f: Any) -> None:
    if any(r["actor_id"] == a["id"] and r["activity"] == activity for r in call("GET", f"{b}/knowledge/responsibilities")):
        return
    call("POST", f"{b}/knowledge/responsibilities", actor_id=a["id"], category=cat, activity=activity, process_id=pid, **f)


def adopt_activate(b: str, key: str) -> None:
    rules = call("GET", f"{b}/control/lotd/sod/rules")
    r = next((x for x in rules if x["key"] == key), None) or call("POST", f"{b}/control/lotd/sod/rules/adopt", key=key)
    if r["state"] != "active":
        call("POST", f"{b}/control/lotd/sod/rules/{r['id']}/state", state="active", note="Règle retenue pour la qualification (examen de la taille de l'entité).")


def auth_rule(b: str, title: str, authorities: list[Any], mode: str = "simple", **f: Any) -> None:
    if any(r["title"] == title for r in call("GET", f"{b}/control/lotd/auth/rules")):
        return
    r = call("POST", f"{b}/control/lotd/auth/rules", title=title, authorities=authorities, validation_mode=mode, currency="XOF", **f)
    call("POST", f"{b}/control/lotd/auth/rules/{r['id']}/state", state="structured", note="Structuration fictive de qualification validée par l'auditeur.")


def sahel() -> None:
    b = mission("Sahel")
    print("== Sahel")
    procs = call("GET", f"{b}/knowledge/processes")
    procs = procs if isinstance(procs, list) else procs.get("processes", [])
    pid = procs[0]["id"] if procs else None
    acheteur = actor(b, "Acheteur (fictif)", "function")
    daf = actor(b, "Directeur administratif et financier (fictif)", "function")
    dg = actor(b, "Directeur général (fictif)", "function")
    fatou = actor(b, "Fatou Ndiaye (fictive)", "person", function_ids=[acheteur["id"]])
    mariam = actor(b, "Mariam Sy (fictive)", "person", function_ids=[daf["id"]])
    actor(b, "Gaëlle Ba (fictive)", "person", function_ids=[dg["id"]])
    resp(b, fatou, "initiation", "Demande d'achat", pid)
    resp(b, fatou, "authorisation", "Autorisation des commandes", pid)  # cumul potentiel dans un même processus
    resp(b, fatou, "execution", "Saisie des ventes (autre processus)", None)  # processus non précisé : informations insuffisantes
    resp(b, mariam, "recording", "Enregistrement comptable", pid, valid_from="2024-01-01", valid_to="2024-06-30")
    resp(b, mariam, "reconciliation", "Rapprochement fournisseurs", pid, valid_from="2024-07-01", valid_to="2024-12-31")  # successifs : aucun candidat
    for k in ("SOD-01", "SOD-05"):
        adopt_activate(b, k)
    out = call("POST", f"{b}/control/lotd/sod/analyse")
    print("  analyse :", out["summary"], "écartés :", len(out["excluded"]))
    auth_rule(b, "Commandes jusqu'à 2 000 000 XOF (fictif)", [acheteur["id"]], operation="Commande d'achat", max_amount="2000000", max_inclusive=True)
    auth_rule(b, "Commandes de 2 000 000 à 5 000 000 XOF (fictif)", [daf["id"]], operation="Commande d'achat", min_amount="2000000", min_inclusive=False, max_amount="5000000", max_inclusive=True)
    auth_rule(b, "Commandes au-delà de 5 000 000 XOF (fictif)", [daf["id"], dg["id"]], "joint", operation="Commande d'achat", min_amount="5000000", min_inclusive=False)
    if not call("GET", f"{b}/control/lotd/auth/delegations"):
        d = call("POST", f"{b}/control/lotd/auth/delegations", from_actor_id=daf["id"], to_actor_id=fatou["id"], power="Autorisation des commandes pendant congés", operations=["Commande d'achat"], max_amount="5000000", currency="XOF", valid_from="2024-06-01", valid_to="2024-06-30", source="Note de service fictive n° 12")
        call("POST", f"{b}/control/lotd/auth/delegations/{d['id']}/state", state="structured", note="Délégation fictive structurée par l'auditeur.")
    for amount, date in (("1999999", "2024-05-10"), ("2000000", "2024-05-10"), ("2000001", "2024-05-10"), ("5000001", "2024-05-10"), ("3000000", "2024-06-15")):
        r = call("POST", f"{b}/control/lotd/auth/resolve", operation="Commande d'achat", amount=amount, currency="XOF", date=date)
        print("  résolution", amount, date, "->", r["state"], r["rule"]["key"] if r.get("rule") else "-")
    print("  devise différente ->", call("POST", f"{b}/control/lotd/auth/resolve", operation="Commande d'achat", amount="1000", currency="EUR", date="2024-05-10")["state"])


def atelier() -> None:
    b = mission("Atelier")
    print("== Atelier")
    procs = call("GET", f"{b}/knowledge/processes")
    procs = procs if isinstance(procs, list) else procs.get("processes", [])
    pid = procs[0]["id"] if procs else None
    stocks = actor(b, "Responsable stocks (fictif)", "function")
    magasin = actor(b, "Magasinier (fictif)", "function")
    dind = actor(b, "Direction industrielle (fictive)", "function")
    dg = actor(b, "Direction générale (fictive)", "function")
    omar = actor(b, "Omar Kane (fictif)", "person", function_ids=[stocks["id"], magasin["id"]])  # plusieurs fonctions
    resp(b, magasin, "custody", "Garde des matières premières", pid)
    resp(b, stocks, "recording", "Enregistrement des mouvements de stock (GPAO)", pid, shared_with=[magasin["id"]])  # héritée par plusieurs voies
    resp(b, omar, "custody", "Remplacement temporaire du magasinier", pid, valid_from="2024-03-01", valid_to="2024-04-30")
    adopt_activate(b, "SOD-04")
    out = call("POST", f"{b}/control/lotd/sod/analyse")
    print("  analyse :", out["summary"], "écartés :", len(out["excluded"]))
    auth_rule(b, "Sorties de matières (fictif) — Direction industrielle", [dind["id"]], operation="Sortie de matières", max_amount="1000000", valid_from="2024-01-01", valid_to="2024-12-31")
    auth_rule(b, "Sorties de matières (fictif) — Direction générale", [dg["id"]], operation="Sortie de matières", max_amount="1500000", valid_from="2024-01-01", valid_to="2024-12-31")  # contradiction non tranchée
    r = call("POST", f"{b}/control/lotd/auth/resolve", operation="Sortie de matières", amount="800000", currency="XOF", date="2024-05-10")
    print("  règles contradictoires ->", r["state"])
    print("  droit informatique inconnu :", call("GET", f"{b}/control/lotd/lot-e-contract")["systems"][:1])


if __name__ == "__main__":
    sahel()
    atelier()
    print("OK : qualification lot D (script). Décisions, revue et conclusions à saisir dans le navigateur.")
