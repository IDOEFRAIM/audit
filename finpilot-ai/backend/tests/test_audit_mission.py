"""Mission d'audit complète : planification, feuilles maîtresses, tests d'écritures avancés, programme et visas,
échantillonnage MUS (taille et évaluation), anomalies relevées, points d'audit, clôture, dossier PDF.

Toutes les valeurs attendues sont calculées ICI à la main (Decimal), sans le moteur. Données fictives, aucun LLM.
"""

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.audit import mus
from app.audit import planning as pl
from tests.conftest import Importer
from tests.test_audit import CONCL, journal, load, mission, run

D = Decimal


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def base(o: str, aid: str) -> str:
    return f"/api/organizations/{o}/audits/{aid}"


# ---------- MUS : facteurs, taille, évaluation ----------


def test_poisson_factors_match_known_values() -> None:
    # bornes supérieures de Poisson publiées (−ln(1 − c) pour k = 0), arrondies à 4 décimales
    assert mus.upper_limit_factor(0, D(95)) == D("2.9957")
    assert mus.upper_limit_factor(1, D(95)) == D("4.7439")
    assert mus.upper_limit_factor(2, D(95)) == D("6.2958")
    assert mus.upper_limit_factor(3, D(95)) == D("7.7537")
    assert mus.upper_limit_factor(0, D(90)) == D("2.3026")
    assert mus.upper_limit_factor(1, D(90)) == D("3.8897")


def test_mus_sample_size() -> None:
    out = mus.sample_size(D(1_000_000), D(50_000), D(95))
    # n = ⌈1 000 000 × 2,9957 / 50 000⌉ = ⌈59,914⌉ = 60 ; J = 50 000 / 2,9957
    assert out["size"] == int((D(1_000_000) * D("2.9957") / D(50_000)).to_integral_value(ROUND_CEILING)) == 60
    assert D(out["interval"]) == (D(50_000) / D("2.9957")).quantize(D("0.01"), ROUND_HALF_UP)
    with pytest.raises(ValueError):
        mus.sample_size(D(0), D(1), D(95))


def test_mus_evaluation_hand_computed() -> None:
    items = [
        {"ref": "a", "book": D(2000), "audited": D(1500)},  # t = 0,25 → 2 500
        {"ref": "b", "book": D(5000), "audited": D(5000)},
        {"ref": "c", "book": D(12000), "audited": D(11000)},  # élément clé : 1 000 réel
        {"ref": "d", "book": D(4000), "audited": D(3600)},  # t = 0,10 → 1 000
    ]
    r = mus.evaluate(items, D(10_000), D(95), D(30_000))
    bp = D("2.9957") * 10_000
    uml = bp + D(2500) * (D("4.7439") - D("2.9957")) + D(1000) * (D("6.2958") - D("4.7439")) + D(1000)
    assert D(r["basic_precision"]) == bp.quantize(D("0.01"))
    assert D(r["uml_over"]) == uml.quantize(D("0.01")) == D("36879.40")
    assert D(r["projected_over"]) == D(4500)  # 2 500 + 1 000 + 1 000 (clé)
    assert r["tolerable_exceeded"] is True and "conclusion appartient" not in r["reading"]
    ok = mus.evaluate([{"ref": "a", "book": D(100), "audited": D(100)}], D(10_000), D(95), D(30_000))
    assert D(ok["uml_over"]) == bp.quantize(D("0.01")) and ok["tolerable_exceeded"] is False
    pending = mus.evaluate([{"ref": "a", "book": D(100), "audited": None}], D(10), D(95), D(1))
    assert pending["status"] == "incomplete" and pending["pending"] == ["a"]


# ---------- planification ----------


