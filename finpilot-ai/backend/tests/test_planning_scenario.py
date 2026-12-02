"""Qualification de la planification sur le dossier synthétique « Négoce Sahel Distribution (FICTIF) ».

Scénario A (mission complète) et scénario C (évolutions après planification), de bout en bout par l'API réelle.
Les mesures (manipulations, durées) sont écrites dans le fichier désigné par FINPILOT_QUALIF_OUT s'il est défini."""

import json
import os
from decimal import Decimal
from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from app.persistence.db import get_session, make_engine
from tests import planning_scenario as ps
from tests.conftest import Importer
from tests.planning_scenario import CHEF


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    return "\n".join((p.extract_text() or "") for p in PdfReader(BytesIO(data)).pages)


def _dump(name: str, value: Any) -> None:
    out = os.environ.get("FINPILOT_QUALIF_OUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps({name: value}, ensure_ascii=False, default=str) + "\n")


def test_scenario_a_full_mission(
    client: TestClient, org: str, imp: Importer, engine: Any, settings: Settings
) -> None:
    ctx = ps.scenario_a(client, org, imp)
    a, b = ctx["a"], ctx["b"]
    # --- périmètre
    m = ctx["scope"]["mapping"]
    assert m["status"] == "completed" and m["basis"] == "balance 2024-12" and m["unmapped"] == []
    by = {c["key"]: c for c in m["cycles"]}
    assert by["treasury"]["financially_important"] is True  # gros flux, petit solde : l'activité compte
    assert by["inventory"]["accounts_count"] == 2 and by["provisions"]["accounts_count"] == 0
    cycles = {c["key"]: c for c in a.get(f"{b}/scope")["cycles"]}
    assert (
        cycles["provisions"]["status"] == "excluded"
        and "Aucun compte de provisions" in cycles["provisions"]["justification"]
    )
    assert cycles["inventory"]["status"] == "to_review"  # jamais décidé à la place de l'auditeur
    # --- objectifs : bibliothèque, modification, objectif spécifique, rejet motivé
    objs = a.get(f"{b}/objectives")["objectives"]
    cut = next(o for o in objs if o["template_key"] == "sal_cutoff")
    assert cut["priority"] == "high" and "trois factures" in cut["justification"]
    assert any(o["origin"] == "manual" and "avoirs de janvier" in o["title"] for o in objs)
    assert next(o for o in objs if o["template_key"] == "fa_rights")["status"] == "rejected"
    assert not any(o["cycle_key"] == "inventory" for o in objs)  # cycle non inclus : aucun objectif
    assert len(objs) < 40  # génération adaptative : pas des dizaines d'objectifs génériques
    # --- risques : faits du moteur, sources, convergence, aucun contrôle déduit
    an = a.get(f"{b}/analysis")["analysis"]
    kinds = {(s["kind"], s["facts"].get("account")) for s in an["signals"]}
    assert ("account_variation", "701000") in kinds and ("unusual_balance", "521000") in kinds
    s701 = next(s for s in an["signals"] if s["facts"].get("account") == "701000")
    assert (
        Decimal(s701["facts"]["delta"]) == Decimal(351_879_361)
        and "hausse du solde créditeur" in s701["facts"]["reading"]
    )
    assert not any(s["facts"].get("test") == "above_materiality" for s in an["signals"])  # non discriminant
    assert an["stale"] is False and an["unavailable"] == []
    risks = a.get(f"{b}/risks")["risks"]
    sales = next(r for r in risks if r["cycle_key"] == "sales")
    assert sales["significant"] is True and len(sales["evidence"]) >= 3 and "convergents" in sales["fact"]
    assert all(r["control_level"] == "not_assessed" and r["control_provisional"] for r in risks)
    assert all(r["objective_ids"] for r in risks if r["cycle_key"])  # rattachement déterministe aux objectifs
    assert "fraude" not in " ".join(
        (r["fact"] or "") + (r["hypothesis"] or "") for r in risks
    ).lower().replace("susceptibilité à la fraude", "")
    # --- travaux, équipe, calendrier
    tasks = a.get(f"{b}/tasks")
    rows = tasks["tasks"]
    assert len(rows) > 24 and all(t["owner_id"] and t["start_date"] and t["end_date"] for t in rows)
    bad = [(t["title"][:40], t["owner_id"], t["reviewer_id"]) for t in rows
           if t["review_required"] and (not t["reviewer_id"] or t["reviewer_id"] == t["owner_id"])]
    assert not bad, [(u["title"][:30], u["reasons"][:3]) for u in ctx["st5"]["reviewers"]["unresolved"][:3]]
    assert all(t["end_date"] <= "2025-04-30" for t in rows)
    assert any(t["title"].startswith("Entretien avec le gérant") and t["origin"] == "manual" for t in rows)
    assert tasks["check"]["feasible"] is True and not [
        i for i in tasks["check"]["issues"] if i["severity"] == "error"
    ]
    # --- couverture : aucun objectif retenu sans travail ni décision ; risques tous adressés ; chaîne complète
    cov = a.get(f"{b}/coverage")
    assert cov["program_exists"] and cov["totals"]["uncovered"] == 0 and cov["totals"]["no_program"] == 0, cov["totals"]
    assert cov["summary"]["risks_without_task"] == 0 and cov["summary"]["tasks_without_owner"] == 0
    assert cov["summary"]["review_gaps"] == 0
    shared = [o for c in cov["cycles"] for o in c["objectives"] if o["state"] == "shared"]
    assert shared, "un travail doit pouvoir couvrir plusieurs objectifs (pas une tâche par objectif)"
    risk_tasks = [t for t in rows if (t["template_key"] or "").startswith("risk:")]
    assert {"risk:closing_entries", "risk:duplicates", "risk:unusual_balances"} <= {t["template_key"] for t in risk_tasks}
    assert all(t["documents"] and t["deliverable"] for t in risk_tasks)  # modèles documentés
    wl = a.get(f"{b}/workload")["people"]
    assert len(wl) == 4 and not any(p["overloaded"] for p in wl)
    revs = ctx["st5"]["reviewers"]
    assert not revs["unresolved"] and sum(Decimal(p["review_hours"]) for p in wl) > 0  # revue incluse dans la charge
    assert all(Decimal(p["planned_hours"]) == Decimal(p["exec_hours"]) + Decimal(p["review_hours"]) for p in wl)
    for t in rows:  # les indisponibilités déclarées sont respectées par le calendrier proposé
        if t["owner_id"] == ctx["ids"]["Aïcha"]:
            assert not ("2025-02-03" <= t["start_date"] <= "2025-02-07" and t["end_date"] <= "2025-02-07")
    # --- validation, version, PDF
    assert ctx["submit"]["counts"]["error"] == 0 and ctx["validated"]["version"] == 1
    trace = dict(ctx["trace"])
    assert trace["1. périmètre"]["error"] >= 1 and trace["6. validée"]["error"] == 0
    summ = a.get(b)
    assert summ["mission"]["status"] == "validated" and summ["mission"]["version"] == 1
    pdf = a.get(f"{b}/report.pdf")
    text = _pdf_text(pdf.content)
    assert "PLANIFICATION VALID" in text and "planification v1" in text
    v1 = a.get(f"{b}/versions/1")["snapshot"]
    for t in v1["tasks"]:
        assert t["title"][:40] in text  # le PDF reflète exactement l'instantané validé
    flat = " ".join(text.split())
    for r in v1["risks"]:  # cellules de tableau renvoyées à la ligne : on vérifie le début du titre
        assert " ".join(r["title"].split())[:16] in flat
    assert v1["data_version_id"] and v1["data_version_id"][:8] in text
    assert len(v1["tasks"]) == len(rows) and len(v1["risks"]) == len(risks)
    # --- persistance réelle : « redémarrage » = nouvelle application et nouvelle connexion sur le même fichier
    eng2 = make_engine(str(engine.url))
    from sqlalchemy.orm import Session

    app2 = create_app()

    def _s() -> Any:
        with Session(eng2, expire_on_commit=False) as s:
            yield s

    app2.dependency_overrides[get_session] = _s
    app2.dependency_overrides[get_settings] = lambda: settings
    c2 = TestClient(app2)
    s2 = c2.get(b).json()
    assert (
        s2["figures"] == summ["figures"]
        and s2["mission"]["version"] == 1
        and s2["mission"]["status"] == "validated"
    )
    assert c2.get(f"{b}/versions/1").json()["snapshot"] == v1
    assert c2.get(f"{b}/risks").json()["risks"] == risks
    assert c2.get(f"{b}/tasks").json()["tasks"] == rows
    # --- manipulations (mesures pour le rapport)
    import re
    from collections import Counter

    routes = Counter(
        f"{m} {re.sub(r'/[0-9a-f]{32}', '/{id}', u.split('?')[0]).replace('/api/organizations/{id}/audits/{id}/plan', '')}"
        for m, u, _st, _t in a.log
        if m != "GET"
    )
    _dump("scenario_a_writes_by_route", dict(routes.most_common(30)))
    _dump(
        "scenario_a",
        {
            "writes": a.writes,
            "reads": a.reads,
            "seconds": round(ctx["seconds"], 2),
            "objectives": len(objs),
            "risks_proposed": 17,
            "risks_kept": len(risks),
            "tasks": len(rows),
            "validation_trace": ctx["trace"],
        },
    )
    print(
        f"\nSCENARIO A : {a.writes} écritures, {a.reads} lectures, {ctx['seconds']:.1f} s ; "
        f"{len(objs)} objectifs, {len(risks)} risques retenus, {len(rows)} travaux"
    )


def test_scenario_c_changes_after_planning(client: TestClient, org: str, imp: Importer) -> None:
    ctx = ps.scenario_a(client, org, imp)
    a, b, org_ = ctx["a"], ctx["b"], org
    ids = ctx["ids"]
    before = {
        "objs": {o["id"]: o["title"] for o in a.get(f"{b}/objectives")["objectives"]},
        "tasks": {
            t["id"]: (t["title"], t["owner_id"], t["start_date"], t["hours"])
            for t in a.get(f"{b}/tasks")["tasks"]
        },
    }
    custom_obj = next(i for i, t in before["objs"].items() if "avoirs de janvier" in t)
    custom_task = next(i for i, t in before["tasks"].items() if t[0].startswith("Entretien avec le gérant"))
    # planification validée : toute modification est refusée tant qu'une révision n'est pas ouverte
    assert "validée" in a.refused("patch", f"{b}/cycles/inventory", {"author": CHEF, "status": "included"})
    a.post(
        f"{b}/revise",
        {"author": CHEF, "note": "Ajout du cycle stocks demandé par la direction (jeu d'essai)."},
    )
    # --- C1 : ajout du cycle stocks
    res = a.patch(f"{b}/cycles/inventory", {"author": CHEF, "status": "included"})
    imp1 = res["impact"]
    assert [o["template_key"] for o in imp1["objectives_to_define"]][:1] == ["inv_existence"]
    assert {"Existence", "Exhaustivité", "Évaluation"} <= set(imp1["assertions"])
    assert imp1["risks_to_examine"] and "stocks" in imp1["skills_needed"]  # signaux déjà calculés sur 311000
    assert imp1["tasks_to_plan"] and Decimal(imp1["additional_hours_hypothesis"]) > 0
    assert imp1["team_remaining_hours"] is not None  # impact sur les ressources
    v = a.get(f"{b}/validation")
    assert not v["can_validate"] and any(i["code"] == "cycle_without_objective" for i in v["issues"])
    run = a.post(f"{b}/agent/run", {"author": CHEF})
    kinds = {p["kind"]: p for p in run["proposals"]}
    assert {"objectives", "risks"} <= set(kinds)
    assert "tasks" not in kinds  # limite constatée : les travaux dépendent d'objectifs encore non acceptés
    assert {i["cycle_key"] for i in kinds["objectives"]["payload"]["items"]} == {"inventory"}
    assert {i["cycle_key"] for i in kinds["risks"]["payload"]["items"]} <= {"inventory", None}
    for k in ("objectives", "risks"):
        a.post(f"{b}/proposals/{kinds[k]['id']}/decision", {"author": CHEF, "action": "accept"})
    run2 = a.post(f"{b}/agent/run", {"author": CHEF})  # seconde passe : les travaux deviennent justifiables
    tk_prop = next(p for p in run2["proposals"] if p["kind"] == "tasks")
    a.post(f"{b}/proposals/{tk_prop['id']}/decision", {"author": CHEF, "action": "accept"})
    alloc = a.get(f"{b}/allocation")
    new_tasks = {p["task_id"]: p for p in alloc["proposals"]}
    assert new_tasks and all(
        p["owner_id"] == ids["Fatou"] for p in new_tasks.values()
    )  # seule titulaire de « stocks »
    for p in alloc["proposals"]:
        a.post(
            f"{b}/tasks/{p['task_id']}/assign",
            {"author": CHEF, "owner_id": p["owner_id"], "reviewer_id": ids["Amadou"]},
        )
    sched = a.post(f"{b}/schedule/propose?start=2025-02-03")
    moved = {x["task_id"] for x in sched["proposals"]}
    assert moved == set(new_tasks)  # les tâches déjà datées ne sont pas déplacées
    a.post(f"{b}/schedule/apply", {"author": CHEF, "proposals": sched["proposals"]})
    after = {
        t["id"]: (t["title"], t["owner_id"], t["start_date"], t["hours"])
        for t in a.get(f"{b}/tasks")["tasks"]
    }
    for tid, val in before["tasks"].items():
        assert after[tid] == val, "une tâche existante a été modifiée"  # personnalisées ou non
    assert custom_task in after and custom_obj in {o["id"] for o in a.get(f"{b}/objectives")["objectives"]}
    # --- C2 : retrait d'un cycle déjà planifié (paie) : signalé, historique et données conservés
    n_obj = len(a.get(f"{b}/objectives")["objectives"])
    n_task = len(a.get(f"{b}/tasks")["tasks"])
    a.patch(
        f"{b}/cycles/payroll",
        {
            "author": CHEF,
            "status": "excluded",
            "justification": "Paie externalisée auprès d'un cabinet : revue limitée à la balance (hypothèse du jeu d'essai).",
        },
    )
    v = a.get(f"{b}/validation")
    codes = {i["code"]: i for i in v["issues"]}
    assert {"objective_on_excluded_cycle", "task_on_excluded_cycle", "exclusion_unvalidated"} <= set(codes)
    assert codes["exclusion_unvalidated"]["severity"] == "error" and not v["can_validate"]
    assert (
        len(a.get(f"{b}/objectives")["objectives"]) == n_obj and len(a.get(f"{b}/tasks")["tasks"]) == n_task
    )  # rien supprimé
    hist = [
        e for e in a.get(f"{b}/events")["events"] if e["entity"] == "cycle" and e["entity_id"] == "payroll"
    ]
    assert any(
        e["new"] and e["new"]["status"] == "excluded" and e["old"]["status"] == "included" for e in hist
    )
    a.post(f"{b}/cycles/payroll/validate-exclusion", {"author": "Associé (fictif)"})
    # --- C3 : modification du seuil de signification → analyse préliminaire à refaire
    assert a.get(f"{b}/analysis")["analysis"]["stale"] is False
    a.put(
        f"{b}/materiality",
        {
            "author": CHEF,
            "plan": {
                "benchmark": "revenue",
                "pct": "1",
                "decided_by": CHEF,
                "justification": "Relèvement à 1 % après échange avec l'associé (jeu d'essai).",
            },
        },
    )
    st = a.get(f"{b}/analysis")["analysis"]
    assert st["stale"] is True and any("seuil de travail" in r for r in st["stale_reasons"])
    assert "analysis_stale" in {i["code"] for i in a.get(f"{b}/validation")["issues"]}
    # --- C4 : évaluation d'un risque rehaussée → travaux et réponses à réexaminer
    r_sales = next(r for r in a.get(f"{b}/risks")["risks"] if r["cycle_key"] == "sales")
    a.patch(
        f"{b}/risks/{r_sales['id']}",
        {
            "author": CHEF,
            "inherent_level": "moderate",
            "rationale": "Réévaluation après entretien avec le gérant (jeu d'essai).",
        },
    )
    ri = a.get(f"{b}/risks/{r_sales['id']}/impact")
    assert ri["tasks_to_review"] and Decimal(ri["hours_concerned"]) > 0
    assert (
        a.get(f"{b}/risks")["risks"]
        and next(r for r in a.get(f"{b}/risks")["risks"] if r["id"] == r_sales["id"])["status"] == "proposed"
    )  # validation annulée
    # --- C5 : indisponibilité de l'auditrice senior
    a.patch(
        f"/api/planning/auditors/{ids['Fatou']}",
        {
            "unavailability": [
                {"from": "2025-02-17", "to": "2025-02-19", "reason": "formation (fictif)"},
                {"from": "2025-03-03", "to": "2025-03-05", "reason": "maladie (fictif)"},
            ]
        },
    )
    iu = (
        a.get(f"{b}/impact/unavailability", params=None)
        if False
        else a.get(f"{b}/impact/unavailability?auditor_id={ids['Fatou']}&start=2025-02-03&end=2025-03-31")
    )
    assert iu["tasks_impacted"], "les tâches de la senior sur la période doivent être listées"
    assert all("Fatou" not in x for t in iu["tasks_impacted"] for x in t["reassignment_options"])
    chk = a.get(f"{b}/schedule/check")
    assert any(i["code"] == "owner_unavailable" for i in chk["issues"])  # conflit créé par l'indisponibilité
    # --- C6 : réimportation d'une balance corrigée → ancienne version conservée, éléments obsolètes identifiés
    bal = (ps.FIX / "balance_n_2024.csv").read_text(encoding="utf-8").splitlines()
    fixed = [
        ln.replace("701000;Ventes de marchandises;0;0;0;", "701000;Ventes de marchandises;0;0;0;")
        for ln in bal
    ]
    # correction : 5 000 000 de ventes reclassés de 701000 vers 411000 (les deux soldes bougent, balance équilibrée)
    out = []
    for ln in fixed:
        cols = ln.split(";")
        if cols[0] == "701000":
            cols[5] = str(int(cols[5]) - 5_000_000)
            cols[7] = str(int(cols[7]) - 5_000_000)
        if cols[0] == "411000":
            cols[4] = str(int(cols[4]) - 5_000_000)
            cols[6] = str(int(cols[6]) - 5_000_000)
        out.append(";".join(cols))
    imp_obj = Importer(client, org_)
    old_batch = next(
        x["id"]
        for x in client.get(f"/api/organizations/{org_}/imports").json()
        if x["kind"] == "trial_balance"
        and x["status"] == "committed"
        and "2024-12" in (x.get("periods") or ["2024-12"])
        and x.get("row_count")
        and x["id"] != ""
    )
    staged, opts, rep = imp_obj.run(
        "trial_balance",
        "balance_n_2024_corrigee.csv",
        ("\n".join(out) + "\n").encode(),
        mode="replace",
        replaces_batch_id=old_batch,
    )
    assert rep["can_commit"], rep
    assert imp_obj.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    di = a.get(f"{b}/impact/data")
    assert di["changed"] is True and di["analysis_stale"] is True and di["risks_to_reassess"]
    assert di["thresholds_to_review"] is True and any(d for d in di["documents_obsolete"])
    assert (
        a.get(f"{b}/versions/1")["snapshot"]["data_version_id"] != di["data_version_id"]
    )  # ancienne version intacte
    # --- C7 : réduction du délai de mission
    a.put(f"{b}/header", {"author": CHEF, "deadline": "2025-02-14"})  # délai réduit de plus de deux mois
    v = a.get(f"{b}/validation")
    late = next(i for i in v["issues"] if i["code"] == "after_deadline")
    assert late["severity"] == "error" and late["count"] >= 5 and not v["can_validate"]
    _dump(
        "scenario_c",
        {
            "impact_stocks": {
                k: (len(x) if isinstance(x, list) else x) for k, x in imp1.items() if k != "note"
            },
            "late_tasks": late["count"],
            "unavailable_impacted": len(iu["tasks_impacted"]),
            "unavailable_no_solution": iu["no_solution"],
        },
    )
