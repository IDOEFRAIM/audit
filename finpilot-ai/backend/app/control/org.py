"""Resolution DETERMINISTE des responsabilites effectives (LOT D) a partir de l'organisation de l'etape II.

Aucun referentiel organisationnel n'est cree : acteurs (`kn_actor`), responsabilites (`kn_responsibility`), activites cartographiees
(`kn_process.nodes`) et delegations structurees (`ic_auth_delegation`) sont LUS. Une meme responsabilite obtenue par plusieurs voies
(directe, fonction, fonctions simultanees, partage, delegation, activite) n'apparait QU'UNE fois, avec TOUTES ses voies de provenance.
Une responsabilite prevue par une procedure n'est pas confondue avec une responsabilite effectivement exercee (base prevue / declaree /
observee conservee). Aucune classification de texte libre : une activite sans nature reste « non classee »."""

from collections import defaultdict
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.knowledge import reference as ref
from app.persistence.knowledge_models import KnActor, KnProcess, KnResponsibility
from app.persistence.lotd_models import IcAuthDelegation
from app.persistence.lote_models import IcItAccount
from app.persistence.models import AuditEngagement
from app.planning import common as cm

NATURES = ref.RESPONSIBILITY_CATEGORIES
BASIS_RANK = {"planned": 0, "declared": 1, "observed": 2}
ROUTE_LABELS = {
    "direct": "Directe",
    "function": "Par une fonction",
    "shared": "Responsabilité partagée",
    "delegation": "Par délégation",
    "temporary": "Affectation temporaire",
    "activity": "Participation à une activité cartographiée",
    "it_access": "Droit informatique (signification métier confirmée)",
}


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def _norm(text: str | None) -> str:
    return cm.fold(text)


def functions_of(person: KnActor, actors: dict[str, KnActor]) -> list[str]:
    """Fonctions d'une personne : liens declares des deux cotes (personne -> fonctions, fonction -> titulaires), sans doublon."""
    ids = [f for f in (person.function_ids or []) if f in actors]
    for a in actors.values():
        if a.kind != "person" and person.id in (a.holder_ids or []) and a.id not in ids:
            ids.append(a.id)
    return ids


def holders_of(func: KnActor, actors: dict[str, KnActor]) -> list[str]:
    """Titulaires d'une fonction : liens declares des deux cotes."""
    ids = [h for h in (func.holder_ids or []) if h in actors]
    for a in actors.values():
        if a.kind == "person" and func.id in (a.function_ids or []) and a.id not in ids:
            ids.append(a.id)
    return ids


