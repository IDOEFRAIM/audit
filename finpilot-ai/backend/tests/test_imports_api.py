import io
from datetime import datetime
from decimal import Decimal

import openpyxl
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.imports.service import _resolve_stored
from app.persistence.models import (
    Account,
    AccountingAnomaly,
    AccountingEntry,
    ImportBatch,
    TrialBalance,
)
from tests.conftest import FIXTURES, Importer

HEADER = "entry_id,entry_date,account_code,debit,credit,currency\n"


def csv(*lines: str, header: str = HEADER) -> bytes:
    return (header + "\n".join(lines) + "\n").encode()


def codes(report: dict) -> set[str]:  # type: ignore[type-arg]
    return {a["kind"] for a in report["alerts"]}


# ---------- journal valide ----------

def test_valid_csv_full_flow(imp: Importer, engine: Engine) -> None:
    content = (FIXTURES / "journal_demo.csv").read_bytes()
    staged, opts, rep = imp.run("journal", "journal_demo.csv", content)

    assert staged["delimiter"] == ";" and staged["row_count"] == 7
    assert len(staged["preview"]) == 7
    assert set(staged["suggested_mapping"]) == {
        "entry_id", "entry_date", "account_code", "account_label", "description",
        "debit", "credit", "currency", "journal_code"}
    assert rep["can_commit"] and rep["valid_rows"] == 7 and rep["invalid_rows"] == 0
    assert rep["alerts"] == []
    assert rep["checks_not_performed"]  # transparence : comptes inconnus non verifies

    r = imp.commit(staged["batch_id"], opts)
    assert r.status_code == 200 and r.json()["imported_rows"] == 7
    with Session(engine) as s:
        deb = sum(s.scalars(select(AccountingEntry.debit)), Decimal(0))
        cre = sum(s.scalars(select(AccountingEntry.credit)), Decimal(0))
        assert deb == cre == Decimal("2760000")
        assert s.scalar(select(func.count()).select_from(Account)) == 6
        assert s.scalars(select(ImportBatch.status)).one() == "committed"
        e = s.scalars(select(AccountingEntry).where(AccountingEntry.source_row == 2)).one()
        assert e.debit == Decimal("1180000") and e.account_code == "411000"

    # un import traite ne peut pas etre rejoue
    assert imp.commit(staged["batch_id"], opts).status_code == 422


def test_same_file_flagged_as_duplicate(imp: Importer) -> None:
    content = (FIXTURES / "journal_demo.csv").read_bytes()
    s1, o1, _ = imp.run("journal", "a.csv", content)
    assert s1["duplicate_of_batch"] is None
    assert imp.commit(s1["batch_id"], o1).status_code == 200
    s2 = imp.stage("journal", "b.csv", content)
    assert s2["duplicate_of_batch"] == s1["batch_id"]


def test_valid_xlsx(imp: Importer, engine: Engine) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Pièce", "Date", "Compte", "Débit", "Crédit", "Devise"])
    ws.append(["X1", datetime(2024, 3, 1), 601000, 150.5, None, "XOF"])
    ws.append(["X1", datetime(2024, 3, 1), 401000, None, 150.5, "XOF"])
    buf = io.BytesIO()
    wb.save(buf)
    staged, opts, rep = imp.run("journal", "j.xlsx", buf.getvalue())
    assert rep["can_commit"] and rep["valid_rows"] == 2 and rep["alerts"] == []
    assert imp.commit(staged["batch_id"], opts).status_code == 200
    with Session(engine) as s:
        assert s.scalar(select(AccountingEntry.debit).where(AccountingEntry.account_code == "601000")
                        ) == Decimal("150.5")


# ---------- rejets ----------

def test_missing_required_column(imp: Importer) -> None:
    content = b"entry_id,entry_date,account_code,debit,currency\nP1,2024-01-01,601,10,XOF\n"
    staged, opts, rep = imp.run("journal", "x.csv", content)
    assert not rep["can_commit"] and "credit" in rep["missing_required"]
    r = imp.commit(staged["batch_id"], opts)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_failed"


