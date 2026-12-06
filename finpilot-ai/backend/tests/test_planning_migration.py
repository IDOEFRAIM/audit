"""Migration 0014 sur une base ISOLÉE reconstituée à l'état 0013, avec des données existantes (missions, balances,
journal) : préservation, contraintes, création d'une planification, redémarrage, sauvegarde/restauration, retour arrière.
Aucun contact avec le serveur pilote."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.main import create_app
from app.persistence.db import get_session, make_engine
from tests import planning_scenario as ps
from tests.conftest import Importer

ROOT = Path(__file__).resolve().parents[1]
NEW_TABLES = {
    "plan_header",
    "plan_cycle",
    "plan_document",
    "plan_objective",
    "plan_risk",
    "plan_auditor",
    "plan_member",
    "plan_task",
    "plan_proposal",
    "plan_version",
    "plan_event",
}


def _cfg(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def _migrate(url: str, rev: str, down: bool = False) -> None:
    e = create_engine(url)
    with e.begin() as conn:
        cfg = _cfg(url)
        cfg.attributes["connection"] = conn
        (command.downgrade if down else command.upgrade)(cfg, rev)
    e.dispose()


def _client(url: str, settings: Settings) -> TestClient:
    eng = make_engine(url)
    app = create_app()

    def _s() -> Iterator[Session]:
        with Session(eng, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[get_session] = _s
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def _counts(db: Path, tables: set[str] | None = None) -> dict[str, int]:
    con = sqlite3.connect(db)
    try:
        names = [
            r[0]
            for r in con.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
            )
        ]
        return {
            n: con.execute(f'select count(*) from "{n}"').fetchone()[0]
            for n in names
            if n != "alembic_version" and (tables is None or n in tables)
        }
    finally:
        con.close()


def test_migration_0014_with_existing_data_backup_restore_downgrade(
    tmp_path: Path, settings: Settings
) -> None:
    db = tmp_path / "pilot_like.db"
    url = f"sqlite:///{db.as_posix()}"
    _migrate(url, "0013")  # état antérieur : sans les tables de planification
    assert not NEW_TABLES & set(inspect(create_engine(url)).get_table_names())
    client = _client(url, settings)
    org = client.post("/api/organizations", json={"name": "Négoce Sahel (fictif)"}).json()["id"]
    client.patch(f"/api/organizations/{org}", json={"chart_of_accounts": "SYSCOHADA"})
    ps.load_dataset(client, org, Importer(client, org))
    a = ps.Api(client)
    aid = ps.create_mission(a, org)
    plan = f"/api/organizations/{org}/audits/{aid}/plan"
    with pytest.raises(Exception, match="plan_header|no such table"):  # avant migration : tables absentes
        client.get(plan)
    old = _counts(db)
    mission_before = client.get(f"/api/organizations/{org}/audits/{aid}").json()
    lead_before = client.get(f"/api/organizations/{org}/audits/{aid}/lead-schedule").json()
    assert old["accounting_entry"] > 800 and old["trial_balance"] > 20 and old["audit_engagement"] == 1

    # sauvegarde AVANT migration (méthode du script de déploiement : API de sauvegarde SQLite)
    bak0 = tmp_path / "before_0014.bak"
    src = sqlite3.connect(db)
    dst = sqlite3.connect(bak0)
    src.backup(dst)
    src.close()
    dst.close()

    _migrate(url, "head")
    new = _counts(db)
    for t, n in old.items():  # 4. aucune donnée existante perdue ou modifiée en nombre
        assert new[t] == n, t
    assert set(new) >= NEW_TABLES and all(new[t] == 0 for t in NEW_TABLES)
    con = sqlite3.connect(db)
    assert con.execute("pragma integrity_check").fetchone()[0] == "ok"
    assert con.execute("pragma foreign_key_check").fetchall() == []
    # 5. contraintes et relations ajoutées
    fks = {t: {(r[2], r[3]) for r in con.execute(f"pragma foreign_key_list({t})")} for t in NEW_TABLES}
    assert ("audit_engagement", "engagement_id") in fks["plan_task"] and (
        "audit_engagement",
        "engagement_id",
    ) in fks["plan_risk"]
    assert ("organization", "organization_id") in fks["plan_header"] and (
        "plan_auditor",
        "auditor_id",
    ) in fks["plan_member"]
    idx = {r[1] for r in con.execute("pragma index_list(plan_cycle)")} | {
        r[1] for r in con.execute("pragma index_list(plan_member)")
    }
    assert {"uq_plan_cycle_key", "uq_plan_member"} <= idx  # unicité d'un cycle et d'un membre par mission
    con.execute("pragma foreign_keys=on")
    with pytest.raises(sqlite3.IntegrityError):  # une tâche ne peut pas désigner une mission inexistante
        con.execute(
            "insert into plan_task(id, engagement_id, title, step, work_type, priority, hours_basis, status, origin, "
            "review_required, created_by, created_at, updated_at) values ('x','inconnue','t','tests','other','medium',"
            "'unset','planned','manual',1,'a','2026-01-01','2026-01-01')"
        )
    con.close()
    # les anciennes données restent lisibles et identiques
    assert client.get(f"/api/organizations/{org}/audits/{aid}").json() == mission_before
    assert client.get(f"/api/organizations/{org}/audits/{aid}/lead-schedule").json() == lead_before

    # 6. nouvelle planification
    client2 = _client(url, settings)
    a2 = ps.Api(client2)
    a2.post(f"{plan}/cycles/seed", {"author": ps.CHEF}, expect=201)
    a2.patch(f"{plan}/cycles/sales", {"author": ps.CHEF, "status": "included"})
    a2.post(f"{plan}/objectives/generate", {"author": ps.CHEF}, expect=201)
    n_obj = len(a2.get(f"{plan}/objectives")["objectives"])
    assert n_obj >= 1

    # 7-8. redémarrage : nouvelle application, nouvelle connexion, même fichier
    client3 = _client(url, settings)
    assert len(client3.get(f"{plan}/objectives").json()["objectives"]) == n_obj
    assert (
        next(c for c in client3.get(f"{plan}/scope").json()["cycles"] if c["key"] == "sales")["status"]
        == "included"
    )

    # 9. sauvegarde après planification, modification, restauration
    bak1 = tmp_path / "after_plan.bak"
    s1 = sqlite3.connect(db)
    d1 = sqlite3.connect(bak1)
    s1.backup(d1)
    s1.close()
    d1.close()
    ps.Api(client3).post(
        f"{plan}/objectives",
        {
            "author": ps.CHEF,
            "title": "Ajouté après la sauvegarde",
            "cycle_key": "sales",
            "assertions": ["existence"],
        },
        expect=201,
    )
    assert len(client3.get(f"{plan}/objectives").json()["objectives"]) == n_obj + 1
    for sidecar in (Path(str(db) + "-wal"), Path(str(db) + "-shm")):
        sidecar.unlink(missing_ok=True)
    db.write_bytes(bak1.read_bytes())  # restauration (le service est arrêté dans la procédure réelle)
    client4 = _client(url, settings)
    assert (
        len(client4.get(f"{plan}/objectives").json()["objectives"]) == n_obj
    )  # l'ajout postérieur a disparu
    assert client4.get(f"/api/organizations/{org}/audits/{aid}").json() == mission_before
    # restauration de la sauvegarde d'AVANT migration, puis remigration : même résultat
    db.write_bytes(bak0.read_bytes())
    assert not NEW_TABLES & set(inspect(create_engine(url)).get_table_names())
    _migrate(url, "head")
    assert _counts(db)["accounting_entry"] == old["accounting_entry"]

    # retour arrière : données existantes intactes, tables de planification retirées (la planification est perdue)
    ps.Api(_client(url, settings)).post(f"{plan}/cycles/seed", {"author": ps.CHEF}, expect=201)
    _migrate(url, "0013", down=True)
    after_down = _counts(db)
    assert not NEW_TABLES & set(after_down)
    for t, n in old.items():
        assert after_down[t] == n, t


def test_models_match_migration(tmp_path: Path) -> None:
    """Les colonnes créées par la migration correspondent aux modèles (aucune dérive entre `create_all` et Alembic)."""
    from app.persistence.models import Base

    url = f"sqlite:///{(tmp_path / 'drift.db').as_posix()}"
    _migrate(url, "head")
    insp = inspect(create_engine(url))
    drift: dict[str, Any] = {}
    for t in sorted(NEW_TABLES):
        model_cols = {c.name for c in Base.metadata.tables[t].columns}
        db_cols = {c["name"] for c in insp.get_columns(t)}
        if model_cols != db_cols:
            drift[t] = {
                "model_only": sorted(model_cols - db_cols),
                "migration_only": sorted(db_cols - model_cols),
            }
    assert drift == {}
    with create_engine(url).connect() as conn:
        assert conn.execute(text("select count(*) from plan_header")).scalar() == 0


def test_migration_0016_downgrade_and_upgrade_preserve_planning_data(tmp_path: Path, settings: Settings) -> None:
    """0016 (corrections de mapping, checklist, grille RND, compétences vérifiées, filiation des risques) : un retour à 0015
    conserve les tables et colonnes antérieures avec leurs données ; la remontée recrée les objets avec leurs valeurs par
    défaut. Les données propres à 0016 sont perdues au retour arrière : d'où la sauvegarde exigée avant migration."""
    db = tmp_path / "m16.db"
    url = f"sqlite:///{db.as_posix()}"
    _migrate(url, "head")
    client = _client(url, settings)
    org = client.post("/api/organizations", json={"name": "Dossier 0016 (fictif)"}).json()["id"]
    client.patch(f"/api/organizations/{org}", json={"chart_of_accounts": "SYSCOHADA"})
    ps.load_dataset(client, org, Importer(client, org))
    a = ps.Api(client)
    aid = ps.create_mission(a, org)
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    a.post(f"{b}/cycles/seed", {"author": ps.CHEF}, expect=201)
    a.put(f"{b}/mapping/overrides", {"author": ps.CHEF, "accounts": ["601000"], "cycle_key": "inventory", "justification": "Achats de marchandises : stocks (test)."})
    a.post(f"{b}/checklist/generate", {"author": ps.CHEF}, expect=201)
    client.post("/api/planning/auditors", json={"name": "Test", "experience": "senior", "skills": ["ventes"], "verified_skills": ["ventes"]})
    before = _counts(db)
    assert before["plan_account_override"] == 1 and before["plan_checklist_item"] > 0
    _migrate(url, "0015", down=True)
    con = sqlite3.connect(db)
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        assert not {"plan_account_override", "plan_checklist_item", "plan_risk_grid"} & tables
        cols = {r[1] for r in con.execute("pragma table_info(plan_auditor)")}
        assert "verified_skills" not in cols and "skills" in cols
        assert con.execute("select count(*) from plan_auditor").fetchone()[0] == before["plan_auditor"]
        assert con.execute("select count(*) from plan_cycle").fetchone()[0] == before["plan_cycle"]
    finally:
        con.close()
    _migrate(url, "head")
    after = _counts(db)
    assert after["plan_auditor"] == before["plan_auditor"] and after["plan_cycle"] == before["plan_cycle"]
    assert after["plan_account_override"] == 0 and after["plan_checklist_item"] == 0  # perdus au retour arrière (sauvegarde requise)
    con = sqlite3.connect(db)
    try:
        assert con.execute("select verified_skills from plan_auditor limit 1").fetchone()[0] == "[]"  # valeur par défaut
        assert "grid_version" in {r[1] for r in con.execute("pragma table_info(plan_risk)")}
    finally:
        con.close()


