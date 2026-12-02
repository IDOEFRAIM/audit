"""Module d'audit : tests de dépistage, échantillonnage reproductible, feuilles de travail, revues, clôture.

Les valeurs attendues sont calculées ici à la main sur un jeu fictif, sans le moteur. Aucun appel LLM."""

from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app.audit import engine as eng
from tests.conftest import Importer

CONCL = "Conclusion de test saisie par l'auditeur (fictive)."
HEADER = "entry_id,entry_date,account_code,debit,credit,currency,description\n"
ROWS = [
    # pièce, date, compte, débit, crédit, libellé
    ("P001", "2024-01-10", "601000", "1000000", "", "Achat"),
    ("P001", "2024-01-10", "521000", "", "1000000", "Achat"),
    ("P002", "2024-01-15", "521000", "250000", "", "Vente"),
    ("P002", "2024-01-15", "701000", "", "250000", "Vente"),
    ("P004", "2024-01-20", "601000", "3200", "", "Frais"),
    ("P004", "2024-01-20", "401000", "", "3200", "Frais"),
    ("P005", "2024-01-31", "622000", "1500000", "", ""),
    ("P005", "2024-01-31", "521000", "", "1500000", ""),
    ("P006", "2024-01-12", "625000", "7000", "", "x"),
    ("P006", "2024-01-12", "521000", "", "7000", "x"),
    ("P007", "2024-01-12", "625000", "7000", "", "x"),
    ("P007", "2024-01-12", "521000", "", "7000", "x"),
    ("P008", "2024-01-18", "601000", "5000", "", "Divers"),
    ("P008", "2024-01-18", "401000", "", "4000", "Divers"),
]


def journal(rows: list[tuple[str, ...]] = ROWS) -> bytes:
    return (HEADER + "".join(",".join(r[:5]) + ",XOF," + r[5] + "\n" for r in rows)).encode()


def load(imp: Importer, rows: list[tuple[str, ...]] = ROWS, name: str = "j.csv", **extra: object) -> None:
    staged, opts, _ = imp.run("journal", name, journal(rows), **extra)
    r = imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True})
    assert r.status_code == 200, r.text


