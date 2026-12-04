"""Rattachement des comptes aux cycles : classification et corrections manuelles.

Quatre états, jamais confondus :
- `auto`        : une seule règle (préfixe le plus long) désigne un cycle ;
- `custom`      : correction manuelle du professionnel (justifiée, historisée) ; elle PRIME sur la règle automatique
                  tant que son cycle existe dans la mission ;
- `to_confirm`  : rattachement incertain (deux cycles ont un préfixe de même longueur, ou le cycle d'une correction
                  n'existe plus) : un cycle provisoire est utilisé, mais le professionnel doit trancher ;
- `unrecognised`: aucune règle ne couvre le compte : jamais rattaché arbitrairement.

Les corrections sont rattachées au NUMÉRO de compte : elles survivent à une réimportation. Aucune décision (objectif,
risque, travail) n'est supprimée par une correction : l'analyse d'impact liste ce qui est à réexaminer.
"""

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailure
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import (
    PlanAccountOverride,
    PlanCycle,
    PlanEvent,
    PlanObjective,
    PlanRisk,
    PlanTask,
)
from app.planning import common as cm

STATUS_LABELS = {
    "auto": "Automatique",
    "custom": "Personnalisé",
    "to_confirm": "À confirmer",
    "unrecognised": "Non reconnu",
}


def overrides(session: Session, e: AuditEngagement) -> dict[str, PlanAccountOverride]:
    rows = session.scalars(select(PlanAccountOverride).where(PlanAccountOverride.engagement_id == e.id))
    return {r.account: r for r in rows}


def classify(code: str, rows: list[PlanCycle], ovr: dict[str, PlanAccountOverride]) -> dict[str, Any]:
    """Cycle, état et candidats d'UN compte (fonction pure, déterministe)."""
    keys = {c.key for c in rows}
    o = ovr.get(code)
    if o is not None and o.cycle_key in keys:
        if o.provisional:
            return {
                "cycle": o.cycle_key,
                "status": "to_confirm",
                "candidates": [o.cycle_key],
                "note": "Rattachement manuel provisoire : à confirmer.",
            }
        return {"cycle": o.cycle_key, "status": "custom", "candidates": [o.cycle_key]}
    best = 0
    cands: list[str] = []
    for c in rows:
        for p in c.prefixes:
            if code.startswith(p):
                if len(p) > best:
                    best, cands = len(p), [c.key]
                elif len(p) == best and c.key not in cands:
                    cands.append(c.key)
    if o is not None:  # correction orpheline : le cycle visé n'existe plus
        return {
            "cycle": cands[0] if cands else None,
            "status": "to_confirm",
            "candidates": cands,
            "note": f"La correction manuelle visait un cycle qui n'existe plus ({o.cycle_key}).",
        }
    if not cands:
        return {"cycle": None, "status": "unrecognised", "candidates": []}
    if len(cands) > 1:
        return {
            "cycle": cands[0],
            "status": "to_confirm",
            "candidates": cands,
            "note": "Plusieurs cycles ont un préfixe de même longueur pour ce compte.",
        }
    return {"cycle": cands[0], "status": "auto", "candidates": cands}


def signature(session: Session, e: AuditEngagement) -> str:
    """Empreinte du rattachement (corrections + préfixes des cycles) : change dès que le rattachement peut changer."""
    from app.planning import scope as sc

    parts = [f"{c.key}:{','.join(c.prefixes)}" for c in sc.cycles(session, e)]
    parts += [f"{a}>{o.cycle_key}" for a, o in sorted(overrides(session, e).items())]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


# ---------- consultation ----------


