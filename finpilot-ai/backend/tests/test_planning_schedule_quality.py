"""Priorité 4 : chemin critique et marges, propositions de dates cohérentes avec le contrôle de calendrier,
replanification locale, réviseurs (qualification) et équipes insuffisantes."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.planning import scheduler as sch
from tests.conftest import Importer
from tests.test_planning import A, base, mk_auditor, ok, setup


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


D = Decimal


def item(i: str, hours: int, deps: list[str] | None = None, owner: str | None = None, start: date | None = None, end: date | None = None) -> sch.Item:
    return sch.Item(i, i.upper(), start=start, end=end, hours=D(hours), owner=owner, depends_on=deps or [])


# ---------- chemin critique (calcul à la main) ----------


def test_critical_path_diamond_and_float() -> None:
    # A(16 h = 2 j) → B(24 h = 3 j) → D(8 h = 1 j) ; A → C(8 h = 1 j) → D. Durée idéale = 2 + 3 + 1 = 6 jours.
    items = [item("a", 16), item("b", 24, ["a"]), item("c", 8, ["a"]), item("d", 8, ["b", "c"])]
    cp = sch.critical_path(items, sch.Calendar(), {})
    rows = {r["id"]: r for r in cp["tasks"]}  # type: ignore[attr-defined]
    assert cp["project_working_days"] == 6 and cp["critical"] == ["a", "b", "d"]
    assert rows["c"]["float_days"] == 2 and rows["c"]["earliest_start"] == 2 and rows["c"]["latest_start"] == 4
    assert all(rows[k]["float_days"] == 0 for k in "abd")


def test_critical_path_is_dependency_based_and_exposes_resource_delay() -> None:
    # deux tâches indépendantes du même responsable, placées l'une après l'autre : pas critiques entre elles (sans
    # dépendance), mais la seconde est RETARDÉE par la ressource : le retard est exposé à part
    t1 = item("t1", 16, owner="p", start=date(2024, 3, 4), end=date(2024, 3, 5))
    t2 = item("t2", 16, owner="p", start=date(2024, 3, 6), end=date(2024, 3, 7))
    cp = sch.critical_path([t1, t2], sch.Calendar(), {"p": sch.Person("p", "P")})
    rows = {r["id"]: r for r in cp["tasks"]}  # type: ignore[attr-defined]
    assert cp["project_working_days"] == 2 and rows["t2"]["delay_days"] == 2 and rows["t1"]["delay_days"] == 0
    assert "ressources" in str(cp["note"])
    circ = sch.critical_path([item("x", 8, ["y"]), item("y", 8, ["x"])], sch.Calendar(), {})
    assert circ["feasible"] is False and "circulaire" in str(circ["reason"])  # jamais un résultat approximatif


def test_proposals_avoid_owner_absence_and_pass_the_schedule_check() -> None:
    # défaut corrigé : une tâche ne doit pas enjamber l'absence de son responsable (le contrôle la refuserait)
    cal = sch.Calendar(holidays=frozenset({date(2024, 3, 6)}))
    p = sch.Person("p", "Paul", unavailable=[(date(2024, 3, 7), date(2024, 3, 8))])
    items = [item("a", 24, owner="p"), item("b", 8, ["a"], owner="p")]
    res = sch.propose_dates(items, cal, {"p": p}, date(2024, 3, 4), None)
    props = {x["task_id"]: x for x in res["proposals"]}  # type: ignore[attr-defined]
    # 3 jours travaillés requis ; lun 4 + mar 5 puis férié mer 6 + absence jeu 7-ven 8 : la fenêtre repart lundi 11
    assert props["a"]["start"] == "2024-03-11" and props["a"]["end"] == "2024-03-13"
    assert props["b"]["start"] == "2024-03-14"
    for it in items:
        it.start, it.end = date.fromisoformat(props[it.id]["start"]), date.fromisoformat(props[it.id]["end"])
    chk = sch.check_schedule(items, cal, {"p": p}, None, date(2024, 3, 1))
    assert not [i for i in chk["issues"] if i["severity"] == "error"]  # type: ignore[attr-defined]


def test_heuristic_instances_are_valid_and_reproducible() -> None:
    from tests.perf_scheduling import run

    a, b = run(40, 5, 3), run(40, 5, 3)
    assert a["makespan"] == b["makespan"]  # déterministe
    assert int(a["makespan"]) >= int(a["lower_bound"])  # type: ignore[call-overload]  (jamais sous la borne : sinon calcul faux)


# ---------- replanification locale ----------


def _team(client: TestClient, b: str, with_deadline: str | None = None) -> dict[str, Any]:
    sam = mk_auditor(client, name="Sam", skills=["ventes"])
    pia = mk_auditor(client, name="Pia", experience="expert", skills=["ventes"], verified_skills=["ventes"])
    jo = mk_auditor(client, name="Jo", experience="junior")  # compétences NON renseignées
    for a_, r in ((sam, "senior"), (pia, "partner"), (jo, "junior")):
        ok(client.post(f"{b}/team", json={"author": A, "auditor_id": a_["id"], "role": r}), 201)
    if with_deadline:
        ok(client.put(f"{b}/header", json={"author": A, "deadline": with_deadline}))
    return {"sam": sam, "pia": pia, "jo": jo}


def test_local_replanning_reassign_shift_preserve_confirmed(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    t = _team(client, b)
    mk = lambda title, **k: ok(client.post(f"{b}/tasks", json={"author": A, "title": title, "hours": "24", "start_date": "2024-02-05",  # noqa: E731
                                                              "end_date": "2024-02-07", "required_skills": ["ventes"], **k}), 201)
    t1, t2 = mk("Test des ventes"), mk("Rapprochement clients")
    for x in (t1, t2):
        ok(client.post(f"{b}/tasks/{x['id']}/assign", json={"author": A, "owner_id": t["sam"]["id"]}))
    ok(client.patch(f"{b}/tasks/{t2['id']}", json={"author": A, "status": "confirmed"}))
    q = {"auditor_id": t["sam"]["id"], "start": "2024-02-06", "end": "2024-02-08"}
    rp = ok(client.get(f"{b}/impact/unavailability/replan", params=q))
    rows = {x["id"]: x for x in rp["tasks"]}
    assert set(rows) == {t1["id"], t2["id"]} and rp["note"]
    # travail confirmé : préservé (rien proposé) sauf autorisation explicite
    assert rows[t2["id"]]["action"] == "needs_authorization" and rows[t2["id"]]["shift"] is None
    # travail non confirmé : réaffectation proposée, compétence non renseignée signalée (jamais présumée acquise)
    r1 = rows[t1["id"]]
    assert r1["action"] == "reassign"
    names = {x["name"]: x for x in r1["reassignments"]}
    assert names["Pia"]["skills_verified"] is True
    # compétence obligatoire inconnue (Jo) : jamais proposé, motif explicite
    assert "Jo" not in names and any("compétence obligatoire non établie" in x for x in r1["excluded"])
    assert r1["shift"]["start"] > "2024-02-08" and "start" in r1["shift"]  # option de décalage aussi examinée
    # avec autorisation, le travail confirmé est examiné
    rp2 = ok(client.get(f"{b}/impact/unavailability/replan", params={**q, "allow_confirmed": True}))
    assert next(x for x in rp2["tasks"] if x["id"] == t2["id"])["action"] in {"reassign", "shift"}
    # lecture seule : aucune affectation modifiée
    assert next(x for x in ok(client.get(f"{b}/tasks"))["tasks"] if x["id"] == t1["id"])["owner_id"] == t["sam"]["id"]


def test_local_replanning_flags_impossible_conflicts(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    sam = mk_auditor(client, name="Sam", skills=["ventes"])
    ok(client.post(f"{b}/team", json={"author": A, "auditor_id": sam["id"], "role": "senior"}), 201)
    ok(client.put(f"{b}/header", json={"author": A, "deadline": "2024-02-12"}))
    t1 = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Test des ventes", "hours": "40", "start_date": "2024-02-05",
                                           "end_date": "2024-02-09"}), 201)
    ok(client.post(f"{b}/tasks/{t1['id']}/assign", json={"author": A, "owner_id": sam["id"]}))
    rp = ok(client.get(f"{b}/impact/unavailability/replan", params={"auditor_id": sam["id"], "start": "2024-02-07", "end": "2024-02-09"}))
    r = rp["tasks"][0]
    # seul intervenant : pas de réaffectation ; décalage après l'absence = dépasse l'échéance → impossible, jamais « rendu faisable »
    assert r["reassignments"] == [] and r["action"] == "impossible" and rp["feasible"] is False
    assert any("after_deadline" in c for c in r["shift"]["new_conflicts"])
    assert rp["summary"]["impossible"] == 1


def test_critical_path_endpoint(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    a = ok(client.post(f"{b}/tasks", json={"author": A, "title": "A", "hours": "16"}), 201)
    c = ok(client.post(f"{b}/tasks", json={"author": A, "title": "B", "hours": "24", "depends_on": [a["id"]]}), 201)
    cp = ok(client.get(f"{b}/schedule/critical-path"))
    assert cp["project_working_days"] == 5 and cp["critical"] == [a["id"], c["id"]]


# ---------- réviseurs : qualification ----------


def test_reviewer_proposal_rules(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    owner = mk_auditor(client, name="Olga", experience="confirmed", skills=["ventes"])
    blocked = mk_auditor(client, name="Bruno", experience="expert")
    away = mk_auditor(client, name="Alice", experience="expert")
    ok_rev = mk_auditor(client, name="Marc", experience="senior")
    ok(client.patch(f"/api/planning/auditors/{blocked['id']}", json={"conflicts": [{"organization_id": org, "blocking": True, "note": "Lien familial (test)"}]}))
    ok(client.patch(f"/api/planning/auditors/{away['id']}", json={"unavailability": [{"from": "2024-02-09", "to": "2024-02-16"}]}))
    for a_, r in ((owner, "senior"), (blocked, "partner"), (away, "manager"), (ok_rev, "manager")):
        # le membre en conflit bloquant peut être refusé dès l'ajout : c'est le comportement attendu
        client.post(f"{b}/team", json={"author": A, "auditor_id": a_["id"], "role": r})
    t = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Test des ventes", "hours": "40", "start_date": "2024-02-05",
                                          "end_date": "2024-02-09", "review_required": True}), 201)
    ok(client.post(f"{b}/tasks/{t['id']}/assign", json={"author": A, "owner_id": owner["id"]}))
    prop = ok(client.get(f"{b}/reviewers"))
    assert len(prop["proposals"]) == 1
    p = prop["proposals"][0]
    # jamais l'exécutant (auto-revue), jamais le membre en conflit bloquant, jamais quelqu'un d'indisponible à la fin du travail
    assert p["reviewer_id"] == ok_rev["id"] and p["reviewer_id"] not in {owner["id"], blocked["id"], away["id"]}
    assert Decimal(p["review_hours"]) == Decimal("6.00")
    # la revue vient APRÈS la tâche : la charge de revue n'est pas imputée pendant l'exécution
    ok(client.post(f"{b}/reviewers/apply", json={"author": A, "items": [{"task_id": t["id"], "reviewer_id": p["reviewer_id"]}]}))
    r = client.post(f"{b}/tasks/{t['id']}/assign", json={"author": A, "reviewer_id": owner["id"]})
    assert r.status_code in {409, 422}  # auto-revue refusée


def test_insufficient_team_is_recognised_not_forced(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    ok(client.put(f"{b}/header", json={"author": A, "deadline": "2024-02-09"}))
    solo = mk_auditor(client, name="Solo", skills=["ventes"])
    ok(client.post(f"{b}/team", json={"author": A, "auditor_id": solo["id"], "role": "senior"}), 201)
    for i in range(3):  # 3 × 40 h pour une personne sur une semaine (40 h de capacité)
        ok(client.post(f"{b}/tasks", json={"author": A, "title": f"Travail {i}", "hours": "40", "start_date": "2024-02-05",
                                          "end_date": "2024-02-09"}), 201)
    alloc = ok(client.get(f"{b}/allocation"))
    # le moteur reconnaît qu'aucune affectation faisable n'existe pour tout le monde : il n'en propose qu'une et
    # signale les autres avec le motif, au lieu de surcharger l'unique intervenant
    assert len(alloc["proposals"]) == 1 and len(alloc["unresolved"]) == 2
    assert all(u["reasons"] for u in alloc["unresolved"])
    # l'affectation manuelle forcée est signalée comme surcharge par le contrôle de calendrier
    for t in ok(client.get(f"{b}/tasks"))["tasks"]:
        client.post(f"{b}/tasks/{t['id']}/assign", json={"author": A, "owner_id": solo["id"]})
    chk = ok(client.get(f"{b}/schedule/check"))
    assert chk["feasible"] is False and "overload" in {i["code"] for i in chk["issues"]}
    # réviseurs : aucun superviseur → aucune proposition, jamais l'exécutant
    rv = ok(client.get(f"{b}/reviewers"))
    assert all(p["reviewer_id"] != solo["id"] for p in rv["proposals"])
    assert not ok(client.get(f"{b}/validation"))["can_validate"]


def test_replanning_shifts_are_cumulative_never_stacked_on_the_same_slot(client: TestClient, org: str, imp: Importer) -> None:
    """Défaut observé en navigateur : 4 décalages individuellement faisables, appliqués ensemble, surchargeaient la même
    journée. Les propositions doivent tenir compte les unes des autres."""
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    sam = mk_auditor(client, name="Sam", skills=["ventes"])
    ok(client.post(f"{b}/team", json={"author": A, "auditor_id": sam["id"], "role": "senior"}), 201)
    ids = []
    for i, (s_, e_) in enumerate((("2024-02-05", "2024-02-05"), ("2024-02-06", "2024-02-06"), ("2024-02-07", "2024-02-07"))):
        t = ok(client.post(f"{b}/tasks", json={"author": A, "title": f"T{i}", "hours": "8", "start_date": s_, "end_date": e_}), 201)
        ok(client.post(f"{b}/tasks/{t['id']}/assign", json={"author": A, "owner_id": sam["id"]}))
        ids.append(t["id"])
    rp = ok(client.get(f"{b}/impact/unavailability/replan", params={"auditor_id": sam["id"], "start": "2024-02-05", "end": "2024-02-09"}))
    starts = sorted(x["shift"]["start"] for x in rp["tasks"] if x["action"] == "shift")
    assert len(starts) == 3 and len(set(starts)) == 3  # trois jours distincts, pas trois fois le même
    assert all(x["shift"]["feasible"] for x in rp["tasks"])