def test_materiality_plan_from_benchmark(client: TestClient, org: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org)
    p = client.get(f"{base(org, aid)}/planning").json()
    bm = p["benchmarks"]
    # produits 250 000 ; charges 1 000 000 + 3 200 + 1 500 000 + 7 000 × 2 + 5 000 = 2 522 200
    assert D(bm["revenue"]["value"]) == D(250_000)
    assert D(bm["expenses"]["value"]) == D(2_522_200)
    assert D(bm["result"]["value"]) == D(2_272_200)
    assert bm["total_assets"]["value"] is None and bm["total_assets"]["reason"]  # jamais zéro
    body = {
        "materiality": {
            "benchmark": "expenses",
            "pct": "1",
            "performance_pct": "75",
            "trivial_pct": "5",
            "justification": "Entité à faible résultat : repère charges (fictif).",
            "decided_by": "A. Auditeur",
        }
    }
    r = client.put(f"{base(org, aid)}/planning", json=body)
    assert r.status_code == 200, r.text
    plan = r.json()["plan"]
    assert D(plan["overall"]) == D("25222.00")  # 2 522 200 × 1 %
    assert D(plan["performance"]) == D("18916.50")  # × 75 %
    assert D(plan["trivial"]) == D("1261.10")  # × 5 %
    e = client.get(f"/api/organizations/{org}/audits/{aid}").json()
    assert (
        e["planned"]
        and D(e["materiality"]) == D("25222.00")
        and D(e["performance_materiality"]) == D("18916.50")
    )
    # les tests utilisent désormais le seuil de travail : lignes ≥ 18 916,50 = P001 ×2, P002 ×2, P005 ×2
    assert run(client, org, aid, "above_materiality")["result"]["exceptions_count"] == 6
    bad = client.put(
        f"{base(org, aid)}/planning",
        json={**body, "materiality": {**body["materiality"], "benchmark": "total_assets"}},
    )
    assert bad.status_code == 409 and "indisponible" in bad.json()["error"]["message"]
    manual = {**body["materiality"], "benchmark": "manual"}
    assert client.put(f"{base(org, aid)}/planning", json={"materiality": manual}).status_code == 422
    over = [{"key": "a", "label": "A", "prefixes": ["6"]}, {"key": "b", "label": "B", "prefixes": ["6"]}]
    assert client.put(f"{base(org, aid)}/planning", json={**body, "cycles": over}).status_code == 409


def test_planning_requires_chart_for_pl_benchmarks(client: TestClient, org_id: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org_id)
    bm = client.get(f"{base(org_id, aid)}/planning").json()["benchmarks"]
    assert bm["revenue"]["value"] is None and "Référentiel" in bm["revenue"]["reason"]


# ---------- feuilles maîtresses ----------

BAL_HEADER = (
    "Compte;Libellé;Débit ouverture;Crédit ouverture;Mouvement débit;Mouvement crédit;"
    "Solde débiteur;Solde créditeur;Période;Devise\n"
)


def bal_csv(period: str, rows: list[tuple[str, int, int, int, int, int, int]]) -> bytes:
    return (
        BAL_HEADER
        + "".join(
            f"{a};L{a};{od};{oc};{md};{mc};{cd};{cc};{period};XOF\n" for a, od, oc, md, mc, cd, cc in rows
        )
    ).encode()


def lead_dossier(client: TestClient, org: str, imp: Importer) -> str:
    from tests.test_analysis_api import load as load_any

    # N-1 : capital 1 000, banque 1 000
    load_any(
        imp,
        "trial_balance",
        "n1.csv",
        bal_csv("2023-12", [("101000", 0, 1000, 0, 0, 0, 1000), ("521000", 1000, 0, 0, 0, 1000, 0)]),
    )
    # N : ouverture banque 900 (au lieu de 1 000 : écart d'ouverture −100) ; 411000 et 701000 sans journal
    load_any(
        imp,
        "trial_balance",
        "n.csv",
        bal_csv(
            "2024-12",
            [
                ("101000", 0, 1000, 0, 0, 0, 1000),
                ("521000", 900, 0, 500, 200, 1300, 0),
                ("601000", 0, 0, 200, 0, 200, 0),
                ("701000", 0, 0, 0, 550, 0, 550),
                ("411000", 0, 0, 50, 0, 50, 0),
            ],
        ),
    )
    j = journal(
        [
            ("P1", "2024-03-01", "601000", "200", "", "achat"),
            ("P1", "2024-03-01", "521000", "", "200", "achat"),
            ("P2", "2024-06-01", "521000", "500", "", "vente"),
            ("P2", "2024-06-01", "701000", "", "500", "vente"),
        ]
    )
    staged, opts, _ = imp.run("journal", "j.csv", j)
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    return mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")


