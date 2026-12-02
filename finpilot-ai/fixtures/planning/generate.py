"""Génère le dossier SYNTHÉTIQUE « Négoce Sahel Distribution (FICTIF) » pour qualifier le module de planification.

Entreprise commerciale FICTIVE, devise FCFA (XOF), référentiel SYSCOHADA, exercice N = 2024, N-1 = 2023.
La balance N est CALCULÉE à partir de la balance N-1 et du journal (aucune valeur ajustée pour satisfaire un test) ;
le journal est équilibré pièce par pièce. Des particularités réalistes sont plantées (voir presentation_entreprise_fictive.md).
Usage (WSL) :  python fixtures/planning/generate.py
"""

import calendar
import csv
import json
import random
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent
rng = random.Random(20241231)

# ---- balance N-1 (avant clôture : comptes de gestion présents) : (compte, libellé, débit, crédit) ----
N1 = [
    ("101000", "Capital social", 0, 100_000_000), ("111000", "Réserve légale", 0, 10_000_000),
    ("121000", "Report à nouveau créditeur", 0, 75_000_000), ("162000", "Emprunts auprès des établissements de crédit", 0, 30_000_000),
    ("241000", "Matériel et outillage", 60_000_000, 0), ("284100", "Amortissements du matériel", 0, 25_000_000),
    ("311000", "Marchandises", 95_000_000, 0), ("401000", "Fournisseurs", 0, 80_000_000),
    ("411000", "Clients", 140_000_000, 0), ("421000", "Personnel, rémunérations dues", 0, 6_000_000),
    ("431000", "Sécurité sociale", 0, 7_000_000), ("441000", "État, impôts et taxes", 0, 9_000_000),
    ("521000", "Banques", 63_000_000, 0), ("571000", "Caisse", 2_000_000, 0),
    ("601000", "Achats de marchandises", 430_000_000, 0), ("622000", "Locations", 24_000_000, 0),
    ("624000", "Transports", 18_000_000, 0), ("641000", "Impôts et taxes", 15_000_000, 0),
    ("661000", "Rémunérations du personnel", 80_000_000, 0), ("681000", "Dotations aux amortissements", 15_000_000, 0),
    ("701000", "Ventes de marchandises", 0, 600_000_000),
]
LABEL = {a: l for a, l, _, _ in N1}
LABEL.update({"603000": "Variation des stocks de marchandises", "664000": "Charges sociales", "671000": "Intérêts des emprunts",
              "658000": "Charges diverses", "471000": "Comptes d'attente", "443100": "TVA facturée"})

lines: list[tuple[str, date, str, int, int, str]] = []  # (pièce, date, compte, débit, crédit, libellé)
seq: dict[str, int] = defaultdict(int)


def workday(y: int, m: int) -> date:
    while True:
        d = date(y, m, rng.randint(1, calendar.monthrange(y, m)[1]))
        if d.weekday() < 5:
            return d


def post(prefix: str, d: date, entries: list[tuple[str, int, int]], desc: str) -> None:
    seq[prefix] += 1
    pid = f"{prefix}-2024-{seq[prefix]:04d}"
    assert sum(x[1] for x in entries) == sum(x[2] for x in entries), (pid, entries)
    for acc, db, cr in entries:
        lines.append((pid, d, acc, db, cr, desc))


def split(total: int, n: int, low: float = 0.4) -> list[int]:
    w = [rng.uniform(low, 1.6) for _ in range(n)]
    parts = [int(total * x / sum(w)) for x in w]
    parts[-1] += total - sum(parts)
    return parts


MONTH_W = [0.065, 0.07, 0.075, 0.075, 0.08, 0.08, 0.085, 0.085, 0.09, 0.095, 0.09, 0.11]
SALES_ORD, PURCH, RECEIPTS, SUPPLIER_PAID = 815_000_000, 750_000_000, 990_000_000, 735_000_000
CLIENTS = ["Distribution Ouest", "Grossiste Kita", "Maison Sylla", "Boutiques Reunies", "Supermarche Plateau", "Cooperative Sahel"]
SUPPLIERS = ["Alpha Import", "Beta Logistique", "Gamma Agro", "Delta Emballages", "Epsilon Trading"]

