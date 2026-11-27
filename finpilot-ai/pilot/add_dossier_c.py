"""Ajoute le dossier C (bilan, classification explicite) à une base pilote existante, avec contrôles.
Usage : python pilot/add_dossier_c.py [--base http://127.0.0.1:8001] [--out pilot/out]"""

import argparse
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import journey  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://127.0.0.1:8001")
ap.add_argument("--out", default="pilot/out")
a = ap.parse_args()
rep = journey.Report()
with httpx.Client(base_url=a.base, timeout=120) as c:
    journey.dossier_c(journey.Api(c), rep, Path(a.out))
for ok, label in rep.checks:
    print("OK   " if ok else "ÉCHEC", label)
print(f"{sum(ok for ok, _ in rep.checks)}/{len(rep.checks)} contrôles réussis")
sys.exit(1 if rep.failed else 0)
