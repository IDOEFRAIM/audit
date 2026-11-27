"""Phase 8 (tranche performance) : diagnostic financier, investigation du résultat, notes, rapport.

Chaque scénario calcule ses valeurs attendues ICI, avec Decimal et sans le moteur (référence indépendante).
Données fictives. Aucun appel LLM."""

from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.ai.client import LLMUnavailable
from app.diagnostic import engine as eng
from app.investigation import engine as inv
from tests.conftest import Importer
from tests.test_ai import use_llm
from tests.test_analysis_api import J_HEADER, load

D = Decimal
Entry = tuple[str, str, str, int, int]  # pièce, date, compte, débit, crédit


def pl(
    piece: str, day: str, *, rev: dict[str, int] | None = None, exp: dict[str, int] | None = None
) -> list[Entry]:
    """Pièce équilibrée : produits/charges contre la banque 521000."""
    out: list[Entry] = []
    for acc, amt in (rev or {}).items():
        out += [(piece, day, "521000", amt, 0), (piece, day, acc, 0, amt)]
    for acc, amt in (exp or {}).items():
        out += [(piece, day, acc, amt, 0), (piece, day, "521000", 0, amt)]
    return out


def csv(entries: list[Entry]) -> bytes:
    return (
        J_HEADER + "".join(f"{p},{d},{a},{db or ''},{cr or ''},XOF\n" for p, d, a, db, cr in entries)
    ).encode()


def indep(entries: list[Entry]) -> dict[str, dict[str, Decimal]]:
    """Référence indépendante : produits = Σ(crédit−débit) 7*, charges = Σ(débit−crédit) 6*, par mois."""
    out: dict[str, dict[str, Decimal]] = {}
    for _p, day, acc, db, cr in entries:
        m = out.setdefault(day[:7], {"revenue": D(0), "expenses": D(0)})
        if acc.startswith("7"):
            m["revenue"] += cr - db
        elif acc.startswith("6"):
            m["expenses"] += db - cr
    for m in out.values():
        m["result"] = m["revenue"] - m["expenses"]
    return out


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def diag(client: TestClient, o: str, **body: object) -> dict:  # type: ignore[type-arg]
    r = client.post(f"/api/organizations/{o}/diagnostics", json=body)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def dim(d: dict, key: str) -> dict:  # type: ignore[type-arg]
    return next(x for x in d["dimensions"] if x["key"] == key)


def step(d: dict, a: str, b: str, kind: str = "sequential") -> dict:  # type: ignore[type-arg]
    return next(s for s in d["steps"] if (s["period_a"], s["period_b"], s["kind"]) == (a, b, kind))


def measure(s: dict, name: str) -> dict:  # type: ignore[type-arg]
    return next(m for m in s["measures"] if m["name"] == name)


def check_against_independent(d: dict, entries: list[Entry]) -> None:  # type: ignore[type-arg]
    exp = indep(entries)
    for r in d["readings"]:
        if r["state"] == "no_movement":
            continue
        for k in ("revenue", "expenses", "result"):
            assert D(r[k]) == exp[r["period"]][k], (r["period"], k)
    for s in d["steps"]:
        rec = s["reconciliation"]
        assert rec["reconciled"] and D(rec["residual"]) == 0
        # somme exacte des contributions (affichées + autres) = variation du résultat
        assert sum(D(c["delta"]) for c in s["contributions"]) + D(s["other_accounts_change"]) == D(
            rec["total_change"]
        )
        if s["components"]:
            assert s["components_reconciled"] is True
        assert sum(D(x["delta"]) for x in s["rubriques"]) == D(rec["total_change"])


# ---------- 1 : croissance des produits et du résultat ----------


def test_s1_growth_of_revenue_and_result(client: TestClient, org: str, imp: Importer) -> None:
    e = pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400, "661000": 200}) + pl(
        "B", "2024-02-10", rev={"701000": 1500}, exp={"601000": 450, "661000": 250}
    )
    load(imp, "journal", "j.csv", csv(e))
    d = diag(client, org)
    assert d["status"] == "completed" and d["data_version"]["number"] == 1 and d["run_id"]
    check_against_independent(d, e)
    s = step(d, "2024-01", "2024-02")
    assert D(measure(s, "revenue")["pct"]) == D("50") and D(measure(s, "result")["delta"]) == 400
    assert D(measure(s, "result")["pct"]) == D("100")  # 400 -> 800
    assert s["revenue_up_result_down"] is False
    assert dim(d, "activity")["status"] == "favorable" and dim(d, "profitability")["status"] == "favorable"
    for f in d["facts"]:  # chaque fait porte sa formule
        assert f["formula"] and f["id"].startswith("F:")


