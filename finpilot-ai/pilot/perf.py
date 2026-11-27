"""Mesure de performance (baseline) du diagnostic et de l'investigation sur des volumes croissants.

Base SQLite TEMPORAIRE (jamais la base de développement ni pilote). Les écritures sont insérées en masse
(équilibrées, 24 mois, ~30 comptes). Mesures séparées : lecture des données (build_dataset), diagnostic
complet, investigation, persistance de l'analyse, rapport PDF. Aucune mesure n'est inventée : exécuter
    python pilot/perf.py 1000 10000 100000
Usage depuis WSL avec le venv du projet.
"""

import json
import sys
import tempfile
import time
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.analytics.service import build_dataset  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.diagnostic.models import DiagnosticScope  # noqa: E402
from app.diagnostic.service import diagnose, diagnose_recorded  # noqa: E402
from app.investigation.models import InvestigationScope  # noqa: E402
from app.investigation.service import investigate_recorded  # noqa: E402
from app.persistence.db import make_engine  # noqa: E402
from app.persistence.models import AccountingEntry, Base, ImportBatch, Organization, SourceFile  # noqa: E402
from app.reports import draft as drafts  # noqa: E402
from app.versioning import service as versions  # noqa: E402

REV = ["701000", "706000", "707000", "758000"]
EXP = ["601000", "605000", "611000", "622000", "624000", "625000", "626000", "628000", "631000", "641000",
       "661000", "662000", "671000", "681000"]
BANK = "521000"


