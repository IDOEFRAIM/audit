"""Jeu de donnees FICTIF d'etape II (qualification) sur « [DEMO] Sahel Negoce Distribution » : achats-fournisseurs,
ventes-clients, tresorerie. Refuse tout serveur hors mode demonstration. Idempotent (saute ce qui existe deja).
Usage (WSL) : ~/.venvs/finpilot/bin/python demo/seed_step2_qualification.py

Rien n'est « complete » artificiellement : les reponses sont des DECLARATIONS d'interlocuteurs fictifs ; les ecarts, les
informations manquantes et les reserves restent a traiter par l'auditeur (depuis l'interface)."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=60)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
org = next(o for o in c.get("/api/organizations").json() if "Sahel" in o["name"])["id"]
audits = c.get(f"/api/organizations/{org}/audits").json()
audits = audits if isinstance(audits, list) else audits["items"]
B = f"/api/organizations/{org}/audits/{audits[0]['id']}/knowledge"
A = "Auditeur (qualification)"


def call(method: str, path: str, **body: Any) -> Any:
    r = c.request(method, f"{B}/{path}", json={"author": A, **body} if method != "GET" else None)
    assert r.status_code in (200, 201), (method, path, r.status_code, r.text)
    return r.json()


def existing(path: str, key: str = "title") -> dict[str, dict[str, Any]]:
    d = call("GET", path)
    if isinstance(d, dict):
        d = d.get("actors") or d.get("procedures") or []
    return {x[key if key in x else "name"]: x for x in d}


# ---------- organisation ----------
have = existing("actors", "name")


def actor(name: str, kind: str, **f: Any) -> dict[str, Any]:
    if name in have:
        return have[name]
    a = call("POST", "actors", name=name, kind=kind, **f)
    have[name] = a
    return a


dg = actor("Direction générale", "direction")
daf_dir = actor("Direction administrative et financière", "direction", parent_id=dg["id"])
achats_s = actor("Service achats", "service", parent_id=daf_dir["id"], cycle_keys=["purchases"])
compta_s = actor("Service comptabilité", "service", parent_id=daf_dir["id"])
commercial_s = actor("Service commercial", "service", parent_id=dg["id"], cycle_keys=["sales"])
treso_s = actor("Trésorerie", "service", parent_id=daf_dir["id"], cycle_keys=["treasury"])
magasin_s = actor("Magasin central", "service", parent_id=dg["id"])
f_dg = actor("Directeur général", "function", parent_id=dg["id"], role="manager", responsibilities=["Autorise les engagements importants"])
f_daf = actor("DAF", "function", parent_id=daf_dir["id"], role="manager", responsibilities=["Valide les commandes", "Autorise les paiements"], delegations=[{"to": "Trésorier", "scope": "Signature des virements courants (déclaré en entretien, non vérifié)"}])
f_achats = have.get("Responsable achats (fictif)") or actor("Responsable achats (fictif)", "function", parent_id=achats_s["id"], role="manager")
f_mag = have.get("Magasinier (fictif)") or actor("Magasinier (fictif)", "function", parent_id=magasin_s["id"], role="executor")
f_compta = actor("Comptable fournisseurs", "function", parent_id=compta_s["id"], role="executor", responsibilities=["Rapprochement des factures", "Comptabilisation"])
f_com = actor("Responsable commercial", "function", parent_id=commercial_s["id"], role="manager")
f_fact = actor("Responsable facturation", "function", parent_id=commercial_s["id"], role="executor", responsibilities=["Établissement et contrôle des factures"])
f_tres = actor("Trésorier", "function", parent_id=treso_s["id"], role="manager", responsibilities=["Rapprochements bancaires", "Gestion de la caisse"])
f_caiss = actor("Caissier", "function", parent_id=treso_s["id"], role="executor")
actor("Fatou Ndiaye (fictive)", "person", function_ids=[f_daf["id"]])
actor("Ibrahima Sow (fictif)", "person", function_ids=[f_achats["id"]])
actor("Mame Diarra Ba (fictive)", "person", function_ids=[f_compta["id"]])
actor("Cheikh Fall (fictif)", "person", function_ids=[f_tres["id"], f_caiss["id"]])  # cumul de fonctions déclaré

# ---------- preuves ----------
ev_have = existing("evidence")


def evidence(title: str, **f: Any) -> dict[str, Any]:
    return ev_have.get(title) or call("POST", "evidence", title=title, collector=A, **f)


ev_org = evidence("Organigramme au 31/12/2024", source_type="org_chart", status="documented", source_person="DAF", page_ref="p. 1", limits="Non daté par la direction ; version fournie par la DAF.")
ev_man = evidence("Manuel de procédures d'achat v2", source_type="procedure_manual", status="documented", source_person="Responsable achats", page_ref="§4.2 à 4.5", document_version="2", limits="Manuel non signé ; date d'entrée en vigueur non précisée.")
ev_bc = evidence("Bon de commande BC-2024-0417 (exemple)", source_type="operational_document", status="documented", source_person="Service achats", page_ref="1 page")
ev_scr = evidence("Capture d'écran ERP — écran de réception", source_type="screenshot", status="observed", source_person="Magasinier", limits="Capture faite lors d'une seule réception.")
ev_bq = evidence("État de rapprochement bancaire (dernier disponible)", source_type="accounting_document", status="documented", source_person="Trésorier", page_ref="p. 1", limits="Mois non précisé sur l'état.")
ev_fac = evidence("Registre des factures de vente (extrait)", source_type="system_extract", status="documented", source_person="Responsable facturation", limits="Extrait de 20 lignes, non exhaustif.")
ev_caisse = evidence("Procès-verbal de comptage de caisse", source_type="operational_document", status="observed", source_person="Caissier", limits="Un seul comptage observé.")

# ---------- entretiens ----------
iv_have = existing("interviews")
ANS: dict[str, tuple[str, str, list[str], str | None]] = {}


def interview(title: str, guide: str, who: str, cycle: str, by: str, answers: dict[int, tuple[str, list[str]]], docs: list[str], ev: str | None = None) -> dict[str, Any]:
    if title in iv_have:
        return iv_have[title]
    iv = call("POST", "interviews", title=title, guide_key=guide, interviewee_id=who, cycle_keys=[cycle], documents_requested=docs, planned_date="2025-02-10")
    for i, (txt, ctl) in answers.items():
        q = iv["questions"][i]
        body: dict[str, Any] = {"answer": txt, "answered_by": by}
        if ctl:
            body["structured"] = {"controls_declared": ctl}
        if ev and i in (3, 4, 5):
            body["evidence_ids"] = [ev]
        r = c.put(f"{B}/interviews/{iv['id']}/questions/{q['id']}", json={"author": A, **body})
        assert r.status_code == 200, r.text
    call("PATCH", f"interviews/{iv['id']}", status="held", actual_date="2025-02-12")
    return iv


interview(
    "Entretien Responsable achats — circuit achat-paiement", "achats", f_achats["id"], "purchases", "Responsable achats",
    {
        0: ("Le besoin naît du magasin ou d'un service ; le demandeur remplit une demande d'achat papier signée de son chef de service.", []),
        1: ("Le chef de service autorise la demande ; au-delà d'un montant que je ne peux pas préciser, la DAF autorise aussi.", ["Autorisation de la demande par le chef de service"]),
        2: ("Nous consultons en général deux fournisseurs habituels ; pas de grille de critères écrite.", []),
        3: ("Le bon de commande est créé dans l'ERP, numéroté automatiquement.", ["Numérotation automatique des bons de commande"]),
        4: ("Toutes les commandes sont validées par la DAF avant envoi au fournisseur, y compris les commandes urgentes.", ["Validation des commandes par la DAF avant envoi"]),
        5: ("Le magasinier compare le bon de livraison au bon de commande et vérifie les quantités.", ["Contrôle quantitatif à la réception"]),
        6: ("Un bon de réception est établi dans l'ERP par le magasinier.", ["Bon de réception établi par le magasinier"]),
        7: ("La comptable reçoit la facture, la rapproche du bon de commande et du bon de réception avant d'autoriser le paiement. Les écarts sont signalés à mon service.", ["Rapprochement facture / bon de commande / bon de réception avant paiement"]),
        8: ("La DAF autorise les paiements sur présentation de la facture rapprochée.", ["Autorisation des paiements par la DAF"]),
        9: ("Les factures payées sont tamponnées « payé » ; je ne sais pas si l'ERP bloque un second paiement.", []),
    },
    ["Manuel des procédures d'achat", "Liste des fournisseurs actifs", "Journal des commandes de l'exercice"], ev_bc["id"],
)
interview(
    "Entretien Comptable fournisseurs — traitement des factures", "achats", f_compta["id"], "purchases", "Comptable fournisseurs",
    {
        4: ("Pour les commandes urgentes, la commande part parfois avant validation et elle est régularisée après réception, quand la DAF est absente.", []),
        6: ("Je ne reçois pas toujours le bon de réception ; je m'appuie alors sur le bon de livraison signé.", []),
        7: ("Je rapproche la facture du bon de commande ; le bon de réception, quand il est disponible. Les écarts de prix sont traités par mail avec les achats.", ["Rapprochement facture / bon de commande"]),
        9: ("Je vérifie dans le journal des paiements que la facture n'a pas déjà été réglée.", ["Vérification manuelle des doubles paiements dans le journal"]),
    },
    ["Journal des paiements fournisseurs"],
)
interview(
    "Entretien Responsable commercial — facturation et recouvrement", "commercial", f_com["id"], "sales", "Responsable commercial",
    {
        0: ("Je valide chaque devis avant le démarrage d'une prestation.", ["Validation des devis par le responsable commercial"]),
        1: ("Un contrat est signé pour les clients réguliers ; les petites ventes se font sur bon de commande client.", []),
        2: ("La facturation est faite par le service facturation sur la base du bon de livraison ou du rapport de prestation signé.", []),
        3: ("Les factures sont numérotées chronologiquement par l'ERP (FAC-AAAA-NNNN).", ["Numérotation chronologique automatique des factures"]),
        4: ("La responsable facturation relit chaque facture avant l'envoi ; pas de second contrôle.", ["Relecture des factures avant envoi"]),
        5: ("Les encaissements sont enregistrés par la trésorerie puis lettrés par la comptabilité.", []),
        6: ("Un état des créances est édité chaque fin de mois.", ["État mensuel des créances"]),
        7: ("Les relances sont faites par téléphone puis par courrier ; le rythme n'est pas formalisé.", []),
    },
    ["Contrats clients de l'exercice", "Balance âgée clients"], ev_fac["id"],
)
interview(
    "Entretien Trésorier — caisse et rapprochements bancaires", "tresorerie", f_tres["id"], "treasury", "Trésorier",
    {
        0: ("Je suis responsable de la caisse ; le caissier y a accès en journée.", []),
        1: ("Chaque encaissement donne lieu à un reçu numéroté.", ["Reçu numéroté pour chaque encaissement"]),
        2: ("Les dépenses de caisse sont autorisées par la DAF sur justificatif.", ["Autorisation des dépenses de caisse par la DAF"]),
        3: ("Le manuel de trésorerie fixe un plafond de caisse à 500 000 FCFA (règle de l'entité, à vérifier sur le manuel).", []),
        4: ("Je compte la caisse chaque semaine avec le caissier.", ["Comptage hebdomadaire de la caisse"]),
        5: ("Les rapprochements bancaires sont établis chaque mois.", ["Rapprochement bancaire mensuel"]),
        6: ("La DAF les revoit ; la revue n'est pas toujours datée.", []),
        7: ("Les chéquiers sont dans le coffre ; les accès bancaires sont à mon nom.", []),
    },
    ["Manuel de trésorerie", "Rapprochements bancaires de l'exercice"], ev_bq["id"],
)

# ---------- observations ----------
ob_have = existing("observations")


def observation(title: str, **f: Any) -> None:
    if title not in ob_have:
        call("POST", "observations", title=title, **f)


observation("Rapprochement bancaire — dernier état disponible", cycle_key="treasury", theme_keys=["D6", "D7"], activity="Rapprochement bancaire", expected_practice="Rapprochement mensuel (manuel de trésorerie, déclaré).", declared_practice="Les rapprochements sont établis chaque mois.", observed_practice="Le dernier état disponible couvre le mois de septembre ; aucun état pour octobre à décembre n'a été présenté.", comparison="partial", comparison_note="Seul le dernier état a été présenté ; les états suivants peuvent exister sans avoir été fournis.", documents_seen=["État de rapprochement bancaire"], evidence_ids=[ev_bq["id"]], limits="Un seul état examiné ; aucune généralisation possible.")
observation("Facturation — numérotation observée", cycle_key="sales", theme_keys=["C4"], activity="Facturation", declared_practice="Numérotation chronologique par l'ERP.", observed_practice="Les 20 factures de l'extrait se suivent sans rupture de numérotation.", comparison="match", documents_seen=["Registre des factures de vente"], evidence_ids=[ev_fac["id"]], limits="Extrait de 20 lignes : la séquence complète n'est pas vérifiée.")
observation("Caisse — comptage observé", cycle_key="treasury", theme_keys=["D5"], activity="Gestion de caisse", declared_practice="Comptage hebdomadaire avec le caissier.", observed_practice="Un comptage a été réalisé en présence du trésorier et du caissier ; le procès-verbal est signé par les deux.", comparison="match", documents_seen=["Procès-verbal de comptage"], evidence_ids=[ev_caisse["id"]], limits="Un seul comptage observé : la fréquence hebdomadaire n'est pas établie.")

# ---------- procédures ----------
pr_have = existing("procedures")
manual = pr_have.get("Manuel de procédures d'achat (v2)")
if manual is None:
    manual = call("POST", "procedures", title="Manuel de procédures d'achat (v2)", cycle_key="purchases", status="written", version="2", manual_ref="Manuel §4", owner_id=f_achats["id"], evidence_ids=[ev_man["id"]], theme_keys=["B1", "B8"],
        steps=[
            {"activity": "Demande d'achat", "actor_id": f_achats["id"], "action": "Le service demandeur remplit la demande", "output_doc": "Demande d'achat signée", "theme_keys": ["B1"]},
            {"activity": "Commande", "actor_id": f_achats["id"], "action": "Création et validation du bon de commande", "approver": "DAF", "control": "Validation du bon de commande par la DAF avant envoi", "output_doc": "Bon de commande", "theme_keys": ["B4", "B5"]},
            {"activity": "Réception", "actor_id": f_mag["id"], "action": "Contrôle des quantités et établissement du bon de réception", "control": "Comparaison bon de livraison / bon de commande", "output_doc": "Bon de réception", "theme_keys": ["B6", "B7"]},
            {"activity": "Traitement de la facture", "actor_id": f_compta["id"], "action": "Rapprochement facture, bon de commande, bon de réception", "control": "Triple rapprochement avant paiement", "output_doc": "Facture rapprochée", "theme_keys": ["B8"]},
            {"activity": "Paiement", "actor_id": f_daf["id"], "action": "Autorisation du paiement", "approver": "DAF", "control": "Autorisation du paiement sur facture rapprochée", "theme_keys": ["B9"]},
        ],
        rules=[
            {"kind": "reconciliation", "text": "Toute facture est rapprochée du bon de commande et du bon de réception avant paiement", "source": "Manuel d'achat v2 §4.4"},
            {"kind": "numbering", "text": "Bons de commande numérotés automatiquement par l'ERP", "source": "Manuel d'achat v2 §4.2"},
            {"kind": "validation", "text": "Validation de la DAF pour toute commande", "source": "Manuel d'achat v2 §4.3"},
        ],
        matrix=[
            {"step_order": 4, "criterion": "Rapprochement facture / bon de commande / bon de réception avant paiement", "declared": "Rapprochement systématique (Responsable achats)", "observed": "Bon de réception absent lors du traitement observé", "source": "Observation du 12/02", "outcome": "gap", "explanation": "Le bon de réception n'était pas disponible ; une observation ponctuelle.", "consequence": "Paiement possible sans preuve de réception", "future_check": "Tester un échantillon de factures payées (étape III)"},
        ])
if "Procédure de facturation (ventes)" not in pr_have:
    call("POST", "procedures", title="Procédure de facturation (ventes)", cycle_key="sales", status="partial", version="1", theme_keys=["C3", "C4", "C5"],
        steps=[
            {"activity": "Contrat ou bon de commande client", "actor_id": f_com["id"], "output_doc": "Contrat / bon de commande client", "theme_keys": ["C2"]},
            {"activity": "Réalisation de la prestation", "actor_id": f_com["id"], "output_doc": "Rapport de prestation signé"},
            {"activity": "Établissement de la facture", "actor_id": f_fact["id"], "action": "Facturation sur la base du rapport signé", "output_doc": "Facture", "theme_keys": ["C3"]},
            {"activity": "Contrôle de la facture", "actor_id": f_fact["id"], "control": "Relecture avant envoi", "theme_keys": ["C5"]},
        ],
        rules=[{"kind": "numbering", "text": "Numérotation chronologique FAC-AAAA-NNNN", "source": "Entretien responsable commercial (déclaré)"}],
    )
if "Procédure de caisse et de rapprochement bancaire" not in pr_have:
    call("POST", "procedures", title="Procédure de caisse et de rapprochement bancaire", cycle_key="treasury", status="unwritten", theme_keys=["D4", "D6"],
        steps=[{"activity": "Comptage de caisse", "actor_id": f_tres["id"], "control": "Comptage hebdomadaire", "theme_keys": ["D5"]}, {"activity": "Rapprochement bancaire", "actor_id": f_tres["id"], "control": "Revue par la DAF", "approver": "DAF", "theme_keys": ["D6", "D7"]}],
        rules=[
            {"kind": "ceiling", "text": "Plafond de caisse", "value": "500 000 FCFA", "source": "Déclaré par le trésorier (à confirmer sur le manuel)"},
            {"kind": "frequency", "text": "Rapprochement bancaire", "value": "mensuelle", "source": "Déclaré par le trésorier"},
        ],
    )

# ---------- cartographies (ventes, trésorerie) ----------
pc_have = existing("processes")


def build(title: str, tpl: str, cycle: str, lanes: list[tuple[str, str]], fixes: dict[str, dict[str, Any]], extra_nodes: list[dict[str, Any]], extra_edges: list[dict[str, Any]], drop_edges: list[tuple[str, str]]) -> None:
    if title in pc_have:
        return
    p = call("POST", "processes", title=title, template_key=tpl, cycle_key=cycle)
    lane_ids = {name: f"l_{i}" for i, (name, _) in enumerate(lanes)}
    L = [{"id": lane_ids[n], "label": n, "actor_id": a} for n, a in lanes]
    by_label = {n["label"]: n for n in p["nodes"]}
    nodes = []
    for n in p["nodes"]:
        fx = fixes.get(n["label"], {})
        n = {**n, **{k: v for k, v in fx.items() if k != "lane"}}
        if "lane" in fx:
            n["lane_id"] = lane_ids[fx["lane"]]
        nodes.append(n)
    nodes += extra_nodes
    ids = {n["label"]: n["id"] for n in nodes}
    edges = [e for e in p["edges"] if (by_label_id(p, e["source"]), by_label_id(p, e["target"])) not in drop_edges]
    for e in extra_edges:
        edges.append({"id": e["id"], "source": ids.get(e["source"], e["source"]), "target": ids.get(e["target"], e["target"]), "label": e.get("label")})
    r = c.put(f"{B}/processes/{p['id']}", json={"author": A, "lanes": L, "nodes": nodes, "edges": edges})
    assert r.status_code == 200, r.text


def by_label_id(p: dict[str, Any], nid: str) -> str:
    return next(n["label"] for n in p["nodes"] if n["id"] == nid)


build(
    "Cycle ventes — facturation et recouvrement", "sales", "sales",
    [("Service commercial", f_com["id"]), ("Facturation", f_fact["id"]), ("Trésorerie", f_tres["id"])],
    {
        "Demande du client": {"lane": "Service commercial", "actor_id": f_com["id"], "status": "declared"},
        "Formalisation du contrat": {"lane": "Service commercial", "actor_id": f_com["id"], "status": "declared"},
        "Autorisation de la prestation": {"lane": "Service commercial", "actor_id": f_com["id"], "status": "declared", "controls": ["Validation des devis par le responsable commercial"]},
        "Réalisation de la prestation": {"lane": "Service commercial", "actor_id": f_com["id"], "status": "declared"},
        "Facturation": {"lane": "Facturation", "actor_id": f_fact["id"], "status": "observed", "controls": ["Numérotation chronologique automatique des factures"], "evidence_ids": [ev_fac["id"]]},
        "Contrôle de la facture": {"lane": "Facturation", "actor_id": f_fact["id"], "status": "declared", "controls": ["Relecture des factures avant envoi"]},
        "Transmission au client": {"lane": "Facturation", "actor_id": f_fact["id"], "status": "declared"},
        "Enregistrement de la créance": {"lane": "Facturation", "actor_id": f_fact["id"], "status": "declared"},
        "Encaissement": {"lane": "Trésorerie", "actor_id": f_tres["id"], "status": "declared"},
        "Suivi et relance": {"lane": "Service commercial", "actor_id": f_com["id"], "status": "declared", "controls": ["État mensuel des créances"]},
    },
    [{"id": "d1", "label": "Facture conforme ?", "kind": "decision", "lane_id": "l_1", "actor_id": f_fact["id"], "category": "control", "status": "declared", "systems": [], "documents_in": [], "documents_out": [], "controls": [], "theme_keys": ["C5"], "evidence_ids": [], "procedure_ids": [], "risk_ids": [], "source_refs": []}],
    [{"id": "x1", "source": "Contrôle de la facture", "target": "Facture conforme ?"}, {"id": "x2", "source": "Facture conforme ?", "target": "Transmission au client", "label": "oui"}, {"id": "x3", "source": "Facture conforme ?", "target": "Facturation", "label": "non : correction (boucle)"}],
    [("Contrôle de la facture", "Transmission au client")],
)
build(
    "Cycle trésorerie — caisse et rapprochements", "treasury", "treasury",
    [("Trésorerie", f_tres["id"]), ("Direction administrative et financière", f_daf["id"])],
    {
        "Demande d'encaissement ou de décaissement": {"lane": "Trésorerie", "actor_id": f_caiss["id"], "status": "declared"},
        "Justification": {"lane": "Trésorerie", "actor_id": f_caiss["id"], "status": "declared", "controls": ["Reçu numéroté pour chaque encaissement"]},
        "Autorisation": {"lane": "Direction administrative et financière", "actor_id": f_daf["id"], "status": "declared", "controls": ["Autorisation des dépenses de caisse par la DAF"]},
        "Exécution": {"lane": "Trésorerie", "actor_id": f_caiss["id"], "status": "declared"},
        "Enregistrement": {"lane": "Trésorerie", "actor_id": f_tres["id"], "status": "declared"},
        "Rapprochement": {"lane": "Trésorerie", "actor_id": f_tres["id"], "status": "observed", "controls": ["Rapprochement bancaire mensuel"], "evidence_ids": [ev_bq["id"]]},
        "Revue": {"lane": "Direction administrative et financière", "actor_id": f_daf["id"], "status": "declared", "controls": ["Revue des rapprochements par la DAF (non toujours datée)"]},
    },
    [], [], [],
)
print("jeu de données de qualification chargé")