# ---------- 2 : produits en hausse, résultat en baisse ----------


def test_s2_revenue_up_result_down_is_decomposed_and_reconciled(
    client: TestClient, org: str, imp: Importer
) -> None:
    e = pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400, "661000": 200}) + pl(
        "B", "2024-02-10", rev={"701000": 1200}, exp={"601000": 700, "661000": 300}
    )
    load(imp, "journal", "j.csv", csv(e))
    d = diag(client, org)
    check_against_independent(d, e)
    s = step(d, "2024-01", "2024-02")
    assert s["revenue_up_result_down"] is True
    comp = {c["name"]: c for c in s["components"]}
    assert (D(comp["revenue"]["delta"]), D(comp["expenses"]["delta"])) == (200, 400)
    assert D(comp["revenue"]["effect_on_result"]) + D(comp["expenses"]["effect_on_result"]) == -200
    assert D(measure(s, "result")["delta"]) == -200
    top = {c["account_code"]: D(c["delta"]) for c in s["contributions"]}
    assert top == {"601000": D(-300), "661000": D(-100), "701000": D(200)}
    assert dim(d, "profitability")["status"] == "degradation"
    assert dim(d, "activity")["status"] == "favorable"
    txt = " ".join(f["text"] for f in d["findings"])
    assert "augmentent alors que le résultat diminue" in txt and "cause n'est pas établie" in txt
    assert "parce que" not in txt and "en raison" not in txt.lower()  # aucune causalité inventée


def test_s2b_investigation_of_the_result_exposes_components_and_rubriques(
    client: TestClient, org: str, imp: Importer
) -> None:
    e = pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400, "661000": 200}) + pl(
        "B", "2024-02-10", rev={"701000": 1200}, exp={"601000": 700, "661000": 300}
    )
    load(imp, "journal", "j.csv", csv(e))
    r = client.post(
        f"/api/organizations/{org}/investigations",
        json={"aggregate": "result", "period_a": "2024-01", "period_b": "2024-02"},
    ).json()
    comp = {c["name"]: D(c["delta"]) for c in r["components"]}
    assert comp == {"revenue": 200, "expenses": 400} and r["components_reconciled"] is True
    assert sum(D(x["delta"]) for x in r["rubriques"]) == D(r["total_change"]) == -200
    rub = {x["key"]: D(x["delta"]) for x in r["rubriques"]}
    assert rub == {"60": -300, "66": -100, "70": 200}
    assert any("alors que le résultat diminue" in f["text"] for f in r["findings"])
    assert [f["id"] for f in r["findings"]] == [f"C{i}" for i in range(1, len(r["findings"]) + 1)]


# ---------- 3 : baisse des marges (ratios du moteur existant, valeurs indépendantes) ----------


def test_s3_margin_decline(client: TestClient, org: str, imp: Importer) -> None:
    e = pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 500}) + pl(
        "B", "2024-02-10", rev={"701000": 1000}, exp={"601000": 700}
    )
    load(imp, "journal", "j.csv", csv(e))
    d = diag(client, org)
    rate = {f["period"]: D(f["value"]) for f in d["facts"] if f["id"].startswith("F:commercial_margin_rate")}
    assert rate == {"2024-01": D(50), "2024-02": D(30)}
    assert dim(d, "profitability")["status"] == "degradation"


# ---------- 7 / 8 : hausse d'un compte ; variation répartie ----------


