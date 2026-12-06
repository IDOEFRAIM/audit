"""Registre consolide des controles et objectifs de controle (LOT A). Un controle a une identite STABLE, des versions
historisees, des relations multiples (risques, objectifs, cycles, processus, acteurs, systemes) et des statuts INDEPENDANTS.
Aucune efficacite n'est deduite ; l'absence de preuve ne produit jamais de conclusion positive."""

from datetime import datetime
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import reference as rf
from app.control import sources as src
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcCandidate, IcControl, IcObjective
from app.persistence.knowledge_models import KnActor, KnProcess, KnSystem
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanObjective, PlanRisk
from app.planning import common as cm
from app.planning import library as lib


def _live(session: Session, model: Any, e: AuditEngagement) -> list[Any]:
    return list(
        session.scalars(
            select(model)
            .where(model.engagement_id == e.id, model.removed_at.is_(None))
            .order_by(model.created_at, model.id)
        )
    )


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() if d else None


def _ids(v: Any, what: str) -> list[str]:
    if v is None:
        return []
    if not isinstance(v, list) or any(not isinstance(x, str) or not x for x in v):
        raise ValidationFailure(f"{what} : liste de valeurs attendue.")
    return list(dict.fromkeys(v))


def similar(
    text: str, pool: list[tuple[str, str]], limit: int = 3, floor: float = 0.55
) -> list[dict[str, Any]]:
    """PROPOSITIONS de rapprochement (similitude textuelle) : jamais une identite ; l'auditeur decide."""
    a = cm.fold(text)
    scored: list[dict[str, Any]] = []
    for pid, ptxt in pool:
        b = cm.fold(ptxt)
        ta, tb = set(a.split()), set(b.split())
        jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
        score = max(SequenceMatcher(None, a, b).ratio(), jac)
        if score >= floor:
            scored.append({"id": pid, "title": ptxt, "score": round(score, 2)})
    return sorted(scored, key=lambda x: -x["score"])[:limit]


# ------------------------------------------------------------------ verifications de references
def _check_refs(session: Session, e: AuditEngagement, f: dict[str, Any], control: bool) -> dict[str, Any]:
    out = dict(f)

    def owned(model: Any, key: str, what: str) -> None:
        if key in out:
            ids = _ids(out[key], what)
            for i in ids:
                row = session.get(model, i)
                if row is None or row.engagement_id != e.id:
                    raise ValidationFailure(f"{what} : élément introuvable dans cette mission.")
            out[key] = ids

    owned(PlanRisk, "risk_ids", "Risque")
    owned(PlanObjective, "plan_objective_ids", "Objectif d'audit")
    owned(KnProcess, "process_ids", "Processus")
    owned(KnActor, "actor_ids", "Responsable")
    owned(KnSystem, "system_ids", "Système")
    owned(IcObjective, "objective_ids", "Objectif de contrôle")
    for k in ("cycle_keys", "assertions", "evidence_ids", "unknown_fields"):
        if k in out:
            out[k] = _ids(out[k], k)
    for k in ("expected_documents", "planned_exceptions"):
        if k in out:
            out[k] = [str(x).strip() for x in (out[k] or []) if str(x).strip()]
    if bad := [a for a in out.get("assertions", []) if a not in lib.ASSERTIONS]:
        raise ValidationFailure("Assertion inconnue : " + ", ".join(bad) + ".")
    if control:
        if out.get("control_type", "unknown") not in rf.CONTROL_TYPES:
            raise ValidationFailure("Type de contrôle inconnu (préventif, détectif, non déterminé).")
        if out.get("execution_mode", "unknown") not in rf.EXECUTION_MODES:
            raise ValidationFailure("Mode d'exécution inconnu.")
        if out.get("frequency_basis") not in (None, *rf.FREQUENCY_BASES):
            raise ValidationFailure("Base de la fréquence inconnue.")
        if bad := [k for k in out.get("unknown_fields", []) if k not in rf.UNKNOWN_FIELD_KEYS]:
            raise ValidationFailure("Information déclarable inconnue : " + ", ".join(bad) + ".")
    return out


def _title(v: Any) -> str:
    return cm.clean(v, "Intitulé", 3)[:300]