def test_currency_from_default_when_column_absent(imp: Importer) -> None:
    content = b"entry_id,entry_date,account_code,debit,credit\nP1,2024-01-01,601,10,\nP1,2024-01-01,401,,10\n"
    staged = imp.stage("journal", "x.csv", content)
    no_default = imp.validate(staged["batch_id"], {"mapping": staged["suggested_mapping"]})
    assert "currency" in no_default.json()["missing_required"]
    ok = imp.validate(staged["batch_id"], {"mapping": staged["suggested_mapping"],
                                          "default_currency": "xof"})
    assert ok.json()["can_commit"]


def test_malformed_files_rejected_cleanly(imp: Importer, client: TestClient, org_id: str,
                                          settings: Settings) -> None:
    for name, content in [
        ("bin.csv", b"\x00\x01\x02binary\x00"),
        ("fake.xlsx", b"ceci n'est pas un zip"),
        ("zip.xlsx", b"PK\x03\x04not really"),
        ("empty.csv", b""),
        ("blank.csv", b"\n\n  \n"),
        ("note.txt", b"a,b\n1,2\n"),
        ("dupcols.csv", b"a,a\n1,2\n"),
    ]:
        r = imp.upload("journal", name, content)
        assert r.status_code in (413, 422), (name, r.status_code)
        assert r.json()["error"]["message"]
    assert client.get(f"/api/organizations/{org_id}/imports").json() == []  # rien conserve
    uploads = settings.upload_dir
    assert not uploads.exists() or not any(p.is_file() for p in uploads.rglob("*"))


def test_invalid_rows_require_explicit_acceptance(imp: Importer, engine: Engine) -> None:
    content = csv("P1,2024-01-01,601,100,,XOF", "P1,2024-01-01,401,,100,XOF",
                  "P2,31/02/2024,601,50,,XOF",        # date invalide
                  "P3,2024-01-02,601,abc,,XOF",       # montant invalide
                  "P4,2024-01-02,601,,,XOF",          # aucun montant
                  "P5,2024-01-02,60 1,5,,XOF",        # code invalide
                  "P6,2024-01-02,601,5,,EURO")        # devise invalide
    staged, opts, rep = imp.run("journal", "x.csv", content)
    assert rep["valid_rows"] == 2 and rep["invalid_rows"] == 5
    bad = {r["source_row"]: r["issues"][0]["field"] for r in rep["invalid_row_samples"]}
    assert bad == {4: "entry_date", 5: "debit", 6: "debit/credit", 7: "account_code", 8: "currency"}

    r = imp.commit(staged["batch_id"], opts)
    assert r.status_code == 422 and "accept_invalid_rows" in r.json()["error"]["message"]
    r = imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True})
    assert r.status_code == 200 and r.json()["skipped_invalid_rows"] == 5
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(AccountingEntry)) == 2


def test_unusual_encoding_cp1252(imp: Importer, engine: Engine) -> None:
    text = "Pièce;Date;Compte;Libellé;Débit;Crédit;Devise\nP1;05/01/2024;601;Café été;10,5;;XOF\n" \
           "P1;05/01/2024;401;Café été;;10,5;XOF\n"
    staged, opts, rep = imp.run("journal", "x.csv", text.encode("cp1252"))
    assert staged["encoding"] == "cp1252" and rep["can_commit"]
    imp.commit(staged["batch_id"], opts)
    with Session(engine) as s:
        assert s.scalars(select(AccountingEntry.description)).first() == "Café été"


def test_french_piece_number_headers_are_suggested(imp: Importer) -> None:
    for header in ("N° pièce", "N° de pièce", "Numéro de pièce"):
        raw = f"{header};Date;Compte;Débit;Crédit;Devise\nP1;2024-01-01;601;1;;XOF\n"
        staged = imp.stage("journal", "x.csv", raw.encode())
        assert staged["suggested_mapping"].get("entry_id") == header, header


def test_utf8_bom_semicolon(imp: Importer) -> None:
    raw = "﻿entry_id;entry_date;account_code;debit;credit;currency\nP1;2024-01-01;601;1;;XOF\n"
    staged = imp.stage("journal", "x.csv", raw.encode("utf-8"))
    assert staged["columns"][0] == "entry_id"


