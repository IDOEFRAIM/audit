"""Qualification FICTIVE de l'etape III, LOT G (Atelier) : perimetre limite aux cycles portant des controles, appreciations limitees, validation du cycle par un second intervenant (declaratif), appreciation globale, rapport interne. PARCOURS PAR SCRIPT (API) ; la CLOTURE est ensuite realisee dans le navigateur. Refuse tout serveur hors demonstration. Usage (WSL) : python demo/seed_step3_lot_g_closure.py"""
import sys


import httpx
c = httpx.Client(base_url="http://127.0.0.1:8021", timeout=180)
if not c.get("/api/health").json().get("demo_mode"):
    sys.exit("REFUS : serveur non demonstration")
A, V = "Auditeur A (qualification G)", "Réviseur B (qualification G)"
org = next(o for o in c.get("/api/organizations").json() if "Atelier" in o["name"])["id"]
au = c.get(f"/api/organizations/{org}/audits").json(); au = au if isinstance(au, list) else au["items"]
b0 = f"/api/organizations/{org}/audits/{au[0]['id']}"
g = f"{b0}/control/lotg"
ctl = c.get(f"{b0}/control/controls").json()
cyc = sorted({k for x in ctl for k in x["cycle_keys"]})
print("cycles portant des contrôles :", cyc, [x["title"][:40] for x in ctl])
for s in c.get(f"{g}/scope").json():
    if s["cycle_key"] not in cyc and s["plan_status"] != "not_applicable" and s["plan_status"] != "excluded":
        r = c.patch(f"{b0}/plan/cycles/{s['cycle_key']}", json={"author": A, "status": "not_applicable", "justification": "Périmètre de la mission limité aux cycles portant des contrôles évalués (scénario de qualification fictif)."})
        assert r.status_code == 200, r.text
for k in cyc:
    r = c.put(f"{b0}/control/lotf/cycle-conclusions/{k}", json={"author": A, "result": "limited", "text": "Appréciation limitée : paramétrage de la GPAO inspectable seulement via le prestataire ; tests partiels (qualification fictive).", "open_points": "Obtenir l'accès au paramétrage."})
    assert r.status_code == 200, r.text
    c.post(f"{g}/cycles/{k}/submit", json={"author": A}).raise_for_status()
    d = c.get(f"{g}/cycles/{k}").json()
    keep = [{"label": p["label"], "note": "Réserve conservée : sera reprise à l'étape IV (qualification fictive)."} for p in d["reserves"]["pending_work"]] + [{"label": x, "note": "Source modifiée connue, conservée en réserve."} for x in d["reserves"]["pending_stale_sources"]]
    r = c.post(f"{g}/cycles/{k}/validate", json={"author": V, "note": "Dossier revu dans son état documenté ; aucune présomption d'efficacité.", "reserves": keep})
    print(k, r.status_code, r.json().get("state_label", r.text[:200]))
r = c.put(f"{g}/appraisal", json={"author": A, "scope_of_work": "Cycles portant des contrôles évalués.", "limitations": "Appréciation limitée : accès au paramétrage GPAO non obtenu ; aucune opinion d'audit.", "further_work": "Étape IV : à définir par l'auditeur."})
print("appraisal", r.status_code)
rep = c.post(f"{b0}/control/lotf/reports", json={"author": A, "level": "internal", "finding_ids": [], "cycle_keys": cyc}); print("report", rep.status_code)
rd = c.get(f"{g}/closure").json()["readiness"]
print("ready", rd["ready"], [x["label"] for x in rd["conditions"] if not x["ok"]])
