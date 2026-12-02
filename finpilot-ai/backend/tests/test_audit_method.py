"""Démarche d'audit en 7 étapes : prise de connaissance, contrôle interne, suivi des recommandations."""

from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.audit import method as mt
from tests.conftest import Importer
from tests.test_audit import CONCL, load, mission, run


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def b(o: str, aid: str) -> str:
    return f"/api/organizations/{o}/audits/{aid}"


def test_knowledge_sections_saved_and_counted(client: TestClient, org: str) -> None:
    aid = mission(client, org)
    got = client.get(f"{b(org, aid)}/knowledge").json()
    assert len(got["sections"]) == 7 and all(s["text"] == "" for s in got["sections"])
    r = client.put(f"{b(org, aid)}/knowledge/activity", json={"text": "Négoce de matériaux.", "by": "A"})
    assert r.status_code == 200
    s = {x["key"]: x for x in r.json()["sections"]}
    assert s["activity"]["text"] == "Négoce de matériaux." and s["activity"]["by"] == "A"
    ph = {p["number"]: p for p in client.get(f"{b(org, aid)}/phases").json()}
    assert ph[2]["state"] == "in_progress" and ph[2]["detail"] == "1/7 sections rédigées"
    # une section vidée n'est plus comptée ; une clé inconnue est refusée
    client.put(f"{b(org, aid)}/knowledge/activity", json={"text": " ", "by": "A"})
    ph = {p["number"]: p for p in client.get(f"{b(org, aid)}/phases").json()}
    assert ph[2]["state"] == "not_started"
    assert client.put(f"{b(org, aid)}/knowledge/zzz", json={"text": "x", "by": "A"}).status_code == 404


def test_controls_crud_summary_and_validation(client: TestClient, org: str) -> None:
    aid = mission(client, org)
    key = client.get(f"{b(org, aid)}/planning").json()["cycles"][0]["key"]
    body = {
        "cycle": key,
        "risk": "Achats non autorisés",
        "risk_level": "high",
        "control": "Double validation des bons de commande",
        "created_by": "A",
    }
    assert client.post(f"{b(org, aid)}/controls", json={**body, "cycle": "inconnu"}).status_code == 409
    c = client.post(f"{b(org, aid)}/controls", json=body)
    assert c.status_code == 201, c.text
    cid = c.json()["id"]
    assert c.json()["design"] == "not_assessed" and c.json()["operating"] == "not_tested"
    client.patch(f"{b(org, aid)}/controls/{cid}", json={"design": "deficient"})
    out = client.get(f"{b(org, aid)}/controls").json()
    assert out["summary"] == {
        "total": 1,
        "design_assessed": 1,
        "design_deficient": 1,
        "operating_tested": 0,
        "operating_deficient": 0,
        "high_risk": 1,
        "without_procedure": 1,
    }
    assert client.patch(f"{b(org, aid)}/controls/{cid}", json={"procedure_id": "nope"}).status_code == 404
    assert client.post(f"{b(org, aid)}/controls", json={**body, "design": "bien"}).status_code == 422


def _finding(client: TestClient, org: str, aid: str) -> str:
    f = client.post(
        f"{b(org, aid)}/findings",
        json={
            "title": "Séparation des tâches",
            "observation": "Le même agent saisit et valide.",
            "risk": "high",
            "recommendation": "Séparer les rôles.",
            "created_by": "A",
        },
    ).json()
    return str(f["id"])


