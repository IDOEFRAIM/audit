"""Parcours de qualification de la planification sur le dossier SYNTHÉTIQUE « Négoce Sahel Distribution (FICTIF) ».

Ce module n'est pas un test : il rejoue, par l'API réelle (les mêmes appels que l'interface), les étapes d'un chef de
mission. Il fonctionne avec un `TestClient` (base isolée) ou un `httpx.Client` sur un serveur de test. Il compte les
appels d'ÉCRITURE (« manipulations ») et mesure les durées pour le rapport de qualification.
"""

import json
import time
from pathlib import Path
from typing import Any

FIX = Path(__file__).resolve().parents[2] / "fixtures" / "planning"
CHEF = "Amadou Diallo (fictif)"  # responsable de mission


class Api:
    """Client minimal : compte les écritures, mesure les durées, lève sur erreur HTTP inattendue."""

    def __init__(self, client: Any) -> None:
        self.c = client
        self.writes = 0
        self.reads = 0
        self.log: list[tuple[str, str, int, float]] = []

    def _do(self, method: str, url: str, expect: int | tuple[int, ...] = (200, 201), **kw: Any) -> Any:
        t0 = time.perf_counter()
        r = getattr(self.c, method)(url, **kw)
        self.log.append((method.upper(), url, r.status_code, time.perf_counter() - t0))
        if method == "get":
            self.reads += 1
        else:
            self.writes += 1
        exp = (expect,) if isinstance(expect, int) else expect
        if r.status_code not in exp:
            raise AssertionError(f"{method.upper()} {url} -> {r.status_code} : {r.text[:1500]}")
        return r if r.headers.get("content-type", "").startswith("application/pdf") else r.json()

    def get(self, url: str, **kw: Any) -> Any:
        return self._do("get", url, **kw)

    def post(self, url: str, json: Any = None, **kw: Any) -> Any:
        return self._do("post", url, json=json if json is not None else {}, **kw)

    def patch(self, url: str, json: Any, **kw: Any) -> Any:
        return self._do("patch", url, json=json, **kw)

    def put(self, url: str, json: Any, **kw: Any) -> Any:
        return self._do("put", url, json=json, **kw)

    def refused(self, method: str, url: str, json: Any = None) -> Any:
        """Appel qui DOIT être refusé : retourne le message d'erreur."""
        r = getattr(self.c, method)(url, json=json if json is not None else {})
        assert r.status_code >= 400, f"{method} {url} aurait dû être refusé"
        return r.json()["error"]["message"]


def load_dataset(c: Any, org: str, imp: Any, with_n1: bool = True) -> dict[str, str]:
    """Importe balance N-1, balance N et journal (fichiers du jeu d'essai). Retourne les identifiants de lots."""
    ids: dict[str, str] = {}
    files = ([("trial_balance", "balance_n1_2023.csv", "n1")] if with_n1 else []) + [
        ("trial_balance", "balance_n_2024.csv", "n"),
        ("journal", "journal_2024.csv", "journal"),
    ]
    for kind, name, key in files:
        staged, opts, rep = imp.run(kind, name, (FIX / name).read_bytes())
        assert rep["can_commit"], (name, rep)
        r = imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True})
        assert r.status_code == 200, r.text
        ids[key] = staged["batch_id"]
    return ids


def create_mission(a: Api, org: str) -> str:
    a.post(
        f"/api/organizations/{org}/audits",
        {
            "title": "Audit des états financiers 2024 — Négoce Sahel Distribution (fictif)",
            "date_from": "2024-01-01",
            "date_to": "2024-12-31",
            "currency": "XOF",
            "materiality": "5000000",
            "created_by": CHEF,
            "materiality_basis": "Seuil provisoire avant planification (jeu d'essai fictif).",
        },
        expect=201,
    )
    return str(a.get(f"/api/organizations/{org}/audits")[0]["id"])