def test_lead_schedule_reconciliation_and_analytics(client: TestClient, org: str, imp: Importer) -> None:
    aid = lead_dossier(client, org, imp)
    r = client.get(f"{base(org, aid)}/lead-schedule").json()
    assert r["status"] == "completed" and r["period_n"] == "2024-12" and r["period_n1"] == "2023-12"
    acc = {a["account"]: a for c in r["cycles"] for a in c["accounts"]}
    cyc = {a["account"]: c["key"] for c in r["cycles"] for a in c["accounts"]}
    assert cyc == {
        "101000": "equity",
        "521000": "treasury",
        "601000": "purchases",
        "701000": "sales",
        "411000": "sales",
    }
    # banque : 1 000 → 1 300 (+300) ; mouvement balance +300 = journal (+500 − 200) → aucun écart
    assert D(acc["521000"]["delta"]) == D(300) and D(acc["521000"]["recon_gap"]) == 0
    assert D(acc["521000"]["opening_gap"]) == D(-100)  # ouverture 900 ≠ clôture N-1 1 000
    # 701000 : mouvement balance −550, journal −500 → écart −50 ; 411000 : +50 sans journal → écart +50
    assert D(acc["701000"]["recon_gap"]) == D(-50) and D(acc["411000"]["recon_gap"]) == D(50)
    ck = r["checks"]
    assert ck["recon_gaps"] == 2 and ck["opening_gaps"] == 1 and ck["balance_n_balanced"] is True
    # variations ≥ 100 (seuil de travail = seuil global ici) : 521000 (+300), 601000 (+200), 701000 (−550)
    assert ck["significant_variations"] == 3 and acc["411000"]["significant"] is False
    assert "Compte nouveau en N" in " ".join(acc["601000"]["flags"])
    w = client.post(f"{base(org, aid)}/lead-schedule/freeze", json={"created_by": "A"})
    assert w.status_code == 201
    wps = client.get(f"{base(org, aid)}/workpapers").json()
    assert wps[0]["kind"] == "lead" and wps[0]["result"]["checks"]["recon_gaps"] == 2


def test_blank_opening_columns_are_not_reported_as_gaps(client: TestClient, org: str, imp: Importer) -> None:
    from tests.test_analysis_api import load as load_any

    load_any(
        imp,
        "trial_balance",
        "n1.csv",
        bal_csv("2023-12", [("101000", 0, 0, 0, 0, 0, 1000), ("521000", 0, 0, 0, 0, 1000, 0)]),
    )
    load_any(
        imp,
        "trial_balance",
        "n.csv",
        bal_csv("2024-12", [("101000", 0, 0, 0, 0, 0, 1000), ("521000", 0, 0, 0, 0, 1000, 0)]),
    )
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    r = client.get(f"{base(org, aid)}/lead-schedule").json()
    assert (
        r["checks"]["opening_blank"] is True and r["checks"]["opening_gaps"] is None
    )  # non vérifiable, pas 2
    assert any("non renseignée" in n for n in r["notes"])


def test_lead_schedule_without_balance_is_insufficient(client: TestClient, org: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org)
    r = client.get(f"{base(org, aid)}/lead-schedule").json()
    assert r["status"] == "insufficient" and r["reason"]


# ---------- tests d'écritures avancés ----------


