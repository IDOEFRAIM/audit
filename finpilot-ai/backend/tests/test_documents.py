"""Gestion documentaire : dépôt, extraction, métadonnées confirmées, rattachements, rapprochement, justification,
intégration à l'audit. Valeurs attendues calculées à la main. Données fictives, aucun LLM, aucun OCR téléchargé."""

from decimal import Decimal
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.documents import extract as ex
from tests.conftest import Importer
from tests.test_audit import CONCL, journal, mission, run

D = Decimal
INVOICE_LINES = [
    "FACTURE N° FA-2024-017",
    "Date : 15/01/2024",
    "Fournisseur : Papeterie Centrale (fictif)",
    "NIF : 1234567A",
    "Total HT : 1 000 000",
    "TVA 18 % : 180 000",
    "Total TTC : 1 180 000",
]


def invoice_pdf(lines: list[str] = INVOICE_LINES) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for ln in lines:
        c.drawString(72, y, ln)
        y -= 20
    c.save()
    return buf.getvalue()


def png() -> bytes:
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (20, 20), "white").save(buf, format="PNG")
    return buf.getvalue()


ROWS = [
    ("P1", "2024-01-16", "601000", "1000000", "", "Papeterie FA-2024-017"),
    ("P1", "2024-01-16", "445100", "180000", "", "Papeterie FA-2024-017"),
    ("P1", "2024-01-16", "401000", "", "1180000", "Papeterie FA-2024-017"),
    ("P2", "2024-03-20", "601000", "1180000", "", "Achat divers"),
    ("P2", "2024-03-20", "401000", "", "1180000", "Achat divers"),
    ("P3", "2024-01-20", "625000", "50000", "", "Taxi"),
    ("P3", "2024-01-20", "521000", "", "50000", "Taxi"),
]


@pytest.fixture
def org(client: TestClient, org_id: str, imp: Importer) -> str:
    staged, opts, _ = imp.run("journal", "j.csv", journal(ROWS))
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    return org_id


def up(
    client: TestClient,
    o: str,
    content: bytes,
    name: str = "facture.pdf",
    doc_type: str = "purchase_invoice",
    by: str = "A. Comptable",
):  # type: ignore[no-untyped-def]
    return client.post(
        f"/api/organizations/{o}/documents",
        data={"doc_type": doc_type, "uploaded_by": by},
        files={"file": (name, content)},
    )


# ---------- extraction (unitaire) ----------


def test_amount_parsing_and_candidates() -> None:
    assert ex.parse_amount("1 180 000") == D(1180000)
    assert ex.parse_amount("1.180.000,50") == D("1180000.50")
    assert ex.parse_amount("1180000,5") == D("1180000.5")
    assert ex.parse_amount("12.5") == D("12.5")
    c = ex.candidates("\n".join(INVOICE_LINES))
    assert c["totals"]["ht"]["value"] == "1000000" and c["totals"]["vat"]["value"] == "180000"
    assert c["totals"]["ttc"]["value"] == "1180000"
    assert c["dates"][0]["value"] == "2024-01-15" and c["references"] == ["FA-2024-017"]
    assert any("Cohérence vérifiée" in x for x in c["checks"]) and c["tax_ids"][0].startswith("NIF")
    bad = ex.candidates("Total HT : 1 000\nTVA : 180\nTotal TTC : 1 200\nle 3 mars 2024")
    assert any("INCOHÉRENCE" in x for x in bad["checks"]) and bad["dates"][0]["value"] == "2024-03-03"
    assert ex.sniff(b"%PDF-1.4 ...") == ("application/pdf", ".pdf") and ex.sniff(b"hello") is None


# ---------- dépôt ----------


def test_upload_extract_dedupe_and_download(client: TestClient, org: str) -> None:
    pdf = invoice_pdf()
    r = up(client, org, pdf)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["mime"] == "application/pdf" and d["duplicate"] is False and d["confirmed_by"] is None
    ext = d["extraction"]
    assert ext["status"] == "ok" and ext["method"] == "pdf_text"
    assert ext["candidates"]["totals"]["ttc"]["value"] == "1180000"
    again = up(client, org, pdf, name="copie.pdf").json()
    assert again["duplicate"] is True and again["id"] == d["id"]  # pas de second stockage
    f = client.get(f"/api/organizations/{org}/documents/{d['id']}/file")
    assert f.status_code == 200 and f.content == pdf and f.headers["x-content-type-options"] == "nosniff"
    # le contenu réel est contrôlé, pas l'extension
    assert up(client, org, b"pas un pdf", name="faux.pdf").status_code == 422
    assert up(client, org, b"", name="vide.pdf").status_code == 422
    assert up(client, org, pdf + b"x", doc_type="inconnu").status_code == 422
    assert up(client, org, pdf + b"y", by=" ").status_code == 422
    found = client.get(f"/api/organizations/{org}/documents", params={"q": "Papeterie"}).json()
    assert [x["id"] for x in found] == [d["id"]]  # recherche dans le texte extrait


