"""Qualification FICTIVE de l'etape III, LOT C sur les dossiers de demonstration (API uniquement : PARCOURS PILOTE PAR SCRIPT).
Refuse tout serveur hors mode demonstration. Idempotent (saute ce qui existe). Usage (WSL) :
  ~/.venvs/finpilot/bin/python demo/seed_step3_lot_c.py

Les populations sont ENTIEREMENT FICTIVES. Rien n'est force : aucune conclusion positive n'est posee, la revue, la correction et plusieurs
saisies sont laissees au navigateur ; les elements impossibles a tester et les exceptions restent visibles."""

import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=120)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A = "Auditeur (qualification lot C)"
FROZEN = {"submitted", "reviewed", "concluded"}


def mission(name: str) -> str:
    org = next(o for o in c.get("/api/organizations").json() if name in o["name"])["id"]
    audits = c.get(f"/api/organizations/{org}/audits").json()
    audits = audits if isinstance(audits, list) else audits["items"]
    return f"/api/organizations/{org}/audits/{audits[0]['id']}"


def call(verb: str, url: str, **body: Any) -> Any:
    r = c.request(verb, url, json={"author": A, **body} if verb not in {"GET", "DELETE"} else None)
    assert r.status_code in (200, 201, 204), (verb, url, r.status_code, r.text[:400])
    return r.json() if r.content else None


def csv_sahel() -> str:
    rows = ["Facture;Date;Montant;BC;BR;Montant BC;Date réception;Date paiement;Fournisseur"]
    for n in range(1, 31):
        amount = 1_000_000 + n * 25_000
        po_amount = amount + (180_000 if n == 7 else 0)  # écart fictif sur F-007
        br = "" if n in (5, 18, 24) else f"BR-{n:03d}"  # bons de réception absents des données (à vérifier : absent ou non communiqué ?)
        rec = f"2024-{(n - 1) % 12 + 1:02d}-04"
        pay = f"2024-{(n - 1) % 12 + 1:02d}-{'02' if n == 12 else '25'}"  # F-012 : paiement avant réception
        rows.append(f"F-{n:03d};2024-{(n - 1) % 12 + 1:02d}-{(n % 20) + 1:02d};{amount};BC-{n:03d};{br};{po_amount};{rec};{pay};Fournisseur {'ABC'[n % 3]}")
    return "\n".join(rows)


def csv_atelier() -> str:
    rows = ["Sortie;Date;Quantité;OF;Autorisé par;Stock avant;Bloqué GPAO"]
    for n in range(1, 26):
        month = 1 + (n - 1) % 12
        of = "" if n in (9, 21) else f"OF-{200 + n}"  # deux sorties sans ordre de fabrication
        qty = 40 + n
        stock = 30 if n == 14 else 500  # sortie 14 supérieure au stock : le blocage aurait dû jouer
        rows.append(f"S-{n:03d};2024-{month:02d}-{(n % 25) + 1:02d};{qty};{of};{'Magasinier' if n % 5 else 'Resp. stocks'};{stock};{'non' if n == 14 else 'oui'}")
    return "\n".join(rows)


def ensure_pop(b: str, title: str, csv: str, mapping: dict[str, str], **f: Any) -> dict[str, Any]:
    ex = next((p for p in call("GET", f"{b}/control/lotc/populations") if p["title"] == title), None)
    if ex:
        return ex  # type: ignore[no-any-return]
    p = call("POST", f"{b}/control/lotc/populations", title=title, source_kind="csv", period_from="2024-01-01", period_to="2024-12-31", unit=f.get("unit", "élément"), declared_count=f.get("declared"), inclusion=f.get("inclusion"),
             limits="Population fictive de démonstration.")  # fmt: skip
    r = call("POST", f"{b}/control/lotc/populations/{p['id']}/import-csv", csv=csv, mapping=mapping)
    print("  population", title, r["population"]["quality"]["count"], "éléments ; constats :", r["population"]["quality"]["flags"])
    return r["population"]  # type: ignore[no-any-return]


