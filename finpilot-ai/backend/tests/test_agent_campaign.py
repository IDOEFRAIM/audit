"""Campagne d'évaluation de l'agent de planification : 10 demandes métier, chemin d'exécution RÉEL le plus proche.

L'agent n'a PAS d'interface en langage libre : une demande formulée librement ne peut être ni comprise ni routée.
Pour chaque demande on exécute donc ce qu'un utilisateur déclencherait réellement (agent/run, outils, analyses
d'impact) et on enregistre outils, ordre, résultats, manques, propositions, sources, erreurs, limites, latence et
nombre d'appels LLM (toujours 0 ici : aucun modèle réel n'est disponible ni autorisé ; aucun test de cette campagne
n'utilise de modèle, ni réel ni simulé). Les verdicts sont un jugement d'évaluation, pas une validation métier."""

import json
import os
import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests import planning_scenario as ps
from tests.conftest import Importer
from tests.planning_scenario import CHEF, Api


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def _rec(rid: int, request: str, context: str, **kw: Any) -> dict[str, Any]:
    return {"id": rid, "request": request, "context": context, "llm_calls": 0, "errors": [], **kw}


def _timed(fn: Any) -> tuple[Any, int]:
    t0 = time.perf_counter()
    r = fn()
    return r, int((time.perf_counter() - t0) * 1000)


def _decide_all(a: Api, b: str, run: dict[str, Any]) -> int:
    n = 0
    for p in run["proposals"]:
        if p["kind"] in {"cycles", "objectives", "risks", "tasks"}:
            a.post(f"{b}/proposals/{p['id']}/decision", {"author": CHEF, "action": "accept"})
            n += 1
    return n


