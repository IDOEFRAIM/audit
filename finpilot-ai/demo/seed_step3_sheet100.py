"""Qualification FICTIVE : feuille de test MODIFIABLE de 100 operations (dossier Sahel Negoce Distribution, donnees entierement fictives).
PARCOURS PILOTE PAR SCRIPT (API). Refuse tout serveur hors demonstration. Idempotent. Ne touche PAS aux feuilles historiques (deja revues).
Usage (WSL) :  ~/.venvs/finpilot/bin/python demo/seed_step3_sheet100.py

Contenu : 100 factures fictives, 8 attributs (6 regles deterministes + 2 verifications manuelles), des resultats calcules laisses
a confirmer, des exceptions, des cas non applicables, des elements impossibles a tester, des resultats incomplets et trois pieces
justificatives accessibles. Aucune conclusion n'est posee ; la feuille n'est PAS soumise a revue (elle reste modifiable)."""

import io
import os
import sys
from typing import Any

import httpx

c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=180)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A = "Auditeur (qualification feuille 100)"
SUFFIX = os.environ.get("SHEET_SUFFIX", "")  # ex. SHEET_SUFFIX=B pour créer une copie supplémentaire modifiable
TITLE = "Triple rapprochement — feuille de qualification (100 opérations)" + (f" — copie {SUFFIX}" if SUFFIX else "")


def call(verb: str, url: str, **body: Any) -> Any:
    r = c.request(verb, url, json={"author": A, **body} if verb not in {"GET", "DELETE"} else None)
    assert r.status_code in (200, 201, 204), (verb, url, r.status_code, r.text[:400])
    return r.json() if r.content else None


def csv100() -> str:
    rows = ["Facture;Date;Montant;BC;BR;Montant BC;Date réception;Date paiement;Fournisseur;Visa;Autorisation"]
    for n in range(1, 101):
        month = (n - 1) % 12 + 1
        amount = 800_000 + n * 11_000
        po = amount + (150_000 if n % 13 == 7 else 0)
        br = "" if n % 17 == 5 else f"BR-{n:03d}"
        rec = f"2024-{month:02d}-05"
        pay = f"2024-{month:02d}-{'03' if n % 19 == 12 else '26'}"
        visa = "" if n % 23 == 9 else "OK"
        auth = "" if n % 29 == 14 else "DAF"
        rows.append(f"F-{n:03d};2024-{month:02d}-{(n % 20) + 1:02d};{amount};BC-{n:03d};{br};{po};{rec};{pay};Fournisseur {'ABCD'[n % 4]};{visa};{auth}")
    return "\n".join(rows)


