"""Parcours complet du pilote, rejouable sur un serveur (base pilote) ou dans les tests (TestClient).

Création du dossier -> import -> validation -> analyse -> investigation -> commentaire -> finalisation
-> export PDF, avec comparaison aux résultats attendus de fixtures/pilot/expected.json (calculés
indépendamment du moteur). Aucun appel LLM : tout est déterministe.

Usage (serveur pilote lancé) :
    python pilot/journey.py --base http://127.0.0.1:8001 --out pilot/out
"""

import argparse
import json
import sys
from dataclasses import dataclass, field
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures"
EXPECTED = json.loads((FIX / "pilot" / "expected.json").read_text(encoding="utf-8"))
TOL = Decimal("0.0001")


@dataclass
class Report:
    checks: list[tuple[bool, str]] = field(default_factory=list)
    ids: dict[str, str] = field(default_factory=dict)

    def check(self, ok: bool, label: str) -> None:
        self.checks.append((bool(ok), label))

    @property
    def failed(self) -> list[str]:
        return [label for ok, label in self.checks if not ok]


def dec(v: Any) -> Decimal:
    return Decimal(str(v))


def close(a: Any, b: Any) -> bool:
    return abs(dec(a) - dec(b)) <= TOL


class Api:
    def __init__(self, client: Any) -> None:
        self.c = client

    def call(self, method: str, path: str, **kw: Any) -> Any:
        r = self.c.request(method, "/api" + path, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path} -> {r.status_code} {r.text[:300]}")
        return r

    def j(self, method: str, path: str, **kw: Any) -> Any:
        return self.call(method, path, **kw).json()


def create_dossier(api: Api, name: str, company: str) -> str:
    o = api.j("POST", "/organizations", json={"name": name, "company_name": company})
    api.j("PATCH", f"/organizations/{o['id']}", json={"chart_of_accounts": "SYSCOHADA"})
    return str(o["id"])


def do_import(api: Api, org: str, path: Path, rep: Report, label: str, **extra: Any) -> dict[str, Any]:
    st = api.j("POST", f"/organizations/{org}/imports", data={"kind": "journal"},
               files={"file": (path.name, path.read_bytes())})
    opts = {"mapping": st["suggested_mapping"], **extra}
    val = api.j("POST", f"/organizations/{org}/imports/{st['batch_id']}/validate", json=opts)
    rep.check(val["can_commit"], f"{label} : validation sans erreur bloquante")
    res = api.j("POST", f"/organizations/{org}/imports/{st['batch_id']}/commit",
                json={**opts, "accept_invalid_rows": True})
    return {"batch_id": st["batch_id"], "validation": val, **res}


def investigate(api: Api, org: str, aggregate: str, a: str, b: str) -> dict[str, Any]:
    return api.j("POST", f"/organizations/{org}/investigations",  # type: ignore[no-any-return]
                 json={"aggregate": aggregate, "period_a": a, "period_b": b})


def finalize_report(api: Api, org: str, runs: list[str], comment: str, rep: Report, label: str,
                    out: Path | None, stem: str) -> str:
    kinds = {r["id"]: r["kind"] for r in api.j("GET", f"/organizations/{org}/runs")}
    d = api.j("POST", f"/organizations/{org}/report-drafts", json={
        "investigation_run_ids": [r for r in runs if kinds.get(r) == "investigation"],
        "diagnostic_run_ids": [r for r in runs if kinds.get(r) == "diagnostic"]})
    d = api.j("PATCH", f"/organizations/{org}/report-drafts/{d['id']}", json={
        "expected_revision": d["revision"], "edits": {"summary": {"commentary": comment}},
        "add_free_sections": [{"title": "Contexte de la mission", "text": "Données fictives de démonstration."}]})
    prev = api.call("GET", f"/organizations/{org}/report-drafts/{d['id']}/preview.pdf").content
    rep.check(prev.startswith(b"%PDF"), f"{label} : aperçu PDF")
    f = api.j("POST", f"/organizations/{org}/report-drafts/{d['id']}/finalize",
              json={"expected_revision": d["revision"]})
    pdf = api.call("GET", f"/organizations/{org}/reports/{f['report_id']}/pdf").content
    rep.check(f["status"] == "finalized" and pdf.startswith(b"%PDF"), f"{label} : finalisation et PDF")
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{stem}.pdf").write_bytes(pdf)
    rep.ids[f"{stem}_pdf_text"] = pdf_text(pdf)
    return str(f["report_id"])