sales_m = [int(SALES_ORD * w / sum(MONTH_W)) for w in MONTH_W]
sales_m[-1] += SALES_ORD - sum(sales_m)
for m in range(1, 13):
    for amt in split(sales_m[m - 1], rng.randint(7, 10)):
        post("VT", workday(2024, m), [("411000", amt, 0), ("701000", 0, amt)], f"Vente {rng.choice(CLIENTS)}")
rec_m = [int(RECEIPTS * w / sum(MONTH_W)) for w in MONTH_W]
rec_m[-1] += RECEIPTS - sum(rec_m)
for m in range(1, 13):
    for amt in split(rec_m[m - 1], rng.randint(6, 9)):
        post("BQ", workday(2024, m), [("521000", amt, 0), ("411000", 0, amt)], f"Encaissement {rng.choice(CLIENTS)}")
pur_m = [int(PURCH * w / sum(MONTH_W)) for w in MONTH_W]
pur_m[-1] += PURCH - sum(pur_m)
for m in range(1, 13):
    for amt in split(pur_m[m - 1], rng.randint(5, 8)):
        post("AC", workday(2024, m), [("601000", amt, 0), ("401000", 0, amt)], f"Achat {rng.choice(SUPPLIERS)}")
pay_m = [int(SUPPLIER_PAID * w / sum(MONTH_W)) for w in MONTH_W]
pay_m[-1] += SUPPLIER_PAID - sum(pay_m)
for m in range(1, 13):
    for amt in split(pay_m[m - 1], rng.randint(4, 6)):
        post("BQ", workday(2024, m), [("401000", amt, 0), ("521000", 0, amt)], f"Règlement fournisseur {rng.choice(SUPPLIERS)}")

# paie, charges sociales, loyers, transport
for m in range(1, 13):
    last = max(d for d in (date(2024, m, x) for x in range(1, calendar.monthrange(2024, m)[1] + 1)) if d.weekday() < 5)
    post("PA", last, [("661000", 8_750_000, 0), ("421000", 0, 8_750_000)], f"Salaires {calendar.month_name[m]}")
    post("PA", last, [("664000", 1_575_000, 0), ("431000", 0, 1_575_000)], f"Charges sociales {calendar.month_name[m]}")
    if m < 12:  # décembre non réglé à la clôture : dette de paie au 31/12
        post("BQ", last, [("421000", 8_750_000, 0), ("521000", 0, 8_750_000)], f"Paiement salaires {calendar.month_name[m]}")
    post("BQ", workday(2024, m), [("622000", 2_200_000, 0), ("521000", 0, 2_200_000)], "Loyer entrepôt")
    t = rng.randint(1_400_000, 2_300_000)
    post("BQ", workday(2024, m), [("624000", t, 0), ("521000", 0, t)], "Transport marchandises")
post("BQ", date(2024, 1, 10), [("421000", 6_000_000, 0), ("521000", 0, 6_000_000)], "Paiement salaires décembre N-1")
for d, amt in ((date(2024, 1, 15), 7_000_000), (date(2024, 4, 15), 4_725_000), (date(2024, 7, 15), 4_725_000),
               (date(2024, 10, 15), 4_725_000), (date(2024, 12, 16), 3_150_000)):
    post("BQ", d, [("431000", amt, 0), ("521000", 0, amt)], "Règlement cotisations sociales")
for d, amt in ((date(2024, 1, 31), 9_000_000), (date(2024, 4, 30), 4_000_000), (date(2024, 7, 31), 4_000_000),
               (date(2024, 10, 31), 4_000_000)):
    post("BQ", d, [("441000", amt, 0), ("521000", 0, amt)], "Règlement impôts et taxes")