def pdf(lines: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    cv = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for ln in lines:
        cv.drawString(50, y, ln.encode("latin-1", "replace").decode("latin-1"))
        y -= 18
    cv.save()
    return buf.getvalue()


def main() -> None:
    org = next(o for o in c.get("/api/organizations").json() if "Sahel" in o["name"])["id"]
    audits = c.get(f"/api/organizations/{org}/audits").json()
    audits = audits if isinstance(audits, list) else audits["items"]
    b = f"/api/organizations/{org}/audits/{audits[0]['id']}"
    k = f"{b}/control/lotc"
    ctl = next(x for x in call("GET", f"{b}/control/controls") if x["title"].startswith("Triple rapprochement"))
    if any(t["title"] == TITLE for t in call("GET", f"{k}/tests")):
        print("feuille déjà créée : inchangée")
        return
    pop = call("POST", f"{k}/populations", title="Factures fournisseurs 2024 — qualification (100, fictives)" + (f" {SUFFIX}" if SUFFIX else ""), source_kind="csv", period_from="2024-01-01", period_to="2024-12-31", unit="facture",
               declared_count=100, inclusion="Factures fournisseurs de marchandises de l'exercice 2024 (données fictives).", limits="Population fictive de démonstration.")
    pop = call("POST", f"{k}/populations/{pop['id']}/import-csv", csv=csv100(), mapping={"ref": "Facture", "date": "Date", "amount": "Montant"})["population"]
    attrs = [
        ("A1", "Bon de commande", "Bon de commande référencé", "presence", {"type": "presence", "field": "BC"}),
        ("A2", "Bon de réception", "Bon de réception référencé", "presence", {"type": "presence", "field": "BR"}),
        ("A3", "Montants concordants", "Montant facture = montant du bon de commande", "amount_compare", {"type": "amount_match", "left": "amount", "right": "Montant BC", "tolerance": "0"}),
        ("A4", "Réception avant paiement", "Date de réception ≤ date de paiement", "date_compare", {"type": "date_order", "earlier": "Date réception", "later": "Date paiement"}),
        ("A5", "Visa du comptable", "Visa présent sur la facture", "presence", {"type": "presence", "field": "Visa"}),
        ("A6", "Autorisation de paiement", "Autorisation du DAF référencée", "presence", {"type": "presence", "field": "Autorisation"}),
        ("A7", "Pièce archivée", "Les trois pièces sont archivées ensemble", "inspection", None),
        ("A8", "Délai de paiement", "Paiement dans le délai convenu avec le fournisseur", "inspection", None),
    ]
    t = call("POST", f"{k}/tests", control_id=ctl["id"], title=TITLE, population_id=pop["id"], objective="Tout paiement fournisseur correspond à une réception constatée (feuille de qualification)",
             assertions=["occurrence", "completeness"], method_justification="Population de 100 factures fictives : examen exhaustif justifié par la finalité de qualification de l'interface.",
             size_justification="Toutes les factures sont examinées (jeu de qualification).", scope="Factures fournisseurs de marchandises", owner=A, period_from="2024-01-01", period_to="2024-12-31")
    ids = {}
    for key, label, crit, ctype, rule in attrs:
        a = call("POST", f"{k}/tests/{t['id']}/attributes", key=key, label=label, criterion=crit, check_type=ctype, criterion_source="Procédure de l'entité (étape II)", **({"rule": rule} if rule else {"mandatory": True}))
        ids[key] = a["id"]
    call("POST", f"{k}/tests/{t['id']}/sample", method="exhaustive", params={}, note="Examen exhaustif des 100 factures")
    print("règles déterministes :", call("POST", f"{k}/tests/{t['id']}/auto"))
    grid = call("GET", f"{k}/tests/{t['id']}/grid")
    for r in grid["rows"][:10]:  # quelques résultats calculés confirmés après relecture ; les autres restent « à confirmer »
        for cell in r["cells"].values():
            if cell.get("auto_state") == "computed" and cell["value"] != "not_tested":
                call("POST", f"{k}/results/{cell['id']}/confirm", note="Confirmé après relecture de la règle et des données.")
    # pièces justificatives accessibles (entièrement fictives)
    evid = {}
    for n in (7, 13, 27):
        name = f"fiche_rapprochement_F-{n:03d}_fictive{SUFFIX}.pdf"
        d = c.post(f"/api/organizations/{org}/documents", files={"file": (name, pdf(["FICHE DE RAPPROCHEMENT — DOCUMENT FICTIF DE DEMONSTRATION", f"Facture fournisseur F-{n:03d} — société fictive", "Bon de commande, bon de réception et paiement rapprochés par l'auditeur (fictif)."]), "application/pdf")}, data={"doc_type": "other", "uploaded_by": A})
        assert d.status_code in (200, 201), d.text[:200]
        evid[n] = call("POST", f"{b}/knowledge/evidence", source_type="accounting_document", title=f"Fiche de rapprochement F-{n:03d} (pièce fictive){(' ' + SUFFIX) if SUFFIX else ''}", document_id=d.json()["id"], description="Pièce fictive de qualification.")["id"]
    refs = [r["ref"] for r in grid["rows"]]
    for i, ref in enumerate(refs[:30], start=1):  # A7 saisi sur les 30 premières ; A8 sur les 15 premières ; le reste reste « non testé » (feuille incomplète)
        ev = [evid[i]] if i in evid else []
        if i <= 20:
            call("PUT", f"{k}/tests/{t['id']}/results", item_ref=ref, attribute_id=ids["A7"], value="conforms", **({"evidence_ids": ev} if ev else {}))
        elif i <= 23:
            call("PUT", f"{k}/tests/{t['id']}/results", item_ref=ref, attribute_id=ids["A7"], value="na", explanation="Facture d'avoir : pas de pièce de réception attendue.")
        elif i <= 26:
            call("PUT", f"{k}/tests/{t['id']}/results", item_ref=ref, attribute_id=ids["A7"], value="cannot_test", absence_kind="not_provided", explanation="Dossier d'archivage non communiqué par le magasin.")
        elif i == 27:
            call("PUT", f"{k}/tests/{t['id']}/results", item_ref=ref, attribute_id=ids["A7"], value="exception", absence_kind="absent", expected_value="Trois pièces archivées ensemble", observed_value="Bon de réception archivé séparément", explanation="Pièces dispersées entre deux classeurs.", evidence_ids=ev)
        if i <= 15:
            call("PUT", f"{k}/tests/{t['id']}/results", item_ref=ref, attribute_id=ids["A8"], value="conforms")
    st = call("GET", f"{k}/tests/{t['id']}")["stats"]
    print("statistiques :", {x: st.get(x) for x in ("selected", "examined", "exception_results", "na_results", "unconcluded_results")})
    print("feuille modifiable créée :", t["id"])


if __name__ == "__main__":
    main()
