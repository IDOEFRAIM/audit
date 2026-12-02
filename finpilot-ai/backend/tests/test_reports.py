from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.ai.client import LLMUnavailable
from app.ai.service import clear_cache
from app.persistence.models import AnalysisReport
from tests.conftest import Importer
from tests.test_ai import good_answer, use_llm
from tests.test_analysis_api import TWO_MONTHS, load


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


@pytest.fixture
def two_months(org: str, imp: Importer) -> str:
    load(imp, "journal", "j.csv", TWO_MONTHS)
    return org


def pdf_text(content: bytes) -> str:
    assert content.startswith(b"%PDF")
    return "\n".join(p.extract_text() for p in PdfReader(BytesIO(content)).pages)


def make(client: TestClient, org_id: str, **body: object):  # type: ignore[no-untyped-def]
    return client.post(f"/api/organizations/{org_id}/reports", json=body)


def download(client: TestClient, org_id: str, rid: str) -> bytes:
    r = client.get(f"/api/organizations/{org_id}/reports/{rid}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    return r.content


def test_report_generated_without_llm(client: TestClient, two_months: str) -> None:
    def down(_: str, __: str) -> str:
        raise LLMUnavailable("llm arrêté")

    use_llm(client, down)
    r = make(client, two_months)
    assert r.status_code == 200 and r.json()["ai_summary_included"] is False
    text = pdf_text(download(client, two_months, r.json()["id"]))
    for expected in (
        "Rapport d'analyse financière",
        "Indicateurs financiers",
        "Produits",
        "Charges",
        "ni un audit",
        "Fichier importé",
        "Sources, hypothèses et limites",
    ):
        assert expected in text
    assert "Comparaison 2024-01" in text  # deux periodes -> comparaison incluse
    assert "Données insuffisantes" in text  # ratio non calculable : jamais remplace par 0


def test_report_listed_and_persisted(client: TestClient, two_months: str) -> None:
    rid = make(client, two_months).json()["id"]
    rows = client.get(f"/api/organizations/{two_months}/reports").json()
    assert [x["id"] for x in rows] == [rid]


def test_report_amounts_match_engine(client: TestClient, two_months: str) -> None:
    a = client.get(f"/api/organizations/{two_months}/analysis").json()
    rev = next(m for m in a["metrics"] if m["code"] == "revenue" and m["period"] == a["periods"][-1])
    text = pdf_text(download(client, two_months, make(client, two_months).json()["id"]))
    from decimal import Decimal

    expected = f"{Decimal(rev['value']):,.2f}".replace(",", " ").replace(".", ",")
    assert expected.replace(" ", "") in text.replace(" ", "").replace(" ", "")


def test_report_no_data(client: TestClient, org: str) -> None:
    r = make(client, org)
    assert r.status_code == 200
    assert "Aucune donnée importée" in pdf_text(download(client, org, r.json()["id"]))


def test_report_requires_chart_of_accounts(client: TestClient, org_id: str) -> None:
    assert make(client, org_id).status_code == 422


def test_untrusted_markup_in_labels_does_not_break_pdf(client: TestClient, org: str, imp: Importer) -> None:
    label = "<b>Gras</b> <font color=red>& <para>x"
    csv = (
        "entry_id,entry_date,account_code,account_label,debit,credit,currency\n"
        f'M1,2024-01-10,701000,"{label}",,1000,XOF\nM1,2024-01-10,521000,Banque,1000,,XOF\n'
    ).encode()
    load(imp, "journal", "m.csv", csv)
    r = make(client, org)
    assert r.status_code == 200
    assert "<b>Gras</b>" in pdf_text(download(client, org, r.json()["id"]))


def test_ai_summary_included_only_when_validated(client: TestClient, two_months: str) -> None:
    use_llm(client, good_answer)
    r = make(client, two_months, include_ai_summary=True).json()
    assert r["ai_summary_included"] is True
    assert "Synthèse rédigée par l'IA locale" in pdf_text(download(client, two_months, r["id"]))

    clear_cache()  # sinon la redaction deja validee (meme prompt) serait reutilisee : voulu, teste ailleurs
    use_llm(
        client, lambda s, u: '{"observations":[{"text":"Le résultat vaut 424242 XOF.","fact_ids":["F1"]}]}'
    )
    r = make(client, two_months, include_ai_summary=True).json()
    assert r["ai_summary_included"] is False and r["ai_summary_note"]
    text = pdf_text(download(client, two_months, r["id"]))
    assert "424242" not in text and "Synthèse rédigée par l'IA locale" not in text


def test_download_isolation_and_traversal(client: TestClient, engine: Engine, two_months: str) -> None:
    rid = make(client, two_months).json()["id"]
    other = client.post("/api/organizations", json={"name": "Autre"}).json()["id"]
    assert client.get(f"/api/organizations/{other}/reports/{rid}/pdf").status_code == 404
    assert client.get(f"/api/organizations/{two_months}/reports/inconnu/pdf").status_code == 404
    with Session(engine) as s:  # un chemin corrompu en base ne doit jamais sortir du dossier rapports
        rep = s.get(AnalysisReport, rid)
        assert rep is not None
        rep.pdf_path = "../../t.db"
        s.commit()
    assert client.get(f"/api/organizations/{two_months}/reports/{rid}/pdf").status_code == 404