def pdf_text(pdf: bytes) -> str:
    from pypdf import PdfReader

    return "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)


def dossier_a(api: Api, rep: Report, out: Path | None, prefix: str = "[PILOTE] ") -> str:
    exp = EXPECTED["dossier_A"]
    org = create_dossier(api, prefix + exp["name"], "Boutique Soleil SARL (fictif)")
    do_import(api, org, FIX / "evaluation" / "journal_2024-01.csv", rep, "A janvier")
    feb = do_import(api, org, FIX / "evaluation" / "journal_2024-02.csv", rep, "A février")
    rep.check(feb["data_version"]["number"] == 2, "A : version V2 après deux imports")

    an = api.j("GET", f"/organizations/{org}/analysis")
    series = {p["period"]: p for p in an["series"]}
    for m, e in exp["after_import_jan_feb"].items():
        if m.startswith("2024"):
            rep.check(close(series[m]["revenue"], e["revenue"]) and close(series[m]["expenses"], e["expenses"])
                      and close(series[m]["result"], e["result"]), f"A analyse {m} = attendu indépendant")
    rep.check(bool(an.get("mapping_disclaimer")), "A : avertissement mapping SYSCOHADA non validé présent")
    treas = [m for m in an["metrics"] if m["code"] == "treasury"]
    rep.check(all(m["value"] is None for m in treas), "A : trésorerie = données insuffisantes (jamais 0)")

    ex = exp["after_import_jan_feb"]["expenses_change_jan_feb"]
    inv = investigate(api, org, "expenses", "2024-01", "2024-02")
    rep.check(close(inv["total_change"], ex["change"]) and close(inv["total_change_pct"], ex["change_pct"]),
              "A investigation charges = attendu indépendant")
    got = {c["account_code"]: c["delta"] for c in inv["contributions"]}
    rep.check(all(close(got.get(k, 0), v) for k, v in ex["contributions"].items()), "A contributions par compte")
    rep.check(inv["reconciliation"]["reconciled"], "A réconciliation exacte")
    rep.check(all(h["status"] == "non_demontree" for h in inv["hypotheses"]), "A hypothèses non démontrées")
    rep.ids["A_run_v2"] = inv["run_id"]

    corr = do_import(api, org, FIX / "evaluation" / "journal_2024-02_corrige.csv", rep, "A correction",
                     mode="correct", replaces_batch_id=feb["batch_id"], change_note="Facture A2 rectifiée")
    rep.check(corr["data_version"]["number"] == 3, "A : version V3 après correction")
    old = api.j("GET", f"/organizations/{org}/runs/{inv['run_id']}")
    rep.check(old["status"] == "obsolete", "A : ancienne investigation obsolète")
    new = api.j("POST", f"/organizations/{org}/runs/{inv['run_id']}/recompute")
    ex2 = exp["after_correction"]["expenses_change_jan_feb"]
    rep.check(new["status"] == "current" and close(new["result"]["total_change"], ex2["change"])
              and close(new["result"]["total_change_pct"], ex2["change_pct"]),
              "A recalcul = attendu indépendant après correction")
    finalize_report(api, org, [new["id"]], "Commentaire de démonstration : la hausse des charges est à vérifier.",
                    rep, "A rapport", out, "rapport_A_boutique_soleil")
    t = rep.ids["rapport_A_boutique_soleil_pdf_text"]
    rep.check("Données V3" in t and "Version finale" in t and "Commentaire rédigé par l'utilisateur" in t,
              "A PDF : version, finalisation, commentaire étiqueté")
    rep.check("Données insuffisantes" in t, "A PDF : « Données insuffisantes » affiché")
    rep.ids["A"] = org
    return org