def test_image_without_ocr_is_explicit(client: TestClient, org: str) -> None:
    d = up(client, org, png(), name="ticket.png", doc_type="receipt").json()
    assert d["mime"] == "image/png"
    if not ex.ocr_available():
        assert d["extraction"]["status"] == "ocr_unavailable" and d["extraction"]["candidates"] is None
    meta = client.get("/api/documents/meta").json()
    assert meta["ocr_available"] == ex.ocr_available() and "purchase_invoice" in meta["doc_types"]


def blank_pdf() -> bytes:
    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_scanned_pdf_ocr_pipeline(monkeypatch: pytest.MonkeyPatch) -> None:
    """PDF sans couche texte : pages rendues puis OCR (simulés ici : aucun programme n'est exigé)."""
    pdf = blank_pdf()
    monkeypatch.setattr(ex, "ocr_available", lambda: True)
    monkeypatch.setattr(ex, "pdf_render_available", lambda: True)
    monkeypatch.setattr(ex, "_render_pdf_pages", lambda _c: [b"p1", b"p2"])
    pages = {b"p1": "\n".join(INVOICE_LINES[:4]), b"p2": "\n".join(INVOICE_LINES[4:])}
    monkeypatch.setattr(ex, "_ocr_image", lambda img, _s: pages[img])
    r = ex.extract_text(pdf, "application/pdf")
    assert r["status"] == "ok" and r["method"] == "ocr"
    assert any("erreurs de lecture" in w for w in r["warnings"])
    c = ex.candidates(r["text"])
    assert c["totals"]["ttc"]["value"] == "1180000" and c["references"] == ["FA-2024-017"]
    # une lecture vide n'est jamais transformée en valeur
    monkeypatch.setattr(ex, "_ocr_image", lambda _i, _s: "")
    assert ex.extract_text(pdf, "application/pdf")["status"] == "empty"

    # échec du rendu : erreur explicite
    def boom(_c: bytes) -> list[bytes]:
        raise RuntimeError("pdftoppm en échec")

    monkeypatch.setattr(ex, "_render_pdf_pages", boom)
    err = ex.extract_text(pdf, "application/pdf")
    assert err["status"] == "error" and err["text"] == ""


def test_scanned_pdf_without_tools_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ex, "ocr_available", lambda: True)
    monkeypatch.setattr(ex, "pdf_render_available", lambda: False)
    r = ex.extract_text(blank_pdf(), "application/pdf")
    assert (
        r["status"] == "ocr_unavailable" and r["text"] == "" and any("pdftoppm" in w for w in r["warnings"])
    )


def test_metadata_confirmation(client: TestClient, org: str) -> None:
    d = up(client, org, invoice_pdf()).json()
    url = f"/api/organizations/{org}/documents/{d['id']}"
    bad = client.patch(
        url,
        json={"confirmed_by": "A", "amount_ht": "1000000", "amount_vat": "180000", "amount_ttc": "1200000"},
    )
    assert bad.status_code == 409 and "incohérents" in bad.json()["error"]["message"]
    ok = client.patch(
        url,
        json={
            "confirmed_by": "A. Comptable",
            "amount_ht": "1000000",
            "amount_vat": "180000",
            "amount_ttc": "1180000",
            "doc_date": "2024-01-15",
            "reference": "FA-2024-017",
            "third_party": "Papeterie Centrale (fictif)",
            "currency": "xof",
        },
    ).json()
    assert (
        ok["confirmed_by"] == "A. Comptable" and D(ok["amount_ttc"]) == D(1180000) and ok["currency"] == "XOF"
    )
    assert client.patch(url, json={"amount_ttc": "1"}).status_code == 422  # auteur obligatoire


# ---------- rapprochement, rattachement, justification ----------


