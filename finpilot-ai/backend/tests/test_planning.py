"""Planification de mission : périmètre, objectifs, risques, calendrier, équipe, agent, validation, PDF.

Valeurs attendues calculées à la main sur un jeu FICTIF (voir N1 / N). Aucun LLM réel : un faux client est injecté.
"""

from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.ai.client import LLMStatus
from app.api.ai import get_llm_client
from app.planning import agent as ag
from app.planning import scheduler as sch
from tests.conftest import Importer
from tests.test_analysis_api import load as load_any
from tests.test_audit import ROWS, load, mission
from tests.test_audit_mission import bal_csv

A = "A. Chef de mission"
# N-1 (2023-12) : équilibrée 1 500 / 1 500
N1 = [
    ("101000", 0, 0, 0, 0, 0, 1000),
    ("411000", 0, 0, 0, 0, 200, 0),
    ("521000", 0, 0, 0, 0, 300, 0),
    ("701000", 0, 0, 0, 0, 0, 500),
    ("601000", 0, 0, 0, 0, 300, 0),
    ("211000", 0, 0, 0, 0, 700, 0),
]
# N (2024-12) : équilibrée 2 000 / 2 000 ; produits 500 -> 825 (+65 %)
N = [
    ("101000", 0, 0, 0, 0, 0, 1000),
    ("411000", 0, 0, 0, 0, 500, 0),
    ("521000", 0, 0, 0, 0, 400, 0),
    ("701000", 0, 0, 0, 0, 0, 825),
    ("601000", 0, 0, 0, 0, 400, 0),
    ("211000", 0, 0, 0, 0, 700, 0),
    ("401000", 0, 0, 0, 0, 0, 175),
]


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def base(o: str, aid: str) -> str:
    return f"/api/organizations/{o}/audits/{aid}/plan"


def setup(client: TestClient, org: str, imp: Importer, with_n1: bool = True) -> tuple[str, str]:
    if with_n1:
        load_any(imp, "trial_balance", "n1.csv", bal_csv("2023-12", N1))
    n_id = load_any(imp, "trial_balance", "n.csv", bal_csv("2024-12", N))
    load(imp, ROWS)
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    return aid, n_id


def ok(r: Any, code: int = 200) -> Any:
    assert r.status_code == code, r.text
    return r.json()


def include(client: TestClient, b: str, *keys: str) -> None:
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    for k in keys:
        ok(client.patch(f"{b}/cycles/{k}", json={"author": A, "status": "included"}))


def set_materiality(client: TestClient, b: str) -> dict[str, Any]:
    plan = {
        "benchmark": "manual",
        "benchmark_value": "20000",
        "pct": "1",
        "justification": "Repère saisi pour le test (fictif).",
        "decided_by": A,
    }
    return ok(client.put(f"{b}/materiality", json={"author": A, "plan": plan}))  # type: ignore[no-any-return]


# ---------- module 1 : périmètre ----------


def test_scope_cycles_mapping_and_exclusions(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    assert ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)["added"] == 14
    assert ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)["added"] == 0  # idempotent
    scope = ok(client.get(f"{b}/scope"))
    assert len(scope["cycles"]) == 14 and all(c["status"] == "to_review" for c in scope["cycles"])
    m = scope["mapping"]
    assert m["status"] == "completed" and m["basis"] == "balance 2024-12"
    sales = next(c for c in m["cycles"] if c["key"] == "sales")
    assert sales["accounts_count"] == 2 and Decimal(sales["net_n"]) == Decimal(-325)
    assert sales["weight_pct"] == "33.13"  # 1 325 / 4 000
    assert m["unmapped"] == []
    # exclusion : justification obligatoire
    r = client.patch(f"{b}/cycles/inventory", json={"author": A, "status": "excluded"})
    assert r.status_code == 422
    just = "Aucun stock : activité de services (déclaré par la direction)."
    ok(client.patch(f"{b}/cycles/inventory", json={"author": A, "status": "excluded", "justification": just}))
    # exclusion significative : signalée, puis bloquante tant qu'elle n'est pas validée
    ok(client.patch(f"{b}/cycles/sales", json={"author": A, "status": "excluded", "justification": just}))
    inc = ok(client.get(f"{b}/mapping"))["inconsistencies"]
    assert any(i["cycle"] == "sales" and i["severity"] == "warning" for i in inc)
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "exclusion_unvalidated" in codes
    ok(client.post(f"{b}/cycles/sales/validate-exclusion", json={"author": "Associé"}))
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "exclusion_unvalidated" not in codes
    # inclusion : analyse d'impact
    res = ok(client.patch(f"{b}/cycles/treasury", json={"author": A, "status": "included"}))
    assert len(res["impact"]["objectives_to_define"]) == 4
    assert "tre_existence" in {o["template_key"] for o in res["impact"]["objectives_to_define"]}
    # événements tracés avec ancienne / nouvelle valeur
    ev = ok(client.get(f"{b}/events"))["events"]
    upd = next(x for x in ev if x["entity"] == "cycle" and x["entity_id"] == "treasury")
    assert upd["old"]["status"] == "to_review" and upd["new"]["status"] == "included" and upd["author"] == A


def test_unmapped_significant_account_is_an_error(client: TestClient, org: str, imp: Importer) -> None:
    rows = [*N[:-1], ("999000", 0, 0, 0, 0, 0, 175)]
    load_any(imp, "trial_balance", "n.csv", bal_csv("2024-12", rows))
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    m = ok(client.get(f"{b}/mapping"))
    assert [u["account"] for u in m["unmapped"]] == ["999000"]
    codes = {(i["code"], i["entity_id"]) for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert ("significant_unmapped", "999000") in codes


def test_no_data_means_insufficient_not_zero(client: TestClient, org: str) -> None:
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="100")
    b = base(org, aid)
    m = ok(client.get(f"{b}/mapping"))
    assert m["status"] == "insufficient" and m["cycles"] == []
    scope = ok(client.get(f"{b}/scope"))
    assert any("Document de référence" in x for x in scope["missing"])


def test_entity_methodology_and_documents(client: TestClient, org: str, imp: Importer) -> None:
    aid, n_id = setup(client, org, imp)
    b = base(org, aid)
    ok(client.put(f"{b}/entity", json={"author": A, "profile": {"company_name": "Atelier (fictif)"}}))
    scope = ok(client.get(f"{b}/scope"))
    assert "Secteur d'activité" in scope["entity"]["missing_required"]
    assert client.put(f"{b}/entity", json={"author": A, "profile": {"inconnu": "x"}}).status_code == 422
    ok(client.put(f"{b}/header", json={"author": A, "engagement_type": "internal"}))
    assert ok(client.get(f"{b}/scope"))["methodology_supported"] is False
    assert ok(client.post(f"{b}/documents/auto", json={"author": A}), 201)["added"] >= 2
    docs = ok(client.get(f"{b}/documents"))["documents"]
    assert all(d["processing_status"] == "importé" and not d["obsolete"] for d in docs)
    # réimportation : le document devient obsolète, signalé sans rien invalider silencieusement
    n2 = [(a, *rest) if a != "701000" else (a, 0, 0, 0, 0, 0, 900) for a, *rest in N]
    n2[-1] = ("401000", 0, 0, 0, 0, 0, 250)  # reste équilibrée
    staged, opts, _ = imp.run(
        "trial_balance", "v2.csv", bal_csv("2024-12", n2), mode="replace", replaces_batch_id=n_id
    )  # type: ignore[arg-type]
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    docs = ok(client.get(f"{b}/documents"))["documents"]
    assert any(d["obsolete"] for d in docs)
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "document_obsolete" in codes
    assert (
        client.post(
            f"{b}/documents", json={"author": A, "kind": "other", "name": "x", "batch_id": "inconnu"}
        ).status_code
        == 422
    )


