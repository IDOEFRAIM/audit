"""Qualification indépendante (sans LLM) sur des dossiers synthétiques riches : commercial, services, industriel, et la
révision d'une mission validée. Les résultats (détections, signaux manqués, faux positifs) sont consignés dans
docs/audit/qualification/qualification_runs.jsonl et analysés dans le rapport ; les jeux ne sont PAS modifiés pour passer."""

import json
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.conftest import Importer
from tests.qual_data import DOSSIERS, Dossier
from tests.test_analysis_api import load as load_any
from tests.test_audit import mission
from tests.test_audit_mission import bal_csv
from tests.test_planning import A, base, mk_auditor, ok

NL = chr(10)
OUT = Path(__file__).resolve().parents[2] / "docs" / "audit" / "qualification" / "qualification_runs.jsonl"

# Rattachement attendu (bibliothèque SYSCOHADA simplifiée de FinPilot) : préfixe -> cycle
EXPECTED_CYCLE = {"411": "sales", "70": "sales", "706": "sales", "601": "purchases", "602": "purchases", "401": "purchases",
                  "622": "purchases", "624": "purchases", "521": "treasury", "311": "inventory", "321": "inventory",
                  "603": "inventory", "241": "fixed_assets", "244": "fixed_assets", "231": "fixed_assets",
                  "2841": "fixed_assets", "2844": "fixed_assets", "681": "fixed_assets", "661": "payroll", "421": "payroll",
                  "431": "payroll", "441": "taxes", "641": "taxes", "101": "equity", "121": "equity", "164": "debt",
                  "671": "financial", "471": "other_third"}


@pytest.fixture
def org(client: TestClient, org_id: str) -> str:
    client.patch(f"/api/organizations/{org_id}", json={"chart_of_accounts": "SYSCOHADA"})
    return org_id


def load(client: TestClient, org: str, imp: Importer, ds: Dossier) -> tuple[str, str, str]:
    n1, n = ds.balances()
    load_any(imp, "trial_balance", f"{ds.name}_n1.csv", bal_csv("2023-12", n1))
    load_any(imp, "trial_balance", f"{ds.name}_n.csv", bal_csv("2024-12", n))
    staged, opts, rep = imp.run("journal", f"{ds.name}_j.csv", ds.journal_csv())
    assert rep["can_commit"], rep
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="5000000")
    return aid, base(org, aid), staged["batch_id"]