def list_accounts(
    session: Session,
    e: AuditEngagement,
    *,
    q: str | None = None,
    cycle: str | None = None,
    status: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> dict[str, Any]:
    """Comptes de la base d'analyse avec leur rattachement. Recherche par numéro ou libellé (sans accent ni casse)."""
    from app.planning import scope as sc

    m = sc.account_mapping(session, e)
    if m["status"] != "completed":
        return {"status": m["status"], "reason": m["reason"], "items": [], "total": 0, "counts": {}}
    labels = {c["key"]: c["label"] for c in m["cycles"]}
    ovr = overrides(session, e)
    items: list[dict[str, Any]] = []
    for c in m["cycles"]:
        for a in c["accounts"]:
            items.append(
                {**a, "cycle_key": c["key"], "cycle_label": c["label"], "mapping_status": a["mapping_status"]}
            )
    for u in m["unmapped"]:
        items.append({**u, "cycle_key": None, "cycle_label": None, "mapping_status": "unrecognised"})
    counts = {k: 0 for k in STATUS_LABELS}
    for it in items:
        counts[it["mapping_status"]] += 1
        o = ovr.get(it["account"])
        it["status_label"] = STATUS_LABELS[it["mapping_status"]]
        it["override"] = (
            None
            if o is None
            else {
                "cycle_key": o.cycle_key,
                "justification": o.justification,
                "by": o.created_by,
                "at": o.updated_at.isoformat(),
            }
        )
    needle = cm.fold(q) if q else ""
    sel = [
        it
        for it in items
        if (not needle or needle in cm.fold(it["account"]) or needle in cm.fold(it.get("label") or ""))
        and (not cycle or (it["cycle_key"] or "none") == cycle)
        and (not status or it["mapping_status"] == status)
    ]
    sel.sort(key=lambda it: it["account"])
    return {
        "status": "completed",
        "basis": m["basis"],
        "total": len(sel),
        "counts": counts,
        "cycles": labels,
        "items": sel[offset : offset + limit],
        "limit": limit,
        "offset": offset,
        "status_labels": STATUS_LABELS,
    }


def history(
    session: Session, e: AuditEngagement, account: str | None = None, limit: int = 200
) -> list[dict[str, Any]]:
    q = select(PlanEvent).where(PlanEvent.engagement_id == e.id, PlanEvent.entity == "mapping")
    if account:
        q = q.where(PlanEvent.entity_id == account)
    rows = session.scalars(q.order_by(PlanEvent.created_at.desc(), PlanEvent.id).limit(limit))
    return [
        {
            "id": r.id,
            "account": r.entity_id,
            "action": r.action,
            "old": r.old,
            "new": r.new,
            "author": r.author,
            "justification": r.justification,
            "at": r.created_at.isoformat(),
        }
        for r in rows
    ]


# ---------- corrections ----------


def _summary(m: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        c["key"]: {
            "label": c["label"],
            "status": c["status"],
            "accounts": {a["account"] for a in c["accounts"]},
            "weight_pct": c["weight_pct"],
            "important": c["financially_important"],
        }
        for c in m["cycles"]
    }


def impact(
    session: Session, e: AuditEngagement, before: dict[str, Any], after: dict[str, Any], moved: list[str]
) -> dict[str, Any]:
    """Conséquences d'un changement de rattachement : cycles modifiés, importance, et décisions à réexaminer."""
    b, a = _summary(before), _summary(after)
    cycles_out: list[dict[str, Any]] = []
    review: list[str] = []
    for key in sorted(set(b) | set(a)):
        cb, ca = b.get(key), a.get(key)
        if cb is None or ca is None or cb["accounts"] == ca["accounts"]:
            continue
        objs = list(
            session.scalars(
                select(PlanObjective).where(
                    PlanObjective.engagement_id == e.id, PlanObjective.cycle_key == key
                )
            )
        )
        risks = list(
            session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id, PlanRisk.cycle_key == key))
        )
        tasks = [
            t
            for t in session.scalars(select(PlanTask).where(PlanTask.engagement_id == e.id))
            if key in (t.cycle_keys or []) and t.status != "cancelled"
        ]
        row = {
            "cycle": key,
            "label": ca["label"],
            "status": ca["status"],
            "accounts_before": len(cb["accounts"]),
            "accounts_after": len(ca["accounts"]),
            "weight_before": cb["weight_pct"],
            "weight_after": ca["weight_pct"],
            "important_before": cb["important"],
            "important_after": ca["important"],
            "objectives": len(objs),
            "objectives_validated": sum(1 for o in objs if o.status == "validated"),
            "risks": len(risks),
            "tasks": len(tasks),
        }
        cycles_out.append(row)
        if cb["important"] != ca["important"]:
            word = "devient" if ca["important"] else "cesse d'être"
            review.append(
                f"Le cycle « {ca['label']} » {word} financièrement important : réexaminer son statut et ses objectifs."
            )
        if ca["status"] in {"excluded", "not_applicable"} and len(ca["accounts"]) > len(cb["accounts"]):
            review.append(
                f"Des comptes sont rattachés à un cycle {ca['status'].replace('_', ' ')} : « {ca['label']} »."
            )
        if row["objectives"] or row["risks"] or row["tasks"]:
            review.append(
                f"« {ca['label']} » : {row['objectives']} objectif(s), {row['risks']} risque(s) et {row['tasks']} travail(aux) "
                "existants sont conservés (aucune décision supprimée) ; à réexaminer après ce changement."
            )
    return {
        "moved_accounts": moved,
        "cycles": cycles_out,
        "review": review,
        "note": "Aucun objectif, risque ni travail n'a été supprimé ou modifié. L'analyse préliminaire doit être relancée.",
    }