def test_followup_requires_communication_and_works_after_closure(
    client: TestClient, org: str, imp: Importer
) -> None:
    load(imp)
    aid = mission(client, org)
    wid = run(client, org, aid, "unbalanced_entries")["id"]
    client.post(
        f"{b(org, aid)}/workpapers/{wid}/reviews",
        json={"status": "explained", "text": "Écart relevé.", "reviewer": "B"},
    )
    fid = _finding(client, org, aid)
    client.put(f"{b(org, aid)}/knowledge/activity", json={"text": "Négoce de matériaux.", "by": "A"})
    key = client.get(f"{b(org, aid)}/planning").json()["cycles"][0]["key"]
    client.post(
        f"{b(org, aid)}/controls",
        json={
            "cycle": key,
            "risk": "Achats non autorisés",
            "risk_level": "high",
            "control": "Double validation des commandes",
            "design": "deficient",
            "created_by": "A",
        },
    )
    note = {"status": "planned", "owner": "DAF", "due_date": "2020-01-31", "by": "A"}
    # point non communiqué : pas de suivi
    assert client.post(f"{b(org, aid)}/findings/{fid}/followup", json=note).status_code == 409
    client.patch(f"{b(org, aid)}/findings/{fid}", json={"status": "communicated"})
    assert client.get(f"{b(org, aid)}/dashboard").json()["blockers"] == []
    assert (
        client.post(f"{b(org, aid)}/close", json={"closed_by": "B", "conclusion": CONCL}).status_code == 200
    )
    # mission clôturée : le dossier est figé, mais le suivi reste possible
    assert client.patch(f"{b(org, aid)}/findings/{fid}", json={"risk": "low"}).status_code == 409
    r = client.post(f"{b(org, aid)}/findings/{fid}/followup", json=note)
    assert r.status_code == 201, r.text
    fu = client.get(f"{b(org, aid)}/followup").json()
    (item,) = fu["items"]
    assert item["status"] == "planned" and item["due_date"] == "2020-01-31" and item["overdue"] is True
    assert fu["summary"] == {"findings": 1, "followed": 1, "implemented": 0, "overdue": 1}
    # mise en œuvre : l'historique est conservé, le retard disparaît
    client.post(f"{b(org, aid)}/findings/{fid}/followup", json={"status": "implemented", "by": "A"})
    fu = client.get(f"{b(org, aid)}/followup").json()
    assert fu["items"][0]["status"] == "implemented" and fu["items"][0]["overdue"] is False
    assert [h["status"] for h in fu["items"][0]["history"]] == ["planned", "implemented"]
    ph = {p["number"]: p for p in client.get(f"{b(org, aid)}/phases").json()}
    assert (
        ph[6]["state"] == "done" and ph[7]["state"] == "done" and ph[7]["detail"] == "1/1 point(s) suivi(s)"
    )
    bad = client.post(f"{b(org, aid)}/findings/{fid}/followup", json={"status": "fait", "by": "A"})
    assert bad.status_code == 422
    # dossier PDF : sections ajoutées dans l'ordre de la démarche, avec les saisies de l'auditeur
    from io import BytesIO

    from pypdf import PdfReader

    pdf = client.get(f"{b(org, aid)}/report.pdf")
    text = " ".join((p.extract_text() or "") for p in PdfReader(BytesIO(pdf.content)).pages)
    text = " ".join(text.split())
    for expected in (
        "2. Prise de connaissance de l'entité",
        "Négoce de matériaux.",
        "3. Évaluation du contrôle interne",
        "Achats non autorisés",
        "Défaillant",
        "Suivi des recommandations",
        "Mise en œuvre",
        "Séparation des tâches",
    ):
        assert expected in text, expected
    assert text.index("2. Prise de connaissance") < text.index("3. Évaluation du contrôle interne")
    assert text.index("Suivi des recommandations") < text.index("Conclusion de l'auditeur")


def test_overdue_uses_given_date_and_future_due_is_not_late() -> None:
    f = SimpleNamespace(
        id="f1", status="communicated", title="t", risk="low", recommendation="r", management_response=None
    )
    fu = SimpleNamespace(
        finding_id="f1",
        status="in_progress",
        owner="X",
        note=None,
        due_date=date(2026, 6, 30),
        created_by="A",
        id="u1",
        created_at=datetime(2026, 1, 1),
    )
    with (
        patch.object(mt, "followups", return_value=[fu]),
        patch.object(mt.work, "findings", return_value=[f]),
    ):
        late = mt.tracking(None, None, today=date(2026, 7, 1))  # type: ignore[arg-type]
        ok = mt.tracking(None, None, today=date(2026, 6, 30))  # type: ignore[arg-type]
    assert late[0]["overdue"] is True and ok[0]["overdue"] is False


def test_migration_0010_is_additive(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    eng_ = create_engine(url)
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    insp = inspect(eng_)
    assert {"audit_control", "audit_followup"} <= set(insp.get_table_names())
    assert "knowledge" in {c["name"] for c in insp.get_columns("audit_engagement")}
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0009")
    insp = inspect(eng_)
    assert not {"audit_control", "audit_followup"} & set(insp.get_table_names())
    assert "knowledge" not in {c["name"] for c in insp.get_columns("audit_engagement")}