def test_s7_big_rise_of_one_account_and_s8_spread_variation(
    client: TestClient, org: str, imp: Importer
) -> None:
    e = pl("A", "2024-01-10", rev={"701000": 5000}, exp={"601000": 400, "622000": 300, "661000": 300}) + pl(
        "B", "2024-02-10", rev={"701000": 5000}, exp={"601000": 1900, "622000": 310, "661000": 310}
    )
    load(imp, "journal", "j.csv", csv(e))
    d = diag(client, org)
    check_against_independent(d, e)
    s = step(d, "2024-01", "2024-02")
    first = s["contributions"][0]
    assert first["account_code"] == "601000" and D(first["delta"]) == D(-1500)
    assert D(first["share_of_change_pct"]) > D(95)  # concentré sur un compte
    e2 = pl("A", "2024-03-10", rev={"701000": 5000}, exp={"601000": 300, "622000": 300, "661000": 300}) + pl(
        "B", "2024-04-10", rev={"701000": 5000}, exp={"601000": 400, "622000": 400, "661000": 400}
    )
    org2 = client.post("/api/organizations", json={"name": "Autre"}).json()["id"]
    client.patch(f"/api/organizations/{org2}", json={"chart_of_accounts": "SYSCOHADA"})
    load(Importer(client, org2), "journal", "j.csv", csv(e2))
    s2 = step(diag(client, org2), "2024-03", "2024-04")
    shares = [D(c["share_of_change_pct"]) for c in s2["contributions"]]
    assert len(shares) == 3 and all(abs(x - D("33.3333")) < D("0.01") for x in shares)  # variation répartie


# ---------- 9 / 10 : période absente, incomplète, sans mouvement ----------


def test_s9_absent_period_is_impossible_not_zero(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", csv(pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})))
    d = diag(client, org, periods=["2024-01", "2024-05"])
    assert (
        d["status"] == "impossible"
        and "absente" in d["impossible_reason"]
        and "2024-05" in d["impossible_reason"]
    )
    assert d["run_id"] is None  # rien d'enregistré


def test_s10_incomplete_and_no_movement_periods(client: TestClient, org: str, imp: Importer) -> None:
    e = (
        pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})
        + [("U", "2024-02-10", "601000", 300, 0), ("U", "2024-02-10", "521000", 0, 250)]
        + [("Z", "2024-03-05", "521000", 100, 0), ("Z", "2024-03-05", "512000", 0, 100)]
    )  # mars : trésorerie seule
    load(imp, "journal", "j.csv", csv(e))
    d = diag(client, org)
    states = {r["period"]: r["state"] for r in d["readings"]}
    assert states == {"2024-01": "ok", "2024-02": "incomplete", "2024-03": "no_movement"}
    mar = {f["id"]: f for f in d["facts"] if f["period"] == "2024-03"}
    assert (
        mar["F:revenue:2024-03"]["value"] is None
        and mar["F:revenue:2024-03"]["status"] == "insufficient_data"
    )
    assert "pas un zéro" in mar["F:revenue:2024-03"]["reason"]
    s = step(d, "2024-02", "2024-03")
    assert measure(s, "revenue")["status"] in ("period_without_movement", "insufficient_data")
    assert measure(s, "revenue")["pct"] is None and measure(s, "revenue")["adverse"] is None
    q = dim(d, "quality")
    assert q["status"] == "watch" and q["certainty"]["level"] == "limited"
    assert any("incomplète" in f["text"] for f in d["findings"] if f["dimension"] == "quality")


def test_revenue_absent_is_insufficient_not_zero(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(pl("A", "2024-01-10", exp={"601000": 400}) + pl("B", "2024-02-10", exp={"601000": 500})),
    )
    d = diag(client, org)
    assert all(r["revenue"] is None and r["result"] is None for r in d["readings"])
    assert measure(step(d, "2024-01", "2024-02"), "revenue")["status"] == "insufficient_data"
    assert dim(d, "activity")["status"] == "insufficient"


# ---------- 18 : comparabilité ----------


def test_s18_non_equivalent_periods_are_refused() -> None:
    comp, why = eng.comparability(["2024", "2024-01"])
    assert comp is None and "granularité" in (why or "")
    comp, why = eng.comparability(["2024-Q1", "2024-Q2"])
    assert comp is None and "non reconnu" in (why or "")
    ok, _ = eng.comparability(["2023", "2024"])
    assert ok is not None and ok.granularity == "annual" and not ok.gaps


def test_gaps_are_flagged_never_filled(client: TestClient, org: str, imp: Importer) -> None:
    e = pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400}) + pl(
        "B", "2024-03-10", rev={"701000": 1200}, exp={"601000": 500}
    )
    load(imp, "journal", "j.csv", csv(e))
    d = diag(client, org)
    assert d["comparability"]["gaps"] == ["2024-01 → 2024-03 : 1 période(s) manquante(s)"]
    assert step(d, "2024-01", "2024-03")["consecutive"] is False
    assert any("non consécutives" in f["text"] for f in d["findings"])


