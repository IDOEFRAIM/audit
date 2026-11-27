"""Jeux de démonstration du pilote (SYNTHÉTIQUES, fictifs) et résultats attendus.

Les attendus sont calculés ICI, avec la bibliothèque standard (csv/Decimal), sans importer le moteur de
FinPilot ni le LLM : ils servent de référence indépendante.
  Convention : produits = Σ(crédit − débit) des comptes 7* ; charges = Σ(débit − crédit) des comptes 6*.
Usage : python pilot/datasets.py   -> écrit fixtures/pilot/*.xlsx et fixtures/pilot/expected.json
"""

import csv
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "fixtures" / "evaluation"
OUT = ROOT / "fixtures" / "pilot"
HEADER = ["Pièce", "Date", "Compte", "Libellé compte", "Débit", "Crédit", "Devise"]
D = Decimal
Row = tuple[str, str, str, str, Decimal, Decimal]

# (pièce, date, compte, libellé, montant, nature) : nature "c" charge (débit) / "p" produit (crédit)
B_LINES = [
    ("V01", "2024-01-08", "706000", "Prestations de services", 3000000, "p"),
    ("S01", "2024-01-25", "661000", "Salaires", 1200000, "c"),
    ("L01", "2024-01-05", "622000", "Loyers", 400000, "c"),
    ("T01", "2024-01-15", "628000", "Télécommunications", 90000, "c"),
    ("V02", "2024-02-08", "706000", "Prestations de services", 3300000, "p"),
    ("S02", "2024-02-25", "661000", "Salaires", 1200000, "c"),
    ("L02", "2024-02-05", "622000", "Loyers", 400000, "c"),
    ("T02", "2024-02-15", "628000", "Télécommunications", 95000, "c"),
    ("D02", "2024-02-20", "624000", "Transports", 350000, "c"),
    ("V03", "2024-03-08", "706000", "Prestations de services", 3900000, "p"),
    ("L03", "2024-03-05", "622000", "Loyers", 400000, "c"),
    ("T03", "2024-03-15", "628000", "Télécommunications", 100000, "c"),
    ("DUP", "2024-03-18", "628000", "Télécommunications", 100000, "c"),
    ("DUP", "2024-03-18", "628000", "Télécommunications", 100000, "c"),  # doublon volontaire
]
# pièce déséquilibrée volontaire (février) : débit 120 000 contre crédit 100 000
B_UNBALANCED: list[Row] = [
    ("ERR1", "2024-02-18", "625000", "Entretien", D(120000), D(0)),
    ("ERR1", "2024-02-18", "521000", "Banque", D(0), D(100000)),
]


def b_rows() -> list[Row]:
    rows: list[Row] = []
    for piece, day, acc, label, amt, nature in B_LINES:
        a = D(amt)
        if nature == "c":
            rows += [(piece, day, acc, label, a, D(0)), (piece, day, "521000", "Banque", D(0), a)]
        else:
            rows += [(piece, day, "521000", "Banque", a, D(0)), (piece, day, acc, label, D(0), a)]
    return rows + B_UNBALANCED


def write_b_xlsx(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Journal"
    ws.append(HEADER)
    for piece, day, acc, label, deb, cred in b_rows():
        ws.append([piece, day, acc, label, float(deb) if deb else None, float(cred) if cred else None, "XOF"])
    wb.save(path)


def aggregate(rows: list[Row]) -> dict[str, Any]:
    rev: dict[str, Decimal] = defaultdict(D)
    exp: dict[str, Decimal] = defaultdict(D)
    acc: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(D))
    pieces: dict[str, Decimal] = defaultdict(D)
    for piece, day, a, _label, deb, cred in rows:
        m = day[:7]
        pieces[piece + "|" + m] += deb - cred
        if a.startswith("7"):
            rev[m] += cred - deb
        elif a.startswith("6"):
            exp[m] += deb - cred
            acc[m][a] += deb - cred
    out: dict[str, Any] = {}
    for m in sorted(set(rev) | set(exp)):
        out[m] = {"revenue": str(rev[m]), "expenses": str(exp[m]), "result": str(rev[m] - exp[m]),
                  "expense_by_account": {k: str(v) for k, v in sorted(acc[m].items())}}
    out["_unbalanced_pieces"] = sorted(k.split("|")[0] for k, v in pieces.items() if v != 0)
    return out


