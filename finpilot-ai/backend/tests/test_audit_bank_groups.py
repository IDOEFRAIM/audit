"""Pointage bancaire en lot (1↔n) : valeurs calculées à la main, recherche bornée."""

import time
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from app.audit import bank_groups as bg
from tests.conftest import Importer
from tests.test_audit import load, mission
from tests.test_audit_bank import url

# Journal 521000 (+ = débit) : trois salaires (−300 000, −450 000, −250 000 : −1 000 000), un loyer de
# −700 000 le même jour, un salaire hors fenêtre (05/01, −100 000) et une remise de +600 000 (10/01).
ROWS = [
    ("S01", "2024-01-25", "661000", "300000", "", "SALAIRE DUPONT"),
    ("S01", "2024-01-25", "521000", "", "300000", "SALAIRE DUPONT"),
    ("S02", "2024-01-25", "661000", "450000", "", "SALAIRE DIOP"),
    ("S02", "2024-01-25", "521000", "", "450000", "SALAIRE DIOP"),
    ("S03", "2024-01-26", "661000", "250000", "", "SALAIRE KONE"),
    ("S03", "2024-01-26", "521000", "", "250000", "SALAIRE KONE"),
    ("L01", "2024-01-25", "613000", "700000", "", "LOYER JANVIER"),
    ("L01", "2024-01-25", "521000", "", "700000", "LOYER JANVIER"),
    ("S99", "2024-01-05", "661000", "100000", "", "SALAIRE ARCHIVE"),
    ("S99", "2024-01-05", "521000", "", "100000", "SALAIRE ARCHIVE"),
    ("R01", "2024-01-10", "521000", "600000", "", "REMISE CHEQUES"),
    ("R01", "2024-01-10", "411000", "", "600000", "REMISE CHEQUES"),
]
CSV = (
    "Date;Libellé;Débit;Crédit\n"
    "27/01/2024;VIR SALAIRES JANVIER;1 000 000;\n"
    "12/01/2024;REMISE CHQ 1;;350 000\n"
    "12/01/2024;REMISE CHQ 2;;250 000\n"
).encode()
# mouvement : −1 000 000 + 350 000 + 250 000 = −400 000
FORM = {
    "account": "521000",
    "period_from": "2024-01-01",
    "period_to": "2024-01-31",
    "opening_balance": "2000000",
    "closing_balance": "1600000",
    "created_by": "A. Auditeur",
}
WHO = "A. Auditeur"


def setup(client: TestClient, org_id: str, imp: Importer) -> tuple[str, dict[str, Any]]:
    load(imp, ROWS)
    aid = mission(client, org_id)
    r = client.post(url(org_id, aid), data=FORM, files={"file": ("releve.csv", CSV, "text/csv")})
    assert r.status_code == 201, r.text
    return aid, r.json()  # type: ignore[no-any-return]


def test_group_proposals_both_directions(client: TestClient, org_id: str, imp: Importer) -> None:
    _, d = setup(client, org_id, imp)
    assert d["statement"]["integrity"]["ok"] is True and d["proposals"] == []
    gp = {g["shape"]: g for g in d["group_proposals"]}
    assert set(gp) == {"1-n", "n-1"}
    # 1 virement ↔ 3 salaires : le loyer (autre préfixe) et le salaire hors fenêtre ne sont pas dans le lot
    one_n = gp["1-n"]
    assert [x["entry_id"] for x in one_n["entries"]] == ["S01", "S02", "S03"]
    assert (
        one_n["bank_total"] == one_n["book_total"] == "-1000000.0000" and one_n["label_prefix"] == "salaire"
    )
    assert one_n["ambiguous"] is False and len(one_n["bank_lines"]) == 1
    # 2 lignes de remise ↔ 1 écriture de 600 000
    n_one = gp["n-1"]
    assert [x["label"] for x in n_one["bank_lines"]] == ["REMISE CHQ 1", "REMISE CHQ 2"]
    assert [x["entry_id"] for x in n_one["entries"]] == ["R01"] and n_one["book_total"] == "600000.0000"
    # rien n'est pointé tant qu'une personne n'a pas confirmé ; restent isolés : loyer et salaire hors fenêtre
    assert d["matched_groups"] == [] and d["summary"]["to_confirm_groups"] == 2
    assert d["summary"]["verdict"] == "unexplained"
    assert sorted(x["entry_id"] for x in d["unexplained_book"]) == ["L01", "S99"]
    assert d["unexplained_bank"] == []
    assert d["group_search"]["complete"] is True


