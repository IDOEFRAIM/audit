"""PBC et circularisation : suivi par statuts, écarts, taux de couverture et exports éditables (valeurs à la main)."""

import io
import zipfile
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_audit import mission
from tests.test_audit_mission import lead_dossier


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    return org_id


def url(org: str, aid: str, tail: str = "") -> str:
    return f"/api/organizations/{org}/audits/{aid}/requests{tail}"


def conf(client: TestClient, org: str, aid: str, **over: Any) -> dict[str, Any]:
    body = {
        "kind": "confirmation",
        "title": "Confirmation de solde",
        "counterparty": "Client Alpha SA",
        "account": "411000",
        "book_balance": "50",
        "created_by": "A. Auditeur",
        **over,
    }
    r = client.post(url(org, aid), json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def item(d: dict[str, Any], who: str) -> dict[str, Any]:
    return next(i for i in d["items"] if i.get("counterparty") == who or i["title"] == who)


def test_confirmation_flow_difference_and_explanation(client: TestClient, org: str, imp: Importer) -> None:
    aid = lead_dossier(client, org, imp)
    it = item(conf(client, org, aid), "Client Alpha SA")
    assert it["status"] == "requested" and it["difference"] is None
    rid = it["id"]
    post = lambda **b: client.post(url(org, aid, f"/{rid}/status"), json={"created_by": "A. Auditeur", **b})  # noqa: E731
    assert post(status="sent").status_code == 201
    assert post(status="reminded").status_code == 201
    # une réponse reçue exige le solde indiqué par le tiers
    assert post(status="received").status_code == 409
    d = post(status="received", declared_balance="80").json()
    it = item(d, "Client Alpha SA")
    assert it["difference"] == "30.0000" and it["needs_explanation"] is True  # 80 − 50 : écart non expliqué
    assert d["confirmation_summary"] == {"total": 1, "replied": 1, "no_reply": 0, "to_explain": 1}
    # l'explication exige un commentaire ; sans écart elle serait refusée
    assert post(status="explained").status_code == 409
    d = post(status="explained", note="Facture du 28/12 comptabilisée le 02/01 (décalage de coupure).").json()
    it = item(d, "Client Alpha SA")
    assert (
        it["status"] == "explained"
        and it["needs_explanation"] is False
        and d["confirmation_summary"]["to_explain"] == 0
    )
    assert [h["status"] for h in it["history"]] == [
        "requested",
        "sent",
        "reminded",
        "received",
        "explained",
    ]  # journal conservé


def test_no_difference_cannot_be_explained(client: TestClient, org: str, imp: Importer) -> None:
    aid = lead_dossier(client, org, imp)
    rid = item(conf(client, org, aid), "Client Alpha SA")["id"]
    ok = client.post(
        url(org, aid, f"/{rid}/status"),
        json={"status": "received", "declared_balance": "50", "created_by": "A"},
    )
    assert item(ok.json(), "Client Alpha SA")["difference"] == "0.0000"
    bad = client.post(
        url(org, aid, f"/{rid}/status"), json={"status": "explained", "note": "x", "created_by": "A"}
    )
    assert bad.status_code == 409


def test_coverage_uses_the_balance_or_says_it_cannot(client: TestClient, org: str, imp: Importer) -> None:
    aid = lead_dossier(client, org, imp)
    # balance N : 411000 solde 50 ; 521000 solde 1 300 ; aucun compte 40x
    d = conf(client, org, aid)
    first = item(d, "Client Alpha SA")["id"]
    client.post(
        url(org, aid, f"/{first}/status"),
        json={"status": "received", "declared_balance": "50", "created_by": "A"},
    )
    d = conf(client, org, aid, counterparty="Banque Fictive", account="521000", book_balance="650")
    cov = {c["prefix"]: c for c in d["coverage"]}
    assert (
        cov["41"]["population"] == "50.0000"
        and cov["41"]["selected_pct"] == "100.0"
        and cov["41"]["replied_pct"] == "100.0"
    )
    assert (
        cov["52"]["population"] == "1300.0000"
        and cov["52"]["selected_pct"] == "50.0"
        and cov["52"]["replied_pct"] == "0.0"
    )
    assert cov["40"]["selected_pct"] is None and "Aucun solde" in cov["40"]["reason"]  # pas de faux 0 %


def test_coverage_not_computable_without_balance(client: TestClient, org: str) -> None:
    aid = mission(client, org)
    d = conf(client, org, aid)
    cov = d["coverage"][0]
    assert cov["population"] is None and cov["selected_pct"] is None and cov["reason"]


def test_validation_and_pbc_template(client: TestClient, org: str) -> None:
    aid = mission(client, org)
    assert (
        client.post(url(org, aid), json={"kind": "confirmation", "title": "x", "created_by": "A"}).status_code
        == 409
    )  # tiers requis
    assert (
        client.post(url(org, aid), json={"kind": "inconnu", "title": "x", "created_by": "A"}).status_code
        == 409
    )
    r = client.post(url(org, aid, "/pbc-template"), json={"created_by": "A. Auditeur"})
    assert r.status_code == 201 and r.json()["added"] >= 15
    n = r.json()["pbc_summary"]["total"]
    again = client.post(url(org, aid, "/pbc-template"), json={"created_by": "A. Auditeur"}).json()
    assert again["added"] == 0 and again["pbc_summary"]["total"] == n  # idempotent, rien n'est dupliqué
    pid = again["items"][0]["id"]
    d = client.post(url(org, aid, f"/{pid}/status"), json={"status": "received", "created_by": "A"}).json()
    assert d["pbc_summary"]["received"] == 1
    assert (
        client.post(
            url(org, aid, f"/{pid}/status"), json={"status": "not_applicable", "created_by": "A"}
        ).status_code
        == 409
    )
    # un solde confirmé ne concerne pas une pièce PBC
    assert (
        client.post(
            url(org, aid, f"/{pid}/status"),
            json={"status": "received", "declared_balance": "5", "created_by": "A"},
        ).status_code
        == 409
    )


def test_overdue_pbc(client: TestClient, org: str) -> None:
    aid = mission(client, org)
    d = client.post(
        url(org, aid), json={"kind": "pbc", "title": "Registre", "due_date": "2020-01-01", "created_by": "A"}
    ).json()
    assert d["items"][0]["overdue"] is True and d["pbc_summary"]["overdue"] == 1


def test_exports_are_valid_documents(client: TestClient, org: str, imp: Importer) -> None:
    aid = lead_dossier(client, org, imp)
    conf(client, org, aid)
    conf(client, org, aid, counterparty="Fournisseur <Beta> & Cie", account="401000", book_balance="-1200.5")
    client.post(url(org, aid, "/pbc-template"), json={"created_by": "A"})
    r = client.get(url(org, aid, "/letters.docx"))
    assert r.status_code == 200 and "wordprocessingml" in r.headers["content-type"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert {"[Content_Types].xml", "_rels/.rels", "word/document.xml"} <= set(z.namelist())
    xml = z.read("word/document.xml").decode()
    import xml.dom.minidom as md

    md.parseString(xml)  # XML bien formé, caractères spéciaux échappés
    assert "Client Alpha SA" in xml and "Fournisseur &lt;Beta&gt; &amp; Cie" in xml
    assert (
        "1 200,50" in xml
        and "créditeur" in xml
        and "débiteur" in xml
        and "À relire" not in xml.replace("à relire", "")
    )
    assert xml.count('w:type="page"') == 1  # une lettre par page : 2 lettres, 1 saut
    one = client.get(url(org, aid, "/letters.docx"), params={"ids": "inconnu"})
    assert one.status_code == 409
    w = client.get(url(org, aid, "/pbc.docx"))
    assert w.status_code == 200 and b"word/document.xml" in w.content
    x = client.get(url(org, aid, "/pbc.xlsx"))
    assert x.status_code == 200 and x.content[:2] == b"PK"
    import openpyxl

    ws = openpyxl.load_workbook(io.BytesIO(x.content)).active
    assert ws is not None and ws.cell(1, 2).value == "Pièce demandée" and ws.max_row >= 16


def test_exports_refuse_when_empty(client: TestClient, org: str) -> None:
    aid = mission(client, org)
    assert client.get(url(org, aid, "/pbc.docx")).status_code == 409
    assert client.get(url(org, aid, "/pbc.xlsx")).status_code == 409
    assert client.get(url(org, aid, "/letters.docx")).status_code == 409


def test_migration_0012_is_additive(tmp_path) -> None:  # type: ignore[no-untyped-def]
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
    tables = {"audit_request", "audit_request_event"}
    with e.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    assert tables <= set(inspect(e).get_table_names())
    with e.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0011")
    assert not tables & set(inspect(e).get_table_names())
    assert "audit_bank_match" in inspect(e).get_table_names()