def _grants(session: Session, e: AuditEngagement) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Responsabilites BRUTES (avant heritage) et indicateurs d'information a completer."""
    actors = {a.id: a for a in session.scalars(select(KnActor).where(KnActor.engagement_id == e.id, KnActor.removed_at.is_(None)))}
    grants: list[dict[str, Any]] = []
    info: dict[str, Any] = {"without_actor": [], "unclassified": [], "no_process": 0}
    for r in session.scalars(select(KnResponsibility).where(KnResponsibility.engagement_id == e.id, KnResponsibility.removed_at.is_(None))):
        if r.actor_id not in actors:
            info["without_actor"].append({"kind": "responsibility", "id": r.id, "activity": r.activity})
            continue
        holders = [(r.actor_id, "delegation" if r.delegated_from_id else ("temporary" if (r.valid_from or r.valid_to) else "direct"))]
        holders += [(s, "shared") for s in (r.shared_with or []) if s in actors]
        for hid, rtype in holders:
            grants.append(
                {"holder": hid, "nature": r.category, "process_id": r.process_id, "node_id": r.node_id, "cycle_key": r.cycle_key, "activity": r.activity, "basis": r.basis,
                 "from": r.valid_from, "to": r.valid_to, "route": {"type": rtype, "source": {"kind": "responsibility", "id": r.id}, "delegated_from_id": r.delegated_from_id},
                 "sources": r.sources or [], "evidence_ids": r.evidence_ids or [], "unconfirmed": False}
            )  # fmt: skip
        if not r.process_id:
            info["no_process"] += 1
    for p in session.scalars(select(KnProcess).where(KnProcess.engagement_id == e.id, KnProcess.removed_at.is_(None))):
        lane_actor = {ln["id"]: ln.get("actor_id") for ln in p.lanes or []}
        for n in p.nodes or []:
            if n.get("kind", "activity") != "activity":
                continue
            cat, aid = n.get("category"), n.get("actor_id") or lane_actor.get(n.get("lane_id") or "")
            if not cat:
                info["unclassified"].append({"kind": "node", "process_id": p.id, "node_id": n["id"], "activity": n.get("label")})
                continue
            if cat not in NATURES:
                info["unclassified"].append({"kind": "node", "process_id": p.id, "node_id": n["id"], "activity": n.get("label"), "category": cat})
                continue
            if not aid or aid not in actors:
                info["without_actor"].append({"kind": "node", "process_id": p.id, "node_id": n["id"], "activity": n.get("label")})
                continue
            status = n.get("status", "declared")
            grants.append(
                {"holder": aid, "nature": cat, "process_id": p.id, "node_id": n["id"], "cycle_key": p.cycle_key, "activity": n.get("label") or "", "basis": {"observed": "observed", "planned": "planned"}.get(status, "declared"),
                 "from": None, "to": None, "route": {"type": "activity", "source": {"kind": "process", "id": p.id, "ref": n["id"]}, "delegated_from_id": None},
                 "sources": n.get("source_refs") or [], "evidence_ids": n.get("evidence_ids") or [],
                 "unconfirmed": bool(p.template_key and p.status != "validated" and status == "planned")}
            )  # fmt: skip
    for d in session.scalars(select(IcAuthDelegation).where(IcAuthDelegation.engagement_id == e.id, IcAuthDelegation.removed_at.is_(None), IcAuthDelegation.state == "structured")):
        if d.nature in NATURES and d.to_actor_id in actors:
            procs: list[str | None] = list(d.process_ids or []) or [None]
            for pid in procs:
                grants.append(
                    {"holder": d.to_actor_id, "nature": d.nature, "process_id": pid, "node_id": None, "cycle_key": None, "activity": d.power or d.scope or "Délégation", "basis": d.basis if d.basis in BASIS_RANK else "declared",
                     "from": d.valid_from, "to": d.valid_to, "route": {"type": "delegation", "source": {"kind": "auth_delegation", "id": d.id}, "delegated_from_id": d.from_actor_id},
                     "sources": [], "evidence_ids": d.evidence_ids or [], "unconfirmed": False}
                )  # fmt: skip
    # LOT E : droits informatiques dont la SIGNIFICATION METIER est confirmee par l'auditeur (un droit technique ne prouve pas son usage)
    for acc in session.scalars(select(IcItAccount).where(IcItAccount.engagement_id == e.id, IcItAccount.removed_at.is_(None))):
        if acc.person_id not in actors:
            continue
        for m in acc.business_meaning or []:
            if m.get("nature") not in NATURES:
                continue
            basis = "observed" if acc.verification in {"observed", "verified"} and acc.rights_observed else "declared"
            grants.append(
                {"holder": acc.person_id, "nature": m["nature"], "process_id": m.get("process_id"), "node_id": None, "cycle_key": None, "activity": f"Droit informatique : {acc.profile or acc.account_ref}", "basis": basis,
                 "from": acc.granted_on, "to": acc.disabled_on, "route": {"type": "it_access", "source": {"kind": "it_account", "id": acc.id}, "delegated_from_id": None},
                 "sources": [], "evidence_ids": acc.evidence_ids or [], "unconfirmed": False}
            )  # fmt: skip
    return grants, {"actors": actors, **info}