KN_TABLES = {"kn_sheet", "kn_actor", "kn_evidence", "kn_interview", "kn_observation", "kn_procedure", "kn_process", "kn_item", "kn_risk_link", "kn_dossier", "kn_system", "kn_responsibility"}


def test_migration_0017_is_additive_matches_models_and_downgrades_cleanly(tmp_path: Path, settings: Settings) -> None:
    """Étape II (0017) : schéma additif — aucune table de la planification n'est modifiée ; les modèles correspondent à la
    migration ; le retour à 0016 supprime seulement les tables kn_* et conserve la planification."""
    from app.persistence.models import Base

    db = tmp_path / "m17.db"
    url = f"sqlite:///{db.as_posix()}"
    _migrate(url, "head")
    insp = inspect(create_engine(url))
    assert set(insp.get_table_names()) >= KN_TABLES
    for t in sorted(KN_TABLES):
        assert {c.name for c in Base.metadata.tables[t].columns} == {c["name"] for c in insp.get_columns(t)}, t
    client = _client(url, settings)
    org = client.post("/api/organizations", json={"name": "Dossier 0017 (fictif)"}).json()["id"]
    a = ps.Api(client)
    ps.load_dataset(client, org, Importer(client, org))
    aid = ps.create_mission(a, org)
    a.post(f"/api/organizations/{org}/audits/{aid}/plan/cycles/seed", {"author": ps.CHEF}, expect=201)
    a.post(f"/api/organizations/{org}/audits/{aid}/knowledge/actors", {"author": ps.CHEF, "name": "DAF", "kind": "function"}, expect=201)
    before = _counts(db)
    _migrate(url, "0016", down=True)
    con = sqlite3.connect(db)
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        assert not KN_TABLES & tables
        assert con.execute("select count(*) from plan_cycle").fetchone()[0] == before["plan_cycle"]
    finally:
        con.close()
    _migrate(url, "head")
    con = sqlite3.connect(db)
    try:
        assert con.execute("select count(*) from kn_actor").fetchone()[0] == 0  # perdu au retour arrière (sauvegarde requise)
        assert con.execute("select count(*) from plan_cycle").fetchone()[0] == before["plan_cycle"]
    finally:
        con.close()