# ---------- multi-périodes : tendance, ruptures, N/N-1 ----------


def test_multi_period_trend_ruptures_and_year_over_year(client: TestClient, org: str, imp: Importer) -> None:
    months = [("2023-01", 1000), ("2024-01", 1100), ("2024-02", 2000), ("2024-03", 2100)]
    e: list[Entry] = []
    for i, (m, rev) in enumerate(months):
        e += pl(f"P{i}", f"{m}-10", rev={"701000": rev}, exp={"601000": 500})
    load(imp, "journal", "j.csv", csv(e))
    d = diag(client, org)
    check_against_independent(d, e)
    notable = [(s["period_a"], s["period_b"]) for s in d["steps"] if measure(s, "revenue")["notable"]]
    assert ("2024-01", "2024-02") in notable and ("2024-02", "2024-03") not in notable  # +81,8 % puis +5 %
    yoy = step(d, "2023-01", "2024-01", "year_over_year")
    assert D(measure(yoy, "revenue")["pct"]) == D("10") and d["comparability"]["equivalent_periods_available"]
    high = diag(client, org, rupture_threshold_pct=100)  # seuil relevé : plus de rupture
    assert not [s for s in high["steps"] if measure(s, "revenue")["notable"]]
    assert high["thresholds"]["rupture_threshold_pct"] == "100"
    assert "non normatifs" in high["thresholds"]["note"]


# ---------- 11 : diagnostic partiel, jamais de verdict global ----------


def test_partial_diagnostic_has_no_global_verdict(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})
            + pl("B", "2024-02-10", rev={"701000": 1100}, exp={"601000": 450})
        ),
    )
    d = diag(client, org)
    assert "PARTIEL" in d["global_statement"] and "Aucun diagnostic global" in d["global_statement"]
    for key in ("liquidity", "solvency", "structure", "working_capital", "treasury"):
        x = dim(d, key)
        assert x["status"] == "not_evaluated" and x["status_label"] == "Non évalué" and x["missing"]
    assert {n["code"] for n in d["not_computable"]} >= {"ebitda", "value_added", "net_result", "gross_margin"}
    assert all(n["prerequisite"] for n in d["not_computable"])
    blob = str(d).lower()
    for banned in ("saine", "faillite", "insolvable", "score"):
        assert banned not in blob.replace("aucun score", "")
    assert "mapping" in " ".join(dim(d, "profitability")["certainty"]["justification"]).lower()


def test_single_period_has_no_evolution(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", csv(pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})))
    d = diag(client, org)
    assert d["steps"] == [] and dim(d, "activity")["status"] == "insufficient"
    assert dim(d, "quality")["status"] == "insufficient"
    assert dim(d, "activity")["certainty"]["level"] == "insufficient"


def test_engine_detects_unreconciled_components() -> None:
    comps, eff = inv.result_components(D(100), D(150), D(60), D(70))
    assert eff == D(40)  # (150-100) − (70-60)
    assert eff != D(41)  # une variation de résultat incohérente serait détectée
    from app.investigation.models import Contribution

    c = [
        Contribution(
            account_code="601000",
            account_label=None,
            amount_a=D(0),
            amount_b=D(5),
            delta=D(5),
            share_of_change_pct=None,
            scope="both",
            effect="raises",
        ),
        Contribution(
            account_code="602000",
            account_label=None,
            amount_a=D(0),
            amount_b=D(7),
            delta=D(7),
            share_of_change_pct=None,
            scope="both",
            effect="raises",
        ),
    ]
    from app.accounting.chart import AccountMapping

    assert sum(r.delta for r in inv.rubriques(c, AccountMapping(), D(12))) == D(12)


# ---------- 19 / 20 : versions, obsolescence, reproduction historique ----------


def test_s19_s20_versioning_and_obsolescence(client: TestClient, org: str, imp: Importer) -> None:
    e1 = pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400}) + pl(
        "B", "2024-02-10", rev={"701000": 1200}, exp={"601000": 500}
    )
    load(imp, "journal", "j1.csv", csv(e1))
    d1 = diag(client, org)
    v1 = d1["data_version"]
    load(imp, "journal", "j2.csv", csv(pl("C", "2024-03-10", rev={"701000": 900}, exp={"601000": 700})))  # V2
    run = client.get(f"/api/organizations/{org}/runs/{d1['run_id']}").json()
    assert run["status"] == "obsolete" and run["kind"] == "diagnostic" and run["data_version"]["number"] == 1
    new = client.post(f"/api/organizations/{org}/runs/{d1['run_id']}/recompute").json()
    assert new["status"] == "current" and new["data_version"]["number"] == 2
    assert "2024-03" in [r["period"] for r in new["result"]["readings"]]
    old = client.get(f"/api/organizations/{org}/runs/{d1['run_id']}").json()  # inchangée
    assert old["result"]["readings"] == d1["readings"] and old["status"] == "obsolete"
    hist = diag(client, org, version_id=v1["id"])  # reproduction sur V1
    assert hist["data_version"]["number"] == 1 and hist["readings"] == d1["readings"]
    assert [x["value"] for x in hist["facts"]] == [x["value"] for x in d1["facts"]]


