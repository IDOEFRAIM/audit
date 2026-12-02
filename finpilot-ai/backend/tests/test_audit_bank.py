"""Rapprochement bancaire : valeurs calculées à la main sur le jeu fictif de test_audit (compte 521000)."""

from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.test_audit import load, mission

# Journal 521000 (+ = débit) : P001 −1 000 000 (10/01) ; P002 +250 000 (15/01) ; P005 −1 500 000 (31/01) ;
# P006 −7 000 (12/01) ; P007 −7 000 (12/01).
CSV = (
    "Date;Libellé;Débit;Crédit\n"
    "11/01/2024;VIR ACHAT FOURNISSEUR;1 000 000;\n"
    "12/01/2024;CHQ 0001;7 000;\n"
    "13/01/2024;CHQ 0002;7 000;\n"
    "16/01/2024;REMISE CLIENT;;250 000\n"
    "25/01/2024;FRAIS TENUE DE COMPTE;3 500;\n"
).encode()
# mouvement du relevé = −1 000 000 − 7 000 − 7 000 + 250 000 − 3 500 = −767 500
OPENING, CLOSING = "5000000", "4232500"
FORM = {
    "account": "521000",
    "period_from": "2024-01-01",
    "period_to": "2024-01-31",
    "opening_balance": OPENING,
    "closing_balance": CLOSING,
    "created_by": "A. Auditeur",
    "bank_label": "Banque fictive",
}


def url(org: str, aid: str, tail: str = "") -> str:
    return f"/api/organizations/{org}/audits/{aid}/bank-statements{tail}"


def upload(client: TestClient, org: str, aid: str, content: bytes = CSV, **over: Any) -> Any:
    return client.post(
        url(org, aid), data={**FORM, **over}, files={"file": ("releve.csv", content, "text/csv")}
    )


def setup(client: TestClient, org_id: str, imp: Importer) -> tuple[str, dict[str, Any]]:
    load(imp)
    aid = mission(client, org_id)
    r = upload(client, org_id, aid)
    assert r.status_code == 201, r.text
    return aid, r.json()  # type: ignore[no-any-return]


def test_import_integrity_and_proposals(client: TestClient, org_id: str, imp: Importer) -> None:
    _, d = setup(client, org_id, imp)
    st = d["statement"]
    assert st["line_count"] == 5 and st["movement"] == "-767500.0000"
    assert st["integrity"]["ok"] is True and st["integrity"]["computed_closing"] == "4232500.0000"
    # 4 propositions : achat (écart 1 j), 2 chèques (ambigus : même montant, même date), remise (écart 1 j)
    props = d["proposals"]
    assert len(props) == 4
    by_label = {p["bank_line"]["label"]: p for p in props}
    assert by_label["VIR ACHAT FOURNISSEUR"]["entry"]["entry_id"] == "P001"
    assert by_label["VIR ACHAT FOURNISSEUR"]["gap_days"] == 1
    assert by_label["CHQ 0001"]["entry"]["entry_id"] == "P006" and by_label["CHQ 0001"]["ambiguous"] is True
    assert by_label["CHQ 0002"]["entry"]["entry_id"] == "P007" and by_label["CHQ 0002"]["gap_days"] == 1
    assert by_label["REMISE CLIENT"]["entry"]["amount"] == "250000.0000"
    # rien n'est pointé tant qu'une personne n'a pas confirmé
    assert d["matched"] == [] and d["summary"]["to_confirm"] == 4 and d["summary"]["verdict"] == "unexplained"
    # isolés : frais bancaires (indice, jamais une décision) et le paiement de 1 500 000 sans ligne de relevé
    assert [x["label"] for x in d["unexplained_bank"]] == ["FRAIS TENUE DE COMPTE"]
    assert (
        d["unexplained_bank"][0]["hint"] == "bank_fees" and d["unexplained_bank"][0]["amount"] == "-3500.0000"
    )
    assert [x["entry_id"] for x in d["unexplained_book"]] == ["P005"]
    assert d["summary"]["unexplained_book_net"] == "-1500000.0000"
    assert d["summary"]["unexplained_bank_net"] == "-3500.0000"