def test_confirm_group_then_revoke(client: TestClient, org_id: str, imp: Importer) -> None:
    aid, d = setup(client, org_id, imp)
    sid = d["statement"]["id"]
    for g in d["group_proposals"]:
        r = client.post(
            url(org_id, aid, f"/{sid}/groups"),
            json={
                "bank_line_ids": [x["id"] for x in g["bank_lines"]],
                "source_rows": [x["source_row"] for x in g["entries"]],
                "created_by": WHO,
            },
        )
        assert r.status_code == 201, r.text
    d = client.get(url(org_id, aid, f"/{sid}")).json()
    assert d["group_proposals"] == [] and len(d["matched_groups"]) == 2 and d["summary"]["grouped"] == 2
    assert {g["shape"] for g in d["matched_groups"]} == {"1-n", "n-1"}
    assert all(g["bank_total"] == g["book_total"] and g["by"] == WHO for g in d["matched_groups"])
    # les deux éléments isolés restent à expliquer : le verdict n'est pas « complet »
    assert d["summary"]["verdict"] == "unexplained"
    # un élément d'un lot ne se repointe pas
    g0 = d["matched_groups"][0]
    dup = client.post(
        url(org_id, aid, f"/{sid}/groups"),
        json={
            "bank_line_ids": [g0["bank_lines"][0]["id"]],
            "source_rows": [x["source_row"] for x in g0["entries"]],
            "created_by": WHO,
        },
    )
    assert dup.status_code == 409 and "déjà pointé" in dup.json()["error"]["message"]
    # révocation : le lot disparaît des pointés (la décision reste en base) et est de nouveau proposé
    rv = client.post(
        url(org_id, aid, f"/{sid}/decisions/{g0['id']}/revoke"), json={"revoked_by": "R. Relecteur"}
    )
    assert rv.status_code == 200
    after = rv.json()
    assert len(after["matched_groups"]) == 1 and len(after["group_proposals"]) == 1
    assert (
        client.post(
            url(org_id, aid, f"/{sid}/decisions/{g0['id']}/revoke"), json={"revoked_by": "R. Relecteur"}
        ).status_code
        == 409
    )


def test_manual_group_rules(client: TestClient, org_id: str, imp: Importer) -> None:
    aid, d = setup(client, org_id, imp)
    sid = d["statement"]["id"]
    one_n = next(g for g in d["group_proposals"] if g["shape"] == "1-n")
    bank_id = one_n["bank_lines"][0]["id"]
    rows = {x["entry_id"]: x["source_row"] for x in one_n["entries"]}
    loyer = next(x for x in d["unexplained_book"] if x["entry_id"] == "L01")["source_row"]

    def post(banks: list[str], source_rows: list[int]) -> Any:
        return client.post(
            url(org_id, aid, f"/{sid}/groups"),
            json={"bank_line_ids": banks, "source_rows": source_rows, "created_by": WHO},
        )

    # sommes différentes : refus avec l'écart, rien n'est enregistré
    bad = post([bank_id], [rows["S01"], rows["S02"]])
    assert bad.status_code == 409 and "écart -250000.0000" in bad.json()["error"]["message"]
    # un seul élément de chaque côté : pointage simple ; plusieurs des deux côtés : refusé
    assert post([bank_id], [rows["S01"]]).status_code == 409
    other_bank = [x["id"] for x in next(g for g in d["group_proposals"] if g["shape"] == "n-1")["bank_lines"]]
    assert post([bank_id, other_bank[0]], [rows["S01"], rows["S02"]]).status_code == 409
    assert post([bank_id], [rows["S01"], rows["S01"]]).status_code == 409  # doublon
    assert post([bank_id], [rows["S01"], 99999]).status_code == 404
    assert client.get(url(org_id, aid, f"/{sid}")).json()["matched_groups"] == []
    # un lot manuel choisi par l'auditeur peut sortir du préfixe : loyer 700 000 + salaire 300 000
    ok = post([bank_id], [loyer, rows["S01"]])
    assert ok.status_code == 201, ok.text
    g = ok.json()["matched_groups"][0]
    assert {x["entry_id"] for x in g["entries"]} == {"L01", "S01"} and g["bank_total"] == g["book_total"]
    # les deux salaires restants (S02 + S03 = 700 000) n'ont plus de ligne de relevé : isolés
    left = ok.json()
    assert sorted(x["entry_id"] for x in left["unexplained_book"]) == ["S02", "S03", "S99"]