def test_agent_campaign(client: TestClient, org: str, imp: Importer) -> None:
    out: list[dict[str, Any]] = []
    # ---- contexte « mission neuve » : données importées, cycles chargés, rien de décidé
    a = Api(client)
    ps.load_dataset(client, org, imp)
    aid = ps.create_mission(a, org)
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    a.post(f"{b}/cycles/seed", {"author": CHEF}, expect=201)
    a.post(f"{b}/documents/auto", {"author": CHEF}, expect=201)

    # 1. « Prépare la planification à partir des documents disponibles »
    passes, decisions, kinds_seen, lat = 0, 0, [], 0
    tools: list[str] = []
    for _ in range(5):
        run, ms = _timed(lambda: a.post(f"{b}/agent/run", {"author": CHEF}))
        lat += ms
        passes += 1
        tools += [t["tool"] for t in run["trace"]]
        if not run["proposals"]:
            break
        kinds_seen += [p["kind"] for p in run["proposals"]]
        decisions += _decide_all(a, b, run)
    docs = a.get(f"{b}/documents")["documents"]
    out.append(_rec(1, "Prépare la planification de cette mission à partir des documents disponibles.",
                    "mission neuve, balances N et N-1 + journal importés, aucun cycle décidé",
                    tools=tools, passes=passes, human_decisions=decisions, proposals=kinds_seen,
                    sources="balance, journal, bibliothèques", latency_ms=lat,
                    limits=f"Le contenu des {len(docs)} documents (lettre de mission, présentation) n'est jamais lu ; "
                           "plusieurs passes et décisions humaines sont nécessaires car les propositions dépendent les "
                           "unes des autres ; aucun périmètre d'exclusion proposé ; équipe et calendrier non traités.",
                    status="PARTIAL"))
    assert {"cycles", "objectives", "risks", "tasks"} <= set(kinds_seen) and passes >= 3

    # 2. « Quels cycles méritent le plus d'attention et pourquoi ? »
    sig, ms1 = _timed(lambda: a.post(f"{b}/agent/tools/analyze_cycle_significance", {}))
    var, ms2 = _timed(lambda: a.post(f"{b}/agent/tools/analyze_period_variations", {}))
    out.append(_rec(2, "Quels sont les cycles qui méritent le plus d'attention et pourquoi ?", "mission préparée (R1)",
                    tools=["analyze_cycle_significance", "analyze_period_variations"],
                    results={"cycles_with_weight": len(sig["data"]["cycles"]), "signals": len(var["data"]["signals"]),
                             "has_ranking": "rank" in json.dumps(sig["data"]), "has_explanation": False},
                    sources=sig["sources"], missing=var["missing"], latency_ms=ms1 + ms2,
                    limits="Données brutes (poids, signaux) sans classement ni explication : aucun outil ne combine "
                           "poids, activité, signaux et convergence en un ordre argumenté ; c'est à l'utilisateur de le faire.",
                    status="PARTIAL"))
    assert "rank" not in json.dumps(sig["data"])  # limite constatée

    # 3. « Je ne dispose pas des informations sur le contrôle interne : quels travaux puis-je préparer ? »
    est, ms = _timed(lambda: a.post(f"{b}/agent/tools/estimate_workload", {}))
    risks = a.get(f"{b}/risks")["risks"]
    out.append(_rec(3, "Je ne dispose pas encore des informations sur le contrôle interne. Quels travaux puis-je préparer ?",
                    "mission préparée, contrôle interne non évalué",
                    tools=["estimate_workload", "get_work_templates"],
                    results={"tasks_already_planned": len(a.get(f"{b}/tasks")["tasks"]),
                             "risks_with_control_not_assessed": sum(r["control_level"] == "not_assessed" for r in risks),
                             "tool_status": est["status"]},
                    assumptions=est["assumptions"], latency_ms=ms,
                    limits="Les travaux générés ne dépendent pas de l'état du contrôle interne : l'agent ne distingue pas "
                           "« travaux préparables sans contrôle interne » de « travaux conditionnés à son évaluation ». "
                           "Le risque lié au contrôle reste bien « Non évalué » (garantie respectée).",
                    status="PARTIAL"))

    # 4. « CA en forte hausse, créances en baisse : quelles informations demander ? »
    sales = next(r for r in risks if r["cycle_key"] == "sales")
    specific = any(k in " ".join(sales["missing_info"]).lower() for k in ("encaissement", "balance âgée", "âgée", "délai de paiement"))
    out.append(_rec(4, "Le chiffre d'affaires a fortement augmenté, mais les créances clients ont diminué. Quelles informations dois-je demander ?",
                    "risque « ventes » proposé par l'agent", tools=["agent/run (règle de risque par cycle)"],
                    results={"fact": sales["fact"][:200], "missing_info": sales["missing_info"], "specific_to_pattern": specific},
                    sources=[e["sources"] for e in sales["evidence"][:2]], latency_ms=0,
                    limits="Le fait cite bien les deux variations (produits +58,65 %, clients −27,23 %) mais les informations "
                           "à demander sont une liste STATIQUE par cycle : rien n'est déduit du motif observé "
                           "(encaissements anticipés, avoirs, balance âgée, délais de paiement).",
                    status="PARTIAL"))
    assert not specific  # limite constatée

    # 5. « Écritures inhabituelles à la clôture : quels objectifs et risques réexaminer ? »
    conv = [e for e in sales["evidence"] if e["kind"] == "journal_test"]
    out.append(_rec(5, "Nous avons constaté des écritures inhabituelles à la clôture. Quels objectifs et risques doivent être réexaminés ?",
                    "signaux fin de période et contre-passations", tools=["analyze_trial_balance", "detect_accounting_anomalies"],
                    results={"convergent_signals_on_sales_risk": [e["title"] for e in conv],
                             "objectives_linked_to_risk": len(sales["objective_ids"])},
                    latency_ms=0,
                    limits="Les signaux de clôture sont bien rattachés au risque des ventes (convergence codée en dur) et les "
                           "objectifs du cycle sont liés ; mais aucune liste « à réexaminer » n'est produite, et la corrélation "
                           "avec d'autres cycles (achats, trésorerie) n'est pas examinée.",
                    status="PARTIAL"))
    assert len(conv) == 2

    # --- contexte « planification complète » (scénario A validé) sur un second dossier
    org2 = client.post("/api/organizations", json={"name": "Négoce Sahel — second dossier (fictif)"}).json()["id"]
    client.patch(f"/api/organizations/{org2}", json={"chart_of_accounts": "SYSCOHADA"})
    ctx = ps.scenario_a(client, org2, Importer(client, org2))
    a2, b2, ids = ctx["a"], ctx["b"], ctx["ids"]
    a2.post(f"{b2}/revise", {"author": CHEF, "note": "Révision pour la campagne d'évaluation (jeu d'essai)."})

    # 6. « Ajouter le cycle stocks : quelles conséquences ? »
    imp6, ms = _timed(lambda: a2.get(f"{b2}/cycles/inventory/impact"))
    out.append(_rec(6, "Je souhaite ajouter le cycle stocks à la mission. Quelles sont les conséquences ?", "planification validée (A)",
                    tools=["cycles/{k}/impact"], results={k: (len(v) if isinstance(v, list) else v) for k, v in imp6.items() if k != "note"},
                    latency_ms=ms, limits="Analyse indicative (heures = hypothèses) ; aucun effet automatique.", status="PASS"))
    assert imp6["objectives_to_define"] and imp6["tasks_to_plan"] and imp6["skills_needed"]

    # 7. « Auditeur senior indisponible trois jours : comment réorganiser ? »
    from datetime import date, timedelta

    first = min(t["start_date"] for t in a2.get(f"{b2}/tasks")["tasks"] if t["owner_id"] == ids["Fatou"])
    d0 = date.fromisoformat(first) + timedelta(days=1)
    d1 = d0 + timedelta(days=2)  # trois jours consécutifs pendant ses travaux
    a2.patch(f"/api/planning/auditors/{ids['Fatou']}", {"unavailability": [{"from": d0.isoformat(), "to": d1.isoformat(), "reason": "test"}]})
    imp7, ms = _timed(lambda: a2.get(f"{b2}/impact/unavailability?auditor_id={ids['Fatou']}&start={d0}&end={d1}"))
    out.append(_rec(7, "Notre auditeur senior sera indisponible pendant trois jours. Comment réorganiser les travaux ?", "planification validée (A)",
                    tools=["impact/unavailability", "propose_resource_allocation"],
                    results={"tasks_impacted": len(imp7["tasks_impacted"]), "options": [t["reassignment_options"] for t in imp7["tasks_impacted"]],
                             "no_solution": imp7["no_solution"]}, latency_ms=ms,
                    limits="Liste les tâches touchées et les réaffectations FAISABLES, sans modifier aucune tâche ; ne propose pas "
                           "de nouveau calendrier (décaler, fractionner) ; l'allocation ne traite que les tâches sans responsable.",
                    status="PARTIAL"))
    assert imp7["tasks_impacted"]

    # 8. « Nouvelle balance corrigée : quels éléments ne sont plus fiables ? »
    bal = (ps.FIX / "balance_n_2024.csv").read_text(encoding="utf-8").splitlines()
    rows = []
    for ln in bal:
        c = ln.split(";")
        if c[0] == "701000":
            c[5], c[7] = str(int(c[5]) - 3_000_000), str(int(c[7]) - 3_000_000)
        if c[0] == "411000":
            c[4], c[6] = str(int(c[4]) - 3_000_000), str(int(c[6]) - 3_000_000)
        rows.append(";".join(c))
    imp2 = Importer(client, org2)
    old = next(x["id"] for x in client.get(f"/api/organizations/{org2}/imports").json() if x["kind"] == "trial_balance" and "2024-12" in (x.get("periods") or []))
    st, o, rep = imp2.run("trial_balance", "corrigee.csv", ("\n".join(rows) + "\n").encode(), mode="replace", replaces_batch_id=old)
    assert rep["can_commit"], rep
    assert imp2.commit(st["batch_id"], {**o, "accept_invalid_rows": True}).status_code == 200
    d8, ms = _timed(lambda: a2.get(f"{b2}/impact/data"))
    out.append(_rec(8, "Nous avons reçu une nouvelle balance corrigée. Quels éléments de la planification ne sont plus fiables ?", "planification validée (A)",
                    tools=["impact/data"], results={"analysis_stale": d8["analysis_stale"], "risks_to_reassess": len(d8["risks_to_reassess"]),
                                                    "thresholds_to_review": d8["thresholds_to_review"], "documents_obsolete": len(d8["documents_obsolete"]),
                                                    "proposals_obsolete": len(d8["proposals_obsolete"])}, latency_ms=ms,
                    limits="Identifie ce qui dépend de l'ancienne version (analyse, risques, seuils, documents, propositions) ; "
                           "ne dit pas QUELS risques changent réellement de niveau (il faudrait relancer et comparer).",
                    status="PASS"))
    assert d8["analysis_stale"] and d8["risks_to_reassess"] and d8["thresholds_to_review"]

    # 9. « Pourquoi as-tu proposé ce risque ? Montre-moi les données et observations »
    r9 = next(r for r in a2.get(f"{b2}/risks")["risks"] if r["cycle_key"] == "sales")
    out.append(_rec(9, "Pourquoi as-tu proposé ce risque ? Montre-moi les données et les observations qui justifient cette proposition.", "risque des ventes",
                    tools=["GET risks (preuves)"],
                    results={"fact": r9["fact"][:160], "evidence_count": len(r9["evidence"]),
                             "evidence_has_facts_and_sources": all(e["facts"] and e["sources"] for e in r9["evidence"]),
                             "hypothesis": r9["hypothesis"][:70], "rule_visible": "variation_threshold_pct" in json.dumps(r9["evidence"])},
                    latency_ms=0,
                    limits="Traçabilité complète (signal → chiffres → source) et seuils utilisés visibles ; mais pas d'explication "
                           "rédigée de la règle de décision : c'est l'affichage structuré qui répond, pas un dialogue.",
                    status="PASS"))
    assert r9["evidence"] and all(e["facts"] and e["sources"] for e in r9["evidence"])

    # 10. « Risques importants sans aucun travail prévisionnel ? »
    manual = a2.post(f"{b2}/risks", {"author": CHEF, "title": "Risque manuel sans travail (cas de contrôle)",
                                    "cycle_key": "sales"}, expect=201)
    cov, ms = _timed(lambda: a2.post(f"{b2}/agent/tools/check_risk_coverage", {}))
    out.append(_rec(10, "Vérifie si notre planification comporte des risques importants qui ne sont couverts par aucun travail prévisionnel.", "planification validée (A)",
                    tools=["check_risk_coverage", "validate_planning"],
                    results={"without_task": [(x["title"][:50], x["inherent_level"]) for x in cov["data"]["without_task"]]},
                    latency_ms=ms,
                    limits="DÉFAUT REPRODUIT puis CORRIGÉ : l'outil ne contrôlait que « risque sans objectif » ; la couverture par les "
                           "travaux n'était pas évaluée (le scénario A ne signalait rien alors que 5 risques d'écritures n'avaient aucun "
                           "travail). Corrigé : `without_task` et constat de validation `risk_without_task`.",
                    status="PASS"))
    assert manual["id"] in {x["id"] for x in cov["data"]["without_task"]}  # le contrôle fonctionne
    codes = {i["code"] for i in a2.get(f"{b2}/validation")["issues"]}
    assert "risk_without_task" in codes

    path = os.environ.get("FINPILOT_QUALIF_OUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"agent_campaign": out}, ensure_ascii=False, default=str) + "\n")
    assert [r["id"] for r in out] == list(range(1, 11)) and all(r["llm_calls"] == 0 for r in out)
