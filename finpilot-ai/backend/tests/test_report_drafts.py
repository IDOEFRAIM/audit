"""Lot 5 : rapport editable (brouillon, commentaires, sections libres, finalisation, revision)."""

from io import BytesIO
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from tests.conftest import Importer
from tests.test_analysis_api import J_HEADER, TWO_MONTHS, load

MARCH = (
    J_HEADER + "M3,2024-03-10,701000,,800,XOF\nM3,2024-03-10,601000,300,,XOF\nM3,2024-03-10,521000,500,,XOF\n"
).encode()


@pytest.fixture
def two_months(client: TestClient, org_id: str, imp: Importer) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    load(imp, "journal", "j.csv", TWO_MONTHS)
    return org_id


def base(o: str) -> str:
    return f"/api/organizations/{o}/report-drafts"


def pdf_text(content: bytes) -> str:
    assert content.startswith(b"%PDF")
    return "\n".join(p.extract_text() for p in PdfReader(BytesIO(content)).pages)


def new_draft(client: TestClient, o: str, **body: object) -> dict:  # type: ignore[type-arg]
    r = client.post(base(o), json=body)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def patch(client: TestClient, o: str, d: dict, **body: object):  # type: ignore[no-untyped-def,type-arg]
    return client.patch(f"{base(o)}/{d['id']}", json={"expected_revision": d["revision"], **body})


def sec(d: dict, key: str) -> dict:  # type: ignore[type-arg]
    return next(s for s in d["sections"] if s["key"] == key)


def run_inv(client: TestClient, o: str) -> str:
    r = client.post(
        f"/api/organizations/{o}/investigations",
        json={"aggregate": "expenses", "period_a": "2024-01", "period_b": "2024-02"},
    )
    assert r.status_code == 200, r.text
    return str(r.json()["run_id"])


