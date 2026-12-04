"""Durcissement de l'étape 1 : couverture des objectifs, réponses aux risques, réviseurs groupés et heures de revue,
export Excel, cache de calcul rattaché aux versions, détection de séquences de pièces."""

from datetime import date
from decimal import Decimal
from io import BytesIO

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app.audit import engine as eng
from app.planning import cache
from tests.conftest import Importer
from tests.test_audit_mission import bal_csv
from tests.test_planning import (  # noqa: F401
    A,
    N,
    base,
    include,
    mk_auditor,
    ok,
    set_materiality,
    setup,
)


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def test_sequence_gaps_handle_year_in_prefix() -> None:
    def line(i: str) -> eng.AuditLine:
        return eng.AuditLine(1, i, date(2024, 1, 1), "601000", Decimal(1), Decimal(0), "x")

    lines = [line(f"VT-2024-{n:04d}") for n in (1, 2, 3, 5, 6)] + [line("AC-2024-0001"), line("AC-2024-0002")]
    gaps, reason, _ = eng._gaps(lines)
    assert reason is None and [g["entry_id"] for g in gaps] == ["VT-2024-0004"]


def test_coverage_matrix_decisions_and_no_task_per_objective(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "treasury")
    ok(client.post(f"{b}/objectives/generate", json={"author": A, "scope": "all"}), 201)
    # sans programme : couverture non évaluable, jamais présentée comme couverte
    cov = ok(client.get(f"{b}/coverage"))
    assert cov["program_exists"] is False and cov["totals"]["no_program"] == cov["summary"]["objectives"]
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    cov = ok(client.get(f"{b}/coverage"))
    assert cov["totals"]["uncovered"] == 0 and cov["totals"]["no_program"] == 0
    tasks = ok(client.get(f"{b}/tasks"))["tasks"]
    n_obj = cov["summary"]["objectives"]
    n_cycle_tasks = len([t for t in tasks if t["cycle_keys"] and not (t["template_key"] or "").startswith("risk:")])
    assert n_cycle_tasks < n_obj  # un travail couvre plusieurs objectifs : pas une tâche par objectif
    assert any(o["state"] == "shared" for c in cov["cycles"] for o in c["objectives"])
    # objectif spécifique sur une assertion qu'aucun travail ne couvre : non couvert, bloquant s'il est validé
    man = ok(client.post(f"{b}/objectives", json={"author": A, "title": "Examiner la présentation des produits",
                                                  "cycle_key": "sales", "assertions": ["presentation"]}), 201)
    ok(client.post(f"{b}/objectives/{man['id']}/decision", json={"author": A, "status": "validated"}))
    cov = ok(client.get(f"{b}/coverage", params={"state": "uncovered"}))
    assert [o["id"] for c in cov["cycles"] for o in c["objectives"]] == [man["id"]]
    v = ok(client.get(f"{b}/validation"))
    issue = next(i for i in v["issues"] if i["code"] == "objective_without_task")
    assert issue["severity"] == "error" and not v["can_validate"]
    # décision documentée : justification obligatoire, puis l'objectif n'est plus « non couvert »
    assert client.post(f"{b}/objectives/{man['id']}/coverage", json={"author": A, "status": "provisional",
                                                                     "note": "court"}).status_code == 422
    ok(client.post(f"{b}/objectives/{man['id']}/coverage", json={
        "author": A, "status": "provisional", "note": "Travail de revue de la présentation à définir après réception du modèle d'états."}))
    cov = ok(client.get(f"{b}/coverage"))
    st = next(o["state"] for c in cov["cycles"] for o in c["objectives"] if o["id"] == man["id"])
    assert st == "provisional"
    codes = {i["code"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert "objective_coverage_documented" in codes
    assert not any(i["code"] == "objective_without_task" and i["severity"] == "error"
                   for i in ok(client.get(f"{b}/validation"))["issues"])
    # la régénération ne touche ni l'objectif personnalisé ni sa décision
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    again = next(o for o in ok(client.get(f"{b}/objectives"))["objectives"] if o["id"] == man["id"])
    assert again["coverage_status"] == "provisional" and again["title"] == man["title"]
    # chaîne de traçabilité des travaux : objectifs, assertions, responsable
    row = next(t for t in cov["tasks"] if t["objectives"])
    assert row["assertions"] and "cycles" in row and "flags" in row


def test_risk_response_templates_cover_journal_risks(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "purchases", "treasury")
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    run = ok(client.post(f"{b}/agent/run", json={"author": A}))
    rp = next(p for p in run["proposals"] if p["kind"] == "risks")
    ok(client.post(f"{b}/proposals/{rp['id']}/decision", json={"author": A, "action": "accept"}))
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    tasks = ok(client.get(f"{b}/tasks"))["tasks"]
    rt = [t for t in tasks if (t["template_key"] or "").startswith("risk:")]
    assert rt, "des travaux de réponse aux risques doivent exister"
    for t in rt:  # modèle documenté : documents, livrable, risques liés
        assert t["documents"] and t["deliverable"] and t["risk_ids"]
    cov = ok(client.get(f"{b}/coverage"))
    lost = [r for c in cov["cycles"] for r in c.get("risks_without_task", [])]
    risks = {r["id"]: r for r in ok(client.get(f"{b}/risks"))["risks"]}
    detail = [(risks[i]["title"], risks[i]["cycle_key"], [e["kind"] for e in risks[i]["evidence"]]) for i in risks
              if i in lost or risks[i]["status"] != "rejected" and not any(i in t["risk_ids"] for t in tasks)]
    assert cov["summary"]["risks_without_task"] == 0, detail
    # un travail peut répondre à plusieurs risques
    assert max(len(t["risk_ids"]) for t in rt) >= 1


def test_signal_taxonomy_and_exception_metrics(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    a = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    levels = {s["level"] for s in a["signals"]}
    assert levels <= {"descriptive", "analytical", "unusual", "potential_anomaly"} and "analytical" in levels
    jt = [s for s in a["signals"] if s["kind"] == "journal_test"]
    for s in jt:
        f = s["facts"]
        assert Decimal(f["exception_rate_pct"]) >= 0 and f["population"] > 0 and "limits" in f
        assert s["level"] in {"descriptive", "unusual", "potential_anomaly"}  # jamais un risque validé


def test_review_hours_and_grouped_reviewers(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    partner = mk_auditor(client, name="Pia", experience="expert", skills=["ventes"])
    senior = mk_auditor(client, name="Sam", skills=["ventes"])
    junior = mk_auditor(client, name="Jo", experience="junior", skills=["ventes"])
    mem = {}
    for a_, role in ((partner, "partner"), (senior, "senior"), (junior, "junior")):
        mem[role] = ok(client.post(f"{b}/team", json={"author": A, "auditor_id": a_["id"], "role": role}), 201)
    t1 = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Travail A", "hours": "40", "start_date": "2024-02-05",
                                           "end_date": "2024-02-09", "review_required": True}), 201)
    t2 = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Travail B", "hours": "16", "start_date": "2024-02-05",
                                           "end_date": "2024-02-07", "review_required": True}), 201)
    ok(client.post(f"{b}/tasks/{t1['id']}/assign", json={"author": A, "owner_id": junior["id"]}))
    ok(client.post(f"{b}/tasks/{t2['id']}/assign", json={"author": A, "owner_id": senior["id"]}))
    prop = ok(client.get(f"{b}/reviewers"))
    by_task = {p["task_id"]: p for p in prop["proposals"]}
    assert prop["unresolved"] == [] and set(by_task) == {t1["id"], t2["id"]}
    assert by_task[t1["id"]]["reviewer_id"] != junior["id"] and by_task[t2["id"]]["reviewer_id"] != senior["id"]
    assert Decimal(by_task[t1["id"]]["review_hours"]) == Decimal("6.00")  # 15 % de 40 h (hypothèse réglable)
    done = ok(client.post(f"{b}/reviewers/apply", json={"author": A, "items": [
        {"task_id": p["task_id"], "reviewer_id": p["reviewer_id"]} for p in prop["proposals"]]}))
    assert len(done["done"]) == 2 and done["refused"] == []
    wl = {p["name"]: p for p in ok(client.get(f"{b}/workload"))["people"]}
    rev_total = sum(Decimal(p["review_hours"]) for p in wl.values())
    assert rev_total == Decimal("8.40")  # 6,00 + 2,40
    for p in wl.values():
        assert Decimal(p["planned_hours"]) == Decimal(p["exec_hours"]) + Decimal(p["review_hours"])
    # le ratio est un réglage : 0 → aucune heure de revue imputée
    ok(client.put(f"{b}/header", json={"author": A, "settings": {"review_hours_ratio": "0"}}))
    wl = ok(client.get(f"{b}/workload"))["people"]
    assert all(Decimal(p["review_hours"]) == 0 for p in wl)
    assert client.put(f"{b}/header", json={"author": A, "settings": {"review_hours_ratio": "2"}}).status_code == 422