def ensure_test(b: str, control_id: str, title: str, pop_id: str, attrs: list[dict[str, Any]], **f: Any) -> dict[str, Any]:
    ex = next((t for t in call("GET", f"{b}/control/lotc/tests") if t["title"] == title), None)
    if ex:
        return ex  # type: ignore[no-any-return]
    t = call("POST", f"{b}/control/lotc/tests", control_id=control_id, title=title, population_id=pop_id, **f)
    for a in attrs:
        call("POST", f"{b}/control/lotc/tests/{t['id']}/attributes", criterion_source="Procédure de l'entité (étape II)", **a)
    return t  # type: ignore[no-any-return]


def confirm_auto(b: str, tid: str) -> None:
    for r in call("GET", f"{b}/control/lotc/tests/{tid}/grid")["rows"]:
        for cell in r["cells"].values():
            if cell.get("auto_state") == "computed" and cell["value"] != "not_tested":
                call("POST", f"{b}/control/lotc/results/{cell['id']}/confirm", note="Confirmé après relecture de la règle et des données.")


def sahel() -> None:
    b = mission("Sahel")
    print("== Sahel")
    ctl = next(x for x in call("GET", f"{b}/control/controls") if x["title"].startswith("Triple rapprochement"))
    k = f"{b}/control/lotc"
    if not call("GET", f"{k}/assessments", control_id=ctl["id"], kind="design"):
        call("POST", f"{k}/assessments", kind="design", control_id=ctl["id"], scope="Cycle achats : paiement des factures fournisseurs", info_examined="Manuel de procédures d'achat v2 ; entretiens du responsable achats et du comptable.",
             criteria=[{"key": "risk_adequacy", "label": "Adéquation entre le contrôle et le risque", "status": "met", "justification": None}, {"key": "responsibilities", "label": "Clarté des responsabilités", "status": "partial", "justification": None},
                       {"key": "frequency", "label": "Fréquence du contrôle", "status": "not_examined", "justification": None}], result="partial",
             conclusion="Le triple rapprochement est de nature à prévenir le paiement de marchandises non réceptionnées, mais la responsabilité du rapprochement diffère selon les interlocuteurs (jugement motivé).")  # fmt: skip
        call("POST", f"{k}/assessments", kind="implementation", control_id=ctl["id"], methods=["observation", "interview"], verified_on="2024-11-15", observed="Une facture observée a été rapprochée du bon de commande seulement ; le bon de réception n'était pas disponible.",
             operations=["Facture F-2024-0912"], limits="Observation ponctuelle d'une seule facture : ne démontre pas le fonctionnement sur l'exercice.", result="not_verified")  # fmt: skip
    pop = ensure_pop(b, "Factures fournisseurs 2024 (fictives)", csv_sahel(), {"ref": "Facture", "date": "Date", "amount": "Montant"}, unit="facture", declared=31, inclusion="Factures fournisseurs de marchandises de l'exercice 2024")  # noqa: E501
    attrs = [
        {"key": "A1", "label": "Bon de commande disponible", "criterion": "Bon de commande référencé", "check_type": "presence", "rule": {"type": "presence", "field": "BC"}},
        {"key": "A2", "label": "Bon de réception disponible", "criterion": "Bon de réception référencé", "check_type": "presence", "rule": {"type": "presence", "field": "BR"}},
        {"key": "A3", "label": "Concordance facture / bon de commande", "criterion": "Montants égaux", "check_type": "amount_compare", "rule": {"type": "amount_match", "left": "amount", "right": "Montant BC", "tolerance": "0"}},
        {"key": "A4", "label": "Réception avant paiement", "criterion": "Date de réception ≤ date de paiement", "check_type": "date_compare", "rule": {"type": "date_order", "earlier": "Date réception", "later": "Date paiement"}},
        {"key": "A5", "label": "Preuve de réalisation du rapprochement", "criterion": "Visa ou pointage sur la facture", "check_type": "inspection", "mandatory": True},
    ]
    t = ensure_test(b, ctl["id"], "Triple rapprochement avant paiement — exercice 2024", pop["id"], attrs, objective="Tout paiement fournisseur correspond à une réception constatée", assertions=["occurrence", "completeness"],
                    method_justification="Population de 30 factures : tirage aléatoire reproductible pour obtenir une sélection non orientée.", size_justification="Douze factures, soit un peu plus du tiers de la population, compte tenu de la fréquence quotidienne du contrôle (choix de l'auditeur).",
                    scope="Factures fournisseurs de marchandises", owner="Auditeur (qualification lot C)", due_date="2025-02-28")  # fmt: skip
    if t["work_state"] in FROZEN:
        print("  test déjà soumis à revue : inchangé")
        return
    if not t["sample"]:
        call("POST", f"{k}/tests/{t['id']}/sample", method="random", params={"size": 12, "seed": "SAHEL-2024-TRIPLE"}, note="Tirage préparé par l'auditeur")
        print("  échantillon arrêté (aléatoire, graine SAHEL-2024-TRIPLE)")
    print("  règles déterministes :", call("POST", f"{k}/tests/{t['id']}/auto"))
    confirm_auto(b, t["id"])
    call("PUT", f"{k}/tests/{t['id']}/coverage", intervals=[{"from": "2024-01-01", "to": "2024-09-30", "basis": "factures de janvier à septembre"}], intermediate_date="2024-09-30", followup_work="Compléter octobre à décembre à la date de clôture.")
    print("  statistiques :", {k2: v for k2, v in call("GET", f"{k}/tests/{t['id']}")["stats"].items() if k2 in {"selected", "examined", "exception_results", "unconcluded_results"}})