def test_confirm_explain_revoke_flow(client: TestClient, org_id: str, imp: Importer) -> None:
    aid, d = setup(client, org_id, imp)
    sid = d["statement"]["id"]
    for p in d["proposals"]:
        r = client.post(
            url(org_id, aid, f"/{sid}/matches"),
            json={
                "bank_line_id": p["bank_line"]["id"],
                "source_row": p["entry"]["source_row"],
                "created_by": "A. Auditeur",
            },
        )
        assert r.status_code == 201, r.text
    d = client.get(url(org_id, aid, f"/{sid}")).json()
    assert len(d["matched"]) == 4 and d["proposals"] == [] and d["summary"]["verdict"] == "unexplained"
    fee, cheque = d["unexplained_bank"][0], d["unexplained_book"][0]
    # la catégorie doit correspondre au côté, et un commentaire est exigé pour les cas à justifier
    bad = client.post(
        url(org_id, aid, f"/{sid}/explanations"),
        json={"bank_line_id": fee["id"], "category": "outstanding_payment", "created_by": "A. Auditeur"},
    )
    assert bad.status_code == 409
    nonote = client.post(
        url(org_id, aid, f"/{sid}/explanations"),
        json={"bank_line_id": fee["id"], "category": "unrecorded_payment", "created_by": "A. Auditeur"},
    )
    assert nonote.status_code == 409 and "commentaire" in nonote.json()["error"]["message"].lower()
    ok1 = client.post(
        url(org_id, aid, f"/{sid}/explanations"),
        json={"bank_line_id": fee["id"], "category": "bank_fees", "created_by": "A. Auditeur"},
    )
    assert ok1.status_code == 201, ok1.text
    ok2 = client.post(
        url(org_id, aid, f"/{sid}/explanations"),
        json={
            "source_row": cheque["source_row"],
            "category": "outstanding_payment",
            "created_by": "A. Auditeur",
        },
    )
    final = ok2.json()
    assert final["summary"]["verdict"] == "complete" and final["summary"]["explained"] == 2
    assert final["unexplained_bank"] == [] and final["unexplained_book"] == []
    assert Decimal(final["summary"]["explained_book_net"]) == Decimal("-1500000")
    # un élément déjà pointé ne se pointe pas deux fois
    p = final["matched"][0]
    dup = client.post(
        url(org_id, aid, f"/{sid}/matches"),
        json={
            "bank_line_id": p["bank_line"]["id"],
            "source_row": p["entry"]["source_row"],
            "created_by": "A. Auditeur",
        },
    )
    assert dup.status_code == 409
    # révocation : l'élément redevient non expliqué ; la décision reste dans la base (non supprimée)
    mid = final["explained_book"][0]["id"]
    rv = client.post(url(org_id, aid, f"/{sid}/decisions/{mid}/revoke"), json={"revoked_by": "R. Relecteur"})
    assert rv.status_code == 200 and rv.json()["summary"]["verdict"] == "unexplained"
    assert [x["entry_id"] for x in rv.json()["unexplained_book"]] == ["P005"]
    again = client.post(
        url(org_id, aid, f"/{sid}/decisions/{mid}/revoke"), json={"revoked_by": "R. Relecteur"}
    )
    assert again.status_code == 409


def test_manual_match_requires_same_amount(client: TestClient, org_id: str, imp: Importer) -> None:
    aid, d = setup(client, org_id, imp)
    sid = d["statement"]["id"]
    fee = d["unexplained_bank"][0]
    r = client.post(
        url(org_id, aid, f"/{sid}/matches"),
        json={"bank_line_id": fee["id"], "source_row": 9, "created_by": "A. Auditeur"},
    )
    assert r.status_code == 409 and "Montants différents" in r.json()["error"]["message"]
    # tolérance 0 jour : seuls les rapprochements le même jour restent proposés (jamais de pointage forcé)
    d0 = client.get(url(org_id, aid, f"/{sid}"), params={"tolerance_days": 0}).json()
    assert [p["bank_line"]["label"] for p in d0["proposals"]] == ["CHQ 0001"]


def test_integrity_detects_wrong_balance_and_sign_convention(
    client: TestClient, org_id: str, imp: Importer
) -> None:
    load(imp)
    aid = mission(client, org_id)
    bad = upload(client, org_id, aid, closing_balance="4000000").json()["statement"]["integrity"]
    assert bad["ok"] is False and bad["difference"] == "-232500.0000"
    flipped = upload(client, org_id, aid, credit_is_inflow="false").json()["statement"]["integrity"]
    assert flipped["ok"] is False  # sens inversé : l'écart de contrôle le révèle
    assert "Ne pas conclure" in bad["note"]


def test_import_validation(client: TestClient, org_id: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org_id)
    out = upload(client, org_id, aid, b"Date;Libelle;Debit;Credit\n05/02/2024;X;10;\n")
    assert out.status_code == 422 and "hors de la période" in out.json()["error"]["message"]
    noc = upload(client, org_id, aid, b"a;b\n1;2\n")
    assert noc.status_code == 422 and "non reconnues" in noc.json()["error"]["message"]
    both = upload(client, org_id, aid, b"Date;Debit;Credit\n05/01/2024;10;20\n")
    assert both.status_code == 422
    assert client.get(url(org_id, aid)).json()["statements"] == []  # rien d'enregistré après un refus
    single = upload(
        client,
        org_id,
        aid,
        b"Date;Libelle;Montant\n11/01/2024;VIR;-1000000\n",
        opening_balance="0",
        closing_balance="-1000000",
    )
    assert single.status_code == 201 and single.json()["statement"]["integrity"]["ok"] is True
    assert single.json()["proposals"][0]["entry"]["entry_id"] == "P001"


def test_unavailable_without_journal(client: TestClient, org_id: str) -> None:
    aid = mission(client, org_id)
    r = upload(client, org_id, aid)
    assert (
        r.status_code == 201 and r.json()["status"] == "unavailable" and "Aucune donnée" in r.json()["reason"]
    )


def test_migration_0011_is_additive(tmp_path) -> None:  # type: ignore[no-untyped-def]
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
    tables = {"audit_bank_statement", "audit_bank_line", "audit_bank_match"}
    with e.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    assert tables <= set(inspect(e).get_table_names())
    with e.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0010")
    assert not tables & set(inspect(e).get_table_names())
    assert "audit_followup" in inspect(e).get_table_names()  # la version précédente est intacte