def dossier_b(api: Api, rep: Report, out: Path | None, prefix: str = "[PILOTE] ") -> str:
    exp = EXPECTED["dossier_B"]
    org = create_dossier(api, prefix + exp["name"], "Atelier Lumière SA (fictif)")
    imp = do_import(api, org, FIX / "pilot" / "journal_atelier_lumiere.xlsx", rep, "B xlsx")
    rep.check(imp["data_version"]["number"] == 1, "B : version V1")
    an = api.j("GET", f"/organizations/{org}/analysis")
    series = {p["period"]: p for p in an["series"]}
    for m, e in exp["months"].items():
        rep.check(close(series[m]["revenue"], e["revenue"]) and close(series[m]["expenses"], e["expenses"]),
                  f"B analyse {m} = attendu indépendant")
    det = api.j("POST", f"/organizations/{org}/anomalies/detect")
    anomalies = api.j("GET", f"/organizations/{org}/anomalies")
    rep.check(len(anomalies) > 0, f"B : anomalies détectées ({len(anomalies)}) — pièce déséquilibrée et/ou doublon")
    rules = {a["rule"] for a in anomalies}
    rep.check("entry_debit_equals_credit" in rules, "B : pièce ERR1 déséquilibrée détectée")
    rep.check("identical_lines" in rules, "B : doublon DUP détecté")
    rep.ids["B_anomaly_rules"] = ",".join(sorted(rules))
    rep.ids["B_detect"] = json.dumps(det)

    ex = exp["expenses_change_jan_feb"]
    inv1 = investigate(api, org, "expenses", "2024-01", "2024-02")
    rep.check(close(inv1["total_change"], ex["change"]), "B investigation janv→févr = attendu indépendant")
    got = {c["account_code"]: c["delta"] for c in inv1["contributions"]}
    rep.check(all(close(got.get(k, 0), v) for k, v in ex["contributions"].items()), "B contributions janv→févr")
    states = {d["period"]: d["state"] for d in inv1["diagnostics"]}
    rep.check(states.get("2024-02") == "incomplete", "B : février signalé « incomplet » (pièce déséquilibrée)")

    ex2 = exp["expenses_change_feb_mar"]
    inv2 = investigate(api, org, "expenses", "2024-02", "2024-03")
    rep.check(close(inv2["total_change"], ex2["change"]), "B investigation févr→mars = attendu indépendant")
    sal = [c for c in inv2["contributions"] if c["account_code"] == "661000"]
    rep.check(bool(sal) and sal[0]["scope"] == "only_a" and close(sal[0]["delta"], "-1200000"),
              "B : salaires absents en mars signalés (pas confondus avec un zéro)")
    dg = api.j("POST", f"/organizations/{org}/diagnostics", json={})
    rd = {r["period"]: r for r in dg["readings"]}
    rep.check(all(close(rd[m]["revenue"], e["revenue"]) and close(rd[m]["expenses"], e["expenses"])
                  for m, e in exp["months"].items()), "B diagnostic : lectures = attendus indépendants")
    s1 = next(s for s in dg["steps"] if (s["period_a"], s["period_b"]) == ("2024-01", "2024-02"))
    want = dec(exp["months"]["2024-02"]["result"]) - dec(exp["months"]["2024-01"]["result"])
    rep.check(s1["reconciliation"]["reconciled"] and close(s1["reconciliation"]["total_change"], want),
              "B diagnostic : variation du résultat réconciliée = attendu indépendant")
    dims = {d["key"]: d["status"] for d in dg["dimensions"]}
    rep.check(dims["quality"] == "watch" and dims["liquidity"] == "not_evaluated",
              "B diagnostic : qualité « à surveiller », liquidité « non évaluée »")
    rep.check("PARTIEL" in dg["global_statement"], "B diagnostic : aucun verdict global")
    inv_imp = investigate_impossible(api, org)
    rep.check(inv_imp["status"] == "impossible", "B : période inexistante = impossible, pas de zéro")
    finalize_report(api, org, [dg["run_id"], inv1["run_id"], inv2["run_id"]],
                    "Commentaire de démonstration : pièce ERR1 à corriger auprès du client.",
                    rep, "B rapport", out, "rapport_B_atelier_lumiere")
    t = rep.ids["rapport_B_atelier_lumiere_pdf_text"]
    rep.check("Données V1" in t and "Investigation" in t and "Diagnostic de performance" in t,
              "B PDF : version, diagnostic et investigations")
    rep.ids["B"] = org
    return org


def investigate_impossible(api: Api, org: str) -> dict[str, Any]:
    r = api.j("POST", f"/organizations/{org}/investigations",
              json={"aggregate": "expenses", "period_a": "2024-01", "period_b": "2024-09"})
    return r  # type: ignore[no-any-return]


