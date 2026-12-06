"""Second dossier FICTIF d'etape II (campagne de qualification independante) : « [DEMO] Atelier Industriel du Fleuve »,
entreprise industrielle (production, stock de matieres premieres, GPAO + comptabilite, delegations, procedures ecrites et non
ecrites, pratiques contradictoires, processus transversaux). Refuse tout serveur hors mode demonstration. Idempotent.
Usage (WSL) : ~/.venvs/finpilot/bin/python demo/seed_step2_industrial.py

Les conclusions du premier dossier ne sont PAS reutilisees : tout est declare par des interlocuteurs fictifs de cette entreprise ;
les ecarts, informations manquantes et reserves restent a traiter par l'auditeur."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=60)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
org = next(o for o in c.get("/api/organizations").json() if "Atelier Industriel" in o["name"])["id"]
audits = c.get(f"/api/organizations/{org}/audits").json()
audits = audits if isinstance(audits, list) else audits["items"]
B = f"/api/organizations/{org}/audits/{audits[0]['id']}/knowledge"
A = "Auditeur (qualification 2)"


def call(method: str, path: str, **body: Any) -> Any:
    r = c.request(method, f"{B}/{path}", json={"author": A, **body} if method != "GET" else None)
    assert r.status_code in (200, 201), (method, path, r.status_code, r.text)
    return r.json()


def have(path: str, key: str = "title") -> dict[str, Any]:
    d = call("GET", path)
    if isinstance(d, dict):
        d = next(v for v in d.values() if isinstance(v, list))
    return {x.get(key) or x.get("name"): x for x in d}


# ---------- organisation ----------
act = have("actors", "name")


def actor(name: str, kind: str, **f: Any) -> dict[str, Any]:
    if name not in act:
        act[name] = call("POST", "actors", name=name, kind=kind, **f)
    return act[name]


dg = actor("Direction générale", "direction")
di = actor("Direction industrielle", "direction", parent_id=dg["id"])
daf_d = actor("Direction administrative et financière", "direction", parent_id=dg["id"])
prod_s = actor("Service production", "service", parent_id=di["id"], cycle_keys=["inventory"])
mag_s = actor("Magasin matières premières", "service", parent_id=di["id"], cycle_keys=["inventory"])
achats_s = actor("Service achats", "service", parent_id=daf_d["id"], cycle_keys=["purchases"])
it_s = actor("Service informatique", "service", parent_id=daf_d["id"])
f_dg = actor("Directeur général", "function", parent_id=dg["id"], role="manager")
f_di = actor("Directeur industriel", "function", parent_id=di["id"], role="manager", responsibilities=["Autorise les ordres de fabrication", "Valide les achats de matières"])
f_chef = actor("Chef d'atelier", "function", parent_id=prod_s["id"], role="manager", responsibilities=["Lance la fabrication"])
f_rstock = actor("Responsable stocks", "function", parent_id=mag_s["id"], role="manager", responsibilities=["Tient la GPAO des stocks", "Organise l'inventaire tournant"])
f_mag = actor("Magasinier matières", "function", parent_id=mag_s["id"], role="executor", responsibilities=["Réceptionne et sort les matières"])
f_ach = actor("Responsable achats", "function", parent_id=achats_s["id"], role="manager")
f_compta = actor("Comptable général", "function", parent_id=daf_d["id"], role="executor", responsibilities=["Comptabilise les mouvements de stock"])
f_daf = actor("DAF", "function", parent_id=daf_d["id"], role="manager", responsibilities=["Autorise les paiements"])
f_cdg = actor("Contrôleur de gestion", "function", parent_id=daf_d["id"], role="manager")
f_it = actor("Responsable informatique", "function", parent_id=it_s["id"], role="manager")
moussa = actor("Moussa Kane (fictif)", "person", function_ids=[f_rstock["id"], f_mag["id"]])  # personne exerçant plusieurs fonctions
actor("Awa Sène (fictive)", "person", function_ids=[f_compta["id"]])
actor("Ibou Ba (fictif)", "person", function_ids=[f_chef["id"]])
if not call("GET", "delegations"):
    call("PATCH", f"actors/{f_daf['id']}", delegations=[{"scope": "Autorisation des paiements fournisseurs pendant l'absence du DAF", "to_id": f_cdg["id"], "to": "Contrôleur de gestion", "valid_from": "2025-03-01", "valid_to": "2025-03-31", "basis": "declared", "source": "Note de service n°12 (citée en entretien, non vue)"}])
    call("PATCH", f"actors/{f_dg['id']}", delegations=[{"scope": "Autorisation des achats de matières premières", "to_id": f_di["id"], "to": "Directeur industriel", "basis": "declared"}])

# ---------- systèmes d'information ----------
sysd = have("systems", "name")


def system(name: str, **f: Any) -> dict[str, Any]:
    if name not in sysd:
        sysd[name] = call("POST", "systems", name=name, **f)
    return sysd[name]


gpao = system("GPAO Stockflow (fictif)", kind="stock", function="Gestion des stocks de matières et des ordres de fabrication", business_owner_id=f_rstock["id"], technical_owner="Éditeur (infogérance)", cycle_keys=["inventory"], access_management="Comptes nominatifs ; profil magasinier et profil chef d'atelier (déclarés)", user_profiles=[{"profile": "Magasinier"}, {"profile": "Chef d'atelier"}, {"profile": "Administrateur"}], financial_data=["Quantités et valorisation des stocks", "Consommations matières"], controls=[{"text": "Blocage d'une sortie supérieure au stock disponible", "nature": "automatic", "origin": "declared"}, {"text": "Inventaire tournant hebdomadaire", "nature": "manual", "origin": "declared"}], declared_unknown=["backups"], field_status={"access_management": "declared", "incidents": "none_declared"})
compta = system("Comptabilité Opale (fictif)", kind="accounting", function="Comptabilité générale et analytique", business_owner_id=f_compta["id"], technical_owner="Responsable informatique", cycle_keys=["accounting"], access_management="Droits par journal (déclarés)", backups="Sauvegarde nocturne déclarée par le responsable informatique", financial_data=["Écritures comptables", "Immobilisations"], controls=[{"text": "Contrôle de balance à la saisie", "nature": "automatic", "origin": "declared"}], interfaces=[{"system_id": gpao["id"], "direction": "in", "description": "Écritures de mouvements de stock"}])
if not gpao.get("interfaces"):
    call("PATCH", f"systems/{gpao['id']}", interfaces=[{"system_id": compta["id"], "direction": "out", "description": "Écritures de mouvements de stock"}])

# ---------- preuves ----------
evd = have("evidence")


def evidence(title: str, **f: Any) -> dict[str, Any]:
    if title not in evd:
        evd[title] = call("POST", "evidence", title=title, collector=A, **f)
    return evd[title]


ev_org = evidence("Organigramme industriel 2024", source_type="org_chart", status="documented", source_person="DG", limits="Version non datée.")
ev_man = evidence("Manuel d'achat des matières premières v1", source_type="procedure_manual", status="documented", source_person="Responsable achats", page_ref="§2 et §3", document_version="1")
ev_gp = evidence("Extrait GPAO — sorties de matières (échantillon)", source_type="system_extract", status="documented", source_person="Responsable stocks", limits="Échantillon de 30 lignes.")
ev_inv = evidence("Procès-verbal d'inventaire tournant", source_type="operational_document", status="observed", source_person="Magasinier matières", limits="Un seul PV examiné.")

# ---------- procédures (écrites et non écrites) ----------
prd = have("procedures")
if "Achats de matières premières" not in prd:
    prd["achats"] = call("POST", "procedures", title="Achats de matières premières", cycle_key="purchases", status="written", version="1", manual_ref="Manuel d'achat §2-3", owner_id=f_ach["id"], evidence_ids=[ev_man["id"]],
        steps=[{"activity": "Demande d'approvisionnement", "actor_id": f_rstock["id"]}, {"activity": "Commande", "actor_id": f_ach["id"], "control": "Validation au-delà du plafond du responsable achats", "approver": "Directeur industriel"}],
        rules=[
            {"kind": "ceiling", "text": "Plafond de commande du responsable achats", "value": "2 000 000", "currency": "XOF", "source": "Manuel d'achat §2", "basis": "formal", "authority_id": f_ach["id"], "operation": "Commande de matières", "scope": "Matières premières", "valid_from": "2024-01-01", "expected_documents": ["Bon de commande signé"], "exceptions": ["Commande urgente : accord du directeur industriel par courriel (pratique déclarée)"]},
            {"kind": "validation", "text": "Au-delà du plafond, validation du directeur industriel puis du DG", "source": "Manuel d'achat §3", "basis": "formal", "authority_id": f_di["id"]},
        ])
if "Sortie de matières pour fabrication" not in prd:
    call("POST", "procedures", title="Sortie de matières pour fabrication", cycle_key="inventory", status="written", version="2", manual_ref="Procédure production P-07", owner_id=f_di["id"],
        steps=[{"activity": "Ordre de fabrication", "actor_id": f_chef["id"], "control": "Sortie de matières uniquement sur ordre de fabrication", "output_doc": "Ordre de fabrication"}, {"activity": "Sortie du stock", "actor_id": f_mag["id"], "system": "GPAO Stockflow", "control": "Blocage automatique si stock insuffisant"}],
        rules=[{"kind": "control", "text": "Toute sortie de matières est adossée à un ordre de fabrication", "source": "Procédure P-07 §4", "basis": "formal"}],
        matrix=[{"step_order": 1, "criterion": "Sortie de matières uniquement sur ordre de fabrication", "declared": "Toujours respecté (responsable stocks)", "observed": "Deux sorties sans ordre de fabrication dans l'échantillon", "source": "Observation et extrait GPAO", "outcome": "gap", "explanation": "Sorties urgentes régularisées après coup (déclaré par le chef d'atelier).", "consequence": "Consommations non rattachées à une production", "future_check": "Tester les sorties sans OF sur la période (étape III)"}])
if "Réception et stockage des matières" not in prd:
    call("POST", "procedures", title="Réception et stockage des matières", cycle_key="inventory", status="unwritten", manual_ref=None)
if "Inventaire tournant" not in prd:
    call("POST", "procedures", title="Inventaire tournant", cycle_key="inventory", status="partial", version="1", rules=[{"kind": "frequency", "text": "Inventaire tournant hebdomadaire", "value": "hebdomadaire", "source": "Déclaré par le responsable stocks", "basis": "declared"}])

# ---------- entretiens (contradictoires) ----------
ivs = have("interviews")


def interview(title: str, guide: str, who: str, cycle: str, by: str, answers: dict[int, tuple[str, list[str]]], docs: list[str]) -> None:
    if title in ivs:
        return
    iv = call("POST", "interviews", title=title, guide_key=guide, interviewee_id=who, cycle_keys=[cycle], documents_requested=docs, planned_date="2025-04-07")
    for i, (txt, ctl) in answers.items():
        q = iv["questions"][i]
        body: dict[str, Any] = {"answer": txt, "answered_by": by}
        if ctl:
            body["structured"] = {"controls_declared": ctl}
        r = c.put(f"{B}/interviews/{iv['id']}/questions/{q['id']}", json={"author": A, **body})
        assert r.status_code == 200, r.text
    call("PATCH", f"interviews/{iv['id']}", status="held", actual_date="2025-04-09")


g = {x["key"]: x for x in call("GET", "guides")}
print("guides stocks/production/it:", [(k, len(g[k]["questions"])) for k in ("stocks", "production", "it")])
interview("Entretien Responsable stocks — mouvements de matières", "stocks", f_rstock["id"], "inventory", "Responsable stocks", {0: ("Toutes les entrées et sorties de matières sont enregistrées dans la GPAO ; une sortie n'est possible que sur ordre de fabrication.", ["Sortie sur ordre de fabrication", "Blocage automatique des sorties supérieures au stock"]), 1: ("Le magasin est fermé à clé ; le magasinier et moi avons les clés.", []), 2: ("Inventaire tournant hebdomadaire, inventaire général annuel.", ["Inventaire tournant hebdomadaire"])}, ["Planning des inventaires", "Extrait GPAO des sorties"])
interview("Entretien Chef d'atelier — fabrication et sorties", "production", f_chef["id"], "inventory", "Chef d'atelier", {0: ("Quand une commande est urgente, je fais sortir les matières avant l'ordre de fabrication, qui est régularisé le lendemain.", []), 1: ("Je lance la fabrication dès que le magasin livre les matières.", [])}, ["Ordres de fabrication du mois"])
interview("Entretien Responsable achats — commandes de matières", "achats", f_ach["id"], "purchases", "Responsable achats", {4: ("Au-delà de 2 000 000 XOF, la commande est validée par le directeur industriel ; en urgence un accord par courriel suffit.", ["Validation du directeur industriel au-delà du plafond"])}, ["Journal des commandes de matières"])
interview("Entretien Responsable informatique — GPAO et comptabilité", "it", f_it["id"], "inventory", "Responsable informatique", {0: ("La GPAO est hébergée chez l'éditeur ; les comptes sont créés à la demande du responsable stocks.", []), 1: ("Les sauvegardes de la comptabilité sont nocturnes ; pour la GPAO, je ne sais pas.", [])}, ["Liste des utilisateurs de la GPAO"])

# ---------- observations ----------
obs = have("observations")
if "Sorties de matières — échantillon GPAO" not in obs:
    call("POST", "observations", title="Sorties de matières — échantillon GPAO", cycle_key="inventory", theme_keys=["H1"], activity="Sortie de matières", expected_practice="Sortie uniquement sur ordre de fabrication (P-07 §4).", declared_practice="Toutes les sorties sont adossées à un ordre de fabrication.", observed_practice="Deux sorties de l'échantillon n'ont pas d'ordre de fabrication associé.", comparison="divergence", comparison_note="Échantillon de 30 lignes ; deux sorties sans OF, à rapprocher du témoignage du chef d'atelier.", documents_seen=["Extrait GPAO"], evidence_ids=[ev_gp["id"]], limits="Échantillon non représentatif ; aucune généralisation.")
if "Inventaire tournant — comptage observé" not in obs:
    call("POST", "observations", title="Inventaire tournant — comptage observé", cycle_key="inventory", theme_keys=["H3"], activity="Inventaire", declared_practice="Inventaire tournant hebdomadaire.", observed_practice="Un comptage a été réalisé et le PV signé par le responsable stocks.", comparison="match", evidence_ids=[ev_inv["id"]], limits="Un seul comptage observé.")

# ---------- cartographies : production (exception + boucle, plusieurs systèmes) et stock transversal ----------
pcs = have("processes")


def lane(i: str, label: str, a: dict[str, Any]) -> dict[str, Any]:
    return {"id": i, "label": label, "actor_id": a["id"]}


def nd(i: str, label: str, kind: str, lane_id: str | None, a: dict[str, Any] | None, cat: str | None, status: str = "declared", **x: Any) -> dict[str, Any]:
    return {"id": i, "label": label, "kind": kind, "lane_id": lane_id, "actor_id": a["id"] if a else None, "category": cat, "status": status, "systems": [], "documents_in": [], "documents_out": [], "controls": [], "theme_keys": [], "evidence_ids": [], "procedure_ids": [], "risk_ids": [], "source_refs": [], "system_ids": [], **x}


if "Production — de l'ordre de fabrication au produit fini" not in pcs:
    p = call("POST", "processes", title="Production — de l'ordre de fabrication au produit fini", cycle_key="inventory")
    sortie = [x for x in call("GET", "procedures")["procedures"] if x["title"] == "Sortie de matières pour fabrication"][0]
    nodes = [
        nd("s", "Début", "start", "lp", f_chef, None),
        nd("of", "Ordre de fabrication", "activity", "ld", f_di, "authorisation", documents_out=["Ordre de fabrication"], procedure_ids=[sortie["id"]], system_ids=[gpao["id"]]),
        nd("so", "Sortie de matières du stock", "activity", "lm", f_mag, "custody", "observed", controls=["Blocage automatique des sorties supérieures au stock"], system_ids=[gpao["id"]], evidence_ids=[ev_gp["id"]], procedure_ids=[sortie["id"]]),
        nd("fa", "Fabrication", "activity", "lp", f_chef, "execution"),
        nd("qc", "Contrôle qualité conforme ?", "decision", "lp", f_chef, "control"),
        nd("re", "Retouche", "activity", "lp", f_chef, "execution"),
        nd("pa", "Panne machine (exception)", "activity", "lp", f_chef, "execution", "declared"),
        nd("ep", "Entrée du produit fini en stock", "activity", "lm", f_mag, "recording", system_ids=[gpao["id"], compta["id"]], controls=["Écriture comptable automatique d'entrée en stock (déclarée)"]),
        nd("e", "Fin", "end", "lm", None, None),
    ]
    edges = [("1", "s", "of", None), ("2", "of", "so", None), ("3", "so", "fa", None), ("4", "fa", "qc", None), ("5", "qc", "ep", "oui"), ("6", "qc", "re", "non"), ("7", "re", "fa", "boucle : nouvelle fabrication"), ("8", "fa", "pa", "exception : panne"), ("9", "pa", "fa", "reprise"), ("10", "ep", "e", None)]
    r = c.put(f"{B}/processes/{p['id']}", json={"author": A, "lanes": [lane("lp", "Production", f_chef), lane("ld", "Direction industrielle", f_di), lane("lm", "Magasin", f_mag)], "nodes": nodes, "edges": [{"id": i, "source": a, "target": b, "label": lb} for i, a, b, lb in edges]})
    assert r.status_code == 200, r.text
if "Valorisation et inventaire des stocks (transversal)" not in pcs:
    p2 = call("POST", "processes", title="Valorisation et inventaire des stocks (transversal)", cycle_key="inventory")
    nodes2 = [
        nd("a", "Inventaire tournant", "activity", "lm", f_rstock, "control", "observed", system_ids=[gpao["id"]], evidence_ids=[ev_inv["id"]], controls=["Inventaire tournant hebdomadaire"]),
        nd("b", "Valorisation des stocks", "activity", "lc", f_compta, "recording", system_ids=[gpao["id"], compta["id"]]),
        nd("c", "Revue de la valorisation", "activity", "lc", f_cdg, "review"),
    ]
    r = c.put(f"{B}/processes/{p2['id']}", json={"author": A, "lanes": [lane("lm", "Magasin", f_rstock), lane("lc", "Comptabilité et contrôle", f_compta)], "nodes": nodes2, "edges": [{"id": "1", "source": "a", "target": "b", "label": None}, {"id": "2", "source": "b", "target": "c", "label": None}]})
    assert r.status_code == 200, r.text
print("second dossier chargé")