def step1_scope(a: Api, org: str, aid: str) -> dict[str, Any]:
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    a.put(
        f"{b}/header",
        {
            "author": CHEF,
            "reference": "NSD-2024-01",
            "responsible": CHEF,
            "deadline": "2025-04-30",
            "settings": {"hours_per_day": "8", "holidays": ["2025-04-21"]},
        },
    )
    a.put(
        f"{b}/entity",
        {
            "author": CHEF,
            "profile": {
                "company_name": "Négoce Sahel Distribution SARL (fictive)",
                "sector": "Commerce de gros — produits de grande consommation",
                "legal_form": "SARL",
                "activity": "Négoce et distribution auprès de grossistes et de supermarchés",
                "size": "environ 20 salariés",
                "organisation": "Gérant, comptable, responsable des achats ; clôture sur tableur",
                "regions": "Zone fictive d'Afrique de l'Ouest",
                "accounting_system": "Logiciel local (non précisé)",
            },
        },
    )
    a.post(f"{b}/documents/auto", {"author": CHEF}, expect=201)
    a.post(f"{b}/cycles/seed", {"author": CHEF}, expect=201)
    scope = a.get(f"{b}/scope")
    return scope


def step1_cycles(a: Api, org: str, aid: str, include: list[str]) -> None:
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    for k in include:
        a.patch(f"{b}/cycles/{k}", {"author": CHEF, "status": "included"})
    a.patch(
        f"{b}/cycles/provisions",
        {
            "author": CHEF,
            "status": "excluded",
            "justification": "Aucun compte de provisions (19x) dans la balance ; aucun litige connu à ce stade (à confirmer par la direction).",
        },
    )


def step2_objectives(a: Api, org: str, aid: str) -> dict[str, Any]:
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    a.post(f"{b}/objectives/generate", {"author": CHEF}, expect=201)
    objs = a.get(f"{b}/objectives")["objectives"]
    by = {o["template_key"]: o for o in objs if o["template_key"]}
    a.patch(
        f"{b}/objectives/{by['sal_cutoff']['id']}",
        {
            "author": CHEF,
            "justification": "Ventes de fin d'exercice : trois factures de fin décembre annulées en janvier.",
            "priority": "high",
        },
    )
    a.post(
        f"{b}/objectives",
        {
            "author": CHEF,
            "title": "Examiner les avoirs de janvier liés aux ventes de décembre",
            "cycle_key": "sales",
            "assertions": ["occurrence", "cutoff"],
            "priority": "high",
            "justification": "Contre-passations observées après la clôture.",
        },
        expect=201,
    )
    for k, o in by.items():
        if k in {"fa_existence", "fa_rights"}:
            continue
        if o["status"] != "validated":
            a.post(f"{b}/objectives/{o['id']}/decision", {"author": CHEF, "status": "validated"})
    a.post(
        f"{b}/objectives/{by['fa_rights']['id']}/decision",
        {
            "author": CHEF,
            "status": "rejected",
            "comment": "Droits de propriété non pertinents : un seul camion acquis, facture disponible.",
        },
    )
    return a.get(f"{b}/objectives")


def step3_materiality_and_risks(a: Api, org: str, aid: str) -> dict[str, Any]:
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    a.put(
        f"{b}/materiality",
        {
            "author": CHEF,
            "plan": {
                "benchmark": "revenue",
                "pct": "0.5",
                "justification": "Produits retenus : résultat faible et volatil ; 0,5 % (repère de pratique, jugement du responsable).",
                "decided_by": CHEF,
            },
        },
    )
    an = a.post(f"{b}/analysis/run", {"author": CHEF})["analysis"]
    run = a.post(f"{b}/agent/run", {"author": CHEF})
    return {"analysis": an, "agent": run}


def accept_risks(a: Api, org: str, aid: str, run: dict[str, Any]) -> dict[str, Any]:
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    prop = next(p for p in run["proposals"] if p["kind"] == "risks")
    items = prop["payload"]["items"]
    keep = [
        i
        for i in items
        if i["cycle_key"] in {"sales", "purchases", "treasury", "fixed_assets"} or i["cycle_key"] is None
    ]
    res = a.post(
        f"{b}/proposals/{prop['id']}/decision",
        {
            "author": CHEF,
            "action": "modify",
            "edits": {"items": keep},
            "note": "Sélection des risques retenus par le responsable.",
        },
    )
    return {"kept": len(keep), "dropped": len(items) - len(keep), "result": res}