def test_suggestions_link_and_justification(client: TestClient, org: str) -> None:
    d = up(client, org, invoice_pdf()).json()
    base = f"/api/organizations/{org}/documents/{d['id']}"
    s = client.get(f"{base}/suggestions").json()
    # montant 1 180 000 (proposé), date 15/01, référence FA-2024-017 : P1 (montant + référence + 1 j) ;
    # P2 a le même montant mais 65 j d'écart, hors fenêtre de 31 j
    assert [x["entry_id"] for x in s["items"]] == ["P1"] and "non confirmées" in s["basis"]
    wide = client.get(f"{base}/suggestions", params={"window_days": 100}).json()
    assert [x["entry_id"] for x in wide["items"]] == ["P1", "P2"]
    assert client.get(base).json()["links"] == []  # aucune liaison automatique
    lk = client.post(
        f"{base}/links", json={"target_kind": "journal_entry", "target_id": "P1", "created_by": "A"}
    )
    assert lk.status_code == 201
    assert (
        client.post(
            f"{base}/links", json={"target_kind": "journal_entry", "target_id": "P1", "created_by": "A"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{base}/links", json={"target_kind": "journal_entry", "target_id": "P99", "created_by": "A"}
        ).status_code
        == 404
    )
    j = client.get(f"/api/organizations/{org}/justification", params={"threshold": "100000"}).json()
    # pièces : P1 1 180 000 (justifiée), P2 1 180 000, P3 50 000 → 1/3 ; montant 1 180 000 / 2 410 000
    assert j["pieces"] == 3 and j["justified_pieces"] == 1
    assert D(j["amount_pct"]) == (D(1180000) / D(2410000) * 100).quantize(D("0.01"))
    assert [m["entry_id"] for m in j["missing"]] == ["P2"]  # P3 sous le seuil
    pieces = client.get(f"/api/organizations/{org}/pieces", params={"unlinked": "true"}).json()
    assert {p["entry_id"] for p in pieces["items"]} == {"P2", "P3"}
    on_piece = client.get(
        f"/api/organizations/{org}/linked-documents",
        params={"target_kind": "journal_entry", "target_id": "P1"},
    ).json()
    assert on_piece[0]["document_id"] == d["id"]
    # archivage refusé tant que rattaché ; détachement historisé
    assert client.post(f"{base}/archive", json={"by": "A"}).status_code == 409
    rm = client.post(f"{base}/links/{lk.json()['id']}/remove", json={"by": "B"}).json()
    assert rm["removed_by"] == "B"
    detail = client.get(base).json()
    assert len(detail["links"]) == 1 and detail["links"][0]["removed_at"] is not None  # historique conservé
    assert client.post(f"{base}/archive", json={"by": "A"}).json()["status"] == "archived"
    assert client.get(f"/api/organizations/{org}/documents").json() == []
    assert (
        len(client.get(f"/api/organizations/{org}/documents", params={"include_archived": "true"}).json())
        == 1
    )
    assert client.get(f"{base}/file").status_code == 200  # fichier toujours conservé


# ---------- audit ----------


def test_audit_unsupported_entries_and_evidence(client: TestClient, org: str) -> None:
    d = up(client, org, invoice_pdf()).json()
    client.post(
        f"/api/organizations/{org}/documents/{d['id']}/links",
        json={"target_kind": "journal_entry", "target_id": "P1", "created_by": "A"},
    )
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100000")
    r = run(client, org, aid, "unsupported_entries")["result"]
    assert [e["entry_id"] for e in r["exceptions"]] == ["P2"] and r["summary"]["pieces_with_document"] == 1
    b = f"/api/organizations/{org}/audits/{aid}"
    m = client.post(
        f"{b}/misstatements",
        json={
            "description": "Charge non justifiée P2",
            "kind": "factual",
            "created_by": "A",
            "lines": [{"account": "471000", "debit": "1180000"}, {"account": "601000", "credit": "1180000"}],
        },
    ).json()
    lk = client.post(
        f"/api/organizations/{org}/documents/{d['id']}/links",
        json={"target_kind": "audit_misstatement", "target_id": m["id"], "created_by": "A"},
    )
    assert lk.status_code == 201
    pdf = client.get(f"{b}/report.pdf").content
    from pypdf import PdfReader

    text = " ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
    assert "Pièces justificatives" in text and "facture.pdf" in text and "Charge non justifiée P2" in text
    # mission clôturée : rattachements figés
    client.post(f"{b}/misstatements/{m['id']}/decision", json={"status": "corrected", "decided_by": "DAF"})
    wid = client.get(f"{b}/workpapers").json()[0]["id"]
    client.post(
        f"{b}/workpapers/{wid}/reviews",
        json={"status": "explained", "text": "P2 à justifier.", "reviewer": "B"},
    )
    assert client.post(f"{b}/close", json={"closed_by": "B", "conclusion": CONCL}).status_code == 200
    assert (
        client.post(
            f"/api/organizations/{org}/documents/{d['id']}/links/{lk.json()['id']}/remove", json={"by": "X"}
        ).status_code
        == 409
    )


def test_isolation_and_archived_dossier(client: TestClient, org: str) -> None:
    d = up(client, org, invoice_pdf()).json()
    other = client.post("/api/organizations", json={"name": "Autre (démo)"}).json()["id"]
    assert client.get(f"/api/organizations/{other}/documents/{d['id']}").status_code == 404
    assert client.get(f"/api/organizations/{other}/documents/{d['id']}/file").status_code == 404
    od = up(client, other, invoice_pdf(["Autre facture fictive pour isolation"])).json()
    # une pièce comptable d'un autre dossier n'est pas rattachable
    assert (
        client.post(
            f"/api/organizations/{other}/documents/{od['id']}/links",
            json={"target_kind": "journal_entry", "target_id": "P1", "created_by": "A"},
        ).status_code
        == 404
    )
    assert client.patch(f"/api/organizations/{other}", json={"status": "archived"}).status_code == 200
    assert up(client, other, invoice_pdf(["x" * 30])).status_code == 409


def test_migration_0009_is_additive(tmp_path) -> None:  # type: ignore[no-untyped-def]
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
    assert {"document", "document_link"} <= set(inspect(eng_).get_table_names())
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0008")
    assert not {"document", "document_link"} & set(inspect(eng_).get_table_names())