post("OD", date(2024, 12, 31), [("641000", 16_000_000, 0), ("441000", 0, 16_000_000)], "Impôts et taxes de l'exercice")
for q, d in enumerate((date(2024, 3, 29), date(2024, 6, 28), date(2024, 9, 30), date(2024, 12, 31)), 1):
    post("BQ", d, [("162000", 5_000_000, 0), ("671000", 600_000, 0), ("521000", 0, 5_600_000)], f"Échéance emprunt T{q}")
post("OD", date(2024, 12, 31), [("681000", 18_000_000, 0), ("284100", 0, 18_000_000)], "Dotation aux amortissements")
post("OD", date(2024, 12, 31), [("311000", 35_000_000, 0), ("603000", 0, 35_000_000)], "Variation de stocks selon inventaire")
# acquisition d'immobilisation en décembre, sans dotation au prorata
post("BQ", date(2024, 12, 20), [("241000", 45_000_000, 0), ("521000", 0, 45_000_000)], "Acquisition camion de livraison")

# ---- particularités plantées (à investiguer, non qualifiées par le logiciel) ----
for d, amt, ref in ((date(2024, 12, 27), 50_000_000, "FA-9001"), (date(2024, 12, 28), 40_000_000, "FA-9002"),
                    (date(2024, 12, 30), 55_000_000, "FA-9003")):  # ventes de fin d'année, montants ronds
    post("VT", d, [("411000", amt, 0), ("701000", 0, amt)], f"Vente Client Z facture {ref}")
post("VT", date(2025, 1, 3), [("701000", 50_000_000, 0), ("411000", 0, 50_000_000)], "Avoir Client Z FA-9001")  # contre-passation
post("VT", date(2025, 1, 6), [("701000", 40_000_000, 0), ("411000", 0, 40_000_000)], "Avoir Client Z FA-9002")
dup = [("401000", 12_500_000, 0), ("521000", 0, 12_500_000)]
post("BQ", date(2024, 8, 14), dup, "Règlement fournisseur Alpha Import facture 2231")
post("BQ", date(2024, 8, 14), dup, "Règlement fournisseur Alpha Import facture 2231")  # doublon potentiel
post("OD", date(2024, 11, 17), [("658000", 12_000_000, 0), ("521000", 0, 12_000_000)], "Régularisation diverse")  # dimanche
post("OD", date(2024, 10, 31), [("471000", 18_000_000, 0), ("521000", 0, 18_000_000)], "")  # compte d'attente, sans libellé
post("BQ", date(2024, 9, 12), [("622000", 4_950_000, 0), ("521000", 0, 4_950_000)], "Loyer supplémentaire")
post("BQ", date(2024, 9, 26), [("624000", 4_950_000, 0), ("521000", 0, 4_950_000)], "Transport exceptionnel")
# numérotation : une pièce de vente manquante
lines[:] = [x for x in lines if x[0] != "VT-2024-0050"]

lines.sort(key=lambda x: (x[1], x[0]))
yr = [x for x in lines if x[1] <= date(2024, 12, 31)]
mv: dict[str, list[int]] = defaultdict(lambda: [0, 0])
for _, _, acc, d, c, _ in yr:
    mv[acc][0] += d
    mv[acc][1] += c