def read_csv_rows(path: Path) -> list[Row]:
    with path.open(encoding="utf-8", newline="") as f:
        return [(r["entry_id"], r["entry_date"], r["account_code"], r["account_label"],
                 D(r["debit"] or 0), D(r["credit"] or 0)) for r in csv.DictReader(f)]


def change(agg: dict[str, Any], a: str, b: str, key: str) -> dict[str, Any]:
    va, vb = D(agg[a][key]), D(agg[b][key])
    accs = set(agg[a]["expense_by_account"]) | set(agg[b]["expense_by_account"])
    contrib = {acc: str(D(agg[b]["expense_by_account"].get(acc, "0")) - D(agg[a]["expense_by_account"].get(acc, "0")))
               for acc in sorted(accs)}
    return {"from": str(va), "to": str(vb), "change": str(vb - va),
            "change_pct": str((vb - va) / va * 100) if va else None, "contributions": contrib}


# Dossier C : deux balances de clôture (après affectation du résultat) définies par catégories de bilan.
C_CLASSIFICATION = {
    "equity": ["10"], "long_term_financial_debt": ["16"], "fixed_assets_net": ["24", "28"], "stocks": ["31"],
    "operating_receivables": ["41"], "other_current_assets": ["47"], "treasury_assets": ["52"],
    "operating_payables": ["40", "43"], "other_current_liabilities": ["44"], "short_term_financial_debt": ["56"],
    "confirmed_by": "Comptable de démonstration (fictif)",
}
C_AMOUNTS = {
    "2023-12": dict(eq=5_000_000, ltd=3_000_000, fa=5_500_000, st=1_000_000, orc=2_200_000, oca=100_000,
                    ta=1_700_000, op=2_000_000, ocl=300_000, std=200_000),
    "2024-12": dict(eq=4_000_000, ltd=3_000_000, fa=5_500_000, st=1_200_000, orc=2_300_000, oca=100_000,
                    ta=900_000, op=2_200_000, ocl=300_000, std=500_000),
}


def c_rows(a: dict[str, int]) -> list[tuple[str, str, int]]:
    """Solde net (débit − crédit) par compte ; équilibré par construction."""
    op1 = a["op"] * 6 // 10
    rows = [("101000", "Capital", -a["eq"]), ("162000", "Emprunt bancaire", -a["ltd"]),
            ("241000", "Matériel", a["fa"] + 1_000_000), ("281000", "Amortissements du matériel", -1_000_000),
            ("311000", "Marchandises", a["st"]), ("411000", "Clients", a["orc"]),
            ("476000", "Charges constatées d'avance", a["oca"]), ("521000", "Banque", a["ta"]),
            ("401000", "Fournisseurs", -op1), ("431000", "Organismes sociaux", -(a["op"] - op1)),
            ("444000", "État", -a["ocl"]), ("561000", "Concours bancaires", -a["std"])]
    assert sum(v for _, _, v in rows) == 0
    return rows