def test_chosen_periods_are_precise_for_obsolescence(client: TestClient, org: str, imp: Importer) -> None:
    load(
        imp,
        "journal",
        "j1.csv",
        csv(
            pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})
            + pl("B", "2024-02-10", rev={"701000": 1200}, exp={"601000": 500})
        ),
    )
    d = diag(client, org, periods=["2024-01", "2024-02"])
    load(imp, "journal", "j2.csv", csv(pl("C", "2024-03-10", rev={"701000": 900}, exp={"601000": 700})))
    run = client.get(f"/api/organizations/{org}/runs/{d['run_id']}").json()
    assert run["status"] == "partially_impacted"  # mars n'est pas analysé


# ---------- 23 : LLM indisponible ----------


def test_s23_works_without_llm(client: TestClient, org: str, imp: Importer) -> None:
    def down(_: str, __: str) -> str:
        raise LLMUnavailable("arrêté")

    use_llm(client, down)
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})
            + pl("B", "2024-02-10", rev={"701000": 1100}, exp={"601000": 450})
        ),
    )
    assert diag(client, org)["status"] == "completed"


# ---------- notes de l'utilisateur ----------


def test_notes_are_append_only_and_keep_the_analysis_unchanged(
    client: TestClient, org: str, imp: Importer
) -> None:
    load(
        imp,
        "journal",
        "j.csv",
        csv(
            pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})
            + pl("B", "2024-02-10", rev={"701000": 1100}, exp={"601000": 450})
        ),
    )
    d = diag(client, org)
    before = client.get(f"/api/organizations/{org}/runs/{d['run_id']}").json()["result"]
    url = f"/api/organizations/{org}/runs/{d['run_id']}/notes"
    r = client.post(url, json={"text": "  Hausse des charges à confirmer auprès du client.  "})
    assert r.status_code == 201 and r.json()["text"].startswith("Hausse des charges")
    assert r.json()["data_version_id"] == d["data_version"]["id"]
    client.post(url, json={"text": "Deuxième observation"})
    notes = client.get(url).json()
    assert [n["text"][:5] for n in notes] == ["Hauss", "Deuxi"]
    assert client.get(f"/api/organizations/{org}/runs/{d['run_id']}").json()["result"] == before
    assert client.post(url, json={"text": "   "}).status_code in (409, 422)
    assert client.post(url, json={"text": "x", "autre": 1}).status_code == 422
    assert client.post(url, json={"text": "x" * 5001}).status_code == 422
    other = client.post("/api/organizations", json={"name": "Autre"}).json()["id"]
    assert (
        client.post(f"/api/organizations/{other}/runs/{d['run_id']}/notes", json={"text": "x"}).status_code
        == 404
    )
    assert client.get(f"/api/organizations/{other}/runs/{d['run_id']}/notes").status_code == 404


# ---------- validations d'entrée et dossier archivé ----------


def test_input_validation_and_archived(client: TestClient, org: str, imp: Importer) -> None:
    load(imp, "journal", "j.csv", csv(pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})))
    for bad in (
        {"rupture_threshold_pct": 0},
        {"periods": [f"2024-{i:02d}" for i in range(1, 26)]},
        {"currency": "XOFX"},
        {"version_id": "zz"},
        {"inconnu": 1},
    ):
        assert client.post(f"/api/organizations/{org}/diagnostics", json=bad).status_code == 422, bad
    client.patch(f"/api/organizations/{org}", json={"status": "archived"})
    assert client.post(f"/api/organizations/{org}/diagnostics", json={}).status_code == 409