def mission(client: TestClient, org: str, **over: object) -> str:
    body = {
        "title": "Audit janvier 2024 (fictif)",
        "date_from": "2024-01-01",
        "date_to": "2024-01-31",
        "currency": "XOF",
        "materiality": "1000000",
        "created_by": "A. Auditeur",
        "materiality_basis": "Seuil fixé par l'auditeur pour le test (fictif).",
        **over,
    }
    r = client.post(f"/api/organizations/{org}/audits", json=body)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def run(client: TestClient, org: str, aid: str, code: str, **params: object) -> dict:  # type: ignore[type-arg]
    r = client.post(
        f"/api/organizations/{org}/audits/{aid}/tests",
        json={"code": code, "created_by": "A. Auditeur", "params": params},
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_detection_tests_reference_values(client: TestClient, org_id: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org_id)
    unb = run(client, org_id, aid, "unbalanced_entries")["result"]
    assert unb["exceptions_count"] == 1 and "1000" in unb["exceptions"][0]["detail"]
    assert unb["population"] == 14
    dup = run(client, org_id, aid, "duplicate_lines")["result"]
    assert dup["exceptions_count"] == 4
    gap = run(client, org_id, aid, "sequence_gaps")["result"]
    assert [e["entry_id"] for e in gap["exceptions"]] == ["P003"]
    above = run(client, org_id, aid, "above_materiality")["result"]
    assert above["exceptions_count"] == 4 and above["exceptions"][0]["debit"] in ("1500000.0000", "0.0000")
    rnd = run(client, org_id, aid, "round_amounts")["result"]
    assert rnd["exceptions_count"] == 4 and rnd["summary"]["round_lines"] == 12
    assert rnd["summary"]["share"] == round(12 / 14, 4)
    pe = run(client, org_id, aid, "period_end")["result"]
    assert pe["exceptions_count"] == 2 and pe["params"]["period_end"] == "2024-01-31"
    md = run(client, org_id, aid, "missing_description")["result"]
    assert md["exceptions_count"] == 2
    bf = run(client, org_id, aid, "benford")["result"]
    assert (
        bf["status"] == "insufficient" and "300" in bf["reason"]
    )  # jamais une conclusion sur trop peu de données
    assert "irrégularité" in unb["limits"]


def test_benford_with_enough_data() -> None:
    from datetime import date

    lines = [
        eng.AuditLine(
            i, f"P{i}", date(2024, 1, 1), "601000", Decimal(10 ** (i % 3) * (1 + i % 9)), Decimal(0), "x"
        )
        for i in range(1, 400)
    ]
    res = eng.run_test("benford", lines, Decimal(1), eng.TestParams())
    assert res.status == "completed" and res.summary["n"] == 399
    assert 0 <= res.summary["mad"] < 1 and len(res.summary["digits"]) == 9
    assert "non normatifs" in res.summary["reading"]


def test_sequence_gaps_not_applicable_for_free_ids(client: TestClient, org_id: str, imp: Importer) -> None:
    rows = [
        ("ABC", "2024-01-05", "601000", "10", "", "a"),
        ("ABC", "2024-01-05", "401000", "", "10", "a"),
        ("X-1-Z", "2024-01-06", "601000", "10", "", "a"),
        ("X-1-Z", "2024-01-06", "401000", "", "10", "a"),
    ]
    load(imp, rows)
    aid = mission(client, org_id)
    r = run(client, org_id, aid, "sequence_gaps")["result"]
    assert r["status"] == "not_applicable" and r["exceptions_count"] == 0


def test_no_data_in_scope_is_insufficient_not_zero(client: TestClient, org_id: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org_id, date_from="2025-01-01", date_to="2025-01-31")
    r = run(client, org_id, aid, "above_materiality")["result"]
    assert r["status"] == "insufficient" and r["population"] == 0 and r["reason"]


def test_sampling_is_reproducible_and_key_items_selected(
    client: TestClient, org_id: str, imp: Importer
) -> None:
    load(imp)
    aid = mission(client, org_id)
    url = f"/api/organizations/{org_id}/audits/{aid}/samples"
    spec = {"method": "random", "size": 4, "seed": 42}
    a = client.post(url, json={"created_by": "A", "spec": spec}).json()["result"]
    b = client.post(url, json={"created_by": "A", "spec": spec}).json()["result"]
    assert a["items"] == b["items"] and a["selected"] == 4 and a["seed"] == 42
    c = client.post(url, json={"created_by": "A", "spec": {"method": "random", "size": 4, "seed": 7}})
    assert c.json()["result"]["seed"] == 7
    # sans graine fournie, la graine tirée est enregistrée (donc rejouable)
    d = client.post(url, json={"created_by": "A", "spec": {"method": "random", "size": 2}}).json()["result"]
    e = client.post(url, json={"created_by": "A", "spec": {"method": "random", "size": 2, "seed": d["seed"]}})
    assert e.json()["result"]["items"] == d["items"]
    m = client.post(
        url, json={"created_by": "A", "spec": {"method": "mus", "interval": "1000000", "seed": 1}}
    )
    assert m.status_code == 201
    mus = m.json()["result"]
    keys = [i for i in mus["items"] if i["detail"].startswith("élément clé")]
    assert len(keys) == 4 and mus["population"] == 14
    assert "extrapole" in mus["limits"]
    bad = client.post(url, json={"created_by": "A", "spec": {"method": "mus", "seed": 1}})
    assert bad.status_code == 409


def test_reviews_close_and_stale(client: TestClient, org_id: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org_id)
    base = f"/api/organizations/{org_id}/audits/{aid}"
    w = run(client, org_id, aid, "above_materiality")
    wid = w["id"]
    # clôture impossible sans conclusion
    r = client.post(f"{base}/close", json={"closed_by": "A. Auditeur", "conclusion": CONCL})
    assert r.status_code == 409 and "sans conclusion" in r.json()["error"]["message"]
    # revue : relecteur et statut obligatoires, élément inconnu refusé
    rv = f"{base}/workpapers/{wid}/reviews"
    assert client.post(rv, json={"status": "bogus", "text": "x", "reviewer": "A"}).status_code == 409
    assert (
        client.post(
            rv, json={"status": "explained", "text": "x", "reviewer": "A", "item_ref": "9999"}
        ).status_code
        == 409
    )
    item = w["result"]["exceptions"][0]["source_row"]
    ok = client.post(
        rv,
        json={
            "status": "explained",
            "text": "Facture vue.",
            "reviewer": "A. Auditeur",
            "item_ref": str(item),
        },
    )
    assert ok.status_code == 201
    # une revue d'élément ne conclut pas la feuille
    assert client.post(f"{base}/close", json={"closed_by": "A", "conclusion": CONCL}).status_code == 409
    assert (
        client.post(
            rv, json={"status": "explained", "text": "Pièces justificatives vues.", "reviewer": "A. Auditeur"}
        ).status_code
        == 201
    )
    wp = client.get(f"{base}/workpapers").json()[0]
    assert wp["conclusion"] == "explained" and len(wp["reviews"]) == 2 and wp["stale"] is False
    # nouvelle donnée : la feuille devient obsolète, clôture refusée
    load(
        imp,
        [("P100", "2024-01-09", "601000", "1", "", "n"), ("P100", "2024-01-09", "401000", "", "1", "n")],
        "j2.csv",
        mode="complete",
    )
    wp = client.get(f"{base}/workpapers").json()[0]
    assert wp["stale"] is True
    refused = client.post(f"{base}/close", json={"closed_by": "A. Auditeur", "conclusion": CONCL})
    assert refused.status_code == 409 and "antérieure" in refused.json()["error"]["message"]
    # on rejoue le test sur la nouvelle version : l'ancienne feuille reste intacte (stale), la nouvelle conclut
    w2 = run(client, org_id, aid, "above_materiality")
    assert w2["id"] != wid and w2["data_version_id"] != w["data_version_id"]
    assert w["result"] == client.get(f"{base}/workpapers").json()[0]["result"]  # résultat figé


def test_close_makes_engagement_immutable(client: TestClient, org_id: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org_id)
    base = f"/api/organizations/{org_id}/audits/{aid}"
    w = run(client, org_id, aid, "duplicate_lines")
    client.post(
        f"{base}/workpapers/{w['id']}/reviews",
        json={"status": "unresolved", "text": "À suivre avec le client.", "reviewer": "A. Auditeur"},
    )
    c = client.post(f"{base}/close", json={"closed_by": "A. Auditeur", "conclusion": CONCL})
    assert c.status_code == 200 and c.json()["status"] == "closed" and c.json()["closed_by"] == "A. Auditeur"
    assert client.post(f"{base}/tests", json={"code": "benford", "created_by": "A"}).status_code == 409
    assert (
        client.post(
            f"{base}/workpapers/{w['id']}/reviews", json={"status": "explained", "text": "y", "reviewer": "A"}
        ).status_code
        == 409
    )
    csv = client.get(f"{base}/export.csv")
    assert csv.status_code == 200 and "Lignes en double" in csv.text and "Outil d'aide à l'audit" in csv.text


def test_validation_and_isolation(client: TestClient, org_id: str, imp: Importer) -> None:
    load(imp)
    url = f"/api/organizations/{org_id}/audits"
    good = {
        "title": "t",
        "date_from": "2024-01-01",
        "date_to": "2024-01-31",
        "currency": "XOF",
        "materiality": "10",
        "materiality_basis": "justification",
        "created_by": "A",
    }
    assert client.post(url, json={**good, "materiality": "0"}).status_code == 422  # seuil jamais implicite
    assert client.post(url, json={k: v for k, v in good.items() if k != "materiality"}).status_code == 422
    assert client.post(url, json={**good, "date_to": "2023-12-01"}).status_code == 409
    assert client.post(url, json={**good, "extra": 1}).status_code == 422
    other = client.post("/api/organizations", json={"name": "Autre (démo)"}).json()["id"]
    aid = client.post(url, json=good).json()["id"]
    assert client.get(f"/api/organizations/{other}/audits/{aid}").status_code == 404
    assert client.post(f"{url}/{aid}/tests", json={"code": "nope", "created_by": "A"}).status_code == 404
    cat = client.get("/api/audit/tests").json()
    assert {c["code"] for c in cat} == set(eng.META)


def test_migration_0007_is_additive(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    eng_ = create_engine(url)
    new = {"audit_engagement", "audit_workpaper", "audit_review"}
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    assert new <= set(inspect(eng_).get_table_names())
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0006")
    names = set(inspect(eng_).get_table_names())
    assert not new & names and "organization" in names