def set_overrides(
    session: Session,
    e: AuditEngagement,
    accounts: list[str],
    cycle_key: str,
    justification: str,
    author: str,
    provisional: bool = False,
) -> dict[str, Any]:
    """Rattache un ou plusieurs comptes à un cycle (correction justifiée, historisée)."""
    from app.planning import scope as sc

    cm.ensure_editable(session, e)
    why = cm.clean(justification, "Justification", 10)
    cm.clean(author, "Auteur")
    cyc = sc.get_cycle(session, e, cycle_key)
    codes = sorted({a.strip() for a in accounts if a.strip()})
    if not codes:
        raise ValidationFailure("Aucun compte à corriger.")
    before = sc.account_mapping(session, e)
    known = {a["account"] for c in before.get("cycles", []) for a in c["accounts"]} | {
        u["account"] for u in before.get("unmapped", [])
    }
    unknown = [c for c in codes if c not in known]
    if unknown:
        raise ValidationFailure(
            "Compte(s) absent(s) des données comptables de la mission : " + ", ".join(unknown[:10])
        )
    ovr = overrides(session, e)
    rows = sc.cycles(session, e)
    moved: list[str] = []
    for code in codes:
        cur = classify(code, rows, ovr)
        o = ovr.get(code)
        old = {"cycle": cur["cycle"], "status": cur["status"]}
        if o is None:
            session.add(
                PlanAccountOverride(
                    engagement_id=e.id,
                    account=code,
                    cycle_key=cycle_key,
                    justification=why,
                    provisional=provisional,
                    created_by=author,
                )
            )
        elif o.cycle_key != cycle_key or o.justification != why or o.provisional != provisional:
            o.cycle_key, o.justification, o.created_by, o.provisional = cycle_key, why, author, provisional
        else:
            continue
        want = "to_confirm" if provisional else "custom"
        if cur["cycle"] != cycle_key or cur["status"] != want:
            moved.append(code)
        cm.record(
            session,
            e,
            "mapping",
            code,
            "override",
            old,
            {"cycle": cycle_key, "status": want},
            author,
            justification=why,
        )
    cm.touch_status(cm.header(session, e))
    session.commit()
    after = sc.account_mapping(session, e)
    res = impact(session, e, before, after, moved)
    res["applied"] = len(codes)
    res["cycle"] = cyc.key
    return res


def clear_overrides(
    session: Session, e: AuditEngagement, accounts: list[str], author: str, justification: str | None = None
) -> dict[str, Any]:
    """Retire la correction manuelle : le compte retrouve le rattachement automatique (action historisée)."""
    from app.planning import scope as sc

    cm.ensure_editable(session, e)
    cm.clean(author, "Auteur")
    before = sc.account_mapping(session, e)
    ovr = overrides(session, e)
    moved: list[str] = []
    for code in sorted({a.strip() for a in accounts if a.strip()}):
        o = ovr.get(code)
        if o is None:
            continue
        cm.record(
            session,
            e,
            "mapping",
            code,
            "clear_override",
            {"cycle": o.cycle_key, "status": "custom"},
            {"status": "auto"},
            author,
            justification=(justification or "Retour au rattachement automatique"),
        )
        session.delete(o)
        moved.append(code)
    cm.touch_status(cm.header(session, e))
    session.commit()
    after = sc.account_mapping(session, e)
    res = impact(session, e, before, after, moved)
    res["applied"] = len(moved)
    return res