def jet_rows() -> list[tuple[str, ...]]:
    days = ["02", "03", "04", "05", "08"]  # mardi → lundi, jamais le week-end
    rows: list[tuple[str, ...]] = []
    for i in range(1, 21):
        d = f"2024-01-{days[i % 5]}"
        amt = str(1000 + 10 * i)
        rows += [(f"S{i:02d}", d, "411000", amt, "", "vente"), (f"S{i:02d}", d, "701000", "", amt, "vente")]
    rows += [
        ("X01", "2024-01-10", "601000", "1500", "", "Régularisation divers"),
        ("X01", "2024-01-10", "101000", "", "1500", "Régularisation divers"),
        ("W01", "2024-01-13", "625000", "2000", "", "frais"),  # samedi
        ("W01", "2024-01-13", "521000", "", "2000", "frais"),
        ("N01", "2024-01-15", "601000", "950", "", "achat"),
        ("N01", "2024-01-15", "401000", "", "950", "achat"),
        ("R01", "2024-01-30", "601000", "5000", "", "FNP"),
        ("R01", "2024-01-30", "408000", "", "5000", "FNP"),
        ("R02", "2024-02-02", "408000", "5000", "", "extourne FNP"),  # après la clôture
        ("R02", "2024-02-02", "601000", "", "5000", "extourne FNP"),
        ("D01", "2024-01-16", "625000", "300", "", "taxi"),
        ("D01", "2024-01-16", "625000", "300", "", "taxi"),
        ("D01", "2024-01-16", "521000", "", "600", "taxi"),
    ]
    return rows


def test_advanced_journal_entry_tests(client: TestClient, org: str, imp: Importer) -> None:
    staged, opts, _ = imp.run("journal", "j.csv", journal(jet_rows()))
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    aid = mission(client, org, materiality="1000")
    ids = lambda r: sorted({e["entry_id"] for e in r["exceptions"]})  # noqa: E731
    # 25 pièces dans la mission ; 60→10 n'apparaît que dans X01 (4 %) ; 60→40 et 62→52 : 2 pièces (8 %)
    rare = run(client, org, aid, "rare_account_pairs", rare_pair_max_pct="5")["result"]
    assert ids(rare) == ["X01"] and rare["summary"]["pieces"] == 25
    kw = run(client, org, aid, "sensitive_keywords")["result"]
    assert ids(kw) == ["X01"] and kw["exceptions_count"] == 2  # R02 (« extourne ») est hors période
    near = run(client, org, aid, "near_threshold")["result"]  # [900 ; 1 000[
    assert ids(near) == ["N01"] and near["exceptions_count"] == 2
    we = run(client, org, aid, "weekend_entries")["result"]
    assert ids(we) == ["W01"] and "samedi" in we["exceptions"][0]["detail"]
    rev = run(client, org, aid, "post_closing_reversals")["result"]
    assert ids(rev) == ["R01"] and "R02" in rev["exceptions"][0]["detail"]
    assert rev["summary"]["lines_after_closing_read"] == 2 and rev["population"] == len(jet_rows()) - 2
    dup = run(client, org, aid, "duplicate_lines")["result"]
    assert (
        ids(dup) == ["D01"] and dup["exceptions_count"] == 2 and "répétée" in dup["exceptions"][0]["detail"]
    )


# ---------- programme et visas ----------