# ------------------------------------------------------------------ objectifs de controle
def objective_out(o: IcObjective) -> dict[str, Any]:
    return {
        "id": o.id, "title": o.title, "description": o.description, "risk_ids": o.risk_ids, "assertions": o.assertions,
        "assertion_labels": [lib.ASSERTIONS.get(a, a) for a in o.assertions or []],
        "cycle_keys": o.cycle_keys, "plan_objective_ids": o.plan_objective_ids, "process_ids": o.process_ids,
        "origin": o.origin, "library_key": o.library_key, "library_version": o.library_version,
        "status": o.status, "status_label": rf.label(rf.OBJECTIVE_STATUSES, o.status), "rationale": o.rationale,
        "source_refs": o.source_refs, "evidence_ids": o.evidence_ids, "decided_by": o.decided_by,
        "decided_at": _iso(o.decided_at), "version": o.version, "history": o.history,
        "proposed": o.origin == "library_proposal" and o.status == "candidate",
    }  # fmt: skip


def objectives(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [objective_out(o) for o in _live(session, IcObjective, e)]


def propose_objectives(session: Session, e: AuditEngagement, author: str) -> dict[str, Any]:
    """Propose des objectifs de controle par (cycle, assertion) des risques non ecartes. Idempotent ; jamais retenus d'office."""
    svc.ensure_open(e)
    created = 0
    existing = {
        (o.library_key, (o.cycle_keys or [None])[0]): o
        for o in _live(session, IcObjective, e)
        if o.library_key
    }
    for r in session.scalars(
        select(PlanRisk).where(PlanRisk.engagement_id == e.id).order_by(PlanRisk.created_at)
    ):
        if r.status == "rejected":
            continue
        for a in r.assertions or []:
            lib_o = rf.OBJECTIVE_LIBRARY.get(a)
            if lib_o is None:
                continue
            o = existing.get((a, r.cycle_key))
            ref = {"kind": "plan_risk", "id": r.id, "label": r.title}
            if o is None:
                o = IcObjective(
                    engagement_id=e.id, title=lib_o["title"], assertions=[a], cycle_keys=[r.cycle_key] if r.cycle_key else [],
                    risk_ids=[r.id], plan_objective_ids=list(r.objective_ids or []), origin="library_proposal", library_key=a,
                    library_version=rf.REFERENTIAL_VERSION, status="candidate", created_by=author, source_refs=[ref],
                    rationale=f"Proposé à partir de l'assertion « {lib.ASSERTIONS.get(a, a)} » du risque « {r.title} » (bibliothèque proposée, à valider).",
                    history=[],
                )  # fmt: skip
                session.add(o)
                existing[(a, r.cycle_key)] = o
                created += 1
            elif r.id not in (o.risk_ids or []):
                o.risk_ids = [*o.risk_ids, r.id]
                o.source_refs = [*o.source_refs, ref]
                o.plan_objective_ids = list(dict.fromkeys([*o.plan_objective_ids, *(r.objective_ids or [])]))
    if created:
        cm.record(session, e, "ic_objective", None, "propose", None, {"created": created}, author)
    session.commit()
    return {"created": created, "objectives": objectives(session, e)}


def create_objective(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcObjective:
    svc.ensure_open(e)
    f = _check_refs(session, e, f, False)
    o = IcObjective(
        engagement_id=e.id, title=_title(f.get("title")), origin="auditor", status="retained", created_by=author,
        decided_by=author, decided_at=cm.now(), history=[],
        **{k: f[k] for k in rf.OBJECTIVE_FIELDS if k in f and k != "title"},
    )  # fmt: skip
    session.add(o)
    session.flush()
    cm.record(session, e, "ic_objective", o.id, "create", None, {"title": o.title}, author)
    session.commit()
    return o


def _obj(session: Session, e: AuditEngagement, oid: str) -> IcObjective:
    o: IcObjective = cm.get_row(session, IcObjective, oid, e, "Objectif de contrôle")
    if o.removed_at is not None:
        raise ValidationFailure("Objectif de contrôle retiré.")
    return o


def update_objective(session: Session, e: AuditEngagement, oid: str, author: str, **f: Any) -> IcObjective:
    svc.ensure_open(e)
    o = _obj(session, e, oid)
    f = _check_refs(session, e, f, False)
    if "title" in f:
        f["title"] = _title(f["title"])
    changes = {
        k: {"old": getattr(o, k), "new": v}
        for k, v in f.items()
        if k in rf.OBJECTIVE_FIELDS and getattr(o, k) != v
    }
    if not changes:
        return o
    o.history = [
        *o.history,
        {"version": o.version, "at": cm.now().isoformat(), "by": author, "changes": changes},
    ]
    for k in changes:
        setattr(o, k, f[k])
    o.version += 1
    cm.record(
        session,
        e,
        "ic_objective",
        o.id,
        "update",
        {k: v["old"] for k, v in changes.items()},
        {k: v["new"] for k, v in changes.items()},
        author,
    )
    session.commit()
    return o


def decide_objective(
    session: Session, e: AuditEngagement, oid: str, author: str, status: str, note: str | None
) -> IcObjective:
    svc.ensure_open(e)
    o = _obj(session, e, oid)
    if status not in {"retained", "rejected", "candidate"}:
        raise ValidationFailure("Décision inconnue (retenu, écarté, à examiner).")
    if status == "rejected":
        cm.clean(note, "Justification de l'écartement", 5)
    old = o.status
    o.status, o.decided_by, o.decided_at = status, author, cm.now()
    if note:
        o.rationale = note
    o.history = [
        *o.history,
        {
            "version": o.version,
            "at": cm.now().isoformat(),
            "by": author,
            "decision": status,
            "from": old,
            "note": note,
        },
    ]
    cm.record(
        session,
        e,
        "ic_objective",
        o.id,
        "decide",
        {"status": old},
        {"status": status},
        author,
        justification=note,
    )
    session.commit()
    return o


def remove_objective(session: Session, e: AuditEngagement, oid: str, author: str) -> None:
    svc.ensure_open(e)
    o = _obj(session, e, oid)
    used = [c.title for c in _live(session, IcControl, e) if oid in (c.objective_ids or [])]
    if used:
        raise ConflictError(
            "Objectif utilisé par des contrôles : dissociez-les d'abord (" + "; ".join(used[:3]) + ")."
        )
    o.removed_at = cm.now()
    cm.record(session, e, "ic_objective", oid, "remove", {"title": o.title}, None, author)
    session.commit()


# ------------------------------------------------------------------ controles
def _cand_by_control(session: Session, e: AuditEngagement) -> dict[str, list[IcCandidate]]:
    out: dict[str, list[IcCandidate]] = {}
    for c in session.scalars(
        select(IcCandidate).where(IcCandidate.engagement_id == e.id, IcCandidate.removed_at.is_(None))
    ):
        if c.control_id:
            out.setdefault(c.control_id, []).append(c)
    return out


def source_alerts(c: IcControl, cands: list[IcCandidate]) -> list[dict[str, Any]]:
    """Changements de source NON pris en compte : empreinte connue du controle != empreinte courante, ou source supprimee,
    inaccessible ou remplacee sans prise en compte."""
    by_id = {x.id: x for x in cands}
    out = []
    for ref in c.source_refs or []:
        cand = by_id.get(str(ref.get("candidate_id")))
        if cand is None:
            continue
        changed = ref.get("fingerprint") != (cand.source_ref or {}).get("fingerprint")
        state = "modified" if changed else cand.source_state
        if state == "up_to_date" or (not changed and ref.get("acked_state") == state):
            continue
        out.append({
            "candidate_id": cand.id, "source_key": cand.source_key, "state": state,
            "state_label": rf.label(rf.SOURCE_STATES, state), "label": (cand.source_ref or {}).get("label"),
            "linked_version": ref.get("source_version"), "current_version": (cand.source_ref or {}).get("version"),
            "previous_text": ref.get("text"), "current_text": cand.text, "detected_at": _iso(cand.source_changed_at),
        })  # fmt: skip
    return out


def affected_cycles(
    session: Session, e: AuditEngagement, c: IcControl, cands: list[IcCandidate] | None = None
) -> list[str]:
    cyc = set(c.cycle_keys or [])
    for rid in c.risk_ids or []:
        r = session.get(PlanRisk, rid)
        if r is not None and r.cycle_key:
            cyc.add(r.cycle_key)
    for oid in c.objective_ids or []:
        o = session.get(IcObjective, oid)
        if o is not None:
            cyc.update(o.cycle_keys or [])
    for x in cands or []:
        if x.cycle_key:
            cyc.add(x.cycle_key)
    return sorted(cyc)


def control_out(
    session: Session, e: AuditEngagement, c: IcControl, cands: list[IcCandidate] | None = None
) -> dict[str, Any]:
    cands = cands if cands is not None else _cand_by_control(session, e).get(c.id, [])
    return {
        "id": c.id, "title": c.title, "description": c.description, "objective_ids": c.objective_ids, "risk_ids": c.risk_ids,
        "cycle_keys": c.cycle_keys, "process_ids": c.process_ids, "activity_refs": c.activity_refs, "actor_ids": c.actor_ids,
        "system_ids": c.system_ids, "control_type": c.control_type, "control_type_label": rf.label(rf.CONTROL_TYPES, c.control_type),
        "execution_mode": c.execution_mode, "execution_mode_label": rf.label(rf.EXECUTION_MODES, c.execution_mode),
        "frequency": c.frequency, "frequency_basis": c.frequency_basis, "trigger": c.trigger,
        "execution_description": c.execution_description, "expected_documents": c.expected_documents,
        "planned_exceptions": c.planned_exceptions, "limits": c.limits, "unknown_fields": c.unknown_fields,
        "evidence_ids": c.evidence_ids, "source_refs": c.source_refs,
        "identification_status": c.identification_status, "drop_reason": c.drop_reason,
        "design_status": c.design_status, "implementation_status": c.implementation_status, "operating_status": c.operating_status,
        "status_note": "Statuts indépendants : en LOT A, conception, mise en œuvre et fonctionnement restent non évalués (aucune efficacité déduite).",
        "review_state": c.review_state, "review_state_label": rf.label(rf.REVIEW_STATES, c.review_state),
        "review_by": c.review_by, "review_at": _iso(c.review_at), "review_note": c.review_note,
        "version": c.version, "history": c.history, "created_by": c.created_by, "updated_at": _iso(c.updated_at),
        "origins": [candidate_out(x) for x in cands], "source_alerts": source_alerts(c, cands),
        "affected_cycles": affected_cycles(session, e, c, cands),
    }  # fmt: skip


def controls(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    by = _cand_by_control(session, e)
    return [control_out(session, e, c, by.get(c.id, [])) for c in _live(session, IcControl, e)]


def get_control(session: Session, e: AuditEngagement, cid: str) -> IcControl:
    c: IcControl = cm.get_row(session, IcControl, cid, e, "Contrôle")
    if c.removed_at is not None:
        raise ValidationFailure("Contrôle retiré.")
    return c


def _apply(
    session: Session, e: AuditEngagement, c: IcControl, f: dict[str, Any], author: str, reason: str | None
) -> bool:
    f = _check_refs(session, e, f, True)
    if "title" in f:
        f["title"] = _title(f["title"])
    keys = ("frequency", "actor_ids", "control_type", "execution_mode", "trigger", "expected_documents")
    merged = {**{k: getattr(c, k) for k in keys}, **f}
    unk = f.get("unknown_fields", c.unknown_fields) or []
    if filled := [k for k in unk if merged.get(k) not in (None, "", [], "unknown")]:
        raise ValidationFailure(
            "Une information renseignée ne peut pas être déclarée inconnue : " + ", ".join(filled) + "."
        )
    changes = {
        k: {"old": getattr(c, k), "new": v}
        for k, v in f.items()
        if k in rf.CONTROL_FIELDS and getattr(c, k) != v
    }
    if not changes:
        return False
    versioned = any(k in rf.VERSIONED_FIELDS for k in changes)
    before = affected_cycles(session, e, c)
    if versioned:
        c.history = [
            *c.history,
            {
                "version": c.version,
                "at": cm.now().isoformat(),
                "by": author,
                "changes": changes,
                "reason": reason,
            },
        ]
        c.version += 1
    for k in changes:
        setattr(c, k, f[k])
    reopened = versioned and c.review_state == "validated"
    if reopened:
        c.review_state = "reopened"
    cycles = sorted(set(before) | set(affected_cycles(session, e, c)))
    cm.record(session, e, "ic_control", c.id, "update", {k: v["old"] for k, v in changes.items()}, {k: v["new"] for k, v in changes.items()}, author, justification=reason, impacted=[f"cycle:{x}" for x in cycles])  # fmt: skip
    if reopened:
        cm.record(
            session,
            e,
            "ic_control",
            c.id,
            "reopen",
            {"review_state": "validated"},
            {"review_state": "reopened", "affected_cycles": cycles},
            author,
        )
    return True


def create_control(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcControl:
    svc.ensure_open(e)
    f = _check_refs(session, e, f, True)
    f["title"] = _title(f.get("title"))
    if [k for k in f.get("unknown_fields", []) if f.get(k) not in (None, "", [], "unknown")]:
        raise ValidationFailure("Une information renseignée ne peut pas être déclarée inconnue.")
    c = IcControl(
        engagement_id=e.id,
        created_by=author,
        history=[],
        source_refs=[],
        **{k: f[k] for k in rf.CONTROL_FIELDS if k in f},
    )
    session.add(c)
    session.flush()
    cm.record(session, e, "ic_control", c.id, "create", None, {"title": c.title}, author)
    session.commit()
    return c


def update_control(
    session: Session, e: AuditEngagement, cid: str, author: str, reason: str | None = None, **f: Any
) -> IcControl:
    svc.ensure_open(e)
    c = get_control(session, e, cid)
    _apply(session, e, c, f, author, reason)
    session.commit()
    return c


def drop_control(
    session: Session, e: AuditEngagement, cid: str, author: str, reason: str | None, restore: bool = False
) -> IcControl:
    svc.ensure_open(e)
    c = get_control(session, e, cid)
    if restore:
        c.identification_status, c.drop_reason = "identified", None
    else:
        c.identification_status, c.drop_reason = "dropped", cm.clean(reason, "Motif de l'abandon", 5)
    cm.record(
        session,
        e,
        "ic_control",
        c.id,
        "restore" if restore else "drop",
        None,
        {"reason": reason},
        author,
        justification=reason,
    )
    session.commit()
    return c


def review(
    session: Session, e: AuditEngagement, cid: str, author: str, state: str, note: str | None
) -> IcControl:
    """Revue du contrôle (déclarative). Une validation est refusée tant qu'une source liée a changé sans prise en compte."""
    svc.ensure_open(e)
    c = get_control(session, e, cid)
    if state not in rf.REVIEW_STATES or state == "reopened":
        raise ValidationFailure("État de revue inconnu (brouillon, en revue, validé).")
    if state == "validated":
        if source_alerts(c, _cand_by_control(session, e).get(c.id, [])):
            raise ConflictError(
                "Validation refusée : une source liée a changé ; prenez-la en compte d'abord."
            )
        if not c.source_refs and not c.evidence_ids:
            raise ConflictError("Validation refusée : aucune origine ni preuve rattachée au contrôle.")
    old = c.review_state
    c.review_state, c.review_by, c.review_at, c.review_note = state, author, cm.now(), note
    c.history = [
        *c.history,
        {
            "version": c.version,
            "at": cm.now().isoformat(),
            "by": author,
            "review": state,
            "from": old,
            "note": note,
        },
    ]
    cm.record(
        session,
        e,
        "ic_control",
        c.id,
        "review",
        {"review_state": old},
        {"review_state": state},
        author,
        justification=note,
    )
    session.commit()
    return c


def remove_control(session: Session, e: AuditEngagement, cid: str, author: str) -> None:
    svc.ensure_open(e)
    c = get_control(session, e, cid)
    for x in _cand_by_control(session, e).get(c.id, []):
        x.state, x.control_id = "candidate", None
        x.link_history = [
            *x.link_history,
            {
                "action": "dissociate",
                "control_id": c.id,
                "by": author,
                "at": cm.now().isoformat(),
                "note": "contrôle retiré",
            },
        ]
    c.removed_at = cm.now()
    cm.record(session, e, "ic_control", cid, "remove", {"title": c.title}, None, author)
    session.commit()


# ------------------------------------------------------------------ candidats
def candidate_out(x: IcCandidate) -> dict[str, Any]:
    return {
        "id": x.id, "source_key": x.source_key, "kind": x.kind, "kind_label": rf.label(rf.KINDS, x.kind), "basis": x.basis,
        "basis_label": rf.label(rf.BASES, x.basis), "text": x.text, "context": x.context, "source_ref": x.source_ref,
        "cycle_key": x.cycle_key, "state": x.state, "state_label": rf.label(rf.CANDIDATE_STATES, x.state),
        "control_id": x.control_id, "reject_reason": x.reject_reason, "link_history": x.link_history,
        "text_history": x.text_history, "source_state": x.source_state,
        "source_state_label": rf.label(rf.SOURCE_STATES, x.source_state), "replaced_by_key": x.replaced_by_key,
        "source_changed_at": _iso(x.source_changed_at), "last_synced_at": _iso(x.last_synced_at),
    }  # fmt: skip


def _get_cand(session: Session, e: AuditEngagement, cid: str) -> IcCandidate:
    x: IcCandidate = cm.get_row(session, IcCandidate, cid, e, "Candidat")
    return x


def candidates(session: Session, e: AuditEngagement, **flt: str | None) -> list[dict[str, Any]]:
    rows = list(
        session.scalars(
            select(IcCandidate)
            .where(IcCandidate.engagement_id == e.id, IcCandidate.removed_at.is_(None))
            .order_by(IcCandidate.created_at, IcCandidate.id)
        )
    )
    pool = [(c.id, c.title) for c in _live(session, IcControl, e)]
    out = []
    for x in rows:
        if flt.get("state") and x.state != flt["state"]:
            continue
        if flt.get("kind") and x.kind != flt["kind"]:
            continue
        if flt.get("cycle") and x.cycle_key != flt["cycle"]:
            continue
        if flt.get("basis") and x.basis != flt["basis"]:
            continue
        if flt.get("source_state") and x.source_state != flt["source_state"]:
            continue
        if flt.get("q") and cm.fold(flt["q"]) not in cm.fold(x.text + " " + str(x.context)):
            continue
        d = candidate_out(x)
        d["similar_controls"] = similar(x.text, pool) if x.state == "candidate" else []
        out.append(d)
    return out


def _link_ref(x: IcCandidate, author: str) -> dict[str, Any]:
    return {
        "candidate_id": x.id, "source_key": x.source_key, "kind": x.kind, "fingerprint": (x.source_ref or {}).get("fingerprint"),
        "source_version": (x.source_ref or {}).get("version"), "label": (x.source_ref or {}).get("label"), "text": x.text,
        "basis": x.basis, "linked_by": author, "linked_at": cm.now().isoformat(),
    }  # fmt: skip


def _attach(
    session: Session, e: AuditEngagement, x: IcCandidate, c: IcControl, author: str, action: str
) -> None:
    if x.control_id == c.id:
        return
    if x.control_id:
        raise ConflictError("Ce candidat est déjà rattaché à un autre contrôle : dissociez-le d'abord.")
    c.source_refs = [*[r for r in c.source_refs if r.get("candidate_id") != x.id], _link_ref(x, author)]
    x.state, x.control_id, x.reject_reason = "linked", c.id, None
    x.link_history = [
        *x.link_history,
        {
            "action": action,
            "control_id": c.id,
            "by": author,
            "at": cm.now().isoformat(),
            "fingerprint": (x.source_ref or {}).get("fingerprint"),
        },
    ]
    cm.record(
        session,
        e,
        "ic_candidate",
        x.id,
        action,
        None,
        {"control_id": c.id, "source_key": x.source_key},
        author,
    )


def confirm_candidate(session: Session, e: AuditEngagement, cid: str, author: str, **f: Any) -> IcControl:
    """Confirme un candidat : cree un contrôle consolidé (champs pré-remplis depuis le contexte, modifiables, jamais « efficaces »)."""
    svc.ensure_open(e)
    x = _get_cand(session, e, cid)
    if x.control_id:
        raise ConflictError("Candidat déjà rattaché à un contrôle.")
    ctx = x.context or {}
    base: dict[str, Any] = {
        "title": x.text.splitlines()[0][:300], "description": x.text, "cycle_keys": [x.cycle_key] if x.cycle_key else [],
        "process_ids": [ctx["process_id"]] if ctx.get("process_id") else [],
        "activity_refs": [{"process_id": ctx["process_id"], "node_id": ctx["node_id"]}] if ctx.get("process_id") and ctx.get("node_id") else [],
        "actor_ids": [ctx["actor_id"]] if ctx.get("actor_id") else [], "expected_documents": list(ctx.get("documents_out") or []),
        "system_ids": [ctx["system_id"]] if ctx.get("system_id") else list(ctx.get("system_ids") or []),
    }  # fmt: skip
    if ctx.get("frequency"):
        base["frequency"], base["frequency_basis"] = (
            ctx["frequency"],
            x.basis if x.basis in rf.FREQUENCY_BASES else "declared",
        )
    if x.kind == "system" and ctx.get("nature") in {"automatic", "manual"}:
        base["execution_mode"] = ctx["nature"]
    if x.kind == "legacy_control":
        base["limits"] = (
            "Reprise d'une ancienne saisie : l'appréciation historique n'est pas reprise et doit être refaite."
        )
    declare_unknown = bool(f.pop("declare_unknown", False))
    base.update({k: v for k, v in f.items() if k in rf.CONTROL_FIELDS})
    if declare_unknown:
        base["unknown_fields"] = [
            k for k in rf.UNKNOWN_FIELD_KEYS if base.get(k) in (None, "", [], "unknown")
        ]
    c = create_control(session, e, author, **base)
    _attach(session, e, x, c, author, "confirm")
    session.commit()
    return c


def link_candidate(session: Session, e: AuditEngagement, cid: str, control_id: str, author: str) -> IcControl:
    svc.ensure_open(e)
    x, c = _get_cand(session, e, cid), get_control(session, e, control_id)
    _attach(session, e, x, c, author, "link")
    if c.review_state == "validated":
        c.review_state = "reopened"
        cm.record(
            session,
            e,
            "ic_control",
            c.id,
            "reopen",
            {"review_state": "validated"},
            {"review_state": "reopened", "reason": "nouvelle origine rattachée"},
            author,
        )
    session.commit()
    return c


def dissociate(
    session: Session, e: AuditEngagement, cid: str, author: str, note: str | None = None
) -> IcCandidate:
    svc.ensure_open(e)
    x = _get_cand(session, e, cid)
    if not x.control_id:
        raise ConflictError("Candidat non rattaché.")
    c = session.get(IcControl, x.control_id)
    if c is not None:
        c.source_refs = [r for r in c.source_refs if r.get("candidate_id") != x.id]
        c.history = [
            *c.history,
            {
                "version": c.version,
                "at": cm.now().isoformat(),
                "by": author,
                "dissociated": x.source_key,
                "note": note,
            },
        ]
    x.link_history = [
        *x.link_history,
        {
            "action": "dissociate",
            "control_id": x.control_id,
            "by": author,
            "at": cm.now().isoformat(),
            "note": note,
        },
    ]
    cm.record(
        session,
        e,
        "ic_candidate",
        x.id,
        "dissociate",
        {"control_id": x.control_id},
        None,
        author,
        justification=note,
    )
    x.state, x.control_id = "candidate", None
    session.commit()
    return x


def reject_candidate(
    session: Session, e: AuditEngagement, cid: str, author: str, reason: str | None, restore: bool = False
) -> IcCandidate:
    svc.ensure_open(e)
    x = _get_cand(session, e, cid)
    if restore:
        if x.state != "rejected":
            raise ConflictError("Candidat non écarté.")
        x.state, x.reject_reason = "candidate", None
    else:
        if x.control_id:
            raise ConflictError("Dissociez d'abord le candidat de son contrôle.")
        x.state, x.reject_reason = "rejected", cm.clean(reason, "Motif de l'écartement", 5)
    x.link_history = [
        *x.link_history,
        {
            "action": "restore" if restore else "reject",
            "by": author,
            "at": cm.now().isoformat(),
            "note": reason,
        },
    ]
    cm.record(
        session,
        e,
        "ic_candidate",
        x.id,
        "restore" if restore else "reject",
        None,
        {"reason": reason},
        author,
        justification=reason,
    )
    session.commit()
    return x


def merge_controls(
    session: Session, e: AuditEngagement, source_id: str, into_id: str, author: str, reason: str | None
) -> IcControl:
    """Fusion : le contrôle source est retiré, ses origines et relations passent au contrôle cible ; les deux historiques sont conservés."""
    svc.ensure_open(e)
    if source_id == into_id:
        raise ValidationFailure("Fusion d'un contrôle avec lui-même.")
    s, t = get_control(session, e, source_id), get_control(session, e, into_id)
    cycles = sorted(set(affected_cycles(session, e, s)) | set(affected_cycles(session, e, t)))
    for k in (
        "objective_ids",
        "risk_ids",
        "cycle_keys",
        "process_ids",
        "actor_ids",
        "system_ids",
        "evidence_ids",
        "expected_documents",
    ):
        setattr(t, k, list(dict.fromkeys([*(getattr(t, k) or []), *(getattr(s, k) or [])])))
    t.activity_refs = [*t.activity_refs, *[a for a in s.activity_refs if a not in t.activity_refs]]
    known = {x.get("candidate_id") for x in t.source_refs}
    t.source_refs = [*t.source_refs, *[r for r in s.source_refs if r.get("candidate_id") not in known]]
    for x in _cand_by_control(session, e).get(s.id, []):
        x.control_id = t.id
        x.link_history = [
            *x.link_history,
            {"action": "merge", "from": s.id, "control_id": t.id, "by": author, "at": cm.now().isoformat()},
        ]
    t.history = [
        *t.history,
        {
            "version": t.version,
            "at": cm.now().isoformat(),
            "by": author,
            "merged_from": {"id": s.id, "title": s.title, "version": s.version, "history": s.history},
            "reason": reason,
        },
    ]
    t.version += 1
    if t.review_state == "validated":
        t.review_state = "reopened"
    s.removed_at = cm.now()
    s.history = [
        *s.history,
        {
            "version": s.version,
            "at": cm.now().isoformat(),
            "by": author,
            "merged_into": t.id,
            "reason": reason,
        },
    ]
    cm.record(
        session,
        e,
        "ic_control",
        t.id,
        "merge",
        {"merged_from": s.id},
        {"into": t.id},
        author,
        justification=reason,
        impacted=[f"cycle:{x}" for x in cycles],
    )
    session.commit()
    return t


def acknowledge(session: Session, e: AuditEngagement, cid: str, author: str, note: str | None) -> IcCandidate:
    """Prise en compte d'un changement de source : met à jour la référence connue des contrôles liés (traçable)."""
    x = _get_cand(session, e, cid)
    src.acknowledge(session, e, cid, author, note)
    if x.control_id:
        c = session.get(IcControl, x.control_id)
        if c is not None:
            refs = []
            prev: dict[str, Any] = {}
            for r in c.source_refs:
                if r.get("candidate_id") == x.id:
                    prev = {
                        "previous_text": r.get("text"),
                        "previous_version": r.get("source_version"),
                        "previous_fingerprint": r.get("fingerprint"),
                    }
                    r = {  # noqa: PLW2901
                        **r, "fingerprint": (x.source_ref or {}).get("fingerprint"), "source_version": (x.source_ref or {}).get("version"),
                        "text": x.text, "acked_state": x.source_state, "acked_by": author, "acked_at": cm.now().isoformat(),
                    }  # fmt: skip
                refs.append(r)
            c.source_refs = refs
            c.history = [
                *c.history,
                {
                    "version": c.version,
                    "at": cm.now().isoformat(),
                    "by": author,
                    "source_ack": x.source_key,
                    "note": note,
                    **prev,
                    "current_text": x.text,
                },
            ]
            if c.review_state == "validated":
                c.review_state = "reopened"
                cm.record(
                    session,
                    e,
                    "ic_control",
                    c.id,
                    "reopen",
                    {"review_state": "validated"},
                    {
                        "review_state": "reopened",
                        "reason": "source modifiée prise en compte : nouvelle revue requise",
                    },
                    author,
                )
    session.commit()
    return x