def write_c_csv(period: str, path: Path) -> None:
    head = "Compte;Libellé;Débit ouverture;Crédit ouverture;Mouvement débit;Mouvement crédit;Solde débiteur;Solde créditeur;Période;Devise"
    lines = [head]
    for code, label, net in c_rows(C_AMOUNTS[period]):
        deb, cred = (net, 0) if net > 0 else (0, -net)
        lines.append(f"{code};{label};0;0;{deb};{cred};{deb};{cred};{period};XOF")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def c_expected() -> dict[str, Any]:
    """Indicateurs de bilan calculés indépendamment (arithmétique simple sur les catégories)."""
    out: dict[str, Any] = {}
    for period, a in C_AMOUNTS.items():
        ca = a["st"] + a["orc"] + a["oca"] + a["ta"]
        cl = a["op"] + a["ocl"] + a["std"]
        frng = a["eq"] + a["ltd"] - a["fa"]
        bfr = a["st"] + a["orc"] - a["op"] + a["oca"] - a["ocl"]
        tn = a["ta"] - a["std"]
        out[period] = {
            "frng": str(D(frng)), "bfr": str(D(bfr)), "net_treasury": str(D(tn)),
            "identity_gap": str(D(frng - bfr - tn)),
            "current_ratio": str(D(ca) / D(cl)), "quick_ratio": str(D(ca - a["st"]) / D(cl)),
            "cash_ratio": str(D(a["ta"]) / D(cl)),
            "autonomy_pct": str(D(a["eq"]) / D(a["eq"] + a["ltd"] + cl) * 100),
            "debt_to_equity": str(D(a["ltd"] + a["std"]) / D(a["eq"])),
        }
    return out


def build_expected() -> dict[str, Any]:
    a_jan = aggregate(read_csv_rows(EVAL / "journal_2024-01.csv"))
    a_feb = aggregate(read_csv_rows(EVAL / "journal_2024-02.csv"))
    a_fix = aggregate(read_csv_rows(EVAL / "journal_2024-02_corrige.csv"))
    a_orig = {"2024-01": a_jan["2024-01"], "2024-02": a_feb["2024-02"]}
    a_corr = {"2024-01": a_jan["2024-01"], "2024-02": a_fix["2024-02"]}
    b = aggregate(b_rows())
    return {
        "_note": "Attendus calculés indépendamment du moteur et du LLM (csv + Decimal). Fictifs : aucune validation métier.",
        "dossier_A": {
            "name": "Boutique Soleil SARL (fictif)", "currency": "XOF",
            "files": ["journal_2024-01.csv", "journal_2024-02.csv", "journal_2024-02_corrige.csv"],
            "after_import_jan_feb": {**a_orig, "expenses_change_jan_feb": change(a_orig, "2024-01", "2024-02", "expenses")},
            "after_correction": {**a_corr, "expenses_change_jan_feb": change(a_corr, "2024-01", "2024-02", "expenses")},
            "treasury": "Données insuffisantes (pas de bilan complet : jamais remplacée par zéro)",
        },
        "dossier_C": {
            "name": "Groupe Horizon SA (fictif) — bilan", "currency": "XOF",
            "files": ["balance_2023-12.csv", "balance_2024-12.csv"], "classification": C_CLASSIFICATION,
            "indicators": c_expected(),
            "expected_status": {"liquidity": "degradation", "working_capital": "degradation",
                                "treasury": "degradation", "structure": "degradation"},
        },
        "dossier_B": {
            "name": "Atelier Lumière SA (fictif)", "currency": "XOF", "files": ["journal_atelier_lumiere.xlsx"],
            "months": {k: v for k, v in b.items() if not k.startswith("_")},
            "unbalanced_pieces": b["_unbalanced_pieces"],
            "expenses_change_jan_feb": change(b, "2024-01", "2024-02", "expenses"),
            "expenses_change_feb_mar": change(b, "2024-02", "2024-03", "expenses"),
            "intentional_issues": [
                "pièce ERR1 déséquilibrée (février : débit 120 000, crédit 100 000)",
                "pièce DUP saisie deux fois à l'identique (mars)",
                "aucun salaire en mars (compte 661000 présent en janvier-février, absent en mars)",
            ],
        },
    }


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write_b_xlsx(OUT / "journal_atelier_lumiere.xlsx")
    for _p in C_AMOUNTS:
        write_c_csv(_p, OUT / f"balance_{_p}.csv")
    (OUT / "expected.json").write_text(json.dumps(build_expected(), indent=2, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    print("écrit :", sorted(p.name for p in OUT.iterdir()))
