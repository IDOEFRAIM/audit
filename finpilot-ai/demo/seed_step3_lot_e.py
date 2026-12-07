"""Qualification FICTIVE de l'etape III, LOT E (controles informatiques) sur les dossiers de demonstration.
PARCOURS PILOTE PAR SCRIPT (API) : ce n'est pas une qualification ergonomique. Refuse tout serveur hors mode demonstration. Idempotent.
Usage (WSL) :  ~/.venvs/finpilot/bin/python demo/seed_step3_lot_e.py

Systemes, comptes, populations et ecarts : ENTIEREMENT FICTIFS. Aucune decision de significativite, aucune dependance ni conclusion n'est
posee ici : elles restent a l'auditeur (navigateur)."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=120)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A = "Auditeur (qualification lot E)"


def mission(name: str) -> str:
    org = next(o for o in c.get("/api/organizations").json() if name in o["name"])["id"]
    audits = c.get(f"/api/organizations/{org}/audits").json()
    audits = audits if isinstance(audits, list) else audits["items"]
    return f"/api/organizations/{org}/audits/{audits[0]['id']}"


def call(verb: str, url: str, **body: Any) -> Any:
    r = c.request(verb, url, json={"author": A, **body} if verb not in {"GET", "DELETE"} else None)
    assert r.status_code in (200, 201, 204), (verb, url, r.status_code, r.text[:400])
    return r.json() if r.content else None


def systems_of(b: str) -> list[dict[str, Any]]:
    r = call("GET", f"{b}/knowledge/systems")
    return r["systems"] if isinstance(r, dict) else r  # type: ignore[no-any-return]


def system(b: str, name: str, **f: Any) -> dict[str, Any]:
    ex = next((s for s in systems_of(b) if s["name"] == name), None)
    return ex or call("POST", f"{b}/knowledge/systems", name=name, **f)  # type: ignore[no-any-return]


def actor(b: str, name: str, **f: Any) -> dict[str, Any]:
    ex = next((a for a in call("GET", f"{b}/knowledge/actors")["actors"] if a["name"] == name), None)
    return ex or call("POST", f"{b}/knowledge/actors", name=name, kind="person", **f)  # type: ignore[no-any-return]


def account(b: str, sid: str, ref: str, **f: Any) -> None:
    if any(a["account_ref"] == ref for a in call("GET", f"{b}/control/lote/accounts")):
        return
    call("POST", f"{b}/control/lote/accounts", system_id=sid, account_ref=ref, **f)


def record(b: str, sid: str, kind: str, title: str, **f: Any) -> None:
    if any(r["title"] == title for r in call("GET", f"{b}/control/lote/records")):
        return
    call("POST", f"{b}/control/lote/records", system_id=sid, kind=kind, title=title, **f)


def pop(b: str, title: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    ex = next((p for p in call("GET", f"{b}/control/lotc/populations") if p["title"] == title), None)
    return ex or call("POST", f"{b}/control/lotc/populations", title=title, source_kind="manual", period_from="2024-01-01", period_to="2024-12-31", declared_count=len(items), items=items, unit="facture")  # type: ignore[no-any-return]


def sahel() -> None:
    b = mission("Sahel")
    print("== Sahel")
    compta = system(b, "Logiciel de comptabilité (fictif)", kind="accounting", function="Comptabilité générale", technical_owner="Prestataire fictif A")
    fact = system(b, "Logiciel de facturation (fictif)", kind="erp", function="Facturation clients", interfaces=[{"name": "Logiciel de comptabilité (fictif)", "direction": "out", "description": "Transfert quotidien des factures"}])
    for sid, extra in ((compta["id"], {"domains_in": ["access", "change", "operations"]}), (fact["id"], {"domains_in": ["access", "interfaces"]})):
        call("PUT", f"{b}/control/lote/systems/{sid}/scope", period_from="2024-01-01", period_to="2024-12-31", app_version="v5.1", **extra)
    ex_emp = actor(b, "Ancien salarié comptable (fictif)")
    resp = actor(b, "Responsable des achats (fictif)")
    account(b, compta["id"], "compta.ancien", person_id=ex_emp["id"], status="active", person_left_on="2024-04-30", granted_on="2022-02-01", verification="declared")
    account(b, compta["id"], "compta.admin", account_kind="privileged", status="active", rights_declared=["administration"], verification="declared")
    account(b, fact["id"], "fact.achats", person_id=resp["id"], status="active", profile="Valideur commandes", rights_declared=["créer_commande", "valider_commande"], rights_observed=["créer_commande", "valider_commande"], verification="observed",
            business_meaning=[{"nature": "initiation", "note": "Peut créer une commande"}, {"nature": "authorisation", "note": "Peut valider la commande"}])  # droits potentiellement incompatibles (signification confirmée)
    record(b, compta["id"], "parameter", "Modification du seuil de validation des écritures", occurred_on="2024-07-01", status="observed", data={"expected": "5000000", "observed": "9000000", "access": "accessible", "inspected_on": "2024-11-20"})
    record(b, compta["id"], "backup", "Sauvegarde quotidienne (déclarée)", status="declared", data={"frequency_expected": "quotidienne"})
    record(b, compta["id"], "restore", "Restauration (non documentée)", status="declared", data={"tested": None})
    record(b, compta["id"], "report", "Export du journal des ventes utilisé dans un test", status="declared", data={"report_name": "Journal des ventes", "manual_changes": "unknown", "generated_on": "2024-12-31"})
    call("POST", f"{b}/control/lote/interfaces", title="Facturation vers comptabilité", source_system_id=fact["id"], dest_system_id=compta["id"], frequency="quotidienne", mode="fichier plat", controls={"completude": "Total de contrôle journalier déclaré"}) if not [i for i in call("GET", f"{b}/control/lote/interfaces/map")["documented"]] else None
    src = [{"ref": f"FA-{n:03d}", "date": f"2024-{(n - 1) % 12 + 1:02d}-10", "amount": f"{1000 + n * 10}.00", "data": {"num": f"FA-{n:03d}"}} for n in range(1, 21)]
    dst = [x for x in src if x["ref"] not in {"FA-005", "FA-006"}]  # deux factures non transférées
    dst[3] = {**dst[3], "amount": "9999.00"}  # écart de montant
    dst.append({"ref": "FA-011b", "date": "2024-11-10", "amount": "1110.00", "data": {"num": "FA-011"}})  # doublon / correspondance ambiguë
    s_pop, d_pop = pop(b, "Factures émises (facturation, fictif)", src), pop(b, "Écritures de ventes (comptabilité, fictif)", dst)
    if not call("GET", f"{b}/control/lote/recon"):
        r = call("POST", f"{b}/control/lote/recon", source_population_id=s_pop["id"], dest_population_id=d_pop["id"], params={"key_source": "num", "key_dest": "num", "compare": [{"source_field": "amount", "dest_field": "amount", "kind": "amount", "tolerance": "0.50"}]})
        print("  rapprochement :", r["counts"])
    print("  candidats d'accès :", call("GET", f"{b}/control/lote/access-candidates")["by_code"])


def atelier() -> None:
    b = mission("Atelier")
    print("== Atelier")
    gpao = next(s for s in systems_of(b) if "GPAO" in s["name"])
    stocks = system(b, "Gestion des stocks (fictif)", kind="stock", function="Valorisation et suivi des stocks")
    ctl = next(x for x in call("GET", f"{b}/control/controls") if "GPAO" in x["title"])
    call("PATCH", f"{b}/control/controls/{ctl['id']}", system_ids=[gpao["id"]], reason="Système porteur du contrôle automatique (qualification).") if gpao["id"] not in ctl.get("system_ids", []) else None
    call("PUT", f"{b}/control/lote/systems/{gpao['id']}/scope", period_from="2024-01-01", period_to="2024-12-31", app_version="v7.0", domains_in=["access", "change", "interfaces"],
         domains_out=[{"domain": "operations", "justification": "Exploitation hébergée par un prestataire : aucun accès accordé à la mission."}], access_limits="Paramétrage consultable seulement via le prestataire")
    sc = call("GET", f"{b}/control/lote/systems")
    if not next(s for s in sc if s["id"] == gpao["id"])["scope"]["changes"]:
        call("POST", f"{b}/control/lote/systems/{gpao['id']}/changes", kind="version", date="2024-07-01", description="Passage de la v7.0 à la v7.1 (fictif)", version_from="v7.0", version_to="v7.1")
        call("POST", f"{b}/control/lote/systems/{gpao['id']}/changes", kind="parameter", date="2024-08-15", description="Modification du paramétrage du blocage des sorties (fictif)")
    record(b, gpao["id"], "parameter", "Paramétrage du blocage des sorties", status="declared", data={"control_id": ctl["id"], "expected": "Blocage si quantité > stock", "access": "inaccessible"})
    record(b, gpao["id"], "incident", "Incident GPAO du 12 septembre (fictif)", status="declared", data={"severity": "high", "description": "Arrêt de la planification pendant 6 heures"})
    record(b, gpao["id"], "job", "Traitement nocturne des sorties", status="declared", data={"schedule": "quotidien", "log_available": "no", "failure": "unknown"})
    record(b, gpao["id"], "change", "Mise à jour v7.1", occurred_on="2024-07-01", status="documented", data={"change_kind": "application", "authorization": "documented", "authorized_by": "Direction industrielle", "version_from": "v7.0", "version_to": "v7.1", "tests_done": "oui"})
    if not call("GET", f"{b}/control/lote/interfaces/map")["documented"]:
        call("POST", f"{b}/control/lote/interfaces", title="GPAO vers gestion des stocks", source_system_id=gpao["id"], dest_system_id=stocks["id"], frequency="temps réel", mode="API interne")
    print("  alertes :", [(a["system"], len(a["reasons"])) for a in call("GET", f"{b}/control/lote/alerts")])
    print("  matrice des dépendances :", [(r["control"], r["unassessed_dependencies"]) for r in call("GET", f"{b}/control/lote/dependencies/matrix")["rows"]])


if __name__ == "__main__":
    sahel()
    atelier()
    print("OK : qualification lot E (script). Significativité, dépendances, décisions et conclusions à saisir dans le navigateur.")
