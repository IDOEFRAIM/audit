"""Mesure de performance du module de planification sur des journaux synthétiques de taille croissante.

Usage (WSL) : python -m tests.perf_planning 1000 10000 100000 [--no-cache]
Machine, conditions et résultats : voir docs/audit/PLANNING_SOFTWARE_EXCELLENCE_REPORT.md. Les mesures sont des temps
d'exécution API (TestClient, SQLite sur disque local) : pas des temps de navigateur. Aucun chiffre n'est extrapolé."""

import json
import os
import platform
import random
import resource
import sys
import tempfile
import time
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.main import create_app
from app.persistence.db import get_session, make_engine
from app.persistence.models import Base
from tests.conftest import Importer
from tests.planning_scenario import CHEF, Api

PAIRS = [("411000", "701000"), ("601000", "401000"), ("521000", "411000"), ("401000", "521000"), ("661000", "421000"),
         ("622000", "521000"), ("624000", "521000"), ("421000", "521000"), ("681000", "284100")]
LABEL = {"411000": "Clients", "701000": "Ventes", "601000": "Achats", "401000": "Fournisseurs", "521000": "Banque",
         "661000": "Salaires", "421000": "Personnel", "622000": "Loyers", "624000": "Transports",
         "284100": "Amortissements", "101000": "Capital"}