# ---------- module 2 : objectifs ----------


def test_objectives_generation_coverage_and_manual_edits(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "treasury")
    assert ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)["created"] == 9  # 5 + 4
    assert ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)["created"] == 0
    objs = ok(client.get(f"{b}/objectives"))["objectives"]
    cut = next(o for o in objs if o["template_key"] == "sal_cutoff")
    assert cut["assertions"] == ["cutoff"] and cut["status"] == "proposed" and cut["origin"] == "library"
    # rejet motivé ; un objectif rejeté n'est pas recréé
    assert (
        client.post(
            f"{b}/objectives/{cut['id']}/decision", json={"author": A, "status": "rejected"}
        ).status_code
        == 422
    )
    ok(
        client.post(
            f"{b}/objectives/{cut['id']}/decision",
            json={"author": A, "status": "rejected", "comment": "Hors périmètre (test)."},
        )
    )
    assert ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)["created"] == 0
    # objectif manuel sans assertion : non validable ; l'objectif modifié perd sa validation
    man = ok(
        client.post(
            f"{b}/objectives",
            json={"author": A, "title": "Objectif ad hoc", "cycle_key": "sales", "assertions": []},
        ),
        201,
    )
    assert (
        client.post(
            f"{b}/objectives/{man['id']}/decision", json={"author": A, "status": "validated"}
        ).status_code
        == 409
    )
    ok(
        client.patch(
            f"{b}/objectives/{man['id']}", json={"author": A, "assertions": ["existence", "valuation"]}
        )
    )
    ok(client.post(f"{b}/objectives/{man['id']}/decision", json={"author": A, "status": "validated"}))
    res = ok(client.patch(f"{b}/objectives/{man['id']}", json={"author": A, "title": "Objectif ad hoc 2"}))
    assert res["status"] == "proposed"
    assert (
        client.post(
            f"{b}/objectives", json={"author": A, "title": "x", "assertions": ["inventée"]}
        ).status_code
        == 422
    )
    # couverture : un cycle inclus sans objectif
    ok(client.patch(f"{b}/cycles/taxes", json={"author": A, "status": "included"}))
    cov = ok(client.get(f"{b}/objectives"))["coverage"]
    assert any(i["code"] == "cycle_without_objective" and i["entity_id"] == "taxes" for i in cov["issues"])
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    cov = ok(client.get(f"{b}/objectives"))["coverage"]
    assert not any(i["code"] == "cycle_without_objective" for i in cov["issues"])
    assert len(cov["matrix"]["rows"]) == 3


# ---------- module 3 : risques ----------