def test_program_signoffs_and_segregation(client: TestClient, org: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org)
    b = base(org, aid)
    procs = client.post(f"{b}/program/init").json()
    assert len(procs) == len(pl.LIBRARY)
    assert len(client.post(f"{b}/program/init").json()) == len(pl.LIBRARY)  # idempotent
    unb = next(p for p in procs if p["test_code"] == "unbalanced_entries")
    r = client.post(f"{b}/program/{unb['id']}/run", json={"created_by": "A. Auditeur"})
    assert r.status_code == 201
    p = next(x for x in client.get(f"{b}/program").json() if x["id"] == unb["id"])
    assert p["status"] == "in_progress" and p["workpaper_ids"] == [r.json()["workpaper_id"]]
    sign = f"{b}/program/{unb['id']}/signoff"
    assert client.post(sign, json={"role": "preparer", "name": "A"}).status_code == 409  # pas terminée
    client.patch(f"{b}/program/{unb['id']}", json={"status": "done"})
    assert client.post(sign, json={"role": "preparer", "name": "A"}).status_code == 409  # sans conclusion
    client.patch(f"{b}/program/{unb['id']}", json={"conclusion": "Pièce P008 déséquilibrée, voir anomalie."})
    assert client.post(sign, json={"role": "reviewer", "name": "B"}).status_code == 409  # avant préparateur
    assert client.post(sign, json={"role": "preparer", "name": "A. Auditeur"}).status_code == 200
    assert (
        client.post(sign, json={"role": "reviewer", "name": "a. auditeur"}).status_code == 409
    )  # même personne
    ok = client.post(sign, json={"role": "reviewer", "name": "B. Associé"}).json()
    assert ok["prepared_by"] == "A. Auditeur" and ok["reviewed_by"] == "B. Associé"
    # toute modification efface les visas
    again = client.patch(f"{b}/program/{unb['id']}", json={"conclusion": "Modifiée."}).json()
    assert again["prepared_by"] is None and again["reviewed_by"] is None
    na = procs[-1]
    client.patch(f"{b}/program/{na['id']}", json={"status": "not_applicable"})
    assert (
        client.post(f"{b}/program/{na['id']}/signoff", json={"role": "preparer", "name": "A"}).status_code
        == 409
    )
    custom = client.post(
        f"{b}/program", json={"cycle": "sales", "title": "Test spécifique", "assertions": "E X"}
    )
    assert custom.status_code == 409  # assertion inconnue
    dash = client.get(f"{b}/dashboard").json()
    assert dash["procedures"]["total"] == len(pl.LIBRARY) and dash["blockers"]


# ---------- échantillon audité ----------


def test_sample_items_and_mus_evaluation(client: TestClient, org: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org)
    b = base(org, aid)
    size = client.post(f"{b}/sample-size", json={"confidence": "95", "tolerable": "500000"}).json()
    # valeur comptable = Σ (débit + crédit) des 14 lignes = 2 × 2 772 200 − (5 000 − 4 000) = 5 543 400
    bv = D(5_543_400)
    assert D(size["book_value"]) == bv and size["population_lines"] == 14
    assert size["size"] == int((bv * D("2.9957") / D(500_000)).to_integral_value(ROUND_CEILING))
    w = client.post(
        f"{b}/samples",
        json={"created_by": "A", "spec": {"method": "mus", "interval": size["interval"], "seed": 3}},
    ).json()
    items = w["result"]["items"]
    ev = client.get(f"{b}/workpapers/{w['id']}/evaluation").json()
    assert ev["status"] == "incomplete" and len(ev["pending"]) == len(items)
    url = f"{b}/workpapers/{w['id']}/items"
    assert client.post(url, json={"item_ref": "999", "audited_value": "1", "auditor": "A"}).status_code == 409
    assert (
        client.post(
            url, json={"item_ref": str(items[0]["source_row"]), "audited_value": "-1", "auditor": "A"}
        ).status_code
        == 409
    )
    for it in items:
        client.post(
            url, json={"item_ref": str(it["source_row"]), "audited_value": it["amount"], "auditor": "A"}
        )
    ev = client.get(f"{b}/workpapers/{w['id']}/evaluation?confidence=95").json()
    interval = D(size["interval"])
    assert ev["status"] == "evaluated" and D(ev["uml_over"]) == (D("2.9957") * interval).quantize(D("0.01"))
    assert D(ev["projected_over"]) == 0