with open(OUT / "journal_2024.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["entry_id", "entry_date", "account_code", "debit", "credit", "currency", "description"])
    for pid, d, acc, db, cr, desc in lines:
        w.writerow([pid, d.isoformat(), acc, db or "", cr or "", "XOF", desc])

HEAD = ["Compte", "Libellé", "Débit ouverture", "Crédit ouverture", "Mouvement débit", "Mouvement crédit",
        "Solde débiteur", "Solde créditeur", "Période", "Devise"]


def write_bal(name: str, period: str, rows: list[tuple[str, str, int, int, int, int, int, int]]) -> None:
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(HEAD)
        for a, l, od, oc, md, mc, cd, cc in rows:
            w.writerow([a, l, od, oc, md, mc, cd, cc, period, "XOF"])


# N-1 : seuls les soldes de clôture sont fournis (ouverture et mouvements non renseignés par le client)
write_bal("balance_n1_2023.csv", "2023-12", [(a, l, 0, 0, 0, 0, d, c) for a, l, d, c in N1])
# N : ouverture = clôture N-1 (classes 1 à 5) ; le résultat N-1 (18 000 000) est affecté au report à nouveau
open_bal: dict[str, int] = {}
for a, _, d, c in N1:
    if a[0] in "12345":
        open_bal[a] = d - c
open_bal["121000"] -= 18_000_000  # affectation du résultat de l'exercice précédent (crédit)
accounts = sorted(set(open_bal) | set(mv))
rows_n = []
for a in accounts:
    o = open_bal.get(a, 0)
    od, oc = (o, 0) if o >= 0 else (0, -o)
    md, mc = mv.get(a, [0, 0])
    cl = o + md - mc
    cd, cc = (cl, 0) if cl >= 0 else (0, -cl)
    rows_n.append((a, LABEL.get(a, a), od, oc, md, mc, cd, cc))
assert sum(r[6] for r in rows_n) == sum(r[7] for r in rows_n), "balance N déséquilibrée"
write_bal("balance_n_2024.csv", "2024-12", rows_n)

print("Journal :", len(lines), "lignes ;", len({x[0] for x in lines}), "pièces ;", sum(1 for x in lines if x[1] > date(2024, 12, 31)), "après clôture")
for a, l, od, oc, md, mc, cd, cc in rows_n:
    if a in {"701000", "411000", "521000", "401000", "311000", "471000", "421000"}:
        print(f"  {a} {l[:28]:28} N={cd - cc:>15,}")
rev = sum(r[7] - r[6] for r in rows_n if r[0].startswith("7"))
exp = sum(r[6] - r[7] for r in rows_n if r[0].startswith("6"))
print(f"Produits {rev:,} ; charges {exp:,} ; résultat {rev - exp:,}")

(OUT / "equipe_fictive.json").write_text(json.dumps([
    {"name": "Amadou Diallo (fictif)", "function": "Associé", "experience": "expert", "role": "partner",
     "skills": ["supervision", "ventes", "trésorerie"], "hours_per_day": "6", "unavailability": []},
    {"name": "Fatou Traoré (fictive)", "function": "Auditrice senior", "experience": "senior", "role": "senior",
     "skills": ["ventes", "stocks", "immobilisations", "achats"],
     "unavailability": [{"from": "2025-02-17", "to": "2025-02-19", "reason": "formation (fictif)"}]},
    {"name": "Koffi Mensah (fictif)", "function": "Auditeur junior", "experience": "junior", "role": "junior",
     "skills": ["achats", "trésorerie"], "unavailability": []},
    {"name": "Aïcha Bamba (fictive)", "function": "Auditrice junior", "experience": "unknown", "role": "junior",
     "skills": [], "hours_per_day": "7",
     "unavailability": [{"from": "2025-02-03", "to": "2025-02-07", "reason": "autre mission (fictif)"}]},
], ensure_ascii=False, indent=2), encoding="utf-8")

try:  # lettre de mission fictive (PDF) : reportlab disponible dans l'environnement du backend
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(OUT / "lettre_de_mission_fictive.pdf"), pagesize=A4)
    y = 780
    for t in ["LETTRE DE MISSION (DOCUMENT FICTIF - JEU D'ESSAI)", "",
              "Destinataire : Négoce Sahel Distribution SARL (entreprise fictive)", "Objet : audit des états financiers de l'exercice clos le 31/12/2024",
              "Référentiel comptable : SYSCOHADA (à confirmer)", "Honoraires : fictifs. Date de remise des travaux : 30/04/2025.",
              "", "Ce document n'a aucune valeur contractuelle ; il sert uniquement à tester un logiciel."]:
        c.drawString(60, y, t)
        y -= 20
    c.save()
except ImportError:  # pragma: no cover
    print("reportlab absent : lettre de mission PDF non générée")
