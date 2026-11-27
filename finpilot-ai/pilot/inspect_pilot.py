"""Aperçu rapide de la base pilote (lecture seule) : dossiers, versions, anomalies par règle."""

import argparse
import collections

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://127.0.0.1:8001")
a = ap.parse_args()
with httpx.Client(base_url=a.base + "/api", timeout=30) as c:
    for o in c.get("/organizations").json():
        d = c.get(f"/organizations/{o['id']}/dossier").json()
        v = d["current_version"]
        print(f"{o['name']} ({o['id'][:8]}) — version V{v['number'] if v else '-'} — {len(d['imports'])} imports")
        an = c.get(f"/organizations/{o['id']}/anomalies").json()
        for rule, n in collections.Counter(x["rule"] for x in an).items():
            print(f"   anomalie {rule}: {n}")
        for x in an[:3]:
            print(f"   - {x['severity']}: {x['description']}")