def build(n_lines: int, seed: int = 7) -> tuple[bytes, bytes, bytes]:
    rng = random.Random(seed)
    rows: list[str] = ["entry_id,entry_date,account_code,debit,credit,currency,description"]
    mov: dict[str, int] = {}
    for k in range(max(n_lines // 2, 1)):
        d, c = rng.choice(PAIRS)
        amt = rng.randint(10_000, 9_000_000)
        day = date(2024, 1, 1) + timedelta(days=rng.randint(0, 365))
        pid = f"P-2024-{k:07d}"
        rows.append(f"{pid},{day},{d},{amt},,XOF,Ecriture {k % 997}")
        rows.append(f"{pid},{day},{c},,{amt},XOF,Ecriture {k % 997}")
        mov[d] = mov.get(d, 0) + amt
        mov[c] = mov.get(c, 0) - amt
    if n_lines % 2:  # nombre exact de lignes demandé (test de la limite) : une ligne supplémentaire, volontairement isolée
        rows.append("P-2024-EXTRA,2024-06-30,411000,1000,,XOF,Ligne isolée (test de limite)")
    head = "Compte;Libellé;Débit ouverture;Crédit ouverture;Mouvement débit;Mouvement crédit;Solde débiteur;Solde créditeur;Période;Devise\n"

    def bal(period: str, factor: float) -> bytes:
        out = [head.rstrip("\n")]
        net = 0
        for a, v in sorted(mov.items()):
            v = int(v * factor)
            net += v
            out.append(f"{a};{LABEL.get(a, a)};0;0;0;0;{max(v, 0)};{max(-v, 0)};{period};XOF")
        out.append(f"101000;Capital;0;0;0;0;{max(-net, 0)};{max(net, 0)};{period};XOF")
        return ("\n".join(out) + "\n").encode()

    return "\n".join(rows).encode(), bal("2024-12", 1.0), bal("2023-12", 0.8)


class Timer:
    def __init__(self) -> None:
        self.rows: list[tuple[str, float]] = []

    def step(self, name: str, fn):  # type: ignore[no-untyped-def]
        t0 = time.perf_counter()
        r = fn()
        self.rows.append((name, time.perf_counter() - t0))
        return r


def run(n: int, tmp: Path) -> dict[str, object]:
    db = tmp / f"perf_{n}.db"
    eng = make_engine(f"sqlite:///{db.as_posix()}")
    Base.metadata.create_all(eng)
    settings = Settings(data_dir=tmp / f"data_{n}", max_upload_mb=2000)
    app = create_app()

    def _s() -> Iterator[Session]:
        with Session(eng, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[get_session] = _s
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)
    t = Timer()
    a = Api(client)
    jr, bn, bn1 = t.step("génération des données", lambda: build(n))
    org = client.post("/api/organizations", json={"name": f"Perf {n} (fictif)"}).json()["id"]
    client.patch(f"/api/organizations/{org}", json={"chart_of_accounts": "SYSCOHADA"})
    imp = Importer(client, org)
    status: dict[str, object] = {}
    for kind, name, content in (("trial_balance", "n1.csv", bn1), ("trial_balance", "n.csv", bn), ("journal", "j.csv", jr)):
        def _import(kind=kind, name=name, content=content):  # type: ignore[no-untyped-def]
            staged, opts, rep = imp.run(kind, name, content)
            if not rep.get("can_commit"):
                status[name] = f"refusé : {str(rep)[:120]}"
                return None
            r = imp.commit(staged["batch_id"], {**opts, "accept_invalid_rows": True})
            status[name] = r.status_code
            return r

        t.step(f"import {kind} ({name})", _import)
    if status.get("j.csv") != 200:
        return {"n": n, "status": status, "steps": t.rows, "error": "journal non importé"}
    aid = a.post(f"/api/organizations/{org}/audits", {"title": "Perf (fictif)", "date_from": "2024-01-01",
                                                      "date_to": "2024-12-31", "currency": "XOF", "materiality": "5000000",
                                                      "created_by": CHEF, "materiality_basis": "perf"}, expect=201)["id"]
    b = f"/api/organizations/{org}/audits/{aid}/plan"
    t.step("création du dossier + cycles", lambda: a.post(f"{b}/cycles/seed", {"author": CHEF}, expect=201))
    for k in ("sales", "purchases", "treasury", "payroll", "fixed_assets"):
        a.patch(f"{b}/cycles/{k}", {"author": CHEF, "status": "included"})
    t.step("mapping (1ʳᵉ lecture)", lambda: a.get(f"{b}/mapping"))
    t.step("mapping (2ᵉ lecture)", lambda: a.get(f"{b}/mapping"))
    t.step("synthèse de planification", lambda: a.get(b))
    t.step("validation globale", lambda: a.get(f"{b}/validation"))
    t.step("objectifs (génération)", lambda: a.post(f"{b}/objectives/generate", {"author": CHEF}, expect=201))
    t.step("analyse préliminaire (signaux)", lambda: a.post(f"{b}/analysis/run", {"author": CHEF}))
    run_ = t.step("assistant déterministe (propositions)", lambda: a.post(f"{b}/agent/run", {"author": CHEF}))
    t.step("travaux (génération)", lambda: a.post(f"{b}/tasks/generate", {"author": CHEF}, expect=201))
    t.step("matrice de couverture", lambda: a.get(f"{b}/coverage"))
    t.step("liste des travaux + contrôles", lambda: a.get(f"{b}/tasks"))
    t.step("export Excel", lambda: client.get(f"{b}/export.xlsx").content)
    t.step("export PDF", lambda: client.get(f"{b}/report.pdf").content)
    t.step("mapping (relecture)", lambda: a.get(f"{b}/mapping"))
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    return {"n": n, "status": status, "steps": t.rows, "peak_rss_mb": round(peak), "db_mb": round(db.stat().st_size / 1e6, 1),
            "signals": len(a.get(f"{b}/analysis")["analysis"]["signals"]), "proposals": len(run_["proposals"])}


def limit_check(n: int, tmp: Path) -> dict[str, object]:
    """Import SEUL d'un journal de n lignes : comportement à la limite documentée (200 000 lignes)."""
    eng = make_engine(f"sqlite:///{(tmp / f'lim_{n}.db').as_posix()}")
    Base.metadata.create_all(eng)
    settings = Settings(data_dir=tmp / f"datalim_{n}", max_upload_mb=2000)
    app = create_app()

    def _s() -> Iterator[Session]:
        with Session(eng, expire_on_commit=False) as s:
            yield s

    app.dependency_overrides[get_session] = _s
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)
    org = client.post("/api/organizations", json={"name": f"Limite {n} (fictif)"}).json()["id"]
    client.patch(f"/api/organizations/{org}", json={"chart_of_accounts": "SYSCOHADA"})
    jr, _, _ = build(n)
    t0 = time.perf_counter()
    try:
        staged, opts, rep = Importer(client, org).run("journal", "j.csv", jr)
    except AssertionError as exc:  # refus explicite à l'étape de dépôt (limite de lignes) : c'est le comportement attendu
        return {"n": n, "seconds": round(time.perf_counter() - t0, 1), "refused_at_upload": str(exc)[:200],
                "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)}
    out: dict[str, object] = {"n": n, "seconds": round(time.perf_counter() - t0, 1), "can_commit": rep.get("can_commit")}
    if not rep.get("can_commit"):
        out["refusal"] = str(rep.get("errors") or rep)[:300]
    else:
        r = Importer(client, org).commit(staged["batch_id"], {**opts, "accept_invalid_rows": True})
        out["commit_status"] = r.status_code
    out["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    return out


if __name__ == "__main__":
    from app.planning import cache

    if "--no-cache" in sys.argv:
        cache.enabled = False
    if "--limit" in sys.argv:
        with tempfile.TemporaryDirectory() as d:
            for n in [int(x) for x in sys.argv[1:] if x.isdigit()]:
                print(limit_check(n, Path(d)))
        sys.exit(0)
    if "--json" in sys.argv:  # une exécution = un processus (pic mémoire propre) ; une ligne JSON par exécution
        n0 = int(next(x for x in sys.argv[1:] if x.isdigit()))
        with tempfile.TemporaryDirectory() as d0:
            r0 = run(n0, Path(d0))
        print(json.dumps({"n": n0, "cache": cache.enabled, "peak_rss_mb": r0.get("peak_rss_mb"), "db_mb": r0.get("db_mb"),
                          "steps": {k: round(v, 3) for k, v in r0["steps"]}}))  # type: ignore[attr-defined]
        sys.exit(0)
    sizes = [int(x) for x in sys.argv[1:] if x.isdigit()] or [1000]
    print(f"Machine : {platform.platform()} ; CPU {os.cpu_count()} ; Python {platform.python_version()}")
    with tempfile.TemporaryDirectory() as d:
        for n in sizes:
            res = run(n, Path(d))
            print(f"\n== {n} lignes de journal ==  statut imports: {res['status']}  pic mémoire: {res.get('peak_rss_mb')} Mo  base: {res.get('db_mb')} Mo  cache: {'oui' if cache.enabled else 'non'}")
            for name, sec in res["steps"]:  # type: ignore[attr-defined]
                print(f"  {sec:8.2f} s  {name}")