def atelier() -> None:
    b = mission("Atelier")
    print("== Atelier")
    controls = {x["title"]: x for x in call("GET", f"{b}/control/controls")}
    manual = next(v for t, v in controls.items() if t.startswith("Sortie de matières uniquement"))
    auto = next(v for t, v in controls.items() if "GPAO" in t)
    k = f"{b}/control/lotc"
    if not call("GET", f"{k}/assessments", control_id=auto["id"], kind="design"):
        call("POST", f"{k}/assessments", kind="design", control_id=auto["id"], info_examined="Entretien du responsable stocks ; fiche système GPAO (étape II).", systems=["GPAO Stockflow (fictif)"],
             criteria=[{"key": "it_dependency", "label": "Dépendance à un système informatique", "status": "partial", "justification": None}],
             conclusion="Le blocage automatique est conçu pour empêcher une sortie supérieure au stock, sous réserve de l'appréciation informatique (lot E) : le paramétrage n'est pas examiné ici.", result="inconclusive")  # fmt: skip
    pop = ensure_pop(b, "Sorties de matières 2024 (fictives)", csv_atelier(), {"ref": "Sortie", "date": "Date"}, unit="sortie", declared=25, inclusion="Sorties de matières du magasin de matières premières")
    attrs = [
        {"key": "S1", "label": "Ordre de fabrication référencé", "criterion": "Sortie rattachée à un OF", "check_type": "presence", "rule": {"type": "presence", "field": "OF"}},
        {"key": "S2", "label": "Sortie autorisée par une personne habilitée", "criterion": "Autorisation par le responsable des stocks au-delà du seuil", "check_type": "validation", "mandatory": True},
        {"key": "S3", "label": "Quantité disponible en stock", "criterion": "Quantité sortie ≤ stock avant", "check_type": "amount_compare", "rule": {"type": "numeric_compare", "left": "Quantité", "op": "lte", "right": "Stock avant"}},
        {"key": "S4", "label": "Blocage GPAO déclenché si stock insuffisant", "criterion": "Indicateur de blocage = oui", "check_type": "field", "rule": {"type": "const_equals", "field": "Bloqué GPAO", "value": "oui"}},
    ]
    t = ensure_test(b, manual["id"], "Sorties de matières sur ordre de fabrication — janvier à juin", pop["id"], attrs, objective="Toute sortie de matières correspond à un ordre de fabrication", assertions=["occurrence", "completeness"],
                    method_justification="Population de 25 sorties : sélection exhaustive justifiée par son effectif réduit.", size_justification="Toutes les sorties sont examinées (effectif réduit).",
                    period_from="2024-01-01", period_to="2024-06-30", scope="Magasin de matières premières, premier semestre")  # fmt: skip
    if not t["sample"]:
        call("POST", f"{k}/tests/{t['id']}/sample", method="exhaustive", params={})
    print("  règles déterministes :", call("POST", f"{k}/tests/{t['id']}/auto"))
    confirm_auto(b, t["id"])
    call("PUT", f"{k}/tests/{t['id']}/coverage", intervals=[{"from": "2024-01-01", "to": "2024-06-30"}])
    # modification du contrôle en cours d'exercice : nouvelle version ; l'ancien test reste consultable et signalé
    if auto["version"] == 1:
        call("PATCH", f"{b}/control/controls/{auto['id']}", frequency="À chaque sortie", frequency_basis="declared", reason="Paramétrage du blocage modifié en juillet (déclaré, à inspecter).")
    print("  contrôle GPAO version courante :", call("GET", f"{b}/control/controls/{auto['id']}")["version"])
    # second test : contrôle automatique GPAO, version courante, second semestre (période distincte) ; dépendance informatique visible
    cur = call("GET", f"{b}/control/controls/{auto['id']}")
    attrs2 = [
        {"key": "G1", "label": "Blocage GPAO déclenché lorsque le stock est insuffisant", "criterion": "Indicateur de blocage = oui", "check_type": "field", "rule": {"type": "const_equals", "field": "Bloqué GPAO", "value": "oui"}},
        {"key": "G2", "label": "Quantité sortie ≤ stock disponible", "criterion": "Quantité sortie inférieure ou égale au stock avant", "check_type": "amount_compare", "rule": {"type": "numeric_compare", "left": "Quantité", "op": "lte", "right": "Stock avant"}},
        {"key": "G3", "label": "Paramétrage du blocage inspecté", "criterion": "Capture du paramétrage en vigueur à la date de la sortie", "check_type": "inspection", "mandatory": True},
    ]
    t2 = ensure_test(b, auto["id"], "Blocage automatique GPAO — second semestre (version courante du contrôle)", pop["id"], attrs2, objective="Aucune sortie supérieure au stock n'est possible", assertions=["existence", "completeness"],
                     method_justification="Sélection ciblée des sorties du second semestre, période suivant la modification du paramétrage déclarée en juillet : population examinée sans prétention de représentativité.",
                     size_justification="Toutes les sorties du second semestre sont retenues (effectif réduit) ; aucune extrapolation.", period_from="2024-07-01", period_to="2024-12-31", scope="Magasin de matières premières, second semestre")  # fmt: skip
    if not t2["sample"]:
        call("POST", f"{k}/tests/{t2['id']}/sample", method="targeted", params={"criteria": [{"field": "date", "op": "between", "value": ["2024-07-01", "2024-12-31"]}]}, reason="Période suivant la modification du paramétrage du blocage.")
    print("  second test, règles :", call("POST", f"{k}/tests/{t2['id']}/auto"), "version testée :", t2["control_version"], "/ courante :", cur["version"])
    confirm_auto(b, t2["id"])
    g3 = next(x for x in call("GET", f"{k}/tests/{t2['id']}")["attributes"] if x["key"] == "G3")
    grid = call("GET", f"{k}/tests/{t2['id']}/grid")
    for r in grid["rows"][:3]:
        cell = r["cells"][g3["id"]]
        if cell["value"] == "not_tested":
            call("PUT", f"{k}/tests/{t2['id']}/results", item_ref=r["ref"], item_seq=r["seq"], attribute_id=g3["id"], value="cannot_test", absence_kind="inaccessible", explanation="Accès au paramétrage GPAO non fourni : appréciation informatique à réaliser (lot E).")
    call("PUT", f"{k}/tests/{t2['id']}/coverage", intervals=[{"from": "2024-07-01", "to": "2024-12-31", "basis": "sorties du second semestre"}])
    call("POST", f"{k}/risk-proposals", risk_id=auto["risk_ids"][0], proposed_level="moderate", justification="Conception partiellement appréciée et fonctionnement non conclu : niveau prudent proposé pour examen en planification.",
         control_ids=[auto["id"]], limits="Aucun test conclu à ce jour.", planning_impact="À examiner lors de la révision de la planification.") if auto["risk_ids"] and not call("GET", f"{k}/risk-proposals") else None


sahel()
atelier()