def seed(session: Session, n_lines: int) -> str:
    org = Organization(name="PERF", chart_of_accounts="SYSCOHADA", default_currency="XOF")
    session.add(org)
    session.flush()
    batch = ImportBatch(organization_id=org.id, kind="journal", status="committed",
                        column_mapping={}, periods=[], row_count=n_lines)
    session.add(batch)
    session.flush()
    session.add(SourceFile(batch_id=batch.id, original_name="perf.csv", stored_path="x", sha256="0" * 64,
                           size_bytes=1))
    rows: list[dict[str, object]] = []
    pieces = n_lines // 2
    for i in range(pieces):
        month = i % 24
        day = date(2023 + month // 12, month % 12 + 1, 1 + i % 27)
        revenue = i % 5 == 0
        acc = REV[i % len(REV)] if revenue else EXP[i % len(EXP)]
        amt = Decimal(1000 + (i * 37) % 9000)
        for code, d, c in ((acc, Decimal(0) if revenue else amt, amt if revenue else Decimal(0)),
                           (BANK, amt if revenue else Decimal(0), Decimal(0) if revenue else amt)):
            rows.append(dict(id=uuid.uuid4().hex, organization_id=org.id, batch_id=batch.id, entry_id=f"P{i}",
                             entry_date=day, account_code=code, account_label=None, description=None,
                             debit=d, credit=c, currency="XOF", journal_code=None, source_row=len(rows) + 2))
    for k in range(0, len(rows), 5000):
        session.bulk_insert_mappings(AccountingEntry, rows[k:k + 5000])  # type: ignore[arg-type]
    batch.periods = sorted({r["entry_date"].strftime("%Y-%m") for r in rows})  # type: ignore[attr-defined]
    session.commit()
    return org.id


def timed(label: str, fn, out: dict[str, float]):  # type: ignore[no-untyped-def]
    t = time.perf_counter()
    r = fn()
    out[label] = round((time.perf_counter() - t) * 1000)
    return r


def run(n: int) -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(f"sqlite:///{Path(tmp, 'perf.db').as_posix()}")
        Base.metadata.create_all(engine)
        sm = sessionmaker(bind=engine, expire_on_commit=False)
        res: dict[str, float] = {}
        with sm() as s:
            t = time.perf_counter()
            org = seed(s, n)
            res["seed_ms (non compté)"] = round((time.perf_counter() - t) * 1000)
            timed("version_ms", lambda: (versions.current_version(s, org), s.commit()), res)
            ids = versions.active_batch_ids(s, org)
            timed("lecture_donnees_ms (build_dataset)", lambda: build_dataset(s, org, None, None, None, None, None, ids), res)
            timed("diagnostic_calcul_ms (24 periodes)", lambda: diagnose(s, org, DiagnosticScope()), res)
            r = timed("diagnostic_enregistre_ms (calcul + persistance)", lambda: diagnose_recorded(s, org, DiagnosticScope()), res)
            periods = sorted(p.period for p in r.readings)
            timed("investigation_resultat_ms (2 periodes)", lambda: investigate_recorded(
                s, org, InvestigationScope(aggregate="result", period_a=periods[-2], period_b=periods[-1])), res)
            timed("investigation_resultat_ms (2 periodes, 2e appel)", lambda: investigate_recorded(
                s, org, InvestigationScope(aggregate="result", period_a=periods[-2], period_b=periods[-1])), res)
            d = timed("rapport_brouillon_ms", lambda: drafts.create_draft(
                s, org, title=None, source=None, currency=None, run_ids=[r.run_id or ""]), res)
            settings = Settings(data_dir=Path(tmp))
            timed("rapport_pdf_final_ms", lambda: drafts.finalize(
                s, settings, org, d.id, expected_revision=d.revision, accept_stale=False), res)
            size = len(json.dumps(r.model_dump(mode="json")))
            res["taille_resultat_diagnostic_ko"] = round(size / 1024)
        return {"lignes": n, **res}


def run_balance(n_accounts: int, n_periods: int) -> dict[str, object]:
    """Balances de clôture (n_accounts comptes x n_periods périodes) + classification déclarée."""
    from app.persistence.models import TrialBalance

    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(f"sqlite:///{Path(tmp, 'perf.db').as_posix()}")
        Base.metadata.create_all(engine)
        sm = sessionmaker(bind=engine, expire_on_commit=False)
        res: dict[str, float] = {}
        with sm() as s:
            org = Organization(name="PERF-BAL", chart_of_accounts="SYSCOHADA", default_currency="XOF")
            s.add(org)
            s.flush()
            batch = ImportBatch(organization_id=org.id, kind="trial_balance", status="committed", column_mapping={},
                                periods=[], row_count=n_accounts * n_periods)
            s.add(batch)
            s.flush()
            s.add(SourceFile(batch_id=batch.id, original_name="b.csv", stored_path="x", sha256="1" * 64, size_bytes=1))
            cats = ["10", "16", "24", "31", "41", "47", "52", "40", "44", "56"]
            rows = []
            for p in range(n_periods):
                label = f"{2000 + p // 12}-{p % 12 + 1:02d}"
                tot = Decimal(0)
                for i in range(n_accounts - 1):
                    base = cats[i % len(cats)]
                    code = f"{base}{i:05d}"[:10]
                    net = Decimal((i * 7919 + p * 13) % 100000 - 50000)
                    tot += net
                    rows.append(dict(
                        id=uuid.uuid4().hex, organization_id=org.id, batch_id=batch.id, account_code=code,
                        account_label=None, period=label, currency="XOF", opening_debit=None, opening_credit=None,
                        movement_debit=None, movement_credit=None, closing_debit=max(net, Decimal(0)),
                        closing_credit=max(-net, Decimal(0)), source_row=len(rows) + 2))
                rows.append(dict(
                    id=uuid.uuid4().hex, organization_id=org.id, batch_id=batch.id, account_code="999999",
                    account_label=None, period=label, currency="XOF", opening_debit=None, opening_credit=None,
                    movement_debit=None, movement_credit=None, closing_debit=max(-tot, Decimal(0)),
                    closing_credit=max(tot, Decimal(0)), source_row=len(rows) + 2))
            for k in range(0, len(rows), 5000):
                s.bulk_insert_mappings(TrialBalance, rows[k:k + 5000])  # type: ignore[arg-type]
            batch.periods = sorted({r["period"] for r in rows})  # type: ignore[type-var]
            org.balance_classification = {
                "equity": ["10"], "long_term_financial_debt": ["16"], "fixed_assets_net": ["24"], "stocks": ["31"],
                "operating_receivables": ["41"], "other_current_assets": ["47"], "treasury_assets": ["52"],
                "operating_payables": ["40"], "other_current_liabilities": ["44"],
                "short_term_financial_debt": ["56"], "confirmed_by": "perf"}
            s.commit()
            timed("version_ms", lambda: (versions.current_version(s, org.id), s.commit()), res)
            timed("diagnostic_bilan_calcul_ms", lambda: diagnose(s, org.id, DiagnosticScope()), res)
            timed("diagnostic_bilan_enregistre_ms", lambda: diagnose_recorded(s, org.id, DiagnosticScope()), res)
        return {"comptes": n_accounts, "periodes": n_periods, "lignes_balance": n_accounts * n_periods, **res}


if __name__ == "__main__":
    if sys.argv[1:2] == ["balance"]:
        for spec in sys.argv[2:] or ["500x12", "5000x24"]:
            a, p = spec.split("x")
            print(json.dumps(run_balance(int(a), int(p)), ensure_ascii=False))
        sys.exit(0)
    sizes = [int(x) for x in sys.argv[1:]] or [1000, 10000]
    for n in sizes:
        print(json.dumps(run(n), ensure_ascii=False))