def assess_risks(a: Api, org: str, aid: str) -> list[dict[str, Any]]:
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    rows = a.get(f"{b}/risks")["risks"]
    for r in rows:
        lvl = "high" if (r["cycle_key"] == "sales" or "Écritures" in r["title"]) else "moderate"
        a.patch(
            f"{b}/risks/{r['id']}",
            {
                "author": CHEF,
                "inherent_level": lvl,
                "rationale": f"Évaluation provisoire du responsable (jeu d'essai) : {r['fact'] or r['title']}"[
                    :300
                ],
                "detection_level": "low" if lvl == "high" else "moderate",
            },
        )
        a.post(f"{b}/risks/{r['id']}/decision", {"author": CHEF, "status": "validated"})
    rows = a.get(f"{b}/risks")["risks"]
    top = next(r for r in rows if r["cycle_key"] == "sales" and r["inherent_level"] == "high")
    a.post(
        f"{b}/risks/{top['id']}/significant",
        {
            "author": CHEF,
            "significant": True,
            "justification": "Jugement du responsable : produits de fin d'exercice annulés en janvier.",
        },
    )
    return a.get(f"{b}/risks")["risks"]


def step4_tasks(a: Api, org: str, aid: str) -> dict[str, Any]:
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    res = a.post(f"{b}/tasks/generate", {"author": CHEF}, expect=201)
    a.post(  # tâche personnalisée du responsable : doit survivre à toute régénération
        f"{b}/tasks",
        {
            "author": CHEF,
            "title": "Entretien avec le gérant sur les ventes de décembre",
            "hours": "4",
            "cycle_keys": ["sales"],
            "priority": "high",
            "review_required": False,
            "step": "knowledge",
            "work_type": "interviews",
        },
        expect=201,
    )
    return res


def step5_team(a: Api, org: str, aid: str) -> dict[str, str]:
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    ids: dict[str, str] = {}
    for p in json.loads((FIX / "equipe_fictive.json").read_text(encoding="utf-8")):
        body = {k: p[k] for k in ("name", "function", "experience", "skills") if k in p}
        if "hours_per_day" in p:
            body["hours_per_day"] = p["hours_per_day"]
        aud = a.post("/api/planning/auditors", body, expect=201)
        if p["unavailability"]:
            a.patch(f"/api/planning/auditors/{aud['id']}", {"unavailability": p["unavailability"]})
        m = a.post(f"{b}/team", {"author": CHEF, "auditor_id": aud["id"], "role": p["role"]}, expect=201)
        a.post(
            f"{b}/team/{m['id']}/independence",
            {"by": p["name"], "note": "Déclaration fictive (jeu d'essai)."},
        )
        first = p["name"].split()[0]
        ids[first] = aud["id"]
        ids["m_" + first] = m["id"]
    return ids


TEAM_CYCLES = {
    "Fatou": ["sales", "inventory", "fixed_assets"],
    "Koffi": ["purchases", "treasury"],
    "Aïcha": ["payroll", "taxes", "equity", "debt"],
    "Amadou": [],
}