def effective(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Responsabilites effectives par SUJET (personne, ou fonction sans titulaire), dedupliquees, avec toutes leurs voies."""
    grants, meta = _grants(session, e)
    actors: dict[str, KnActor] = meta["actors"]
    # acteur titulaire d'une responsabilite -> sujets
    subjects: dict[str, dict[tuple[Any, ...], dict[str, Any]]] = defaultdict(dict)

    def add(subject: str, g: dict[str, Any], via: str | None) -> None:
        act = g["node_id"] or _norm(g["activity"])
        key = (g["nature"], g["process_id"], act)
        cur = subjects[subject].get(key)
        route = {**g["route"], "via_actor_id": via, "via": actors[via].name if via and via in actors else None, "type_label": ROUTE_LABELS.get(g["route"]["type"], g["route"]["type"])}
        period = (g["from"], g["to"])
        if cur is None:
            subjects[subject][key] = {
                "subject_id": subject, "nature": g["nature"], "nature_label": NATURES[g["nature"]], "process_id": g["process_id"], "node_id": g["node_id"], "cycle_key": g["cycle_key"],
                "activities": [g["activity"]], "bases": [g["basis"]], "periods": [period], "routes": [route], "sources": list(g["sources"]), "evidence_ids": list(g["evidence_ids"]),
                "unconfirmed": [g["unconfirmed"]],
            }  # fmt: skip
        else:
            if g["activity"] not in cur["activities"]:
                cur["activities"].append(g["activity"])
            cur["bases"].append(g["basis"])
            cur["periods"].append(period)
            if route not in cur["routes"]:
                cur["routes"].append(route)
            cur["sources"] += [s for s in g["sources"] if s not in cur["sources"]]
            cur["evidence_ids"] += [i for i in g["evidence_ids"] if i not in cur["evidence_ids"]]
            cur["unconfirmed"].append(g["unconfirmed"])
            cur["cycle_key"] = cur["cycle_key"] or g["cycle_key"]

    for g in grants:
        a = actors[g["holder"]]
        if a.kind == "person":
            add(a.id, g, None)
        else:
            hs = holders_of(a, actors)
            if hs:
                for h in hs:
                    add(h, g, a.id)
            else:
                add(a.id, g, None)  # fonction sans titulaire connu : le sujet reste la fonction
    out: dict[str, list[dict[str, Any]]] = {}
    for sid, rows in subjects.items():
        lst = []
        for r in rows.values():
            r["undated"] = any(p == (None, None) for p in r["periods"])
            r["basis"] = max(r["bases"], key=lambda b: BASIS_RANK.get(b, 0))
            r["planned_only"] = all(b == "planned" for b in r["bases"])
            r["template_unconfirmed"] = all(r["unconfirmed"]) and bool(r["unconfirmed"])
            r["id"] = f"{sid}:{r['nature']}:{r['process_id'] or '-'}:{r['node_id'] or _norm(r['activities'][0])}"
            lst.append(r)
        out[sid] = sorted(lst, key=lambda x: (x["nature"], x["process_id"] or "", x["id"]))
    homonyms: dict[tuple[str, str], list[str]] = defaultdict(list)
    for a in actors.values():
        homonyms[(a.kind, _norm(a.name))].append(a.id)
    dup = [v for v in homonyms.values() if len(v) > 1]
    return {"by_subject": out, "actors": actors, "without_actor": meta["without_actor"], "unclassified": meta["unclassified"], "no_process": meta["no_process"], "homonyms": dup}


# ------------------------------------------------------------------ chevauchements temporels
def _pair(pa: tuple[date | None, date | None], pb: tuple[date | None, date | None]) -> tuple[str, tuple[date, date] | None]:
    (af, at), (bf, bt) = pa, pb
    # disjonction PROUVEE : une borne connue de chaque cote suffit
    if at is not None and bf is not None and at < bf:
        return "disjoint", None
    if bt is not None and af is not None and bt < af:
        return "disjoint", None
    if af is not None and at is not None and bf is not None and bt is not None:
        lo, hi = max(af, bf), min(at, bt)
        return "overlap", (lo, hi)  # bornes inclusives : un jour commun suffit
    return "unknown", None


def overlap(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Etat de simultaneite de deux responsabilites : `overlap` (periode commune), `disjoint` (prouve) ou `unknown` (date manquante :
    aucune simultaneite ni absence de simultaneite n'est supposee)."""
    ranges: list[tuple[date, date]] = []
    unknown = False
    for pa in a["periods"]:
        for pb in b["periods"]:
            st, rg = _pair(pa, pb)
            if st == "overlap" and rg:
                ranges.append(rg)
            elif st == "unknown":
                unknown = True
    if ranges:
        lo, hi = min(r[0] for r in ranges), max(r[1] for r in ranges)
        return {"state": "overlap", "from": _iso(lo), "to": _iso(hi), "explanation": f"Périodes communes du {lo.isoformat()} au {hi.isoformat()} (bornes incluses)."}
    if unknown:
        return {"state": "unknown", "from": None, "to": None,
                "explanation": "Dates de début ou de fin manquantes : la simultanéité n'est ni établie ni écartée (incertitude temporelle ; aucune hypothèse n'est faite)."}  # fmt: skip
    return {"state": "disjoint", "from": None, "to": None, "explanation": "Périodes successives sans jour commun (disjonction établie par des dates connues)."}