def record(name: str, data: dict[str, Any]) -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    (OUT.parent / f"qualification_{name}.json").write_text(  # écrasé à chaque exécution : pas de cumul
        json.dumps({"dossier": name, **data}, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def detected(a: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for s in a["signals"]:
        f = s["facts"]
        if s["kind"] == "journal_test":
            out.add(str(f.get("test")))
        elif s["kind"] == "account_variation":
            out.add(f"variation:{f.get('account')}")
        elif s["kind"] == "unusual_balance":
            out.add(f"unusual_balance:{f.get('account')}")
    return out


def run_planning(client: TestClient, b: str, org: str) -> dict[str, Any]:
    """Planification complète pilotée par l'API : périmètre, objectifs, analyse, travaux, équipe, calendrier, validation."""
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    m = ok(client.get(f"{b}/mapping"))
    for c in m["cycles"]:
        if c["accounts_count"]:
            ok(client.patch(f"{b}/cycles/{c['key']}", json={"author": A, "status": "included"}))
    ok(client.put(f"{b}/header", json={"author": A, "deadline": "2025-03-14"}))
    ok(client.post(f"{b}/objectives/generate", json={"author": A}), 201)
    ok(client.post(f"{b}/objectives/bulk-decision", json={"author": A, "status": "validated", "ids": [
        o["id"] for o in ok(client.get(f"{b}/objectives"))["objectives"] if o["status"] == "proposed"]}))
    an = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    plan = {"benchmark": "manual", "benchmark_value": "600000000", "pct": "1", "justification": "Repère de qualification (fictif).", "decided_by": A}
    ok(client.put(f"{b}/materiality", json={"author": A, "plan": plan}))
    ok(client.post(f"{b}/tasks/generate", json={"author": A}), 201)
    team = []
    for name, exp, role, skills in (("Awa", "expert", "partner", ["ventes", "achats", "paie", "fiscalité", "stocks", "immobilisations", "écritures comptables", "trésorerie", "capitaux propres", "emprunts", "tiers", "financier", "provisions", "autres produits"]),
                                    ("Koffi", "senior", "senior", ["ventes", "achats", "stocks", "trésorerie", "paie"]),
                                    ("Mariam", "confirmed", "junior", ["ventes", "achats"])):
        a = mk_auditor(client, name=name, experience=exp, skills=skills, verified_skills=skills[:2])
        team.append(ok(client.post(f"{b}/team", json={"author": A, "auditor_id": a["id"], "role": role}), 201))
    for t in team:
        ok(client.post(f"{b}/team/{t['id']}/independence", json={"by": A, "note": "Déclaration de test"}))
    alloc = ok(client.get(f"{b}/allocation"))
    if alloc["proposals"]:
        ok(client.post(f"{b}/allocation/apply", json={"author": A, "items": [{"task_id": p["task_id"], "owner_id": p["owner_id"]} for p in alloc["proposals"]]}))
    auds = {x["name"]: x["id"] for x in ok(client.get("/api/planning/auditors"))["auditors"]}
    for u in ok(client.get(f"{b}/allocation"))["unresolved"]:
        client.post(f"{b}/tasks/{u['task_id']}/assign", json={"author": A, "owner_id": auds["Awa"]})
    prop = ok(client.post(f"{b}/schedule/propose?start=2025-01-02&include_dated=true"))
    if prop["proposals"]:
        ok(client.post(f"{b}/schedule/apply", json={"author": A, "proposals": prop["proposals"]}))
    rv = ok(client.get(f"{b}/reviewers"))
    if rv["proposals"]:
        ok(client.post(f"{b}/reviewers/apply", json={"author": A, "items": [{"task_id": p["task_id"], "reviewer_id": p["reviewer_id"]} for p in rv["proposals"]]}))
    return {"analysis": an, "schedule_feasible": prop["feasible"], "schedule_reasons": prop["reasons"][:3], "alloc_unresolved": len(alloc["unresolved"])}


@pytest.mark.parametrize("name", ["commercial", "services", "industrial"])
def test_independent_dossier(client: TestClient, org: str, imp: Importer, name: str) -> None:
    ds = DOSSIERS[name]()
    _aid, b, _jid = load(client, org, imp, ds)
    # 1. mapping exact sur les comptes du dossier
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    accts = {x["account"]: x for x in ok(client.get(f"{b}/mapping/accounts", params={"limit": 1000}))["items"]}
    wrong = {a: (x["cycle_key"], next(v for k, v in sorted(EXPECTED_CYCLE.items(), key=lambda kv: -len(kv[0])) if a.startswith(k)))
             for a, x in accts.items() if any(a.startswith(k) for k in EXPECTED_CYCLE)
             and x["cycle_key"] != next(v for k, v in sorted(EXPECTED_CYCLE.items(), key=lambda kv: -len(kv[0])) if a.startswith(k))}
    unrecognised = [a for a, x in accts.items() if x["mapping_status"] == "unrecognised"]
    res = run_planning(client, b, org)
    an = res["analysis"]
    det = detected(an)
    missed = sorted(k for k in ds.planted if k not in det)
    strong = sorted(d for d in det if d.split(":")[0] in {"duplicate_lines", "weekend_entries", "period_end", "sequence_gaps", "unbalanced_entries", "post_closing_reversals"})
    # 2. couverture par assertion et objectifs : aucune lacune
    cov = ok(client.get(f"{b}/coverage"))
    # 3. aucune conclusion non démontrée : signaux jamais au-delà de « anomalie potentielle », risques jamais validés d'office
    assert {s["level"] for s in an["signals"]} <= {"descriptive", "analytical", "unusual", "potential_anomaly"}
    risks = ok(client.get(f"{b}/risks"))["risks"]
    assert all(r["status"] != "validated" for r in risks)
    assert not any("fraude" in (r["fact"] or "").lower() for r in risks)
    # 4. validation, versions, exports
    v = ok(client.get(f"{b}/validation"))
    blockers = [(i["code"], i["message"][:80]) for i in v["issues"] if i["severity"] == "error"]
    pdf = client.get(f"{b}/report.pdf")
    xl = client.get(f"{b}/export.xlsx")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF" and xl.status_code == 200
    wb = openpyxl.load_workbook(BytesIO(xl.content))
    assert len(wb.sheetnames) == 13
    record(name, {"accounts": len(accts), "mapping_errors": wrong, "unrecognised": unrecognised, "planted": sorted(ds.planted),
                  "detected_planted": sorted(set(ds.planted) - set(missed)), "missed": missed, "signals": len(an["signals"]),
                  "strong_signals": strong, "unavailable": an["unavailable"], "all_signals": sorted(det), "objectives": cov["summary"]["objectives"], "coverage_totals": cov["totals"],
                  "tasks": cov["summary"]["tasks"], "schedule_feasible": res["schedule_feasible"], "schedule_reasons": res["schedule_reasons"],
                  "alloc_unresolved": res["alloc_unresolved"], "validation_blockers": blockers, "pdf_bytes": len(pdf.content),
                  "xlsx_bytes": len(xl.content)})
    assert not wrong and not unrecognised, (wrong, unrecognised)
    assert cov["totals"]["partial"] == 0


def test_dossier_4_revision_of_a_validated_mission(client: TestClient, org: str, imp: Importer) -> None:
    """Nouvelle balance, changement de périmètre, variation des seuils, nouveaux risques, indisponibilité et délai réduit,
    sur une mission VALIDÉE : rien n'est modifié sans révision justifiée ; les versions sont conservées et comparables."""
    ds = DOSSIERS["commercial"]()
    _aid, b, jid = load(client, org, imp, ds)
    res = run_planning(client, b, org)
    v0 = ok(client.get(f"{b}/validation"))
    assert v0["can_validate"], v0["counts"]
    ok(client.post(f"{b}/submit-review", json={"author": A}))
    v1 = ok(client.post(f"{b}/validate", json={"author": A, "note": "Version initiale validée (qualification)."}), 201)
    assert v1["number"] == 1 if "number" in v1 else True
    # une mission validée n'est modifiable que par une révision justifiée
    assert client.patch(f"{b}/cycles/taxes", json={"author": A, "status": "excluded", "justification": "Exclusion sans révision."}).status_code == 409
    ok(client.post(f"{b}/revise", json={"author": A, "note": "Nouvelle balance, périmètre et délai modifiés (qualification)."}))
    # nouvelle donnée comptable : journal complémentaire (ventes en forte hausse) => nouvelle version des données
    from datetime import date as _d

    for i, d in enumerate(("2024-11-04", "2024-11-12", "2024-12-09")):
        y, m_, d_ = (int(x) for x in d.split("-"))
        ds.add(f"VT-2024-{26 + i:04d}", _d(y, m_, d_), [("411000", 55_000_000), ("701000", -55_000_000)], "Facture complémentaire")
    staged, opts, rep = imp.run("journal", "j_rev.csv", ds.journal_csv(), mode="replace", replaces_batch_id=jid)  # type: ignore[arg-type]
    assert rep["can_commit"], rep
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    stale = ok(client.get(f"{b}/analysis"))["analysis"]
    assert stale["stale"] and any("données" in r for r in stale["stale_reasons"])  # jamais présentée comme à jour
    # périmètre : exclusion justifiée d'un cycle ; seuil : taux de signification divisé par deux
    ok(client.patch(f"{b}/cycles/taxes", json={"author": A, "status": "excluded", "justification": "Fiscalité traitée dans une mission distincte (qualification)."}))
    plan = {"benchmark": "manual", "benchmark_value": "600000000", "pct": "0.5", "justification": "Seuil abaissé après la révision (fictif).", "decided_by": A}
    ok(client.put(f"{b}/materiality", json={"author": A, "plan": plan}))
    again = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    cmp = ok(client.get(f"{b}/analysis/comparison"))
    assert cmp["available"] and (cmp["new"] or cmp["changed"] or cmp["disappeared"])  # nouveaux risques / variations identifiés
    assert cmp["causes"]["thresholds_changed"] or cmp["causes"]["data_changed"]
    # indisponibilité d'un associé + délai réduit : conflits signalés, jamais « rendus faisables »
    auds = {x["name"]: x["id"] for x in ok(client.get("/api/planning/auditors"))["auditors"]}
    rp = ok(client.get(f"{b}/impact/unavailability/replan", params={"auditor_id": auds["Awa"], "start": "2025-01-06", "end": "2025-01-31"}))
    assert rp["tasks"] and {t["action"] for t in rp["tasks"]} <= {"reassign", "shift", "impossible", "needs_authorization"}
    ok(client.put(f"{b}/header", json={"author": A, "deadline": "2025-01-20"}))
    prop = ok(client.post(f"{b}/schedule/propose?start=2025-01-02&include_dated=true"))
    assert prop["feasible"] is False and any("après l'échéance" in r for r in prop["reasons"])
    v = ok(client.get(f"{b}/validation"))
    assert not v["can_validate"]  # délai impossible ou décisions en attente : la nouvelle version ne se valide pas
    # la version 1 reste intacte et consultable ; l'historique est conservé
    vs = ok(client.get(f"{b}/versions"))["versions"]
    assert len(vs) == 1 and ok(client.get(f"{b}/versions/1"))["snapshot"]["header"]["settings"]
    ev = [e["action"] for e in ok(client.get(f"{b}/events"))["events"] if e["entity"] == "plan"]
    assert {"validate", "open_revision"} <= set(ev)
    record("revision", {"new_signals": len(cmp["new"]), "changed_signals": len(cmp["changed"]), "disappeared": len(cmp["disappeared"]),
                        "risks_to_review": len(cmp["risks_to_review"]), "tasks_to_review": len(cmp["tasks_to_review"]),
                        "replan_actions": sorted({t["action"] for t in rp["tasks"]}), "schedule_after_shortening": prop["reasons"][:2],
                        "blockers_after_changes": [(i["code"]) for i in v["issues"] if i["severity"] == "error"], "versions_kept": len(vs),
                        "alloc_unresolved_initial": res["alloc_unresolved"], "reanalysis_signals": len(again["signals"])})


def test_foreign_currency_lines_are_excluded_never_summed_and_signalled(client: TestClient, org: str, imp: Importer) -> None:
    """Restriction prise en charge : une mission = UNE devise. Les lignes dans une autre devise sont exclues (jamais
    additionnées à des XOF), et l'exclusion est signalée (analyse + validation), pas silencieuse."""
    ds = DOSSIERS["services"]()
    n1, n = ds.balances()
    load_any(imp, "trial_balance", "fx_n1.csv", bal_csv("2023-12", n1))
    load_any(imp, "trial_balance", "fx_n.csv", bal_csv("2024-12", n))
    csv = ds.journal_csv().decode().splitlines()
    eur = ["EUR-2024-0001,2024-06-10,411000,50000,,EUR,Facture en euros", "EUR-2024-0001,2024-06-10,706000,,50000,EUR,Facture en euros"]
    # (a) un fichier mélangeant deux devises est REFUSÉ à l'import (alerte bloquante), jamais additionné
    _s, _o, rep = imp.run("journal", "fx_mixed.csv", (NL.join([*csv, *eur]) + NL).encode())
    assert rep["can_commit"] is False and any(a_["kind"] == "mixed_currency" for a_ in rep["alerts"])
    # (b) journal ENTIÈREMENT en EUR dans une mission en XOF : exclu des analyses, exclusion signalée
    staged, opts, rep = imp.run("journal", "fx_eur.csv", (NL.join([csv[0], *eur]) + NL).encode())
    assert rep["can_commit"], rep
    assert imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True}).status_code == 200
    aid = mission(client, org, date_from="2024-01-01", date_to="2024-12-31", materiality="5000000")
    b = base(org, aid)
    ok(client.post(f"{b}/cycles/seed", json={"author": A}), 201)
    an = ok(client.post(f"{b}/analysis/run", json={"author": A}))["analysis"]
    note = next(u for u in an["unavailable"] if u["analysis"] == "devises")
    assert "XOF" in note["reason"] and "conversion" in note["reason"].lower()
    fx = ok(client.get(f"{b}/currency"))
    assert fx["amounts"]["EUR"]["journal_debit"].startswith("50000") and fx["entries"] == {"EUR": 2} and fx["affected"] and fx["decision"] is None
    v = ok(client.get(f"{b}/validation"))
    und = [i for i in v["issues"] if i["code"] == "foreign_currency_undecided"]
    assert und and und[0]["severity"] == "error" and "EUR" in und[0]["message"] and not v["can_validate"]  # décision requise
    assert client.post(f"{b}/currency-decision", json={"author": A, "note": "court"}).status_code == 422
    ok(client.post(f"{b}/currency-decision", json={"author": A, "note": "Facture en euros hors périmètre, traitée dans une mission distincte."}))
    codes = {i["code"]: i["severity"] for i in ok(client.get(f"{b}/validation"))["issues"]}
    assert codes.get("foreign_currency_excluded") == "info" and "foreign_currency_undecided" not in codes
    # les 50 000 EUR ne sont jamais ajoutés à des XOF : le repère « produits » ne les contient pas
    bm = ok(client.get(f"{b}/materiality"))["benchmarks"]["revenue"]
    assert bm["value"] is None or Decimal(bm["value"]) != Decimal(50_000)
    fxinfo = ok(client.get(f"{b}/mapping"))
    assert fxinfo["status"] == "completed"
