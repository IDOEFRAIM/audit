from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.money import to_money
from app.main import app
from app.persistence.db import make_engine
from app.persistence.models import AccountingEntry, ImportBatch, Organization


def test_health_declares_single_user_mode() -> None:
    r = TestClient(app).get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["multi_tenant_security"] is False


def test_money_rejects_float_and_nan() -> None:
    with pytest.raises(TypeError):
        to_money(0.1)
    with pytest.raises(ValueError):
        to_money("NaN")
    with pytest.raises(ValueError):
        to_money("abc")


def test_money_precision_exact() -> None:
    total = sum((to_money("0.1") for _ in range(10)), Decimal(0))
    assert total == Decimal("1.0000")
    assert to_money("1.00005") == Decimal("1.0000")  # arrondi bancaire
    assert to_money("1.00015") == Decimal("1.0002")


def test_migrations_create_schema_and_decimal_roundtrip(tmp_path) -> None:  # type: ignore[no-untyped-def]
    engine = make_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    cfg = Config("alembic.ini")
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    tables = set(inspect(engine).get_table_names())
    assert {
        "organization",
        "import_batch",
        "accounting_entry",
        "trial_balance",
        "financial_metric",
        "accounting_anomaly",
        "ai_conversation",
    } <= tables

    with Session(engine) as s:
        org = Organization(name="Demo SARL")
        s.add(org)
        s.flush()
        batch = ImportBatch(organization_id=org.id, kind="journal")
        s.add(batch)
        s.flush()
        s.add(
            AccountingEntry(
                organization_id=org.id,
                batch_id=batch.id,
                entry_id="P1",
                entry_date=__import__("datetime").date(2024, 1, 5),
                account_code="601000",
                debit=Decimal("123456789.1234"),
                credit=Decimal("0"),
                currency="XOF",
                source_row=2,
            )
        )
        s.commit()
        got = s.query(AccountingEntry).one()
        assert got.debit == Decimal("123456789.1234")  # aucune perte de precision
        assert isinstance(got.debit, Decimal)
