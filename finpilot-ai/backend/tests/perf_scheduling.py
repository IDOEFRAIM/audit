"""Évaluation du moteur de calendrier (heuristique de liste) sur des instances aléatoires REPRODUCTIBLES (graine fixe).

Mesure : validité (dépendances, une tâche à la fois par responsable) et écart de la durée totale (makespan, en jours
travaillés) à la meilleure borne inférieure connue max(chemin critique, charge totale / nombre de personnes).
Usage : python -m tests.perf_scheduling [n_tâches] [n_personnes] [graines...]. Résultats : voir le rapport."""

import random
import sys
import time
from datetime import date
from decimal import Decimal
from math import ceil

from app.planning import scheduler as sch


def instance(n: int, k: int, seed: int) -> tuple[list[sch.Item], dict[str, sch.Person]]:
    rng = random.Random(seed)
    people = {f"p{i}": sch.Person(f"p{i}", f"P{i}") for i in range(k)}
    items = []
    for i in range(n):
        deps = [f"t{j}" for j in rng.sample(range(i), min(i, rng.choice([0, 1, 1, 2, 3])))] if i else []
        items.append(sch.Item(f"t{i}", f"T{i}", hours=Decimal(rng.choice([8, 16, 24, 40, 56])), owner=f"p{rng.randrange(k)}", depends_on=deps))
    return items, people


def run(n: int, k: int, seed: int) -> dict[str, object]:
    cal = sch.Calendar()
    items, people = instance(n, k, seed)
    t0 = time.perf_counter()
    res = sch.propose_dates(items, cal, people, date(2024, 1, 1), None)
    dt = time.perf_counter() - t0
    props = {p["task_id"]: p for p in res["proposals"]}  # type: ignore[attr-defined]
    for it in items:  # validité
        p = props[it.id]
        s = date.fromisoformat(p["start"])
        for d in it.depends_on:
            assert date.fromisoformat(props[d]["end"]) < s, (it.id, d)
    for pid in people:
        iv = sorted((date.fromisoformat(props[i.id]["start"]), date.fromisoformat(props[i.id]["end"])) for i in items if i.owner == pid)
        assert all(a[1] < b[0] for a, b in zip(iv, iv[1:], strict=False)), pid
    first = min(date.fromisoformat(p["start"]) for p in props.values())
    last = max(date.fromisoformat(p["end"]) for p in props.values())
    makespan = len(sch.working_days(first, last, cal))
    cp = sch.critical_path(items, cal, people)["project_working_days"]
    # borne : charge de chaque personne (elle ne fait qu'une tâche à la fois) et chemin critique
    load = max(sum(ceil((i.hours or 0) / 8) for i in items if i.owner == pid) for pid in people)
    lb = max(int(cp), load)  # type: ignore[call-overload]
    return {"seed": seed, "makespan": makespan, "lower_bound": lb, "gap_pct": round((makespan - lb) / lb * 100, 1), "seconds": round(dt, 3)}


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    seeds = [int(x) for x in sys.argv[3:]] or list(range(1, 11))
    rows = [run(n, k, s) for s in seeds]
    for r in rows:
        print(r)
    gaps = [float(r["gap_pct"]) for r in rows]  # type: ignore[arg-type]
    print(f"n={n} personnes={k} : écart moyen {sum(gaps)/len(gaps):.1f} %, max {max(gaps):.1f} %")