def _entry(row: int, amount: str, day: int, label: str) -> Any:
    a = Decimal(amount)
    return SimpleNamespace(
        source_row=row,
        debit=a if a > 0 else Decimal(0),
        credit=-a if a < 0 else Decimal(0),
        entry_date=date(2024, 1, day),
        description=label,
    )


def _line(i: int, amount: str, day: int, label: str) -> Any:
    return SimpleNamespace(
        id=f"b{i}", line_no=i, op_date=date(2024, 1, day), label=label, amount=Decimal(amount)
    )


def test_search_is_bounded_and_honest() -> None:
    # 40 écritures candidates, cible inatteignable : pas de lot inventé, résultat rapide, troncature signalée
    book = [_entry(i, str(1000 + 7 * i), 10, "PAIE X") for i in range(1, 41)]
    bank = [_line(1, "1", 10, "VIR PAIE")]  # cible 1 : aucun candidat n'est ≤ cible
    t = time.monotonic()
    out, stats = bg.propose_groups(bank, book)
    assert out == [] and time.monotonic() - t < 1.0
    big = [_line(1, "9999999", 10, "VIR PAIE")]
    t = time.monotonic()
    out, stats = bg.propose_groups(big, book)
    assert out == [] and time.monotonic() - t < bg.TIME_BUDGET + 1.0
    assert stats.pool_truncated >= 1  # 40 candidats > 20 : seuls les 20 plus proches sont explorés
    # budget de nœuds minuscule : la recherche est interrompue et le dit (jamais « aucun lot » en silence)
    reachable = [_line(1, str(1007 + 1014 + 1021 + 1028 + 1035), 10, "VIR PAIE")]
    _, st2 = bg.propose_groups(reachable, book, max_nodes=3)
    assert st2.budget_exhausted >= 1
    # budget de temps nul : arrêt immédiat, signalé
    _, st3 = bg.propose_groups(reachable, book, time_budget=0.0)
    assert st3.timed_out is True
    # avec un budget normal, le lot de 5 écritures est trouvé (somme exacte)
    found, st4 = bg.propose_groups(reachable, book)
    total = Decimal(1007 + 1014 + 1021 + 1028 + 1035)
    assert len(found) == 1 and sum(k.debit - k.credit for k in found[0].entries) == total
    assert st4.budget_exhausted == 0


def test_search_respects_size_limit_and_window() -> None:
    # 9 écritures de 100 : un lot de 9 dépasse MAX_SIZE (8) → aucune proposition
    book = [_entry(i, "100", 10, "PAIE") for i in range(1, 10)]
    out, _ = bg.propose_groups([_line(1, "900", 10, "VIR")], book)
    assert out == []
    out8, _ = bg.propose_groups([_line(1, "800", 10, "VIR")], book)
    assert (
        len(out8) == 1 and len(out8[0].entries) == 8 and out8[0].ambiguous is True
    )  # plusieurs choix possibles
    # écritures à plus de 7 jours : ignorées
    far = [_entry(1, "100", 25, "PAIE"), _entry(2, "100", 26, "PAIE")]
    assert bg.propose_groups([_line(1, "200", 10, "VIR")], far)[0] == []
    # sens opposé ou sans préfixe de libellé : ignorés
    mixed = [_entry(1, "100", 10, "PAIE"), _entry(2, "100", 10, None), _entry(3, "-100", 10, "PAIE")]
    assert bg.propose_groups([_line(1, "200", 10, "VIR")], mixed)[0] == []


def test_migration_0013_is_additive(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    root = Path(__file__).resolve().parents[1]
    u = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", u)
    e = create_engine(u)
    with e.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    assert "audit_bank_group_item" in inspect(e).get_table_names()
    with e.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0012")
    names = set(inspect(e).get_table_names())
    assert "audit_bank_group_item" not in names and {"audit_bank_match", "audit_request"} <= names