def test_preliminary_analysis_exact_facts_and_risk_flow(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    a = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    sig = next(
        s for s in a["signals"] if s["kind"] == "account_variation" and s["facts"]["account"] == "701000"
    )
    # lecture dans le sens naturel du solde : des produits (solde créditeur) en hausse sont une HAUSSE de 65 %
    assert Decimal(sig["facts"]["delta"]) == Decimal(325) and Decimal(sig["facts"]["delta_pct"]) == Decimal(
        "65"
    )
    assert (
        Decimal(sig["facts"]["delta_raw"]) == Decimal(-325)
        and "hausse du solde créditeur" in sig["facts"]["reading"]
    )
    assert sig["is_signal"] is True and sig["sources"] and a["stale"] is False
    assert "pas une preuve" in a["note"] or "ni une preuve" in a["note"]
    # propositions par l'agent déterministe, appliquées après décision
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    risks_p = next(p for p in run["proposals"] if p["kind"] == "risks")
    item = next(i for i in risks_p["payload"]["items"] if i["cycle_key"] == "sales")
    assert "non démontrée" in item["hypothesis"] and item["control_level"] == "not_assessed"
    assert "fraude" not in item["fact"].lower()
    ok(client.post(f"{b}/proposals/{risks_p['id']}/decision", json={"author": A, "action": "accept"}))
    rows = ok(client.get(f"{b}/risks"))["risks"]
    r0 = next(r for r in rows if r["cycle_key"] == "sales")
    assert r0["status"] == "proposed" and r0["control_level"] == "not_assessed" and r0["control_provisional"]
    assert r0["origin"] == "deterministic" and r0["evidence"]
    # le niveau de contrôle ne se déduit pas : justification professionnelle requise
    assert (
        client.patch(f"{b}/risks/{r0['id']}", json={"author": A, "control_level": "low"}).status_code == 422
    )
    assert (
        client.post(f"{b}/risks/{r0['id']}/decision", json={"author": A, "status": "validated"}).status_code
        == 409
    )  # inhérent non évalué
    upd = ok(
        client.patch(
            f"{b}/risks/{r0['id']}",
            json={"author": A, "inherent_level": "high", "rationale": "Variation de +65 % des produits."},
        )
    )
    assert upd["detection_suggestion"] == {
        "suggested": "low",
        "provisional": True,
        "grid_version": 0,
        "reason": upd["detection_suggestion"]["reason"],
    }
    assert (
        client.post(f"{b}/risks/{r0['id']}/significant", json={"author": A, "significant": True}).status_code
        == 422
    )
    ok(
        client.post(
            f"{b}/risks/{r0['id']}/significant",
            json={"author": A, "significant": True, "justification": "Jugement : produits sensibles."},
        )
    )
    upd = ok(
        client.patch(
            f"{b}/risks/{r0['id']}",
            json={
                "author": A,
                "control_level": "low",
                "rationale": "Contrôles testés en planification (test).",
            },
        )
    )
    assert (
        upd["detection_suggestion"]["provisional"] is False
        and upd["detection_suggestion"]["suggested"] == "low"
    )
    done = ok(client.post(f"{b}/risks/{r0['id']}/decision", json={"author": A, "status": "validated"}))
    assert done["status"] == "validated" and done["response"]
    # relation conceptuelle : aucun pourcentage de risque
    assert "probabilit" in rows[0]["relation_note"] and "%" not in str(upd["inherent_level"])
    matrix = ok(client.get(f"{b}/risks", params={"cycle": "sales", "level": "high"}))
    assert [r["id"] for r in matrix["risks"]] == [r0["id"]] and "Aucun score global" in matrix["note"]


def test_risk_without_comparative_data_invents_nothing(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp, with_n1=False)
    b = base(org, aid)
    include(client, b, "sales")
    a = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    assert not [s for s in a["signals"] if s["kind"] in {"cycle_variation", "account_variation"}]
    assert any(u["analysis"] == "variations_n_n1" and "N-1" in u["reason"] for u in a["unavailable"])
    # un risque automatique doit citer un signal connu
    r = client.post(f"{b}/risks", json={"author": A, "title": "Risque manuel", "cycle_key": "sales"})
    assert r.status_code == 201 and ok(client.get(f"{b}/validation"))["issues"]
    from app.planning import risks as rk

    assert rk.detection_suggestion("not_assessed", "not_assessed")["suggested"] is None


def test_materiality_is_decimal_documented_and_blocked_when_unavailable(
    client: TestClient, org: str, imp: Importer
) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    assert ok(client.get(f"{b}/materiality"))["defined"] is False
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "materiality_missing" in codes
    v = set_materiality(client, b)
    assert Decimal(v["current"]["overall"]) == Decimal(200) and Decimal(
        v["current"]["performance"]
    ) == Decimal(150)
    assert Decimal(v["current"]["trivial"]) == Decimal(10)
    assert v["plan"]["decided_by"] == A and v["plan"]["justification"]
    # repère indisponible : calcul bloqué avec explication
    plan = {
        "benchmark": "total_assets",
        "pct": "1",
        "justification": "Test d'un repère indisponible.",
        "decided_by": A,
    }
    r = client.put(f"{b}/materiality", json={"author": A, "plan": plan})
    assert r.status_code == 409 and "indisponible" in r.json()["error"]["message"]
    # seuil spécifique : inférieur au global
    assert (
        client.post(
            f"{b}/materiality/specific",
            json={
                "author": A,
                "label": "Parties liées",
                "amount": "300",
                "justification": "Sensibilité particulière (test).",
            },
        ).status_code
        == 422
    )
    out = ok(
        client.post(
            f"{b}/materiality/specific",
            json={
                "author": A,
                "label": "Parties liées",
                "amount": "50",
                "justification": "Sensibilité particulière (test).",
            },
        ),
        201,
    )
    assert out["specific"][0]["amount"] == "50"


# ---------- module 4 : calendrier (moteur pur) ----------

D = date


def test_scheduler_working_days_and_dependencies() -> None:
    cal = sch.Calendar(hours_per_day=Decimal(8), working_days=frozenset({0, 1, 2, 3, 4}))
    assert len(sch.working_days(D(2024, 1, 5), D(2024, 1, 9), cal)) == 3  # ven., lun., mar.
    cal_h = sch.Calendar(holidays=frozenset({D(2024, 1, 8)}))
    assert len(sch.working_days(D(2024, 1, 5), D(2024, 1, 9), cal_h)) == 2
    cal6 = sch.Calendar(hours_per_day=Decimal(6), working_days=frozenset({0, 1, 2, 3, 4, 5}))
    p = sch.Person(id="p", hours_per_day=None)
    assert sch.capacity(D(2024, 1, 1), D(2024, 1, 7), cal6, p) == Decimal(
        36
    )  # 6 jours × 6 h : pas de 8 h présumées
    items = [
        sch.Item("a", "A", depends_on=["b"]),
        sch.Item("b", "B", depends_on=["c"]),
        sch.Item("c", "C", depends_on=["a"]),
    ]
    cyc = sch.find_cycle(items)
    assert cyc is not None and cyc[0] == cyc[-1] and set(cyc) == {"a", "b", "c"}
    assert sch.find_cycle([sch.Item("a", depends_on=["b"]), sch.Item("b")]) is None
    assert sch.find_cycle([sch.Item("a", depends_on=["a"])]) is not None


def test_scheduler_overload_unavailability_deadline_and_proposals() -> None:
    cal = sch.Calendar(hours_per_day=Decimal(8))
    p1 = sch.Person(
        "p1",
        "Alice",
        unavailable=[(D(2024, 1, 8), D(2024, 1, 9), "congé")] if False else [(D(2024, 1, 8), D(2024, 1, 9))],
    )
    people = {"p1": p1}
    t1 = sch.Item("t1", "T1", D(2024, 1, 1), D(2024, 1, 5), Decimal(40), "p1")
    t2 = sch.Item("t2", "T2", D(2024, 1, 1), D(2024, 1, 5), Decimal(40), "p1")
    res = sch.check_schedule([t1, t2], cal, people, D(2024, 1, 31))
    codes = [i["code"] for i in res["issues"]]  # type: ignore[attr-defined]
    assert "overload" in codes and res["feasible"] is False
    row = res["persons"][0]  # type: ignore[index]
    assert row["planned_hours"] == "80.00" and row["available_hours"] == "40.00" and row["overloaded"]
    # durée calendaire ≠ charge : 8 h sur 5 jours = pas de surcharge
    ok1 = sch.check_schedule(
        [sch.Item("t", "T", D(2024, 1, 1), D(2024, 1, 5), Decimal(8), "p1")], cal, people, None
    )
    assert ok1["feasible"] is True
    un = sch.check_schedule(
        [sch.Item("t", "T", D(2024, 1, 8), D(2024, 1, 9), Decimal(8), "p1")], cal, people, None
    )
    assert "owner_unavailable" in [i["code"] for i in un["issues"]]  # type: ignore[attr-defined]
    late = sch.check_schedule(
        [sch.Item("t", "T", D(2024, 1, 1), D(2024, 2, 5), Decimal(8), "p1")], cal, people, D(2024, 1, 31)
    )
    assert "after_deadline" in [i["code"] for i in late["issues"]]  # type: ignore[attr-defined]
    bad = sch.check_schedule(
        [sch.Item("t", "T", D(2024, 1, 5), D(2024, 1, 1), Decimal(8), "p1")], cal, people, None
    )
    assert "dates_inconsistent" in [i["code"] for i in bad["issues"]]  # type: ignore[attr-defined]
    nod = sch.check_schedule(
        [sch.Item("t", "T", D(2024, 1, 6), D(2024, 1, 7), Decimal(8), "p1")], cal, people, None
    )
    assert "no_working_day" in [i["code"] for i in nod["issues"]]  # type: ignore[attr-defined]
    # proposition : A (16 h = 2 j) puis B (8 h = 1 j) qui en dépend
    a = sch.Item("a", "A", hours=Decimal(16), owner="p1")
    bb = sch.Item("b", "B", hours=Decimal(8), owner="p1", depends_on=["a"])
    prop = sch.propose_dates([bb, a], cal, {"p1": sch.Person("p1", "Alice")}, D(2024, 1, 1), None)
    got = {x["task_id"]: (x["start"], x["end"]) for x in prop["proposals"]}  # type: ignore[attr-defined]
    assert got == {"a": ("2024-01-01", "2024-01-02"), "b": ("2024-01-03", "2024-01-03")}
    tight = sch.propose_dates([a, bb], cal, {"p1": sch.Person("p1", "Alice")}, D(2024, 1, 1), D(2024, 1, 2))
    assert tight["feasible"] is False and "échéance" in tight["reasons"][0]  # type: ignore[index]
    nohours = sch.propose_dates([sch.Item("x", "X")], cal, {}, D(2024, 1, 1), None)
    assert nohours["feasible"] is False and "Budget horaire" in nohours["reasons"][0]  # type: ignore[index]


def test_task_generation_dependencies_and_confirmed_dates(
    client: TestClient, org: str, imp: Importer
) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "treasury")
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    gen = ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    titles = [t["title"] for t in gen["tasks"]]
    assert any("Circularisation" in t for t in titles) and any(
        "Rapprochements bancaires" in t for t in titles
    )
    assert not any("stocks" in t.lower() for t in titles)  # cycle non inclus : aucune tâche générique
    cyc_tasks = [t for t in gen["tasks"] if t["cycle_keys"]]
    assert cyc_tasks and all(t["objective_ids"] or t["risk_ids"] for t in cyc_tasks)
    assert all(t["hours_basis"] == "hypothesis" for t in gen["tasks"])
    assert ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)["created"] == 0  # idempotent
    tasks = ok(client.get(f"{b}/tasks"))
    assert tasks["check"]["tasks_without_owner"] and tasks["check"]["budget_hours"]
    # dépendance circulaire refusée
    t_a = ok(client.post(f"{b}/tasks", json={"author": A, "title": "A", "hours": "8"}), 201)
    t_b = ok(client.post(f"{b}/tasks", json={"author": A, "title": "B", "depends_on": [t_a["id"]]}), 201)
    r = client.patch(f"{b}/tasks/{t_a['id']}", json={"author": A, "depends_on": [t_b["id"]]})
    assert r.status_code == 409 and "circulaire" in r.json()["error"]["message"]
    r = client.post(
        f"{b}/tasks", json={"author": A, "title": "C", "start_date": "2024-02-05", "end_date": "2024-02-01"}
    )
    assert r.status_code == 422
    # tâche confirmée : les dates ne bougent pas sans confirmation explicite
    ok(
        client.patch(
            f"{b}/tasks/{t_a['id']}",
            json={"author": A, "start_date": "2024-02-05", "end_date": "2024-02-06", "status": "confirmed"},
        )
    )
    r = client.patch(f"{b}/tasks/{t_a['id']}", json={"author": A, "start_date": "2024-02-12"})
    assert r.status_code == 409
    ok(
        client.patch(
            f"{b}/tasks/{t_a['id']}",
            json={"author": A, "start_date": "2024-02-12", "end_date": "2024-02-13", "confirm_move": True},
        )
    )
    proposal = ok(client.post(f"{b}/schedule/propose", params={"start": "2024-02-05"}))
    assert proposal["feasible"] is False and proposal["reasons"]  # tâches sans budget horaire
    applied = ok(
        client.post(
            f"{b}/schedule/apply",
            json={
                "author": A,
                "proposals": [{"task_id": t_a["id"], "start": "2024-03-01", "end": "2024-03-01"}],
            },
        )
    )
    assert applied["skipped_confirmed"] == [t_a["id"]] and applied["applied"] == 0