def test_evaluation_of_samples_drawn_before_amount_field(client: TestClient, org: str, imp: Importer) -> None:
    """Régression : un échantillon ancien (éléments sans « amount ») s'évalue avec débit + crédit, sans erreur."""
    from app.audit.work import book_value

    assert book_value({"debit": "120000.0000", "credit": "0.0000"}) == D(120000)
    assert book_value({"debit": None, "credit": "50"}) == D(50)
    assert book_value({"amount": "7", "debit": "1", "credit": "1"}) == D(7)
    load(imp)
    aid = mission(client, org)
    b = base(org, aid)
    w = client.post(
        f"{b}/samples", json={"created_by": "A", "spec": {"method": "random", "size": 2, "seed": 1}}
    ).json()
    from app.persistence.db import get_session
    from app.persistence.models import AuditWorkpaper

    gen = client.app.dependency_overrides[get_session]()  # type: ignore[attr-defined]
    db = next(gen)
    wp = db.get(AuditWorkpaper, w["id"])
    wp.result = {
        **wp.result,
        "items": [{k: v for k, v in it.items() if k != "amount"} for it in wp.result["items"]],
    }
    db.commit()
    for it in w["result"]["items"]:
        client.post(
            f"{b}/workpapers/{w['id']}/items",
            json={"item_ref": str(it["source_row"]), "audited_value": it["amount"], "auditor": "A"},
        )
    ev = client.get(f"{b}/workpapers/{w['id']}/evaluation")
    assert (
        ev.status_code == 200 and ev.json()["status"] == "evaluated" and D(ev.json()["net_misstatement"]) == 0
    )


# ---------- anomalies et points d'audit ----------


def test_misstatements_effects_and_summary(client: TestClient, org: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org, materiality="1000")
    b = base(org, aid)
    url = f"{b}/misstatements"
    m1 = {
        "description": "Facture fournisseur non provisionnée",
        "kind": "factual",
        "created_by": "A",
        "lines": [{"account": "601000", "debit": "1200"}, {"account": "401000", "credit": "1200"}],
    }
    r = client.post(url, json=m1)
    assert (
        r.status_code == 201
        and D(r.json()["effect_result"]) == D(-1200)
        and D(r.json()["effect_equity"]) == D(-1200)
    )
    eq = {
        "description": "Dividende mal classé",
        "kind": "judgmental",
        "created_by": "A",
        "lines": [{"account": "101000", "debit": "500"}, {"account": "521000", "credit": "500"}],
    }
    r2 = client.post(url, json=eq).json()
    assert D(r2["effect_result"]) == 0 and D(r2["effect_equity"]) == D(-500)
    bad = {**m1, "lines": [{"account": "601000", "debit": "10"}, {"account": "401000", "credit": "9"}]}
    assert client.post(url, json=bad).status_code == 422
    both = {
        **m1,
        "lines": [{"account": "601000", "debit": "1", "credit": "1"}, {"account": "401000", "credit": "0"}],
    }
    assert client.post(url, json=both).status_code == 422
    s = client.get(url).json()["summary"]
    assert s["undecided"] == 2 and D(s["net_effect_result"]) == D(-1200) and s["exceeds_materiality"] is True
    client.post(f"{url}/{r.json()['id']}/decision", json={"status": "corrected", "decided_by": "DAF"})
    s = client.get(url).json()["summary"]
    assert s["corrected"] == 1 and D(s["net_effect_result"]) == 0 and s["exceeds_materiality"] is False
    f = client.post(
        f"{b}/findings",
        json={
            "title": "Séparation des tâches",
            "observation": "Saisie et validation par la même personne.",
            "risk": "high",
            "recommendation": "Séparer les rôles.",
            "created_by": "A",
        },
    )
    assert f.status_code == 201
    p = client.patch(
        f"{b}/findings/{f.json()['id']}", json={"management_response": "Accepté.", "status": "communicated"}
    ).json()
    assert p["status"] == "communicated" and p["management_response"] == "Accepté."


# ---------- clôture complète et dossier PDF ----------