def step5_assign(
    a: Api, org: str, aid: str, ids: dict[str, str], start: str = "2025-02-03"
) -> dict[str, Any]:
    """Attribue les cycles aux intervenants, les tâches (proposition du moteur puis ajustements), les réviseurs,
    puis construit le calendrier. Retourne les constats pour le rapport."""
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    for first, cycles in TEAM_CYCLES.items():
        if cycles:
            a.patch(
                f"{b}/team/{ids['m_' + first]}",
                {"author": CHEF, "cycle_keys": [c for c in cycles if c != "inventory"]},
            )
    alloc = a.get(f"{b}/allocation")
    if alloc["proposals"]:  # une seule action pour toutes les attributions proposées
        a.post(f"{b}/allocation/apply", {"author": CHEF, "items": [
            {"task_id": p["task_id"], "owner_id": p["owner_id"]} for p in alloc["proposals"]]})
    # travaux que la règle d'expérience minimale ne permet pas d'attribuer automatiquement : décision manuelle du chef
    for u in alloc["unresolved"]:
        a.post(f"{b}/tasks/{u['task_id']}/assign", {"author": CHEF, "owner_id": ids["Fatou"]})
    prop = a.post(f"{b}/schedule/propose?start={start}")
    applied = a.post(f"{b}/schedule/apply", {"author": CHEF, "proposals": prop["proposals"]}) if prop["proposals"] else None
    revs = a.get(f"{b}/reviewers")  # réviseurs proposés une fois les dates connues
    if revs["proposals"]:
        a.post(f"{b}/reviewers/apply", {"author": CHEF, "items": [
            {"task_id": p["task_id"], "reviewer_id": p["reviewer_id"]} for p in revs["proposals"]]})
    return {"allocation": alloc, "reviewers": revs, "schedule": prop, "applied": applied, "check": a.get(f"{b}/schedule/check")}


A_INCLUDED = [
    "sales",
    "purchases",
    "treasury",
    "fixed_assets",
    "payroll",
    "equity",
    "debt",
    "taxes",
    "other_third",
    "financial",
    "other_pl",
    "closing",
]


def scenario_a(client: Any, org: str, imp: Any, finalize: bool = True) -> dict[str, Any]:
    """Scénario A : mission complète, de la création à la validation. Retourne le contexte et les mesures."""
    a = Api(client)
    t0 = time.perf_counter()
    trace: list[tuple[str, dict[str, int]]] = []
    load_dataset(client, org, imp)
    aid = create_mission(a, org)
    b = f"/api/organizations/{org}/audits/{aid}/plan"

    def mark(step: str) -> None:
        trace.append((step, a.get(f"{b}/validation")["counts"]))

    scope = step1_scope(a, org, aid)
    step1_cycles(a, org, aid, A_INCLUDED)
    mark("1. périmètre")
    objs = step2_objectives(a, org, aid)
    mark("2. objectifs")
    r3 = step3_materiality_and_risks(a, org, aid)
    acc = accept_risks(a, org, aid, r3["agent"])
    risks = assess_risks(a, org, aid)
    mark("3. risques")
    tasks = step4_tasks(a, org, aid)
    mark("4. travaux")
    ids = step5_team(a, org, aid)
    st5 = step5_assign(a, org, aid, ids)
    mark("5. équipe et calendrier")
    ctx: dict[str, Any] = {
        "a": a,
        "aid": aid,
        "b": b,
        "scope": scope,
        "objectives": objs,
        "r3": r3,
        "accepted": acc,
        "risks": risks,
        "tasks": tasks,
        "ids": ids,
        "st5": st5,
        "trace": trace,
    }
    if finalize:
        pdf_letter = (FIX / "lettre_de_mission_fictive.pdf").read_bytes()
        up = client.post(
            f"/api/organizations/{org}/documents",
            data={"doc_type": "other", "uploaded_by": CHEF},
            files={"file": ("lettre_de_mission_fictive.pdf", pdf_letter, "application/pdf")},
        )
        a.writes += 1
        assert up.status_code == 201, up.text
        a.post(
            f"{b}/documents",
            {
                "author": CHEF,
                "kind": "engagement_letter",
                "name": "Lettre de mission (fictive)",
                "doc_date": "2024-11-15",
                "source": "client (fictif)",
                "document_id": up.json()["id"],
            },
            expect=201,
        )
        ctx["submit"] = a.post(f"{b}/submit-review", {"author": CHEF})
        ctx["validated"] = a.post(
            f"{b}/validate", {"author": CHEF, "note": "Planification validée (jeu d'essai)."}, expect=201
        )
        mark("6. validée")
    ctx["seconds"] = time.perf_counter() - t0
    return ctx