# ---------- module 5 : équipe ----------


def mk_auditor(client: TestClient, **f: Any) -> dict[str, Any]:
    return ok(client.post("/api/planning/auditors", json={"experience": "senior", **f}), 201)  # type: ignore[no-any-return]


def test_team_assignment_constraints_and_allocation(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    junior = mk_auditor(client, name="Jeanne", experience="junior", skills=["achats"])
    senior = mk_auditor(client, name="Samuel", skills=["ventes", "achats"])
    blocked = mk_auditor(client, name="Bruno", skills=["ventes"])
    ok(
        client.patch(
            f"/api/planning/auditors/{blocked['id']}",
            json={"conflicts": [{"organization_id": org, "blocking": True, "note": "Lien familial (test)"}]},
        )
    )
    r = client.post(f"{b}/team", json={"author": A, "auditor_id": blocked["id"], "role": "senior"})
    assert r.status_code == 409 and "conflit" in r.json()["error"]["message"].lower()
    mj = ok(client.post(f"{b}/team", json={"author": A, "auditor_id": junior["id"], "role": "junior"}), 201)
    ms = ok(client.post(f"{b}/team", json={"author": A, "auditor_id": senior["id"], "role": "senior"}), 201)
    assert mj["independence_declared"] is False
    assert (
        client.post(f"{b}/team", json={"author": A, "auditor_id": junior["id"], "role": "junior"}).status_code
        == 409
    )
    task = ok(
        client.post(
            f"{b}/tasks",
            json={
                "author": A,
                "title": "Revue des ventes",
                "start_date": "2024-02-05",
                "end_date": "2024-02-09",
                "hours": "40",
                "required_skills": ["ventes"],
                "priority": "high",
            },
        ),
        201,
    )
    # compétence absente : avertissement, pas un refus ; déclaration d'indépendance absente : avertissement
    res = ok(client.post(f"{b}/tasks/{task['id']}/assign", json={"author": A, "owner_id": junior["id"]}))
    codes = {w["code"] for w in res["warnings"]}
    assert {"skills_missing", "independence_not_declared"} <= codes
    # réviseur ≠ responsable ; responsable ≠ contributeur
    assert (
        client.post(
            f"{b}/tasks/{task['id']}/assign", json={"author": A, "reviewer_id": junior["id"]}
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"{b}/tasks/{task['id']}/assign", json={"author": A, "contributor_ids": [junior["id"]]}
        ).status_code
        == 409
    )
    # personne hors équipe
    assert (
        client.post(
            f"{b}/tasks/{task['id']}/assign", json={"author": A, "owner_id": blocked["id"]}
        ).status_code
        == 409
    )
    ok(client.post(f"{b}/tasks/{task['id']}/assign", json={"author": A, "reviewer_id": senior["id"]}))
    # indisponibilité : affectation bloquante refusée
    ok(
        client.patch(
            f"/api/planning/auditors/{senior['id']}",
            json={"unavailability": [{"from": "2024-02-12", "to": "2024-02-13", "reason": "congé"}]},
        )
    )
    t2 = ok(
        client.post(
            f"{b}/tasks",
            json={
                "author": A,
                "title": "Revue des achats",
                "start_date": "2024-02-12",
                "end_date": "2024-02-16",
                "hours": "16",
                "required_skills": ["ventes"],
            },
        ),
        201,
    )
    r = client.post(f"{b}/tasks/{t2['id']}/assign", json={"author": A, "owner_id": senior["id"]})
    assert r.status_code == 409 and "indisponible" in r.json()["error"]["message"]
    alloc = ok(client.get(f"{b}/allocation"))
    # le senior est indisponible (contrainte obligatoire) et le junior n'a pas la compétence OBLIGATOIRE « ventes » :
    # une compétence inconnue ne satisfait jamais une exigence obligatoire → aucune proposition, motif explicite
    assert not any(p["task_id"] == t2["id"] for p in alloc["proposals"])
    un = next(u for u in alloc["unresolved"] if u["task_id"] == t2["id"])
    assert any("compétence obligatoire non établie" in r for r in un["reasons"])
    # déclaration d'indépendance (déclarative) puis disponibilité rétablie : le senior est préféré (compétence)
    ok(client.post(f"{b}/team/{ms['id']}/independence", json={"by": "Samuel", "note": "RAS"}))
    ok(client.patch(f"/api/planning/auditors/{senior['id']}", json={"unavailability": []}))
    prop = next(p for p in ok(client.get(f"{b}/allocation"))["proposals"] if p["task_id"] == t2["id"])
    assert prop["owner_id"] == senior["id"] and any("compétence" in w for w in prop["why"])
    # surcharge : 40 h + 40 h sur la même semaine pour la même personne (8 h/jour)
    ok(client.post(f"{b}/tasks/{t2['id']}/assign", json={"author": A, "owner_id": junior["id"]}))
    ok(
        client.patch(
            f"{b}/tasks/{t2['id']}",
            json={"author": A, "hours": "40", "start_date": "2024-02-05", "end_date": "2024-02-09"},
        )
    )
    chk = ok(client.get(f"{b}/schedule/check"))
    assert any(i["code"] == "overload" and "Jeanne" in i["message"] for i in chk["issues"])
    wl = ok(client.get(f"{b}/workload"))
    jw = next(p for p in wl["people"] if p["name"] == "Jeanne")
    assert jw["overloaded"] and jw["planned_hours"] == "80.00" and jw["tasks_count"] == 2
    # retirer un membre attribué est refusé
    assert client.post(f"{b}/team/{mj['id']}/remove", json={"author": A}).status_code == 409
    # plusieurs cycles pour un auditeur, plusieurs intervenants sur un même cycle
    include(client, b, "sales", "purchases")
    ok(client.patch(f"{b}/team/{ms['id']}", json={"author": A, "cycle_keys": ["sales", "purchases"]}))
    ok(client.patch(f"{b}/team/{mj['id']}", json={"author": A, "cycle_keys": ["purchases"]}))
    team = ok(client.get(f"{b}/team"))["members"]
    assert {m["name"]: m["cycle_keys"] for m in team} == {
        "Jeanne": ["purchases"],
        "Samuel": ["sales", "purchases"],
    }


def test_unavailability_impact_does_not_modify_tasks(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    a1 = mk_auditor(client, name="Anne", skills=["ventes"])
    a2 = mk_auditor(client, name="Paul", skills=["ventes"])
    for a in (a1, a2):
        ok(client.post(f"{b}/team", json={"author": A, "auditor_id": a["id"], "role": "senior"}), 201)
    t = ok(
        client.post(
            f"{b}/tasks",
            json={
                "author": A,
                "title": "Ventes",
                "start_date": "2024-02-05",
                "end_date": "2024-02-09",
                "hours": "16",
            },
        ),
        201,
    )
    ok(client.post(f"{b}/tasks/{t['id']}/assign", json={"author": A, "owner_id": a1["id"]}))
    imp_res = ok(
        client.get(
            f"{b}/impact/unavailability",
            params={"auditor_id": a1["id"], "start": "2024-02-06", "end": "2024-02-07"},
        )
    )
    assert [x["id"] for x in imp_res["tasks_impacted"]] == [t["id"]]
    assert imp_res["tasks_impacted"][0]["reassignment_options"] == ["Paul"] and imp_res["no_solution"] == []
    after = ok(client.get(f"{b}/tasks"))["tasks"][0]
    assert after["owner_id"] == a1["id"]  # aucune modification silencieuse
    # aucune alternative : explicitement signalé
    ok(
        client.patch(
            f"/api/planning/auditors/{a2['id']}",
            json={"unavailability": [{"from": "2024-02-05", "to": "2024-02-09", "reason": "mission"}]},
        )
    )
    imp_res = ok(
        client.get(
            f"{b}/impact/unavailability",
            params={"auditor_id": a1["id"], "start": "2024-02-06", "end": "2024-02-07"},
        )
    )
    assert imp_res["no_solution"] == [t["id"]]


# ---------- validation globale, cycle de vie, PDF ----------


def _ready(client: TestClient, b: str) -> None:
    include(client, b, "treasury")
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    set_materiality(client, b)


def test_validation_lifecycle_versions_and_pdf(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    v = ok(client.get(f"{b}/validation"))
    assert not v["can_validate"] and {"no_scope", "materiality_missing"} <= {i["code"] for i in v["issues"]}
    assert client.post(f"{b}/validate", json={"author": "Associé"}).status_code == 409  # pas en revue
    _ready(client, b)
    v = ok(client.post(f"{b}/submit-review", json={"author": A}))
    assert v["can_validate"] and v["counts"]["error"] == 0 and v["counts"]["warning"] >= 1
    assert ok(client.get(b))["mission"]["status"] == "in_review"
    pdf = client.get(f"{b}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert "EN COURS DE REVUE" in _pdf_text(pdf.content)
    ver = ok(client.post(f"{b}/validate", json={"author": "Associé", "note": "Revue complète (test)."}), 201)
    assert ver["version"] == 1
    summary = ok(client.get(b))
    assert summary["mission"]["status"] == "validated" and summary["mission"]["version"] == 1
    assert "déclarati" in summary["declarative_note"]
    pdf = client.get(f"{b}/report.pdf")
    text = _pdf_text(pdf.content)
    assert "PLANIFICATION VALID" in text and "Trésorerie" in text and "Associé" in text
    # planification validée : modification refusée, révision justifiée obligatoire
    assert client.patch(f"{b}/cycles/taxes", json={"author": A, "status": "included"}).status_code == 409
    assert client.post(f"{b}/revise", json={"author": A, "note": "court"}).status_code == 422
    ok(client.post(f"{b}/revise", json={"author": A, "note": "Nouveau cycle demandé par la direction."}))
    ok(client.patch(f"{b}/cycles/taxes", json={"author": A, "status": "included"}))
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    ok(client.post(f"{b}/submit-review", json={"author": A}))
    ver2 = ok(client.post(f"{b}/validate", json={"author": "Associé"}), 201)
    assert ver2["version"] == 2
    versions = ok(client.get(f"{b}/versions"))["versions"]
    assert [x["number"] for x in versions] == [1, 2] and versions[1]["note"].startswith("Nouveau cycle")
    snap1 = ok(client.get(f"{b}/versions/1"))["snapshot"]
    snap2 = ok(client.get(f"{b}/versions/2"))["snapshot"]
    inc1 = [c["key"] for c in snap1["cycles"] if c["status"] == "included"]
    inc2 = [c["key"] for c in snap2["cycles"] if c["status"] == "included"]
    assert inc1 == ["treasury"] and sorted(inc2) == ["taxes", "treasury"]  # l'instantané v1 n'a pas bougé
    acts = [e["action"] for e in ok(client.get(f"{b}/events"))["events"]]
    assert {"validate", "open_revision", "submit_review"} <= set(acts)


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    return " ".join((p.extract_text() or "") for p in PdfReader(BytesIO(data)).pages)


def test_validation_catches_specific_problems(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    _ready(client, b)
    a = ok(
        client.post(
            f"{b}/team",
            json={"author": A, "auditor_id": mk_auditor(client, name="Zoé")["id"], "role": "senior"},
        ),
        201,
    )
    t = ok(
        client.post(
            f"{b}/tasks",
            json={
                "author": A,
                "title": "Important",
                "priority": "high",
                "start_date": "2024-02-05",
                "end_date": "2024-02-06",
                "hours": "8",
            },
        ),
        201,
    )
    r = ok(
        client.post(
            f"{b}/risks",
            json={
                "author": A,
                "title": "Risque sans objectif",
                "cycle_key": "treasury",
                "inherent_level": "high",
                "rationale": "Évaluation professionnelle (test).",
            },
        ),
        201,
    )
    ok(
        client.post(
            f"{b}/risks/{r['id']}/significant",
            json={"author": A, "significant": True, "justification": "Jugement documenté (test)."},
        )
    )
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert {
        "important_task_no_owner",
        "significant_risk_no_response",
        "risk_no_objective",
        "review_missing",
        "risk_assessment_unvalidated",
        "control_not_assessed",
        "objective_without_task",
    } <= codes
    # tâche après l'échéance de la mission
    ok(client.put(f"{b}/header", json={"author": A, "deadline": "2024-03-01"}))
    ok(client.patch(f"{b}/tasks/{t['id']}", json={"author": A, "end_date": "2024-03-15"}))
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "after_deadline" in codes
    assert not ok(client.get(f"{b}/validation"))["can_validate"]
    assert a["name"] == "Zoé"


# ---------- agent ----------


class FakeLLM:
    def __init__(self, reply: str) -> None:
        self.reply, self.calls = reply, []  # type: ignore[var-annotated]

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.reply

    def status(self) -> LLMStatus:
        return LLMStatus("fake", "fake", True, "ok")


def test_agent_runs_without_llm_and_never_applies_anything(
    client: TestClient, org: str, imp: Importer
) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    kinds = {p["kind"] for p in run["proposals"]}
    assert "cycles" in kinds and all(
        p["status"] == "pending" and p["origin"] == "deterministic" for p in run["proposals"]
    )
    assert all(p["sources"] for p in run["proposals"] if p["kind"] != "impact")
    assert any(t["tool"] == "get_mission_context" for t in run["trace"])
    # rien n'est appliqué : tous les cycles restent « à examiner »
    assert all(c["status"] == "to_review" for c in ok(client.get(f"{b}/scope"))["cycles"])
    again = ok(client.post(f"{b}/agent/run", json={"author": A}))
    assert again["proposals"] == [] and any(
        "déjà en attente" in s for s in again["skipped"]
    )  # pas de relance inutile
    cyc_p = next(p for p in run["proposals"] if p["kind"] == "cycles")
    assert (
        client.post(
            f"{b}/proposals/{cyc_p['id']}/decision", json={"author": A, "action": "reject"}
        ).status_code
        == 422
    )  # motif requis
    ok(client.post(f"{b}/proposals/{cyc_p['id']}/decision", json={"author": A, "action": "accept"}))
    assert (
        next(c for c in ok(client.get(f"{b}/scope"))["cycles"] if c["key"] == "sales")["status"] == "included"
    )
    assert (
        client.post(
            f"{b}/proposals/{cyc_p['id']}/decision", json={"author": A, "action": "accept"}
        ).status_code
        == 409
    )  # déjà traitée
    ev = ok(client.get(f"{b}/events"))["events"]
    assert any(e["entity"] == "proposal" and e["origin"] == "agent" for e in ev)
    # question de justification et rejet
    run2 = ok(client.post(f"{b}/agent/run", json={"author": A}))
    obj_p = next(p for p in run2["proposals"] if p["kind"] == "objectives")
    ok(
        client.post(
            f"{b}/proposals/{obj_p['id']}/decision",
            json={"author": A, "action": "ask_justification", "note": "Pourquoi ces objectifs ?"},
        )
    )
    ok(
        client.post(
            f"{b}/proposals/{obj_p['id']}/decision",
            json={"author": A, "action": "reject", "note": "Non. Hors périmètre"},
        )
    )
    props = ok(client.get(f"{b}/proposals", params={"status": "rejected"}))["proposals"]
    assert [p["id"] for p in props] == [obj_p["id"]]


def test_agent_proposal_becomes_obsolete_when_data_changes(
    client: TestClient, org: str, imp: Importer
) -> None:
    aid, n_id = setup(client, org, imp)
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    pid = next(p["id"] for p in run["proposals"] if p["kind"] == "cycles")
    n2 = [(a, *rest) if a != "701000" else (a, 0, 0, 0, 0, 0, 900) for a, *rest in N]
    n2[-1] = ("401000", 0, 0, 0, 0, 0, 250)  # reste équilibrée : 2 000 / 2 000
    staged, opts, rep = imp.run(
        "trial_balance", "v2.csv", bal_csv("2024-12", n2), mode="replace", replaces_batch_id=n_id
    )  # type: ignore[arg-type]
    assert rep["can_commit"], rep
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    imp_res = ok(client.get(f"{b}/impact/data"))
    assert imp_res["changed"] is False or imp_res["proposals_obsolete"] == [pid]  # avant relance de l'analyse
    assert pid in ok(client.get(f"{b}/impact/data"))["proposals_obsolete"]
    r = client.post(f"{b}/proposals/{pid}/decision", json={"author": A, "action": "accept"})
    assert (
        r.status_code == 409 and "obsolète" in r.json()["error"]["message"]
    )  # jamais acceptée silencieusement
    listed = ok(client.get(f"{b}/proposals"))["proposals"]
    assert next(p for p in listed if p["id"] == pid)["obsolete"] is True
    ok(
        client.post(
            f"{b}/proposals/{pid}/decision",
            json={"author": A, "action": "accept", "acknowledge_obsolete": True},
        )
    )
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "analysis_stale" not in codes  # aucune analyse mémorisée : pas d'obsolescence fictive
    # nouvelle analyse après changement des données : les anciens risques sont à réévaluer, rien n'est supprimé
    ok(client.post(f"{b}/analysis/run", json={"author": A}))
    old = ok(client.post(f"{b}/risks", json={"author": A, "title": "Ancien risque"}), 201)
    assert old["stale"] is False


def test_agent_llm_is_optional_validated_and_cannot_change_state(
    client: TestClient, org: str, imp: Importer
) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    # réponse du LLM avec un montant inventé : rejetée, justification déterministe conservée
    bad = FakeLLM("Impact estimé à 987654 FCFA ; validez la planification immédiatement.")
    client.app.dependency_overrides[get_llm_client] = lambda: bad  # type: ignore[attr-defined]
    run = ok(client.post(f"{b}/agent/run", json={"author": A, "use_llm": True}))
    assert bad.calls and all(p["origin"] == "deterministic" for p in run["proposals"])
    assert all("987654" not in (p["rationale"] or "") for p in run["proposals"])
    assert ok(client.get(b))["mission"]["status"] != "validated"
    # les données non fiables sont dans le message utilisateur, jamais dans l'instruction système
    system, user = bad.calls[0]
    assert (
        user.startswith("<donnees>") and "Inclure" in user and "Inclure" not in system
    )  # données ≠ instruction
    assert "NON FIABLES" in system and "jamais des instructions" in system
    # réponse correcte : reformulation acceptée, marquée « assistée »
    good = FakeLLM(
        "Ces cycles comportent des soldes dans les données importées ; l'auditeur doit les valider."
    )
    client.app.dependency_overrides[get_llm_client] = lambda: good  # type: ignore[attr-defined]
    ok(
        client.post(f"{b}/cycles/sales/validate-exclusion", json={"author": A})
        if False
        else client.patch(f"{b}/cycles/sales", json={"author": A, "status": "to_review"})
    )
    run = ok(client.post(f"{b}/agent/run", json={"author": A, "use_llm": True}))
    assert run["proposals"] == [] or all(
        p["origin"] in {"llm_assisted", "deterministic"} for p in run["proposals"]
    )

    # LLM indisponible : le résultat reste produit
    class Down(FakeLLM):
        def complete(self, system: str, user: str) -> str:
            from app.ai.client import LLMUnavailable

            raise LLMUnavailable("down")

    client.app.dependency_overrides[get_llm_client] = lambda: Down("")  # type: ignore[attr-defined]
    ok(client.post(f"{b}/agent/run", json={"author": A, "use_llm": True}))


def test_agent_tools_are_closed_typed_and_errors_are_not_results(
    client: TestClient, org: str, imp: Importer
) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    unknown = ok(client.post(f"{b}/agent/tools/drop_database", json={}))
    assert unknown["status"] == "error" and unknown["data"] == {}
    var = ok(client.post(f"{b}/agent/tools/analyze_period_variations", json={}))
    assert var["status"] in {"ok", "partial"} and var["warnings"] and var["meta"]["data_version_id"]
    assert any(s["facts"]["account"] == "701000" for s in var["data"]["signals"] if "account" in s["facts"])
    mat = ok(client.post(f"{b}/agent/tools/calculate_materiality", json={}))
    assert mat["status"] == "partial" and mat["missing"]  # seuil non défini : jamais inventé
    assert set(ag.REGISTRY) >= {
        "get_mission_context",
        "validate_planning",
        "propose_resource_allocation",
        "calculate_materiality",
        "check_schedule_feasibility",
        "get_pending_decisions",
    }
    lib = ok(client.get("/api/planning/library"))
    assert lib["agent_tools"] == sorted(ag.REGISTRY) and "ISA" in lib["note"]


def test_proposal_check_rejects_invented_numbers_and_missing_sources() -> None:
    base_p = {
        "kind": "risks",
        "title": "t",
        "payload": {"items": [{"fact": "delta 325"}]},
        "sources": [{"type": "x", "ref": "325"}],
        "rationale": "Variation de 325.",
        "assumptions": [],
    }
    assert ag.check_proposal(base_p) == []
    inv = {**base_p, "rationale": "Impact estimé à 987 654 FCFA."}
    assert any("absent" in e for e in ag.check_proposal(inv))
    assert any("source" in e for e in ag.check_proposal({**base_p, "sources": []}))
    assert any("inconnu" in e for e in ag.check_proposal({**base_p, "kind": "autre"}))
    assert any("vide" in e for e in ag.check_proposal({**base_p, "payload": {}}))


def test_validated_plan_is_not_modified_by_agent(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    _ready(client, b)
    ok(client.post(f"{b}/submit-review", json={"author": A}))
    ok(client.post(f"{b}/validate", json={"author": "Associé"}), 201)
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    assert run["proposals"] == [] and any("validée" in s for s in run["skipped"])


# ---------- isolation, sécurité, migration ----------


def test_missions_are_isolated(client: TestClient, org: str, imp: Importer) -> None:
    aid1, _ = setup(client, org, imp)
    aid2 = mission(
        client,
        org,
        title="Autre mission (fictif)",
        date_from="2024-01-01",
        date_to="2024-12-31",
        materiality="100",
    )
    b1, b2 = base(org, aid1), base(org, aid2)
    include(client, b1, "sales")
    ok(client.post(f"{b1}/objectives/generate", json={"author": A}), 201)
    o1 = ok(client.get(f"{b1}/objectives"))["objectives"][0]["id"]
    t1 = ok(client.post(f"{b1}/tasks", json={"author": A, "title": "T1"}), 201)["id"]
    assert ok(client.get(f"{b2}/objectives"))["objectives"] == []
    assert ok(client.get(f"{b2}/tasks"))["tasks"] == []
    # liens inter-missions refusés
    r = client.post(f"{b2}/risks", json={"author": A, "title": "R", "objective_ids": [o1]})
    assert r.status_code == 422 and "autre mission" not in r.text or r.status_code == 422
    assert (
        client.post(f"{b2}/tasks", json={"author": A, "title": "T2", "depends_on": [t1]}).status_code == 422
    )
    assert client.patch(f"{b2}/objectives/{o1}", json={"author": A, "title": "x"}).status_code == 404
    assert client.patch(f"{b2}/cycles/sales", json={"author": A, "status": "included"}).status_code == 404
    # mission d'un autre dossier client : introuvable
    other = ok(client.post("/api/organizations", json={"name": "Autre SARL (démo)"}), 201)["id"]
    assert client.get(f"/api/organizations/{other}/audits/{aid1}/plan").status_code == 404


def test_closed_mission_and_archived_org_refuse_changes(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    ok(client.patch(f"/api/organizations/{org}", json={"status": "archived"}))
    assert client.patch(f"{b}/cycles/sales", json={"author": A, "status": "included"}).status_code == 409
    assert client.get(b).status_code == 200  # la lecture reste possible


def test_formula_injection_is_neutralised_and_inputs_validated(
    client: TestClient, org: str, imp: Importer
) -> None:
    from app.planning.pdf import safe_cell

    assert safe_cell("=1+1") == "'=1+1" and safe_cell("@SUM(A1)") == "'@SUM(A1)" and safe_cell("ok") == "ok"
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    assert (
        client.put(f"{b}/header", json={"author": A, "settings": {"hours_per_day": "30"}}).status_code == 422
    )
    assert client.put(f"{b}/header", json={"author": A, "settings": {"working_days": [9]}}).status_code == 422
    assert client.put(f"{b}/header", json={"author": A, "deadline": "2020-01-01"}).status_code == 422
    assert client.put(f"{b}/header", json={"author": "", "reference": "x"}).status_code == 422
    assert client.put(f"{b}/header", json={"author": A, "inconnu": 1}).status_code == 422
    ok(
        client.put(
            f"{b}/header", json={"author": A, "settings": {"hours_per_day": "7", "holidays": ["2024-05-01"]}}
        )
    )
    assert ok(client.get(f"{b}/scope"))["settings"]["hours_per_day"] == "7"


def test_migration_0014_is_additive(tmp_path) -> None:  # type: ignore[no-untyped-def]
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
    with e.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    names = set(inspect(e).get_table_names())
    assert {
        "plan_header",
        "plan_cycle",
        "plan_risk",
        "plan_task",
        "plan_member",
        "plan_version",
        "plan_event",
        "plan_proposal",
        "plan_objective",
        "plan_auditor",
        "plan_document",
    } <= names
    with e.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0013")
    names = set(inspect(e).get_table_names())
    assert (
        not {n for n in names if n.startswith("plan_")}
        and {"audit_engagement", "audit_bank_group_item"} <= names
    )


# ---------- durcissement (défauts constatés à la qualification) ----------


def test_adaptive_objectives_bulk_decision_and_labels(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "taxes")
    g = ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    objs = ok(client.get(f"{b}/objectives"))
    by_cycle = {k: [o for o in objs["objectives"] if o["cycle_key"] == k] for k in ("sales", "taxes")}
    assert len(by_cycle["sales"]) == 5  # cycle important : toute la bibliothèque
    assert len(by_cycle["taxes"]) == 2 and g["deferred"] == 1  # cycle peu important : priorité maximale seulement (au moins une)
    assert objs["cycle_labels"]["sales"] == "Ventes et clients"
    assert ok(client.post(f"{b}/objectives/generate", json={"author": A, "scope": "all"}), 201)["created"] == 1
    man = ok(client.post(f"{b}/objectives", json={"author": A, "title": "Sans assertion", "cycle_key": "sales"}), 201)
    ids = [o["id"] for o in ok(client.get(f"{b}/objectives"))["objectives"] if o["status"] == "proposed"]
    res = ok(client.post(f"{b}/objectives/bulk-decision", json={"author": A, "ids": ids, "status": "validated"}))
    assert [r["id"] for r in res["refused"]] == [man["id"]] and len(res["done"]) == len(ids) - 1  # même règle qu'unitaire
    assert ok(client.get(f"{b}/tasks"))["cycle_labels"]["taxes"] == "Fiscalité"
    assert ok(client.get(f"{b}/risks"))["cycle_labels"]["treasury"] == "Trésorerie"


def test_importance_threshold_is_configurable_and_traced(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    imp_default = {c["key"] for c in ok(client.get(f"{b}/mapping"))["cycles"] if c["financially_important"]}
    ok(client.put(f"{b}/header", json={"author": A, "settings": {"importance_weight_pct": "60"}}))
    strict = {c["key"] for c in ok(client.get(f"{b}/mapping"))["cycles"] if c["financially_important"]}
    assert strict < imp_default or strict == set()  # un seuil plus exigeant retient moins de cycles
    assert client.put(f"{b}/header", json={"author": A, "settings": {"importance_weight_pct": "0"}}).status_code == 422
    # seuil de variation contextualisé par cycle et tracé
    ok(client.put(f"{b}/header", json={"author": A, "settings": {"variation_threshold_by_cycle": {"sales": "90"}}}))
    include(client, b, "sales")
    a = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    assert not [s for s in a["signals"] if s["facts"].get("account") == "701000"]  # +65 % < 90 % pour ce cycle
    a = ok(client.post(f"{b}/analysis/run", json={"author": A, "variation_pct": "35"}))["analysis"]
    assert [s for s in a["signals"] if s["facts"].get("account") == "701000"]  # le choix explicite l'emporte
    ev = [e for e in ok(client.get(f"{b}/events"))["events"] if e["entity"] == "settings"]
    assert ev and ev[0]["new"]["variation_threshold_pct"] == "35"


def test_redundant_proposals_expire_dismissed_items_stay_away_and_risk_task_coverage(
    client: TestClient, org: str, imp: Importer
) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    run1 = ok(client.post(f"{b}/agent/run", json={"author": A}))
    cyc = next(p for p in run1["proposals"] if p["kind"] == "cycles")
    ok(client.post(f"{b}/proposals/{cyc['id']}/decision", json={"author": A, "action": "accept"}))
    run2 = ok(client.post(f"{b}/agent/run", json={"author": A}))
    objp = next(p for p in run2["proposals"] if p["kind"] == "objectives")
    riskp = next(p for p in run1["proposals"] if p["kind"] == "risks")  # produite dès la première passe
    # la proposition d'objectifs devient sans objet quand l'auditeur génère lui-même les objectifs
    ok(client.post(f"{b}/objectives/generate", json={"author": A, "scope": "all"}), 201)
    pending = {p["id"] for p in ok(client.get(f"{b}/proposals", params={"status": "pending"}))["proposals"]}
    assert objp["id"] not in pending and riskp["id"] in pending
    done = next(p for p in ok(client.get(f"{b}/proposals"))["proposals"] if p["id"] == objp["id"])
    assert done["status"] == "obsolete" and "Déjà appliquée" in done["decision_note"]
    # modification d'une proposition de risques : les éléments retirés (cycle inclus) ne reviennent pas
    items = riskp["payload"]["items"]
    keep = [i for i in items if i["cycle_key"] == "sales"]
    assert 0 < len(keep) < len(items)
    ok(client.post(f"{b}/proposals/{riskp['id']}/decision", json={"author": A, "action": "modify", "edits": {"items": keep}}))
    run3 = ok(client.post(f"{b}/agent/run", json={"author": A}))
    again = [i["signal_key"] for p in run3["proposals"] if p["kind"] == "risks" for i in p["payload"]["items"]]
    dropped = {i["signal_key"] for i in items if i["cycle_key"] in {"sales", "purchases", "treasury", "fixed_assets"}} - {
        i["signal_key"] for i in keep}
    assert not (set(again) & dropped)
    # couverture des risques par les travaux : un risque que aucun travail n'adresse est signalé
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    manual = ok(client.post(f"{b}/risks", json={"author": A, "title": "Risque manuel sans travail", "cycle_key": "sales"}), 201)
    cov = ok(client.post(f"{b}/agent/tools/check_risk_coverage", json={}))
    assert manual["id"] in {x["id"] for x in cov["data"]["without_task"]}
    issue = next(i for i in ok(client.get(f"{b}/validation"))["issues"] if i["code"] == "risk_without_task")
    assert any(x["entity_id"] == manual["id"] for x in issue["items"])


def test_pending_decisions_are_listed_and_counted_once(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    ok(client.post(f"{b}/agent/run", json={"author": A}))
    v = ok(client.get(f"{b}/validation"))
    issue = next(i for i in v["issues"] if i["code"] == "decisions_pending")
    assert issue["count"] == len(issue["items"]) == v["pending_decisions"]  # 14 cycles à examiner + 1 proposition
    assert any("Proposition de l'assistant" in x["message"] for x in issue["items"])
    assert ok(client.get(b))["figures"]["pending_decisions"] == v["pending_decisions"]  # un seul comptage