def test_create_draft_has_engine_sections_and_data_version(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    assert d["status"] == "draft" and d["revision"] == 1 and d["stale"] is False
    assert d["data_version"]["number"] == 1
    keys = [s["key"] for s in d["sections"]]
    assert keys[:2] == ["summary", "indicators"] and keys[-1] == "sources" and "comparison" in keys
    assert all(s["origin"] == "engine" and s["commentary"] == "" and s["included"] for s in d["sections"])
    # chiffres du moteur, formates en texte (jamais calcules cote client)
    assert "Données insuffisantes" in str(sec(d, "indicators")["blocks"])
    assert "-60,00 %" in str(sec(d, "comparison")["blocks"])


def test_empty_dossier_refused(client: TestClient, org_id: str) -> None:
    assert client.post(base(org_id), json={}).status_code == 422


def test_commentary_and_inclusion_are_editable_figures_are_not(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    before = sec(d, "comparison")["blocks"]
    r = patch(
        client,
        two_months,
        d,
        title="Rapport clôture janvier-février",
        edits={
            "comparison": {"commentary": "Baisse du résultat expliquée par la hausse des achats."},
            "accounts": {"included": False},
        },
    )
    assert r.status_code == 200, r.text
    d2 = r.json()
    assert d2["revision"] == 2 and d2["title"] == "Rapport clôture janvier-février"
    assert sec(d2, "comparison")["commentary"].startswith("Baisse du résultat")
    assert sec(d2, "comparison")["blocks"] == before  # chiffres inchangés
    assert sec(d2, "accounts")["included"] is False
    # tentative de modifier un chiffre : refus (champs inconnus interdits) ; titre calculé non modifiable
    assert patch(client, two_months, d2, edits={"comparison": {"blocks": []}}).status_code == 422
    assert patch(client, two_months, d2, edits={"comparison": {"title": "x"}}).status_code == 422


def test_optimistic_concurrency(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    assert patch(client, two_months, d, edits={"summary": {"commentary": "A"}}).status_code == 200
    r = patch(client, two_months, d, edits={"summary": {"commentary": "B"}})  # révision périmée
    assert r.status_code == 409
    assert client.get(f"{base(two_months)}/{d['id']}").json()["sections"][0]["commentary"] == "A"


def test_required_section_and_calculated_sections_protected(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    assert patch(client, two_months, d, edits={"sources": {"included": False}}).status_code == 422
    assert patch(client, two_months, d, remove_sections=["comparison"]).status_code == 422
    assert patch(client, two_months, d, edits={"nope": {"commentary": "x"}}).status_code == 404


def test_free_sections_add_remove_and_limit(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    d = patch(
        client, two_months, d, add_free_sections=[{"title": "Contexte client", "text": "Clôture annuelle."}]
    ).json()
    free = [s for s in d["sections"] if s["origin"] == "user"]
    assert len(free) == 1 and free[0]["blocks"] == [] and free[0]["key"].startswith("free:")
    keys = [s["key"] for s in d["sections"]]
    assert keys.index(free[0]["key"]) < keys.index("sources")  # avant les sources/limites
    d = patch(
        client, two_months, d, edits={free[0]["key"]: {"title": "Contexte", "commentary": "Mis à jour"}}
    ).json()
    assert sec(d, free[0]["key"])["title"] == "Contexte"
    d = patch(client, two_months, d, remove_sections=[free[0]["key"]]).json()
    assert not [s for s in d["sections"] if s["origin"] == "user"]
    for i in range(4):
        d = patch(client, two_months, d, add_free_sections=[{"title": f"S{i}"}] * 5).json()
    assert patch(client, two_months, d, add_free_sections=[{"title": "de trop"}]).status_code == 422


def test_investigation_section_with_provenance(client: TestClient, two_months: str) -> None:
    rid = run_inv(client, two_months)
    d = new_draft(client, two_months, investigation_run_ids=[rid, rid])  # doublon ignoré
    invs = [s for s in d["sections"] if s["kind"] == "investigation"]
    assert len(invs) == 1 and invs[0]["run_id"] == rid
    flat = str(invs[0]["blocks"])
    assert "Données V1" in flat and "601000" in flat and "non démontrées" in flat
    assert "Réconciliation" in flat and "exacte" in flat


def test_unknown_investigation_refused(client: TestClient, two_months: str) -> None:
    assert client.post(base(two_months), json={"investigation_run_ids": ["0" * 32]}).status_code == 404


def test_investigation_on_older_version_refused(client: TestClient, two_months: str, imp: Importer) -> None:
    rid = run_inv(client, two_months)
    load(imp, "journal", "mars.csv", MARCH)  # V2
    r = client.post(base(two_months), json={"investigation_run_ids": [rid]})
    assert r.status_code == 409 and "relancez" in r.json()["error"]["message"]


def test_preview_is_labelled_draft_and_skips_excluded_sections(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    d = patch(
        client,
        two_months,
        d,
        edits={
            "comparison": {"included": False},
            "summary": {"commentary": "Note <b>importante</b> & utile"},
        },
    ).json()
    r = client.get(f"{base(two_months)}/{d['id']}/preview.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    t = pdf_text(r.content)
    assert "BROUILLON" in t and "Données V1" in t and "règles 2026.1" in t
    assert "Comparaison 2024-01" not in t
    assert "Commentaire rédigé par l'utilisateur" in t
    assert "<b>importante</b> & utile" in t  # texte littéral, balisage neutralisé


def test_finalize_creates_immutable_report_with_version(
    client: TestClient, two_months: str, engine: Engine
) -> None:
    rid = run_inv(client, two_months)
    d = new_draft(client, two_months, investigation_run_ids=[rid])
    d = patch(
        client, two_months, d, edits={"summary": {"commentary": "Résultat conforme aux attentes."}}
    ).json()
    r = client.post(f"{base(two_months)}/{d['id']}/finalize", json={"expected_revision": d["revision"]})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["status"] == "finalized" and f["report_id"] and f["stale_at_finalization"] is False
    pdf = client.get(f"/api/organizations/{two_months}/reports/{f['report_id']}/pdf")
    t = pdf_text(pdf.content)
    for expected in (
        "Version finale",
        "Données V1",
        "Investigation — Charges",
        "Résultat conforme",
        "Sources, hypothèses et limites",
        "non démontrées",
        "SHA-256",
    ):
        assert expected in t, expected
    assert "BROUILLON" not in t and "non finalisé" not in t
    rows = client.get(f"/api/organizations/{two_months}/reports").json()
    assert rows[0]["data_version_number"] == 1 and rows[0]["stale"] is False
    # immuable
    assert patch(client, two_months, f, edits={"summary": {"commentary": "x"}}).status_code == 409
    again = client.post(f"{base(two_months)}/{d['id']}/finalize", json={"expected_revision": f["revision"]})
    assert again.status_code == 409
    with Session(engine) as s:
        assert (
            s.execute(text("select data_version_id from analysis_report")).scalar() == f["data_version"]["id"]
        )


def test_finalize_with_outdated_revision_refused(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    patch(client, two_months, d, edits={"summary": {"commentary": "A"}})
    r = client.post(f"{base(two_months)}/{d['id']}/finalize", json={"expected_revision": d["revision"]})
    assert r.status_code == 409


def test_draft_becomes_stale_and_finalization_needs_explicit_consent(
    client: TestClient, two_months: str, imp: Importer
) -> None:
    d = new_draft(client, two_months)
    load(imp, "journal", "mars.csv", MARCH)  # V2 : le brouillon est sur V1
    cur = client.get(f"{base(two_months)}/{d['id']}").json()
    assert (
        cur["stale"] is True and cur["current_version"]["number"] == 2 and cur["data_version"]["number"] == 1
    )
    body = {"expected_revision": cur["revision"]}
    r = client.post(f"{base(two_months)}/{d['id']}/finalize", json=body)
    assert r.status_code == 409 and "révision" in r.json()["error"]["message"]
    r = client.post(f"{base(two_months)}/{d['id']}/finalize", json={**body, "accept_stale": True})
    assert r.status_code == 200 and r.json()["stale_at_finalization"] is True
    t = pdf_text(client.get(f"/api/organizations/{two_months}/reports/{r.json()['report_id']}/pdf").content)
    assert "ATTENTION" in t and "version actuelle V2" in t and "Données V1" in t
    rows = client.get(f"/api/organizations/{two_months}/reports").json()
    assert rows[0]["stale"] is True and rows[0]["data_version_number"] == 1  # PDF existant signalé obsolète


def test_revise_recomputes_figures_and_carries_comments(
    client: TestClient, two_months: str, imp: Importer
) -> None:
    rid = run_inv(client, two_months)
    d = new_draft(client, two_months, investigation_run_ids=[rid])
    d = patch(
        client,
        two_months,
        d,
        add_free_sections=[{"title": "Contexte", "text": "Client en croissance."}],
        edits={"summary": {"commentary": "Synthèse relue."}, "anomalies": {"included": False}},
    ).json()
    load(imp, "journal", "mars.csv", MARCH)  # V2
    r = client.post(f"{base(two_months)}/{d['id']}/revise")
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["id"] != d["id"] and n["previous_draft_id"] == d["id"] and n["data_version"]["number"] == 2
    assert n["stale"] is False and n["status"] == "draft"
    assert sec(n, "summary")["commentary"] == "Synthèse relue." and sec(n, "anomalies")["included"] is False
    assert [s for s in n["sections"] if s["origin"] == "user"][0]["commentary"] == "Client en croissance."
    inv = next(s for s in n["sections"] if s["kind"] == "investigation")
    assert inv["run_id"] != rid and "Données V2" in str(inv["blocks"])  # enquête recalculée sur V2
    assert "2024-03" in str(sec(n, "summary")["blocks"])  # chiffres recalculés
    old = client.get(f"{base(two_months)}/{d['id']}").json()  # l'original est intact
    assert old["data_version"]["number"] == 1 and old["revision"] == d["revision"] and old["stale"] is True


def test_revise_a_finalized_report_keeps_the_final_pdf(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    f = client.post(f"{base(two_months)}/{d['id']}/finalize", json={"expected_revision": 1}).json()
    n = client.post(f"{base(two_months)}/{d['id']}/revise").json()
    assert n["status"] == "draft" and n["report_id"] is None
    assert client.get(f"/api/organizations/{two_months}/reports/{f['report_id']}/pdf").status_code == 200


def test_isolation_between_dossiers(client: TestClient, two_months: str) -> None:
    d = new_draft(client, two_months)
    other = client.post("/api/organizations", json={"name": "Autre"}).json()["id"]
    assert client.get(f"{base(other)}/{d['id']}").status_code == 404
    assert client.get(f"{base(other)}/{d['id']}/preview.pdf").status_code == 404
    assert client.post(f"{base(other)}/{d['id']}/revise").status_code == 404
    assert client.get(base(other)).json() == []


def test_archived_dossier_refuses_new_drafts(client: TestClient, two_months: str) -> None:
    client.patch(f"/api/organizations/{two_months}", json={"status": "archived"})
    assert client.post(base(two_months), json={}).status_code == 409


def test_migration_0004_is_additive(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    eng = create_engine(url)
    with eng.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0003")
    with eng.begin() as conn:
        conn.execute(
            text(
                "insert into organization (id,name,chart_of_accounts,default_currency,created_at,status) "
                "values ('o1','Ancien','SYSCOHADA','XOF','2026-01-01 00:00:00','active')"
            )
        )
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    with eng.connect() as c:
        assert c.execute(text("select name from organization")).scalar() == "Ancien"
        assert c.execute(text("select count(*) from report_draft")).scalar() == 0
    with eng.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0003")
    with eng.connect() as c:
        assert c.execute(text("select name from organization")).scalar() == "Ancien"