def do_import_balance(api: Api, org: str, path: Path, rep: Report, label: str) -> dict[str, Any]:
    st = api.j("POST", f"/organizations/{org}/imports", data={"kind": "trial_balance"},
               files={"file": (path.name, path.read_bytes())})
    opts = {"mapping": st["suggested_mapping"]}
    val = api.j("POST", f"/organizations/{org}/imports/{st['batch_id']}/validate", json=opts)
    rep.check(val["can_commit"], f"{label} : validation sans erreur bloquante")
    return api.j("POST", f"/organizations/{org}/imports/{st['batch_id']}/commit",  # type: ignore[no-any-return]
                 json={**opts, "accept_invalid_rows": True})


def dossier_c(api: Api, rep: Report, out: Path | None, prefix: str = "[PILOTE] ") -> str:
    exp = EXPECTED["dossier_C"]
    org = create_dossier(api, prefix + exp["name"], "Groupe Horizon SA (fictif)")
    for f in exp["files"]:
        do_import_balance(api, org, FIX / "pilot" / f, rep, f"C {f}")
    before = api.j("POST", f"/organizations/{org}/diagnostics", json={})
    keys = ("liquidity", "structure", "working_capital", "treasury")
    rep.check(all(d["status"] == "not_evaluated" for d in before["dimensions"] if d["key"] in keys)
              and before["balance"]["status"] == "not_provided",
              "C : sans classification déclarée, les dimensions de bilan sont « Non évalué » (rien d'inféré)")
    put = api.call("PUT", f"/organizations/{org}/classification", json=exp["classification"])
    rep.check(put.status_code == 200, "C : classification déclarée par l'utilisateur et enregistrée")
    dg = api.j("POST", f"/organizations/{org}/diagnostics", json={})
    for period, want in exp["indicators"].items():
        ind = {i["code"]: i for r in dg["balance"]["periods"] if r["period"] == period for i in r["indicators"]}
        ok = (close(ind["frng"]["value"], want["frng"]) and close(ind["bfr"]["value"], want["bfr"])
              and close(ind["net_treasury"]["value"], want["net_treasury"])
              and close(ind["current_ratio"]["value"], want["current_ratio"])
              and close(ind["quick_ratio"]["value"], want["quick_ratio"])
              and close(ind["cash_ratio"]["value"], want["cash_ratio"])
              and close(ind["autonomy"]["value"], want["autonomy_pct"])
              and close(ind["debt_to_equity"]["value"], want["debt_to_equity"]))
        rep.check(ok, f"C bilan {period} = attendus indépendants (FRNG, BFR, trésorerie, liquidité, autonomie, endettement)")
    rep.check(all(close(r["identity_gap"], 0) for r in dg["balance"]["periods"]),
              "C : rapprochement FRNG − BFR = trésorerie nette vérifié (écart nul) sur chaque période")
    st = {d["key"]: d["status"] for d in dg["dimensions"]}
    rep.check(all(st[k] == v for k, v in exp["expected_status"].items()) and st["solvency"] == "not_evaluated",
              "C : statuts attendus (dégradation sur les 4 dimensions de bilan ; solvabilité non évaluée)")
    finalize_report(api, org, [dg["run_id"]], "Commentaire de démonstration : situation de bilan à discuter.", rep,
                    "C rapport", out, "rapport_C_bilan")
    rep.check("Dimensions de bilan" in rep.ids["rapport_C_bilan_pdf_text"], "C PDF : dimensions de bilan présentes")
    rep.ids["C"] = org
    return org


def run_all(client: Any, out: Path | None = None, prefix: str = "[PILOTE] ") -> Report:
    api, rep = Api(client), Report()
    dossier_a(api, rep, out, prefix)
    dossier_b(api, rep, out, prefix)
    dossier_c(api, rep, out, prefix)
    return rep


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8001")
    ap.add_argument("--out", default=str(ROOT / "pilot" / "out"))
    a = ap.parse_args()
    import httpx

    with httpx.Client(base_url=a.base, timeout=120) as c:
        rep = run_all(c, Path(a.out))
        if not rep.failed:  # dossier vide pour la session : le comptable y fait lui-même les imports
            create_dossier(Api(c), "[SESSION] Dossier du comptable (fictif)", "Entreprise fictive")
    for ok, label in rep.checks:
        print(("OK   " if ok else "ÉCHEC"), label)
    print(f"\n{sum(ok for ok, _ in rep.checks)}/{len(rep.checks)} contrôles réussis ; PDF dans {a.out}")
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main())