def test_file_too_large_rejected(imp: Importer) -> None:
    big = HEADER.encode() + b"P1,2024-01-01,601,1,,XOF\n" * 60_000  # > 1 Mo (limite de test)
    r = imp.upload("journal", "big.csv", big)
    assert r.status_code == 413


def test_many_rows_still_processed(imp: Importer, engine: Engine) -> None:
    lines = []
    for i in range(8000):
        lines += [f"E{i},2024-01-01,601,{i + 1},,XOF", f"E{i},2024-01-01,401,,{i + 1},XOF"]
    content = csv(*lines)
    assert len(content) < 1_000_000
    staged, opts, rep = imp.run("journal", "many.csv", content)
    assert rep["valid_rows"] == 16000 and rep["alerts"] == []
    assert imp.commit(staged["batch_id"], opts).status_code == 200
    with Session(engine) as s:
        assert s.scalar(select(func.count()).select_from(AccountingEntry)) == 16000


# ---------- qualite ----------

def test_unbalanced_entry_alert_traceable(imp: Importer, engine: Engine) -> None:
    content = csv("P1,2024-01-01,601,100,,XOF", "P1,2024-01-01,401,,90,XOF")
    staged, opts, rep = imp.run("journal", "x.csv", content)
    (a,) = [a for a in rep["alerts"] if a["kind"] == "unbalanced_entry"]
    assert a["severity"] == "high" and a["source_rows"] == [2, 3] and a["status"] == "open"
    assert a["observed"]["debit"] == "100.0000" and a["observed"]["credit"] == "90.0000"
    assert a["rule"] and a["id"]
    assert rep["can_commit"]  # alerte non bloquante : on n'affirme pas une erreur certaine
    imp.commit(staged["batch_id"], opts)
    with Session(engine) as s:
        assert s.scalars(select(AccountingAnomaly.id)).one() == a["id"]
    # identifiant stable : meme fichier, meme lot -> meme id
    _, _, rep2 = imp.run("journal", "y.csv", content)
    assert rep2["alerts"][0]["id"] != a["id"]  # lot different => id different (cle incluant le lot)


def test_duplicates_negative_and_both_sides(imp: Importer) -> None:
    content = csv("P1,2024-01-01,601,100,,XOF", "P1,2024-01-01,601,100,,XOF",
                  "P1,2024-01-01,401,,200,XOF",
                  "P2,2024-01-01,601,-5,,XOF", "P2,2024-01-01,401,,-5,XOF",
                  "P3,2024-01-01,601,7,7,XOF")
    _, _, rep = imp.run("journal", "x.csv", content)
    assert {"potential_duplicate", "negative_amount", "debit_and_credit"} <= codes(rep)
    dup = next(a for a in rep["alerts"] if a["kind"] == "potential_duplicate")
    assert dup["source_rows"] == [2, 3]


def test_mixed_currency_blocks_commit(imp: Importer) -> None:
    content = csv("P1,2024-01-01,601,100,,XOF", "P1,2024-01-01,401,,100,XOF",
                  "P2,2024-01-01,601,5,,EUR", "P2,2024-01-01,401,,5,EUR")
    staged, opts, rep = imp.run("journal", "x.csv", content)
    assert "mixed_currency" in codes(rep) and not rep["can_commit"]
    assert imp.commit(staged["batch_id"], opts).status_code == 422


def test_period_over_one_year(imp: Importer) -> None:
    content = csv("P1,2022-01-01,601,1,,XOF", "P1,2024-06-01,401,,1,XOF")
    _, _, rep = imp.run("journal", "x.csv", content)
    assert "inconsistent_period" in codes(rep)


# ---------- balance ----------

BAL_HEADER = ("compte,libelle,debit ouverture,credit ouverture,mouvement debit,mouvement credit,"
              "solde debiteur,solde crediteur,periode,devise\n")


def test_trial_balance_valid_and_commit(imp: Importer, engine: Engine) -> None:
    content = (BAL_HEADER +
              "601000,Achats,0,0,400000,0,400000,0,2024-01,XOF\n"
              "401000,Fournisseurs,0,0,0,400000,0,400000,2024-01,XOF\n").encode()
    staged, opts, rep = imp.run("trial_balance", "bal.csv", content)
    assert staged["suggested_mapping"]["closing_debit"] == "solde debiteur"
    assert rep["can_commit"] and rep["alerts"] == []
    assert imp.commit(staged["batch_id"], opts).status_code == 200
    with Session(engine) as s:
        tb = s.scalars(select(TrialBalance).where(TrialBalance.account_code == "601000")).one()
        assert tb.closing_debit == Decimal("400000") and tb.period == "2024-01"