def test_no_data_is_impossible(client: TestClient, org: str) -> None:
    d = diag(client, org)
    assert d["status"] == "impossible" and "Aucune donnée" in d["impossible_reason"]


# ---------- 24 / 25 : rapport éditable avec diagnostic et investigation ----------


def test_report_includes_diagnostic_investigation_and_notes(
    client: TestClient, org: str, imp: Importer
) -> None:
    e = pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400, "661000": 200}) + pl(
        "B", "2024-02-10", rev={"701000": 1200}, exp={"601000": 700, "661000": 300}
    )
    load(imp, "journal", "j.csv", csv(e))
    d = diag(client, org)
    i = client.post(
        f"/api/organizations/{org}/investigations",
        json={"aggregate": "result", "period_a": "2024-01", "period_b": "2024-02"},
    ).json()
    client.post(
        f"/api/organizations/{org}/runs/{d['run_id']}/notes",
        json={"text": "Conclusion du comptable : à suivre."},
    )
    r = client.post(
        f"/api/organizations/{org}/report-drafts",
        json={"diagnostic_run_ids": [d["run_id"]], "investigation_run_ids": [i["run_id"]]},
    )
    assert r.status_code == 200, r.text
    draft = r.json()
    kinds = [s["kind"] for s in draft["sections"]]
    assert "diagnostic" in kinds and "investigation" in kinds and kinds[-1] == "sources"
    fin = client.post(
        f"/api/organizations/{org}/report-drafts/{draft['id']}/finalize",
        json={"expected_revision": draft["revision"]},
    ).json()
    pdf = client.get(f"/api/organizations/{org}/reports/{fin['report_id']}/pdf").content
    text = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
    for expected in (
        "Diagnostic de performance",
        "Diagnostic PARTIEL",
        "Non évalué",
        "Données V1",
        "Décomposition produits / charges",
        "Conclusion du comptable",
        "non démontrées",
        "Indicateurs non calculés",
        "Réconciliation",
    ):
        assert expected in text, expected
    assert "saine" not in text.lower()


def test_report_refuses_a_diagnostic_from_another_version_and_revises_it(
    client: TestClient, org: str, imp: Importer
) -> None:
    load(
        imp,
        "journal",
        "j1.csv",
        csv(
            pl("A", "2024-01-10", rev={"701000": 1000}, exp={"601000": 400})
            + pl("B", "2024-02-10", rev={"701000": 1200}, exp={"601000": 500})
        ),
    )
    d = diag(client, org)
    draft = client.post(
        f"/api/organizations/{org}/report-drafts", json={"diagnostic_run_ids": [d["run_id"]]}
    ).json()
    load(imp, "journal", "j2.csv", csv(pl("C", "2024-03-10", rev={"701000": 900}, exp={"601000": 700})))  # V2
    r = client.post(f"/api/organizations/{org}/report-drafts", json={"diagnostic_run_ids": [d["run_id"]]})
    assert r.status_code == 409 and "relancez" in r.json()["error"]["message"]
    new = client.post(f"/api/organizations/{org}/report-drafts/{draft['id']}/revise").json()
    sec = next(s for s in new["sections"] if s["kind"] == "diagnostic")
    assert (
        new["data_version"]["number"] == 2
        and sec["run_id"] != d["run_id"]
        and "Données V2" in str(sec["blocks"])
    )


# ---------- persistance : migration 0005 ----------


def test_migration_0005_is_additive(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    eng_ = create_engine(url)
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0004")
    with eng_.begin() as conn:
        conn.execute(
            text(
                "insert into organization (id,name,chart_of_accounts,default_currency,created_at,status) "
                "values ('o1','Ancien','SYSCOHADA','XOF','2026-01-01 00:00:00','active')"
            )
        )
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    with eng_.connect() as c:
        assert c.execute(text("select name from organization")).scalar() == "Ancien"
        assert c.execute(text("select count(*) from analysis_note")).scalar() == 0
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0004")
    with eng_.connect() as c:
        assert c.execute(text("select name from organization")).scalar() == "Ancien"