def test_full_mission_close_and_pdf(client: TestClient, org: str, imp: Importer) -> None:
    load(imp)
    aid = mission(client, org)
    b = base(org, aid)
    client.post(
        f"{b}/program",
        json={
            "cycle": "journal",
            "title": "Équilibre des pièces",
            "assertions": "A",
            "test_code": "unbalanced_entries",
        },
    )
    (proc,) = client.get(f"{b}/program").json()
    wid = client.post(f"{b}/program/{proc['id']}/run", json={"created_by": "A"}).json()["workpaper_id"]
    m = client.post(
        f"{b}/misstatements",
        json={
            "description": "Écart P008",
            "kind": "factual",
            "created_by": "A",
            "lines": [{"account": "401000", "debit": "1000"}, {"account": "471000", "credit": "1000"}],
        },
    ).json()
    blockers = client.get(f"{b}/dashboard").json()["blockers"]
    assert any("sans conclusion" in x for x in blockers) and any("décision" in x for x in blockers)
    assert any("Procédure" in x for x in blockers)
    assert client.post(f"{b}/close", json={"closed_by": "A", "conclusion": CONCL}).status_code == 409
    pdf_open = client.get(f"{b}/report.pdf")
    assert pdf_open.status_code == 200 and "PROVISOIRE" in _text(pdf_open.content)
    client.post(
        f"{b}/workpapers/{wid}/reviews",
        json={"status": "explained", "text": "Écart P008 relevé.", "reviewer": "B"},
    )
    client.patch(
        f"{b}/program/{proc['id']}", json={"status": "done", "conclusion": "Une pièce déséquilibrée."}
    )
    client.post(f"{b}/program/{proc['id']}/signoff", json={"role": "preparer", "name": "A. Auditeur"})
    client.post(f"{b}/program/{proc['id']}/signoff", json={"role": "reviewer", "name": "B. Associé"})
    client.post(f"{b}/misstatements/{m['id']}/decision", json={"status": "uncorrected", "decided_by": "DAF"})
    assert client.get(f"{b}/dashboard").json()["blockers"] == []
    assert (
        client.post(f"{b}/close", json={"closed_by": "B. Associé", "conclusion": "court"}).status_code == 422
    )
    c = client.post(f"{b}/close", json={"closed_by": "B. Associé", "conclusion": CONCL})
    assert c.status_code == 200 and c.json()["conclusion"] == CONCL
    text = _text(client.get(f"{b}/report.pdf").content)
    for expected in (
        "Dossier de synthèse d'audit",
        "Mission clôturée",
        "Programme de travail",
        "Équilibre des pièces",
        "Anomalies relevées",
        "Écart P008",
        "Conclusion de l'auditeur",
        "n'est pas un rapport d'audit",
    ):
        assert expected in text, expected
    assert "conclusion de test" in text.lower()
    # mission clôturée : plus aucune modification
    for path, body in ((f"{b}/program/{proc['id']}", {"status": "in_progress"}),):
        assert client.patch(path, json=body).status_code == 409
    assert (
        client.post(
            f"{b}/findings",
            json={
                "title": "x x x",
                "observation": "y y y",
                "risk": "low",
                "recommendation": "z z z",
                "created_by": "A",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{b}/misstatements/{m['id']}/decision", json={"status": "corrected", "decided_by": "X"}
        ).status_code
        == 409
    )


def _text(pdf: bytes) -> str:
    return " ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)


def test_migration_0008_is_additive(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from pathlib import Path

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text

    root = Path(__file__).resolve().parents[1]
    url = f"sqlite:///{(tmp_path / 'm.db').as_posix()}"
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    eng_ = create_engine(url)
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0007")
    with eng_.begin() as conn:
        conn.execute(
            text(
                "insert into organization (id,name,created_at,status) values "
                "('o1','Ancien','2026-01-01 00:00:00','active')"
            )
        )
        conn.execute(
            text(
                "insert into audit_engagement (id,organization_id,title,date_from,date_to,currency,"
                "materiality,materiality_basis,created_by,status,created_at) values ('a1','o1','M',"
                "'2024-01-01','2024-12-31','XOF','100.0000','b','A','open','2026-01-01 00:00:00')"
            )
        )
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    new = {"audit_procedure", "audit_sample_item", "audit_misstatement", "audit_finding"}
    assert new <= set(inspect(eng_).get_table_names())
    with eng_.connect() as c:
        assert c.execute(text("select title, materiality, planning from audit_engagement")).one() == (
            "M",
            "100.0000",
            None,
        )
    with eng_.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0007")
    with eng_.connect() as c:
        assert c.execute(text("select title from audit_engagement")).scalar() == "M"
    assert not new & set(inspect(eng_).get_table_names())
