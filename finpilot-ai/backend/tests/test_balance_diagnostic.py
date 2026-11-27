"""Phase 8, étape 6 : dimensions de bilan (liquidité, structure, BFR, trésorerie) sur balance, avec
classification EXPLICITE. Chaque valeur attendue est calculée ICI avec Decimal (référence indépendante).
Données fictives. Aucun appel LLM."""

from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from tests.conftest import Importer
from tests.test_analysis_api import J_HEADER, load

D = Decimal
HEADER = "Compte;Libellé;Débit ouverture;Crédit ouverture;Mouvement débit;Mouvement crédit;Solde débiteur;Solde créditeur;Période;Devise\n"

FULL = {
    "equity": ["10"],
    "long_term_financial_debt": ["16"],
    "fixed_assets_net": ["24", "28"],
    "stocks": ["31"],
    "operating_receivables": ["41"],
    "other_current_assets": ["47"],
    "treasury_assets": ["52"],
    "operating_payables": ["40", "43"],
    "other_current_liabilities": ["44"],
    "short_term_financial_debt": ["56"],
    "confirmed_by": "Test (comptable fictif)",
}


def bal_rows(
    period: str,
    *,
    eq: int,
    ltd: int,
    fa: int,
    st: int,
    orc: int,
    oca: int,
    ta: int,
    op: int,
    ocl: int,
    std: int,
    extra: list[tuple[str, int]] | None = None,
) -> list[tuple[str, str, int]]:
    """Balance de clôture (solde net débit − crédit) construite à partir des catégories ; équilibrée par construction."""
    rows = [
        ("101000", "Capital", -eq),
        ("162000", "Emprunt", -ltd),
        ("241000", "Matériel", fa + 1_000_000),
        ("281000", "Amortissements", -1_000_000),
        ("311000", "Marchandises", st),
        ("411000", "Clients", orc),
        ("476000", "Charges constatées d'avance", oca),
        ("521000", "Banque", ta),
        ("401000", "Fournisseurs", -(op * 6 // 10)),
        ("431000", "Organismes sociaux", -(op - op * 6 // 10)),
        ("444000", "État", -ocl),
        ("561000", "Concours bancaires", -std),
    ]
    rows += [(c, "Autre", v) for c, v in (extra or [])]
    assert sum(v for _, _, v in rows) == 0, "balance de test déséquilibrée"
    return [(c, lb, v) for c, lb, v in rows if v != 0]


def csv(period: str, rows: list[tuple[str, str, int]]) -> bytes:
    lines = []
    for code, label, net in rows:
        deb, cred = (net, 0) if net > 0 else (0, -net)
        lines.append(f"{code};{label};0;0;{deb};{cred};{deb};{cred};{period};XOF")
    return (HEADER + "\n".join(lines) + "\n").encode()


def base(o: str) -> str:
    return f"/api/organizations/{o}"


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def classify(client: TestClient, o: str, body: dict | None = None):  # type: ignore[no-untyped-def,type-arg]
    return client.put(f"{base(o)}/classification", json=body if body is not None else FULL)


def diag(client: TestClient, o: str, **kw: object) -> dict:  # type: ignore[type-arg]
    r = client.post(f"{base(o)}/diagnostics", json=kw)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def dim(d: dict, key: str) -> dict:  # type: ignore[type-arg]
    return next(x for x in d["dimensions"] if x["key"] == key)


def ind(d: dict, period: str, code: str) -> dict:  # type: ignore[type-arg]
    r = next(p for p in d["balance"]["periods"] if p["period"] == period)
    return next(i for i in r["indicators"] if i["code"] == code)


def two_years(imp: Importer, a: dict[str, int], b: dict[str, int]) -> None:
    load(imp, "trial_balance", "b1.csv", csv("2023-12", bal_rows("2023-12", **a)))
    load(imp, "trial_balance", "b2.csv", csv("2024-12", bal_rows("2024-12", **b)))


# situation de référence 2024-12 : FRNG 1,5 M ; BFR 1,1 M ; TN 0,4 M ; liquidité 4,5/3,0 = 1,5
REF24 = dict(
    eq=4_000_000,
    ltd=3_000_000,
    fa=5_500_000,
    st=1_200_000,
    orc=2_300_000,
    oca=100_000,
    ta=900_000,
    op=2_200_000,
    ocl=300_000,
    std=500_000,
)
# 2023-12 : liquidité (1,0+2,2+0,1+1,7) / 2,5 = 2,0 ; BFR 1,0 M ; trésorerie nette 1,5 M ; FRNG 2,5 M
REF23 = dict(
    eq=5_000_000,
    ltd=3_000_000,
    fa=5_500_000,
    st=1_000_000,
    orc=2_200_000,
    oca=100_000,
    ta=1_700_000,
    op=2_000_000,
    ocl=300_000,
    std=200_000,
)


def test_reference_values_are_exact_and_the_identity_holds(
    client: TestClient, org: str, imp: Importer
) -> None:
    two_years(imp, REF23, REF24)
    assert classify(client, org).status_code == 200
    d = diag(client, org)
    assert d["status"] == "completed" and d["balance"]["status"] == "declared"
    got = {
        c: D(ind(d, "2024-12", c)["value"])
        for c in (
            "frng",
            "bfr_operating",
            "bfr_non_operating",
            "bfr",
            "net_treasury",
            "treasury_identity",
            "current_ratio",
            "quick_ratio",
            "cash_ratio",
            "autonomy",
            "debt_to_equity",
            "fixed_assets_coverage",
        )
    }
    assert got == {
        "frng": D(1_500_000),
        "bfr_operating": D(1_300_000),
        "bfr_non_operating": D(-200_000),
        "bfr": D(1_100_000),
        "net_treasury": D(400_000),
        "treasury_identity": D(0),
        "current_ratio": D("1.5"),
        "quick_ratio": D("1.1"),
        "cash_ratio": D("0.3"),
        "autonomy": D("40"),
        "debt_to_equity": D("0.875"),
        "fixed_assets_coverage": (D(7_000_000) / D(5_500_000)).quantize(D("0.0001")),
    }
    assert D(ind(d, "2023-12", "current_ratio")["value"]) == D("2")  # (1,0+2,0+0,1+1,4) / 2,5
    for p in d["balance"]["periods"]:
        assert p["usable"] and p["identity_gap"] == "0.0000" and not p["unclassified"]
    assert dim(d, "treasury")["certainty"]["level"] == "moderate"
    assert any("rapprochement" in f["text"].lower() and "vérifié" in f["text"] for f in d["findings"])
    for f in d["facts"]:
        assert f["formula"]


# ---------- 4 : dégradation de la liquidité ----------


def test_s4_liquidity_degradation(client: TestClient, org: str, imp: Importer) -> None:
    two_years(imp, REF23, REF24)
    classify(client, org)
    d = diag(client, org)
    liq = dim(d, "liquidity")
    assert liq["status"] == "degradation" and "Liquidité générale" in " ".join(liq["status_basis"])
    delta = next(x for x in d["balance"]["deltas"] if x["code"] == "current_ratio")
    assert (D(delta["value_a"]), D(delta["value_b"]), D(delta["delta"]), D(delta["pct"])) == (
        D(2),
        D("1.5"),
        D("-0.5"),
        D(-25),
    )
    assert (
        delta["adverse"] is True and delta["consecutive"] is False
    )  # 2023-12 -> 2024-12 : pas de mois consécutif
    assert any("Constat comptable" in f["text"] for f in d["findings"] if f["dimension"] == "liquidity")


# ---------- 5 : hausse du BFR ----------


def test_s5_working_capital_increase(client: TestClient, org: str, imp: Importer) -> None:
    two_years(imp, REF23, REF24)
    classify(client, org)
    d = diag(client, org)
    wc = dim(d, "working_capital")
    assert D(ind(d, "2023-12", "bfr")["value"]) == D(
        1_000_000 + 2_200_000 - 2_000_000 + 100_000 - 300_000
    )  # 1 000 000
    assert D(ind(d, "2024-12", "bfr")["value"]) == D(1_100_000)
    assert wc["status"] == "degradation"  # BFR en hausse = défavorable
    assert next(x for x in d["balance"]["deltas"] if x["code"] == "bfr")["adverse"] is True


# ---------- 6 : trésorerie insuffisante ----------


def test_s6_negative_net_treasury_single_period(client: TestClient, org: str, imp: Importer) -> None:
    low = dict(REF24, ta=100_000, std=600_000, eq=3_100_000)  # TN = −500 000
    load(imp, "trial_balance", "b.csv", csv("2024-12", bal_rows("2024-12", **low)))
    classify(client, org)
    d = diag(client, org)
    assert D(ind(d, "2024-12", "net_treasury")["value"]) == D(-500_000)
    t = dim(d, "treasury")
    assert t["status"] == "watch" and "Trésorerie nette négative" in " ".join(t["status_basis"])
    assert dim(d, "liquidity")["status"] == "insufficient"  # une période, ratio 1,19 : ni tendance ni signal
    assert any("Trésorerie nette négative" in f["text"] for f in d["findings"])


# ---------- classification absente, partielle, journal seul ----------


def test_without_classification_dimensions_are_not_evaluated(
    client: TestClient, org: str, imp: Importer
) -> None:
    load(imp, "trial_balance", "b.csv", csv("2024-12", bal_rows("2024-12", **REF24)))
    d = diag(client, org)
    assert d["balance"]["status"] == "not_provided" and d["balance"]["periods"] == []
    for key in ("liquidity", "structure", "working_capital", "treasury", "solvency"):
        x = dim(d, key)
        assert x["status"] == "not_evaluated"
    assert "non déclarée" in dim(d, "treasury")["missing"][0]
    assert not [f for f in d["facts"] if f["id"].startswith("F:frng")]  # rien n'est inféré
    assert "PARTIEL" in d["global_statement"]


def test_partial_classification_evaluates_only_what_is_declared(
    client: TestClient, org: str, imp: Importer
) -> None:
    load(imp, "trial_balance", "b.csv", csv("2024-12", bal_rows("2024-12", **REF24)))
    r = classify(
        client, org, {"treasury_assets": ["52"], "short_term_financial_debt": ["56"], "confirmed_by": "T"}
    )
    assert r.status_code == 200 and "stocks" in r.json()["missing"]
    d = diag(client, org)
    assert D(ind(d, "2024-12", "net_treasury")["value"]) == D(400_000)
    assert dim(d, "treasury")["status"] != "not_evaluated"
    for key in ("liquidity", "structure", "working_capital"):
        x = dim(d, key)
        assert x["status"] == "not_evaluated" and "non renseignées" in x["missing"][0]
    frng = ind(d, "2024-12", "frng")
    assert (
        frng["value"] is None
        and "non renseignées" in frng["reason"]
        and frng["status"] == "insufficient_data"
    )
    assert ind(d, "2024-12", "treasury_identity")["value"] is None
    assert dim(d, "treasury")["certainty"]["level"] == "limited"  # rapprochement non vérifiable


def test_journal_only_has_no_balance_dimensions(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        (J_HEADER + "A,2024-01-10,701000,,1000,XOF\nA,2024-01-10,521000,1000,,XOF\n").encode(),
    )
    classify(client, org)
    d = diag(client, org)
    assert (
        dim(d, "liquidity")["status"] == "not_evaluated"
        and "Aucune balance" in dim(d, "liquidity")["missing"][0]
    )


# ---------- classification incomplète : écart de rapprochement ----------


def test_unclassified_account_breaks_the_identity_and_blocks_conclusions(
    client: TestClient, org: str, imp: Importer
) -> None:
    # compte 181000 (liaison) non classé : actif +100 000 compensé en réduisant la trésorerie
    rows = bal_rows("2024-12", **dict(REF24, ta=800_000), extra=[("181000", 100_000)])
    load(imp, "trial_balance", "b.csv", csv("2024-12", rows))
    classify(client, org)
    d = diag(client, org)
    p = d["balance"]["periods"][0]
    assert [u["account_code"] for u in p["unclassified"]] == ["181000"]
    assert D(p["identity_gap"]) == D(100_000)  # FRNG − BFR − TN = 1,5 − 1,1 − 0,3
    for key in ("liquidity", "structure", "working_capital", "treasury"):
        assert dim(d, key)["status"] == "insufficient" and "non réconcilié" in " ".join(
            dim(d, key)["status_basis"]
        )
        assert dim(d, key)["certainty"]["level"] == "insufficient"
    txt = " ".join(f["text"] for f in d["findings"])
    assert "non classé" in txt and "181000" in txt and "conclusions de bilan non fiables" in txt


# ---------- période inutilisable, balance déséquilibrée ----------


def test_unbalanced_balance_period_is_unusable(client: TestClient, org: str, imp: Importer) -> None:
    rows = bal_rows("2023-12", **REF23)
    rows[0] = (rows[0][0], rows[0][1], rows[0][2] - 50_000)  # déséquilibre volontaire
    load(imp, "trial_balance", "b1.csv", csv("2023-12", rows))
    load(imp, "trial_balance", "b2.csv", csv("2024-12", bal_rows("2024-12", **REF24)))
    classify(client, org)
    d = diag(client, org)
    p23 = next(p for p in d["balance"]["periods"] if p["period"] == "2023-12")
    assert p23["usable"] is False and "déséquilibrée" in p23["reasons"][0] and p23["indicators"] == []
    assert not [f for f in d["facts"] if f["period"] == "2023-12" and f["id"].startswith("F:frng")]
    assert any("inutilisable" in f["text"] for f in d["findings"])
    assert dim(d, "liquidity")["certainty"]["level"] == "limited"


# ---------- balance avant clôture : le résultat est ajouté aux capitaux propres ----------


def test_pre_closing_balance_adds_the_result_to_equity(client: TestClient, org: str, imp: Importer) -> None:
    # capitaux 3,0 M + produits 1,5 M − charges 0,5 M (résultat 1,0 M) = capitaux totaux de 4,0 M, comme REF24
    base_rows = bal_rows(
        "2024-12", **dict(REF24, eq=3_000_000), extra=[("701000", -1_500_000), ("601000", 500_000)]
    )
    load(imp, "trial_balance", "b.csv", csv("2024-12", base_rows))
    classify(client, org)
    d = diag(client, org)
    p = d["balance"]["periods"][0]
    assert D(p["result_added"]) == D(1_000_000) and "résultat de la période est ajouté" in p["assumptions"][0]
    assert D(ind(d, "2024-12", "frng")["value"]) == D(
        3_000_000 + 1_000_000 + 3_000_000 - 5_500_000
    )  # 1 500 000
    assert D(p["identity_gap"]) == 0


# ---------- ratios non définis, signes inhabituels ----------


def test_undefined_ratios_are_not_zero_or_infinite(client: TestClient, org: str, imp: Importer) -> None:
    nodebt = dict(REF24, op=0, ocl=0, std=0, eq=7_000_000)  # actif 10,0 M = capitaux 7,0 + dettes LT 3,0
    load(imp, "trial_balance", "b.csv", csv("2024-12", bal_rows("2024-12", **nodebt)))
    classify(client, org)
    d = diag(client, org)
    for code in ("current_ratio", "quick_ratio", "cash_ratio"):
        i = ind(d, "2024-12", code)
        assert i["value"] is None and "non défini" in i["reason"], code
    assert D(ind(d, "2024-12", "autonomy")["value"]) == D(7_000_000) / D(10_000_000) * 100


def test_unusual_sign_is_flagged_not_hidden(client: TestClient, org: str, imp: Importer) -> None:
    # fournisseurs avec solde débiteur (avance) : total « dettes d'exploitation » négatif
    rows = bal_rows("2024-12", **dict(REF24, op=0, eq=6_200_000, ta=800_000), extra=[("409000", 100_000)])
    load(imp, "trial_balance", "b.csv", csv("2024-12", rows))
    classify(client, org, {**FULL, "operating_payables": ["40", "43"]})
    d = diag(client, org)
    p = d["balance"]["periods"][0]
    assert any("sens inhabituel" in w for w in p["sign_warnings"])
    assert dim(d, "treasury")["certainty"]["level"] == "limited"


# ---------- API de classification ----------


def test_classification_api_validation(client: TestClient, org: str) -> None:
    g = client.get(f"{base(org)}/classification").json()
    assert g["classification"] is None and len(g["missing"]) == 10 and "disclaimer" in g
    assert client.get(f"{base(org)}/classification/suggestion").json()["categories"]["treasury_assets"] == [
        "52",
        "53",
        "57",
    ]
    assert (
        client.get(f"{base(org)}/classification").json()["classification"] is None
    )  # la suggestion n'applique rien
    over = client.put(
        f"{base(org)}/classification", json={"equity": ["10"], "stocks": ["105"], "confirmed_by": "T"}
    )
    assert over.status_code == 422 and over.json()["error"]["details"]["overlaps"]
    assert (
        client.put(f"{base(org)}/classification", json={"equity": ["10"]}).status_code == 422
    )  # confirmed_by
    assert (
        client.put(f"{base(org)}/classification", json={"equity": ["1a"], "confirmed_by": "T"}).status_code
        == 422
    )
    assert (
        client.put(f"{base(org)}/classification", json={"inconnu": ["1"], "confirmed_by": "T"}).status_code
        == 422
    )
    ok = client.put(
        f"{base(org)}/classification", json={"equity": ["10", "11"], "stocks": [], "confirmed_by": "T"}
    )
    assert (
        ok.status_code == 200
        and ok.json()["classification"]["stocks"] == []
        and "stocks" not in ok.json()["missing"]
    )
    assert ok.json()["declared_at"] and ok.json()["fingerprint"]
    assert client.delete(f"{base(org)}/classification").json()["classification"] is None


def test_classification_is_versioned_and_historical_diagnostics_stay_faithful(
    client: TestClient, org: str, imp: Importer
) -> None:
    two_years(imp, REF23, REF24)
    v0 = client.get(f"{base(org)}/dossier").json()["current_version"]["number"]
    classify(client, org)
    d1 = diag(client, org)
    v1 = d1["data_version"]["number"]
    assert v1 == v0 + 1  # la classification est une règle versionnée
    assert classify(client, org).status_code == 200  # identique : pas de nouvelle version
    assert client.get(f"{base(org)}/dossier").json()["current_version"]["number"] == v1
    classify(client, org, {**FULL, "other_current_assets": []})  # change : nouvelle version
    cur = client.get(f"{base(org)}/dossier").json()["current_version"]
    assert cur["number"] == v1 + 1 and cur["change"]["rules"]["classification"]["other_current_assets"] == []
    run = client.get(f"{base(org)}/runs/{d1['run_id']}").json()
    assert run["status"] == "obsolete" and "règles" in run["reason"]
    hist = diag(client, org, version_id=d1["data_version"]["id"])  # reproduction : classification de V
    assert hist["balance"]["classification"] == d1["balance"]["classification"]
    assert [f["value"] for f in hist["facts"]] == [f["value"] for f in d1["facts"]]
    new = client.post(f"{base(org)}/runs/{d1['run_id']}/recompute").json()
    assert (
        new["status"] == "current"
        and new["result"]["balance"]["classification"]["other_current_assets"] == []
    )
    assert client.get(f"{base(org)}/runs/{d1['run_id']}").json()["result"]["balance"]["classification"][
        "other_current_assets"
    ] == ["47"]
    other = client.post("/api/organizations", json={"name": "Autre"}).json()["id"]
    assert client.get(f"{base(other)}/classification").json()["classification"] is None  # isolation


def test_archived_dossier_refuses_classification_changes(client: TestClient, org: str) -> None:
    client.patch(f"{base(org)}", json={"status": "archived"})
    assert classify(client, org).status_code == 409


# ---------- rapport et migration ----------


def test_report_shows_balance_dimensions_and_classification_author(
    client: TestClient, org: str, imp: Importer
) -> None:
    two_years(imp, REF23, REF24)
    classify(client, org)
    d = diag(client, org)
    draft = client.post(f"{base(org)}/report-drafts", json={"diagnostic_run_ids": [d["run_id"]]}).json()
    fin = client.post(
        f"{base(org)}/report-drafts/{draft['id']}/finalize", json={"expected_revision": draft["revision"]}
    ).json()
    pdf = client.get(f"{base(org)}/reports/{fin['report_id']}/pdf").content
    text = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
    for expected in (
        "Dimensions de bilan",
        "Test (comptable fictif)",
        "non validée par un professionnel",
        "Balance 2024-12",
        "Fonds de roulement net global",
        "Liquidité générale",
        "Liquidité",
    ):
        assert expected in text, expected


def test_migration_0006_is_additive(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    eng = create_engine(url)
    with eng.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0005")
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
        assert c.execute(text("select name, balance_classification from organization")).one() == (
            "Ancien",
            None,
        )
    with eng.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0005")
    with eng.connect() as c:
        assert c.execute(text("select name from organization")).scalar() == "Ancien"