def test_trial_balance_unbalanced_and_line_mismatch(imp: Importer) -> None:
    content = (BAL_HEADER +
              "601000,Achats,0,0,400000,0,450000,0,2024-01,XOF\n"
              "401000,Fournisseurs,0,0,0,400000,0,400000,2024-01,XOF\n").encode()
    _, _, rep = imp.run("trial_balance", "bal.csv", content)
    assert {"unbalanced_trial_balance", "total_mismatch"} <= codes(rep)
    mm = next(a for a in rep["alerts"] if a["kind"] == "total_mismatch")
    assert mm["source_rows"] == [2]
    assert mm["observed"] == {"account": "601000", "closing": "450000.0000", "recomputed": "400000.0000"}


def test_trial_balance_missing_amounts_not_zero(imp: Importer) -> None:
    content = b"compte,solde debiteur,solde crediteur,periode,devise\n601,,,2024-01,XOF\n602,5,,2024-01,XOF\n"
    _, _, rep = imp.run("trial_balance", "bal.csv", content)
    assert rep["invalid_rows"] == 1 and rep["valid_rows"] == 1  # cellule vide != 0


def test_trial_balance_requires_amount_pair_and_period(imp: Importer) -> None:
    content = b"compte,devise\n601,XOF\n"
    _, _, rep = imp.run("trial_balance", "bal.csv", content)
    assert not rep["can_commit"]
    assert any("montants" in m for m in rep["missing_required"]) and "period" in rep["missing_required"]


def test_trial_balance_duplicate_account_and_multi_period(imp: Importer) -> None:
    content = (BAL_HEADER +
              "601000,A,0,0,1,0,1,0,2024-01,XOF\n601000,A,0,0,1,0,1,0,2024-01,XOF\n"
              "401000,F,0,0,0,2,0,2,2024-02,XOF\n").encode()
    _, _, rep = imp.run("trial_balance", "bal.csv", content)
    assert {"potential_duplicate", "inconsistent_period"} <= codes(rep)


# ---------- securite ----------

def test_isolation_between_organizations(client: TestClient, imp: Importer) -> None:
    staged = imp.stage("journal", "a.csv", (FIXTURES / "journal_demo.csv").read_bytes())
    other = client.post("/api/organizations", json={"name": "Autre"}).json()["id"]
    for action in ("validate", "commit"):
        r = client.post(f"/api/organizations/{other}/imports/{staged['batch_id']}/{action}",
                        json={"mapping": staged["suggested_mapping"]})
        assert r.status_code == 404
    assert client.get(f"/api/organizations/{other}/imports").json() == []
    assert client.get("/api/organizations/nope/imports").status_code == 404


def test_user_filename_never_used_as_path(imp: Importer, settings: Settings) -> None:
    staged = imp.stage("journal", "../../evil.csv", csv("P1,2024-01-01,601,1,,XOF"))
    assert staged["original_name"] == "evil.csv"
    stored = [p for p in settings.upload_dir.rglob("*") if p.is_file()]
    assert len(stored) == 1 and stored[0].is_relative_to(settings.upload_dir)
    assert "evil" not in stored[0].name


def test_stored_path_traversal_blocked(settings: Settings) -> None:
    import pytest

    from app.core.errors import ValidationFailure
    with pytest.raises(ValidationFailure):
        _resolve_stored(settings, "uploads/../../secret.csv")
    with pytest.raises(ValidationFailure):
        _resolve_stored(settings, "../outside.csv")


def test_bad_mapping_rejected(imp: Importer) -> None:
    staged = imp.stage("journal", "a.csv", csv("P1,2024-01-01,601,1,,XOF"))
    for mapping in ({"entry_id": "nope"}, {"bogus": "debit"}, {"debit": "debit", "credit": "debit"}):
        r = imp.validate(staged["batch_id"], {"mapping": mapping})
        assert r.status_code == 422