def test_reviewers_unresolved_without_supervisor(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    j1 = mk_auditor(client, name="J1", experience="junior")
    j2 = mk_auditor(client, name="J2", experience="junior")
    for a_ in (j1, j2):
        ok(client.post(f"{b}/team", json={"author": A, "auditor_id": a_["id"], "role": "junior"}), 201)
    t = ok(client.post(f"{b}/tasks", json={"author": A, "title": "Travail", "hours": "8", "start_date": "2024-02-05",
                                          "end_date": "2024-02-05"}), 201)
    ok(client.post(f"{b}/tasks/{t['id']}/assign", json={"author": A, "owner_id": j1["id"]}))
    prop = ok(client.get(f"{b}/reviewers"))
    assert prop["proposals"] == [] and "sans supervision" in " ".join(prop["unresolved"][0]["reasons"])  # signalé, pas imposé


def test_excel_export_numbers_text_and_formula_injection(client: TestClient, org: str, imp: Importer) -> None:
    aid, _ = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales", "treasury")
    set_materiality(client, b)
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    evil = '=HYPERLINK("http://example.invalid","x")'
    ok(client.post(f"{b}/objectives", json={"author": A, "title": evil, "cycle_key": "sales", "assertions": ["existence"]}), 201)
    ok(client.patch(f"{b}/cycles/sales", json={"author": A, "justification": "+cmd|' /C calc'!A0"}))
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    r = client.get(f"{b}/export.xlsx")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    wb = openpyxl.load_workbook(BytesIO(r.content))
    assert {"Synthèse", "Périmètre", "Cycles et comptes", "Objectifs et assertions", "Risques", "Seuils de signification",
            "Programme de travail", "Calendrier", "Affectations", "Budget horaire", "Couverture",
            "Informations manquantes", "Sources et versions"} <= set(wb.sheetnames)
    # exploitable : en-têtes figés et filtres de colonnes sur chaque feuille contenant des données
    for ws in wb.worksheets:
        assert ws.freeze_panes == "A2"
        if ws.max_row >= 2:
            assert ws.auto_filter.ref == ws.dimensions, ws.title
    # montants : nombres, pas du texte
    seuils = wb["Seuils de signification"]
    vals = {row[0].value: row[1].value for row in seuils.iter_rows(min_row=2)}
    assert vals["Seuil de signification global"] == 200 and isinstance(vals["Seuil de signification global"], int | float)
    comptes = wb["Cycles et comptes"]
    assert any(isinstance(r_[5].value, int | float) for r_ in comptes.iter_rows(min_row=2) if r_[3].value)
    prog = wb["Programme de travail"]
    assert all(isinstance(r_[7].value, int | float) for r_ in prog.iter_rows(min_row=2) if r_[7].value is not None)
    # injection de formules neutralisée : texte, préfixé, jamais de type formule
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                assert c.data_type != "f", (ws.title, c.coordinate, c.value)
                if isinstance(c.value, str):
                    assert not c.value.startswith(("=", "+", "@")), (ws.title, c.coordinate, c.value)
    objs = [row[1].value for row in wb["Objectifs et assertions"].iter_rows(min_row=2)]
    assert "'" + evil in objs
    src = {row[0].value: row[1].value for row in wb["Sources et versions"].iter_rows(min_row=2)}
    assert src["Mission (identifiant)"] == aid and src["Version des données comptables (identifiant)"]
    assert "Statut de la planification" in src


def test_cache_is_keyed_by_data_version_and_parameters(client: TestClient, org: str, imp: Importer) -> None:
    cache.clear()
    aid, n_id = setup(client, org, imp)
    b = base(org, aid)
    include(client, b, "sales")
    a1 = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    hits0 = cache.stats["hits"]
    ok(client.get(f"{b}/mapping"))
    ok(client.get(f"{b}/validation"))
    ok(client.get(b))
    assert cache.stats["hits"] > hits0  # lectures répétées servies par le cache
    # même version, même paramètre : résultat identique
    a2 = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    assert [s["id"] for s in a1["signals"]] == [s["id"] for s in a2["signals"]]
    # un paramètre change : recalcul (jamais le résultat périmé)
    miss = cache.stats["misses"]
    a3 = ok(client.post(f"{b}/analysis/run", json={"author": A, "variation_pct": "80"}))["analysis"]
    assert cache.stats["misses"] > miss
    assert len(a3["signals"]) < len(a1["signals"])
    # nouvelle version de données : le résultat change (701000 : 825 → 1 200)
    n2 = [(a, *rest) if a != "701000" else (a, 0, 0, 0, 0, 0, 1200) for a, *rest in N]
    n2[-1] = ("401000", 0, 0, 0, 0, 0, 175 + 375)  # équilibre conservé
    n2[1] = ("411000", 0, 0, 0, 0, 500 + 375, 0)
    st, o, rep = imp.run("trial_balance", "v2.csv", bal_csv("2024-12", n2), mode="replace", replaces_batch_id=n_id)  # type: ignore[arg-type]
    assert rep["can_commit"], rep
    assert imp.commit(st["batch_id"], {**o, "accept_invalid_rows": True}).status_code == 200
    a4 = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    s701 = next(s for s in a4["signals"] if s["facts"].get("account") == "701000")
    assert Decimal(s701["facts"]["closing_n"]) == Decimal(-1200)
    assert a4["data_version_id"] != a1["data_version_id"]
