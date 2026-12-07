"""Questionnaire de controle interne (LOT B) : instanciation contextualisee, reponses, revue, demandes complementaires,
tableau de bord, preparation du LOT C.

Garde-fous metier (verifies par test) :
- aucune reponse Oui / Non n'est deduite ; une information absente n'est jamais un « Non » ;
- une reponse « Oui » ne valide jamais un controle ; une reponse « Non » ne cree jamais de faiblesse ;
- aucun score d'efficacite ; l'avancement mesure la completude documentaire, jamais la qualite du controle interne ;
- une reponse conserve son historique et la version exacte de la question ; aucune mise a jour silencieuse."""

import hashlib
from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import evid
from app.control import qci_reference as qr
from app.control import qci_sources as qs
from app.core.errors import ConflictError, ValidationFailure
from app.knowledge import reference as ref
from app.knowledge import service as ks
from app.persistence.control_models import (
    IcControl,
    IcObjective,
    IcQciAnswer,
    IcQciDossier,
    IcQciFollowup,
    IcQciItem,
    IcQciThemeLink,
)
from app.persistence.knowledge_models import KnEvidence, KnItem, KnProcess
from app.persistence.models import AuditEngagement, Organization
from app.persistence.planning_models import PlanRisk
from app.planning import common as cm
from app.planning import library as lib

EXCLUDED_IN_PLAN = {"excluded", "not_applicable"}
ITEM_EDITABLE = [
    "question",
    "description",
    "instructions",
    "typical_evidence",
    "suggested_followups",
    "objective_hint",
    "assertions",
    "cycle_keys",
    "process_ids",
]
ANSWER_FIELDS = [
    "value",
    "flag",
    "basis",
    "declared_by",
    "observation",
    "justification",
    "evidence_ids",
    "control_ids",
    "risk_ids",
    "objective_ids",
    "missing_info",
    "no_control_identified",
]
SNAP_KEYS = [
    "item_version",
    "value",
    "flag",
    "basis",
    "declared_by",
    "observation",
    "justification",
    "source_refs",
    "evidence_ids",
    "control_ids",
    "risk_ids",
    "objective_ids",
    "contradiction_refs",
    "missing_info",
    "no_control_identified",
    "review_state",
]


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def _all(session: Session, model: Any, e: AuditEngagement) -> list[Any]:
    q = select(model).where(model.engagement_id == e.id)
    if hasattr(model, "removed_at"):
        q = q.where(model.removed_at.is_(None))
    return list(session.scalars(q.order_by(model.created_at, model.id)))


# ------------------------------------------------------------------ instanciation
def _cycle_status(session: Session, e: AuditEngagement) -> dict[str, str]:
    return ks.cycle_statuses(session, e)


def instantiate(session: Session, e: AuditEngagement, author: str) -> dict[str, Any]:
    """Cree les questions de la bibliotheque absentes de la mission (idempotent). Une question d'un cycle explicitement EXCLU de
    la planification est creee « exclue » (decision du plan, rouvrable) ; aucune exclusion n'est deduite d'une information absente."""
    svc.ensure_open(e)
    have = {i.code for i in _all(session, IcQciItem, e)}
    cyc = _cycle_status(session, e)
    org = session.get(Organization, e.organization_id)
    created = excluded = 0
    for q in qr.library():
        if q["code"] in have:
            continue
        text = (
            ref.accounting_framework_question(org.chart_of_accounts if org else None)["question"]
            if q["code"] == "G6"
            else q["question"]
        )
        out_of_plan = bool(q["cycle_keys"]) and all(cyc.get(c) in EXCLUDED_IN_PLAN for c in q["cycle_keys"])
        it = IcQciItem(
            engagement_id=e.id, code=q["code"], kind="library", theme_key=q["theme_key"], domain=q["domain"], question=text,
            description=q["description"], instructions=q["instructions"], typical_evidence=q["typical_evidence"],
            suggested_followups=q["suggested_followups"], objective_hint=q["objective_hint"], assertions=q["assertions"],
            cycle_keys=q["cycle_keys"], process_ids=[], origin="finpilot_proposal", library_code=q["code"], library_version=q["version"],
            version=1, text_history=[], scope_state="excluded" if out_of_plan else "proposed", position=q["position"], created_by=author,
            scope_reason="Cycle exclu de la planification (décision du plan) : à confirmer ou rouvrir par l'auditeur." if out_of_plan else None,
            scope_by="plan" if out_of_plan else None,
        )  # fmt: skip
        session.add(it)
        created += 1
        excluded += out_of_plan
    if created:
        cm.record(
            session,
            e,
            "ic_qci_item",
            None,
            "instantiate",
            None,
            {"created": created, "excluded_by_plan": excluded, "library_version": qr.LIBRARY_VERSION},
            author,
        )
    session.commit()
    return {
        "created": created,
        "excluded_by_plan": excluded,
        "total": len(have) + created,
        "library_version": qr.LIBRARY_VERSION,
    }


def _item(session: Session, e: AuditEngagement, iid: str) -> IcQciItem:
    it: IcQciItem = cm.get_row(session, IcQciItem, iid, e, "Question")
    if it.removed_at is not None:
        raise ValidationFailure("Question retirée.")
    return it


def _answer(session: Session, e: AuditEngagement, iid: str) -> IcQciAnswer | None:
    return session.scalars(
        select(IcQciAnswer).where(
            IcQciAnswer.engagement_id == e.id, IcQciAnswer.item_id == iid, IcQciAnswer.removed_at.is_(None)
        )
    ).first()


def _check_ids(
    session: Session, e: AuditEngagement, model: Any, ids: Any, what: str, live: bool = True
) -> list[str]:
    if ids is None:
        return []
    if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
        raise ValidationFailure(f"{what} : liste d'identifiants attendue.")
    for i in ids:
        r = session.get(model, i)
        if r is None or r.engagement_id != e.id or (live and getattr(r, "removed_at", None) is not None):
            raise ValidationFailure(f"{what} : élément introuvable dans cette mission.")
    return list(dict.fromkeys(ids))


# ------------------------------------------------------------------ sorties
def answer_out(
    session: Session, e: AuditEngagement, it: IcQciItem, a: IcQciAnswer | None
) -> dict[str, Any] | None:
    if a is None:
        return None
    alerts = qs.source_alerts(session, e, a.source_refs or [])
    stale = a.item_version != it.version and a.value != "not_filled"
    state = (
        "to_review" if (alerts or stale) and a.review_state in {"reviewed", "in_review"} else a.review_state
    )
    return {
        "id": a.id, "item_id": a.item_id, "item_version": a.item_version, "value": a.value, "value_label": qr.VALUES[a.value], "flag": a.flag,
        "flag_label": qr.FLAGS.get(a.flag or ""), "basis": a.basis, "basis_label": qr.BASES.get(a.basis or ""), "declared_by": a.declared_by,
        "observation": a.observation, "justification": a.justification, "source_refs": a.source_refs, "evidence_ids": a.evidence_ids,
        "control_ids": a.control_ids, "risk_ids": a.risk_ids, "objective_ids": a.objective_ids, "contradiction_refs": a.contradiction_refs,
        "missing_info": a.missing_info, "no_control_identified": a.no_control_identified, "answered_by": a.answered_by, "answered_at": _iso(a.answered_at),
        "review_state": a.review_state, "effective_review_state": state, "effective_review_label": qr.REVIEW_STATES.get(state, state),
        "review_by": a.review_by, "review_at": _iso(a.review_at), "review_note": a.review_note, "history": a.history,
        "source_alerts": alerts, "question_changed": stale, "needs_review": bool(alerts or stale),
    }  # fmt: skip


def item_out(
    session: Session,
    e: AuditEngagement,
    it: IcQciItem,
    a: IcQciAnswer | None,
    cyc: dict[str, str] | None = None,
) -> dict[str, Any]:
    cyc = cyc if cyc is not None else _cycle_status(session, e)
    lib_q = qr.get(it.library_code) if it.library_code else None
    return {
        "id": it.id, "code": it.code, "kind": it.kind, "parent_id": it.parent_id, "theme_key": it.theme_key, "domain": it.domain,
        "domain_label": ref.GROUPS[it.domain][0] if it.domain in ref.GROUPS else "Questions personnalisées", "question": it.question,
        "description": it.description, "instructions": it.instructions, "typical_evidence": it.typical_evidence,
        "suggested_followups": it.suggested_followups, "objective_hint": it.objective_hint, "assertions": it.assertions,
        "assertion_labels": [lib.ASSERTIONS.get(x, x) for x in it.assertions or []], "cycle_keys": it.cycle_keys, "process_ids": it.process_ids,
        "transversal": len(it.cycle_keys or []) != 1, "origin": it.origin, "origin_label": qr.ORIGINS.get(it.origin, it.origin),
        "library_code": it.library_code, "library_version": it.library_version, "version": it.version, "text_history": it.text_history,
        "scope_state": it.scope_state, "scope_reason": it.scope_reason, "scope_by": it.scope_by,
        "cycle_excluded_in_plan": bool(it.cycle_keys) and all(cyc.get(c) in EXCLUDED_IN_PLAN for c in it.cycle_keys),
        "library_update_available": bool(lib_q and it.library_version is not None and lib_q["version"] > it.library_version),
        "library_latest_version": lib_q["version"] if lib_q else None, "position": it.position, "answer": answer_out(session, e, it, a),
        "created_by": it.created_by, "created_at": _iso(it.created_at),
    }  # fmt: skip


def _items_answers(session: Session, e: AuditEngagement) -> list[tuple[IcQciItem, IcQciAnswer | None]]:
    ans = {a.item_id: a for a in _all(session, IcQciAnswer, e)}
    return [
        (i, ans.get(i.id)) for i in sorted(_all(session, IcQciItem, e), key=lambda x: (x.position, x.code))
    ]


def items(session: Session, e: AuditEngagement, **f: str | None) -> list[dict[str, Any]]:
    cyc = _cycle_status(session, e)
    out = []
    for it, a in _items_answers(session, e):
        o = item_out(session, e, it, a, cyc)
        ans = o["answer"] or {}
        if f.get("domain") and it.domain != f["domain"]:
            continue
        if (
            f.get("cycle")
            and f["cycle"] not in (it.cycle_keys or [])
            and not (f["cycle"] == "transversal" and not it.cycle_keys)
        ):
            continue
        if f.get("process_id") and f["process_id"] not in (it.process_ids or []):
            continue
        if f.get("scope") and it.scope_state != f["scope"]:
            continue
        if f.get("value") and (ans.get("value") or "not_filled") != f["value"]:
            continue
        if f.get("basis") and ans.get("basis") != f["basis"]:
            continue
        if f.get("review") and (ans.get("effective_review_state") or "draft") != f["review"]:
            continue
        if f.get("q") and cm.fold(f["q"]) not in cm.fold(
            f"{it.code} {it.question} {ans.get('observation') or ''}"
        ):
            continue
        flag = f.get("flag")
        if flag == "alerts" and not ans.get("needs_review"):
            continue
        if flag == "investigating" and ans.get("flag") != "investigating":
            continue
        if flag == "insufficient" and ans.get("flag") != "insufficient":
            continue
        if flag == "not_linked" and not _unlinked(it, a):
            continue
        out.append(o)
    return out


def _unlinked(it: IcQciItem, a: IcQciAnswer | None) -> bool:
    return bool(
        a and a.value in {"yes", "no"} and not (a.risk_ids or a.control_ids or a.no_control_identified)
    )


def item_detail(session: Session, e: AuditEngagement, iid: str) -> dict[str, Any]:
    it = _item(session, e, iid)
    a = _answer(session, e, iid)
    out = item_out(session, e, it, a)
    seq = [x for x, _ in _items_answers(session, e)]
    idx = next((i for i, x in enumerate(seq) if x.id == it.id), 0)
    out["previous_id"] = seq[idx - 1].id if idx > 0 else None
    out["next_id"] = seq[idx + 1].id if idx + 1 < len(seq) else None
    out["knowledge"] = qs.knowledge(session, e, it)
    out["followups"] = [followup_out(f) for f in _all(session, IcQciFollowup, e) if f.item_id == it.id]
    ctrls = {c.id: c for c in _all(session, IcControl, e)}
    objs = {o.id: o for o in _all(session, IcObjective, e)}
    risks = {r.id: r for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))}
    ans = a
    out["linked"] = {
        "controls": [{"id": c, "title": ctrls[c].title, "version": ctrls[c].version, "review_state": ctrls[c].review_state, "risk_ids": ctrls[c].risk_ids, "objective_ids": ctrls[c].objective_ids} for c in (ans.control_ids if ans else []) if c in ctrls],
        "objectives": [{"id": o, "title": objs[o].title} for o in (ans.objective_ids if ans else []) if o in objs],
        "risks": [{"id": r, "title": risks[r].title, "cycle_key": risks[r].cycle_key} for r in (ans.risk_ids if ans else []) if r in risks],
    }  # fmt: skip
    out["objective_candidates"] = [
        {"id": o.id, "title": o.title, "status": o.status}
        for o in objs.values()
        if o.status != "rejected"
        and (set(o.cycle_keys or []) & set(it.cycle_keys or []) or not it.cycle_keys)
    ]
    out["states_note"] = qr.GENERIC_NOTE
    return out


# ------------------------------------------------------------------ gestion des questions de la mission
def create_item(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcQciItem:
    """Question personnalisee ou question complementaire (rattachee a un parent). Jamais ecrasee par la bibliotheque."""
    svc.ensure_open(e)
    text = cm.clean(f.get("question"), "Question", 10)
    parent = _item(session, e, f["parent_id"]) if f.get("parent_id") else None
    if parent is not None:
        n = sum(1 for i in _all(session, IcQciItem, e) if i.parent_id == parent.id) + 1
        code, kind = f"{parent.code}.{n}", "follow_up"
    else:
        n = sum(1 for i in _all(session, IcQciItem, e) if i.kind == "custom") + 1
        code, kind = f"X-{n:03d}", "custom"
    while any(i.code == code for i in _all(session, IcQciItem, e)):
        n += 1
        code = f"{parent.code}.{n}" if parent else f"X-{n:03d}"
    cycles = (
        f.get("cycle_keys")
        if f.get("cycle_keys") is not None
        else (list(parent.cycle_keys) if parent else [])
    )
    _check_cycles(session, e, cycles)
    procs = _check_ids(session, e, KnProcess, f.get("process_ids"), "Processus")
    it = IcQciItem(
        engagement_id=e.id, code=code, kind=kind, parent_id=parent.id if parent else None, theme_key=parent.theme_key if parent else f.get("theme_key"),
        domain=parent.domain if parent else None, question=text, description=f.get("description"), instructions=f.get("instructions"),
        typical_evidence=list(f.get("typical_evidence") or []), suggested_followups=[], objective_hint=f.get("objective_hint"), assertions=list(f.get("assertions") or (parent.assertions if parent else [])),
        cycle_keys=cycles, process_ids=procs, origin="auditor_custom", version=1, text_history=[], scope_state="retained", scope_by=author,
        position=(parent.position if parent else 10_000 + n), created_by=author,
    )  # fmt: skip
    if it.theme_key and it.theme_key not in ref.THEME_KEYS:
        raise ValidationFailure("Thème inconnu.")
    if bad := [a for a in it.assertions if a not in lib.ASSERTIONS]:
        raise ValidationFailure("Assertion inconnue : " + ", ".join(bad) + ".")
    session.add(it)
    session.flush()
    cm.record(session, e, "ic_qci_item", it.id, "create", None, {"code": code, "kind": kind}, author)
    session.commit()
    return it


def _check_cycles(session: Session, e: AuditEngagement, cycles: Any) -> None:
    if not isinstance(cycles, list) or any(c not in {x["key"] for x in lib.CYCLES} for c in cycles):
        raise ValidationFailure("Cycle inconnu.")


def update_item(
    session: Session, e: AuditEngagement, iid: str, author: str, reason: str | None = None, **f: Any
) -> IcQciItem:
    """Modifie le perimetre ou la formulation. Un changement de formulation cree une nouvelle version de l'instantane (l'ancien
    texte est conserve) ; la reponse existante est signalee « a revoir » : aucune mise a jour silencieuse."""
    svc.ensure_open(e)
    it = _item(session, e, iid)
    if "cycle_keys" in f:
        _check_cycles(session, e, f["cycle_keys"])
    if "process_ids" in f:
        f["process_ids"] = _check_ids(session, e, KnProcess, f["process_ids"], "Processus")
    if "question" in f:
        f["question"] = cm.clean(f["question"], "Question", 10)
    changes = {
        k: {"old": getattr(it, k), "new": v}
        for k, v in f.items()
        if k in ITEM_EDITABLE and getattr(it, k) != v
    }
    if not changes:
        return it
    wording = any(k in changes for k in ("question", "description", "instructions"))
    if wording:
        it.text_history = [
            *it.text_history,
            {
                "version": it.version,
                "question": it.question,
                "description": it.description,
                "instructions": it.instructions,
                "origin": it.origin,
                "library_version": it.library_version,
                "by": author,
                "at": cm.now().isoformat(),
                "reason": reason,
            },
        ]
        it.version += 1
        if it.origin == "finpilot_proposal":
            it.origin = "adapted"
    for k in changes:
        setattr(it, k, f[k])
    if wording:
        _flag_answer(session, e, it, author, "question modifiée par l'auditeur : reconfirmation requise")
    cm.record(
        session,
        e,
        "ic_qci_item",
        it.id,
        "update",
        {k: v["old"] for k, v in changes.items()},
        {k: v["new"] for k, v in changes.items()},
        author,
        justification=reason,
    )
    session.commit()
    return it


def _flag_answer(session: Session, e: AuditEngagement, it: IcQciItem, author: str, why: str) -> None:
    a = _answer(session, e, it.id)
    if a is not None and a.value != "not_filled":
        a.history = [
            *a.history,
            {
                "at": cm.now().isoformat(),
                "by": author,
                "action": "question_changed",
                "note": why,
                "item_version": it.version,
            },
        ]
        if a.review_state in {"reviewed", "in_review"}:
            a.review_state = "to_review"


def set_scope(
    session: Session, e: AuditEngagement, iid: str, author: str, state: str, justification: str | None
) -> IcQciItem:
    svc.ensure_open(e)
    it = _item(session, e, iid)
    if state not in {"proposed", "retained", "excluded"}:
        raise ValidationFailure("Périmètre inconnu (proposée, retenue, exclue).")
    if state == "excluded":
        cm.clean(justification, "Justification de l'exclusion", 5)
    old = it.scope_state
    it.scope_state, it.scope_reason, it.scope_by = (
        state,
        justification if state == "excluded" else (justification or None),
        author,
    )
    cm.record(
        session,
        e,
        "ic_qci_item",
        it.id,
        "scope",
        {"scope_state": old},
        {"scope_state": state},
        author,
        justification=justification,
    )
    session.commit()
    return it


def adopt_library_version(session: Session, e: AuditEngagement, iid: str, author: str) -> IcQciItem:
    """Adoption EXPLICITE d'une nouvelle version de la bibliotheque : l'instantane precedent est conserve, la reponse existante
    doit etre reconfirmee."""
    svc.ensure_open(e)
    it = _item(session, e, iid)
    lq = qr.get(it.library_code) if it.library_code else None
    if lq is None or it.library_version is None or lq["version"] <= it.library_version:
        raise ConflictError("Aucune version plus récente de la bibliothèque pour cette question.")
    it.text_history = [
        *it.text_history,
        {
            "version": it.version,
            "question": it.question,
            "description": it.description,
            "instructions": it.instructions,
            "origin": it.origin,
            "library_version": it.library_version,
            "by": author,
            "at": cm.now().isoformat(),
            "reason": f"adoption de la version {lq['version']} de la bibliothèque",
        },
    ]
    it.question, it.description, it.instructions = lq["question"], lq["description"], lq["instructions"]
    it.typical_evidence, it.suggested_followups, it.assertions = (
        lq["typical_evidence"],
        lq["suggested_followups"],
        lq["assertions"],
    )
    it.library_version, it.origin, it.version = lq["version"], "finpilot_proposal", it.version + 1
    _flag_answer(
        session,
        e,
        it,
        author,
        f"adoption de la version {lq['version']} de la bibliothèque : reconfirmation requise",
    )
    cm.record(
        session, e, "ic_qci_item", it.id, "adopt_version", None, {"library_version": lq["version"]}, author
    )
    session.commit()
    return it


# ------------------------------------------------------------------ reponses
def _sources(session: Session, e: AuditEngagement, refs: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if refs is None:
        return out
    if not isinstance(refs, list):
        raise ValidationFailure("Sources : liste attendue.")
    for r in refs:
        if not isinstance(r, dict) or not r.get("kind") or not r.get("id"):
            raise ValidationFailure("Source : type et identifiant obligatoires.")
        cur = qs.resolve(session, e, str(r["kind"]), str(r["id"]), str(r.get("ref") or ""))
        if cur is None:
            raise ValidationFailure(f"Source introuvable dans cette mission ({r.get('kind')}).")
        if not any(x["kind"] == cur["kind"] and x["id"] == cur["id"] and x["ref"] == cur["ref"] for x in out):
            out.append(cur)
    return out


def _snapshot(a: IcQciAnswer) -> dict[str, Any]:
    return {k: getattr(a, k) for k in SNAP_KEYS}


def set_answer(session: Session, e: AuditEngagement, iid: str, author: str, **f: Any) -> IcQciAnswer:
    """Enregistre ou modifie la reponse. La valeur et son fondement sont separes ; chaque regle metier est verifiee ; l'etat
    precedent est conserve dans l'historique."""
    svc.ensure_open(e)
    it = _item(session, e, iid)
    if it.scope_state == "excluded":
        raise ConflictError("Question exclue du périmètre : rétablissez-la avant de répondre.")
    a = _answer(session, e, iid)
    cur = (
        _snapshot(a)
        if a
        else {k: None for k in SNAP_KEYS}
        | {
            "value": "not_filled",
            "source_refs": [],
            "evidence_ids": [],
            "control_ids": [],
            "risk_ids": [],
            "objective_ids": [],
            "contradiction_refs": [],
            "missing_info": [],
            "no_control_identified": False,
            "item_version": it.version,
            "review_state": "draft",
        }
    )
    new = {**cur}
    for k in ANSWER_FIELDS:
        if k in f:
            new[k] = f[k]
    if "sources" in f:
        new["source_refs"] = _sources(session, e, f["sources"])
    if "contradictions" in f:
        refs = f["contradictions"] or []
        for r in refs:
            if (
                not isinstance(r, dict)
                or r.get("kind") not in {"item", "observation", "evidence"}
                or not qs.resolve(session, e, str(r["kind"]), str(r.get("id")), "")
            ):
                raise ValidationFailure("Contradiction : référence introuvable dans cette mission.")
        new["contradiction_refs"] = [{"kind": r["kind"], "id": r["id"]} for r in refs]
    value, basis, flag = new["value"] or "not_filled", new["basis"] or None, new["flag"] or None
    if value not in qr.VALUES:
        raise ValidationFailure("Réponse inconnue (Oui, Non, Non applicable, Non renseigné).")
    if flag is not None and flag not in qr.FLAGS:
        raise ValidationFailure("État inconnu (investigation en cours, informations insuffisantes).")
    if basis is not None and basis not in qr.BASES:
        raise ValidationFailure("Fondement inconnu.")
    if basis == "test_result":
        raise ValidationFailure(
            "Le fondement « issu d'un test conclu » est réservé aux futurs lots : aucun test n'existe à ce stade."
        )
    new["evidence_ids"] = _check_ids(session, e, KnEvidence, new["evidence_ids"], "Preuve")
    new["control_ids"] = _check_ids(session, e, IcControl, new["control_ids"], "Contrôle")
    new["risk_ids"] = _check_ids(session, e, PlanRisk, new["risk_ids"], "Risque", live=False)
    new["objective_ids"] = _check_ids(session, e, IcObjective, new["objective_ids"], "Objectif de contrôle")
    new["missing_info"] = [str(x).strip() for x in (new["missing_info"] or []) if str(x).strip()]
    if new["no_control_identified"] and new["control_ids"]:
        raise ValidationFailure("Une situation « sans contrôle identifié » ne peut pas citer de contrôle.")
    kinds = {s["kind"] for s in new["source_refs"]} | ({"evidence"} if new["evidence_ids"] else set())
    if value in {"yes", "no"} and basis is None:
        raise ValidationFailure(
            "Une réponse Oui ou Non exige un fondement (déclaratif, documenté, observé ou corroboré)."
        )
    if value == "not_filled" and basis is not None:
        raise ValidationFailure("Une réponse non renseignée n'a pas de fondement.")
    if value == "na":
        cm.clean(new["justification"], "Justification de la non-applicabilité", 5)
    if basis == "declared" and not (
        {"interview", "evidence", "delegation"} & kinds or (new["declared_by"] or "").strip()
    ):
        raise ValidationFailure(
            "Une réponse déclarative doit identifier la déclaration (entretien, preuve ou déclarant)."
        )
    if basis == "documented" and not ({"evidence", "procedure", "rule"} & kinds):
        raise ValidationFailure(
            "Une réponse documentée doit référencer les documents concernés (preuve ou procédure)."
        )
    if basis == "observed" and not ({"observation", "process_node"} & kinds):
        raise ValidationFailure("Une réponse observée doit référencer l'observation ou l'activité observée.")
    if basis == "corroborated" and (len(kinds) < 2 or len(new["source_refs"]) + len(new["evidence_ids"]) < 2):
        raise ValidationFailure(
            "Une réponse corroborée exige au moins deux sources pertinentes de natures différentes."
        )
    now = cm.now()
    prev_state = a.review_state if a else "draft"
    if a is None:
        a = IcQciAnswer(engagement_id=e.id, item_id=iid, created_by=author, history=[])
        session.add(a)
    else:
        if _snapshot(a) == {**new, "item_version": a.item_version}:
            return a  # aucune modification : pas de version d'historique
        a.history = [
            *a.history,
            {
                "at": now.isoformat(),
                "by": author,
                "action": "answer",
                "previous": _snapshot(a),
                "answered_by": a.answered_by,
                "answered_at": _iso(a.answered_at),
            },
        ]
    for k in ANSWER_FIELDS:
        setattr(a, k, new[k] if k not in {"value"} else value)
    a.flag, a.basis = flag, basis
    a.source_refs, a.contradiction_refs = new["source_refs"], new["contradiction_refs"]
    a.item_version, a.answered_by, a.answered_at = it.version, author, now
    a.review_state = "to_review" if prev_state in {"reviewed", "in_review", "to_review"} else "draft"
    cm.record(
        session,
        e,
        "ic_qci_answer",
        a.id,
        "answer",
        {k: cur.get(k) for k in ("value", "basis", "flag")},
        {"value": value, "basis": basis, "flag": flag, "item": it.code},
        author,
    )
    session.commit()
    return a


def reconfirm(
    session: Session, e: AuditEngagement, iid: str, author: str, justification: str | None
) -> IcQciAnswer:
    """Reconfirmation motivee d'une reponse dont une source (ou la question) a change : le contenu de la reponse est maintenu, les
    references sont actualisees ; l'ancien etat est conserve ; une nouvelle revue est requise."""
    svc.ensure_open(e)
    it = _item(session, e, iid)
    a = _answer(session, e, iid)
    if a is None or a.value == "not_filled":
        raise ConflictError("Aucune réponse à reconfirmer.")
    just = cm.clean(justification, "Justification de la reconfirmation", 10)
    alerts = qs.source_alerts(session, e, a.source_refs or [])
    if any(x["state"] == "deleted" for x in alerts):
        raise ConflictError(
            "Une source est supprimée : modifiez la réponse (retirez ou remplacez la source) au lieu de la reconfirmer."
        )
    if not alerts and a.item_version == it.version:
        raise ConflictError("Aucun changement à prendre en compte.")
    refreshed = []
    for r in a.source_refs:
        cur = qs.resolve(session, e, str(r["kind"]), str(r["id"]), str(r.get("ref") or ""))
        refreshed.append(cur or r)
    a.history = [
        *a.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "action": "reconfirm",
            "justification": just,
            "previous_sources": a.source_refs,
            "previous_item_version": a.item_version,
            "alerts": alerts,
        },
    ]
    a.source_refs, a.item_version = refreshed, it.version
    if a.review_state in {"reviewed", "to_review"}:
        a.review_state = "in_review"
    cm.record(
        session,
        e,
        "ic_qci_answer",
        a.id,
        "reconfirm",
        None,
        {"item": it.code, "alerts": len(alerts)},
        author,
        justification=just,
    )
    evid.acknowledge_reconfirmation(session, e, "qci_answer", a.id, author, just)
    session.commit()
    return a


def review_answer(
    session: Session, e: AuditEngagement, iid: str, author: str, state: str, note: str | None
) -> IcQciAnswer:
    """Revue de la REPONSE (documentaire). Refusee tant qu'une source ou la question a change sans reconfirmation ; une revue ne
    transforme jamais une reponse insuffisamment etayee en conclusion positive."""
    svc.ensure_open(e)
    it = _item(session, e, iid)
    a = _answer(session, e, iid)
    if a is None:
        raise ConflictError("Aucune réponse à revoir.")
    if state not in {"draft", "in_review", "reviewed"}:
        raise ValidationFailure("État de revue inconnu (brouillon, en revue, revu).")
    if state == "reviewed":
        if a.value == "not_filled":
            raise ConflictError("Une question non renseignée ne peut pas être marquée revue.")
        if qs.source_alerts(session, e, a.source_refs or []) or a.item_version != it.version:
            raise ConflictError(
                "Revue refusée : une source ou la question a changé ; reconfirmez la réponse d'abord."
            )
    old = a.review_state
    a.review_state, a.review_by, a.review_at, a.review_note = state, author, cm.now(), note
    a.history = [
        *a.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "action": "review",
            "from": old,
            "to": state,
            "note": note,
        },
    ]
    cm.record(
        session,
        e,
        "ic_qci_answer",
        a.id,
        "review",
        {"review_state": old},
        {"review_state": state},
        author,
        justification=note,
    )
    session.commit()
    return a


# ------------------------------------------------------------------ demandes complementaires
def followup_out(f: IcQciFollowup) -> dict[str, Any]:
    return {"id": f.id, "item_id": f.item_id, "kind": f.kind, "kind_label": qr.FOLLOWUP_KINDS.get(f.kind, f.kind), "title": f.title, "detail": f.detail, "status": f.status,
            "resolution": f.resolution, "control_id": f.control_id, "kn_item_id": f.kn_item_id, "source_refs": f.source_refs, "answer_snapshot": f.answer_snapshot,
            "created_by": f.created_by, "created_at": _iso(f.created_at), "note": qr.FOLLOWUP_NOTE}  # fmt: skip


def create_followup(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcQciFollowup:
    """Transforme une information manquante ou une contradiction en demande. Les besoins deja couverts par l'etape II creent
    l'element de suivi existant ; les autres sont des enregistrements de preparation (aucun moteur des lots C, D, E)."""
    svc.ensure_open(e)
    kind = f.get("kind")
    if kind not in qr.FOLLOWUP_KINDS:
        raise ValidationFailure("Type de demande inconnu.")
    it = _item(session, e, f["item_id"]) if f.get("item_id") else None
    a = _answer(session, e, it.id) if it else None
    title = cm.clean(f.get("title"), "Intitulé", 5)
    srcs = (
        _sources(session, e, f["sources"])
        if f.get("sources") is not None
        else list(a.source_refs if a else [])
    )
    control_id = None
    if f.get("control_id"):
        control_id = _check_ids(session, e, IcControl, [f["control_id"]], "Contrôle")[0]
    row = IcQciFollowup(
        engagement_id=e.id, item_id=it.id if it else None, kind=kind, title=title, detail=f.get("detail"), control_id=control_id, source_refs=srcs,
        answer_snapshot={"value": a.value, "basis": a.basis, "flag": a.flag, "item_version": a.item_version, "item_code": it.code} if a and it else ({"item_code": it.code} if it else {}),
        created_by=author,
    )  # fmt: skip
    if kind in qr.KN_KIND:
        kn: KnItem = ks.create_item(
            session, e, author, kind=qr.KN_KIND[kind], title=title, detail=f.get("detail"), cycle_key=(it.cycle_keys[0] if it and len(it.cycle_keys or []) == 1 else None),
            theme_keys=[it.theme_key] if it and it.theme_key else [], sources=[{"kind": s["kind"], "id": s["id"], "ref": s["ref"]} for s in srcs if s["kind"] in {"interview", "observation", "evidence", "procedure"}], for_step3=True,
        )  # fmt: skip
        row.kn_item_id = kn.id
    session.add(row)
    session.flush()
    cm.record(
        session,
        e,
        "ic_qci_followup",
        row.id,
        "create",
        None,
        {"kind": kind, "item": it.code if it else None},
        author,
    )
    session.commit()
    return row


def update_followup(
    session: Session, e: AuditEngagement, fid: str, author: str, status: str, resolution: str | None
) -> IcQciFollowup:
    svc.ensure_open(e)
    f: IcQciFollowup = cm.get_row(session, IcQciFollowup, fid, e, "Demande")
    if status not in {"open", "done", "dropped"}:
        raise ValidationFailure("Statut inconnu.")
    if status != "open":
        cm.clean(resolution, "Résolution motivée", 5)
    f.status, f.resolution = status, resolution
    if f.kn_item_id and status != "open":
        ks.update_item(
            session,
            e,
            f.kn_item_id,
            author,
            status="resolved" if status == "done" else "dropped",
            resolution=(resolution or "") + " (demande du questionnaire)",
        )
    cm.record(
        session,
        e,
        "ic_qci_followup",
        f.id,
        "update",
        None,
        {"status": status},
        author,
        justification=resolution,
    )
    session.commit()
    return f


def followups(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [followup_out(f) for f in _all(session, IcQciFollowup, e)]


# ------------------------------------------------------------------ tableau de bord (completude documentaire uniquement)
def _progress(rows: list[tuple[IcQciItem, IcQciAnswer | None]]) -> dict[str, Any]:
    app = [(i, a) for i, a in rows if i.scope_state != "excluded"]
    answered = [(i, a) for i, a in app if a and a.value != "not_filled"]
    return {
        "applicable": len(app),
        "answered": len(answered),
        "not_filled": len(app) - len(answered),
        "percent": round(100 * len(answered) / len(app)) if app else 0,
    }


def _scoped_rows(
    rows: list[tuple[IcQciItem, IcQciAnswer | None]], cycle: str | None, domain: str | None
) -> list[tuple[IcQciItem, IcQciAnswer | None]]:
    out = rows
    if cycle:
        out = [
            (i, a)
            for i, a in out
            if (cycle in (i.cycle_keys or [])) or (cycle == "transversal" and not i.cycle_keys)
        ]
    if domain:
        out = [(i, a) for i, a in out if i.domain == domain]
    return out


def _contradictions(
    session: Session, e: AuditEngagement, rows: list[tuple[IcQciItem, IcQciAnswer | None]], cycle: str | None
) -> dict[str, int]:
    """Contradictions PROPRES au perimetre demande : celles citees par les reponses du perimetre + celles de l'etape II dont le cycle
    est celui du filtre. Une contradiction de l'etape II sans cycle n'est jamais attribuee a un cycle (comptee a part)."""
    kn = [
        it
        for it in ks.live(session, KnItem, e)
        if it.kind == "contradiction" and it.status in {"open", "in_progress"}
    ]
    answers = sum(
        1
        for i, a in rows
        if a and i.scope_state != "excluded" and a.value != "not_filled" and a.contradiction_refs
    )
    if cycle and cycle != "transversal":
        mine = sum(1 for it in kn if it.cycle_key == cycle)
        return {
            "total": answers + mine,
            "from_answers": answers,
            "step2": mine,
            "step2_without_cycle": sum(1 for it in kn if not it.cycle_key),
        }
    if cycle == "transversal":
        return {
            "total": answers + sum(1 for it in kn if not it.cycle_key),
            "from_answers": answers,
            "step2": sum(1 for it in kn if not it.cycle_key),
            "step2_without_cycle": 0,
        }
    return {
        "total": answers + len(kn),
        "from_answers": answers,
        "step2": len(kn),
        "step2_without_cycle": sum(1 for it in kn if not it.cycle_key),
    }


def dashboard(
    session: Session, e: AuditEngagement, cycle: str | None = None, domain: str | None = None
) -> dict[str, Any]:
    all_rows = _items_answers(session, e)
    rows = _scoped_rows(all_rows, cycle, domain)
    cyc = _cycle_status(session, e)
    outs = {i.id: item_out(session, e, i, a, cyc) for i, a in rows}
    app = [(i, a) for i, a in rows if i.scope_state != "excluded"]
    ans = [(i, a, outs[i.id]["answer"]) for i, a in app if a]
    filled = [(i, a, o) for i, a, o in ans if a.value != "not_filled"]
    contra = _contradictions(session, e, rows, cycle)
    open_contra = contra["total"]
    by_cycle: dict[str, Any] = {}
    for k in sorted({c for i, _a in all_rows for c in (i.cycle_keys or [])}):
        by_cycle[k] = {
            "label": next((c["label"] for c in lib.CYCLES if c["key"] == k), k),
            "plan_status": cyc.get(k),
            "open_contradictions": _contradictions(session, e, _scoped_rows(all_rows, k, None), k)["total"],
            **_progress([(i, a) for i, a in all_rows if k in (i.cycle_keys or [])]),
        }
    by_cycle["transversal"] = {
        "label": "Transversal (sans cycle)",
        "plan_status": None,
        "open_contradictions": _contradictions(
            session, e, _scoped_rows(all_rows, "transversal", None), "transversal"
        )["total"],
        **_progress([(i, a) for i, a in all_rows if not i.cycle_keys]),
    }
    by_domain = {
        g: {"label": v[0], **_progress([(i, a) for i, a in all_rows if i.domain == g])}
        for g, v in ref.GROUPS.items()
    }
    fu = _all(session, IcQciFollowup, e)
    return {
        "instantiated": len(all_rows) > 0, "scope": {"cycle": cycle, "domain": domain}, "contradictions": contra, "library_version": qr.LIBRARY_VERSION, "library_status": qr.LIBRARY_STATUS,
        "counts": {
            "questions": len(rows), "applicable": len(app), "excluded": len(rows) - len(app), "filled": len(filled), "not_filled": len(app) - len(filled),
            "yes": sum(1 for _i, a, _o in filled if a.value == "yes"), "no": sum(1 for _i, a, _o in filled if a.value == "no"), "na": sum(1 for _i, a, _o in filled if a.value == "na"),
            "declared": sum(1 for _i, a, _o in filled if a.basis == "declared"), "documented": sum(1 for _i, a, _o in filled if a.basis == "documented"),
            "observed": sum(1 for _i, a, _o in filled if a.basis == "observed"), "corroborated": sum(1 for _i, a, _o in filled if a.basis == "corroborated"),
            "investigating": sum(1 for _i, a, _o in ans if a.flag == "investigating"), "insufficient": sum(1 for _i, a, _o in ans if a.flag == "insufficient"),
            "open_contradictions": open_contra, "with_missing_info": sum(1 for _i, a, _o in ans if a.missing_info),
            "source_changed": sum(1 for _i, _a, o in ans if o and o["source_alerts"]), "needs_review": sum(1 for _i, _a, o in filled if o and o["needs_review"]),
            "reviewed": sum(1 for _i, _a, o in filled if o and o["effective_review_state"] == "reviewed"),
            "not_linked": sum(1 for i, a in app if _unlinked(i, a)), "library_updates": sum(1 for o in outs.values() if o["library_update_available"]),
            "followups_open": sum(1 for f in fu if f.status == "open"), "followups_total": len(fu),
        },
        "progress": _progress(rows), "by_cycle": by_cycle, "by_domain": by_domain,
        "reading_note": "L'avancement mesure la complétude documentaire du questionnaire, pas l'efficacité des contrôles : aucun score n'est calculé à partir des Oui et des Non ; un questionnaire rempli à 100 % ne signifie pas que le contrôle interne est efficace.",
        "caveats": [qr.GENERIC_NOTE],
    }  # fmt: skip


# ------------------------------------------------------------------ revue du questionnaire
def _fingerprint(session: Session, e: AuditEngagement) -> str:
    h = hashlib.sha256()
    for i, a in _items_answers(session, e):
        h.update(
            f"{i.id}|{i.version}|{i.scope_state}|{a.id if a else ''}|{len(a.history) if a else 0}|{a.value if a else ''}|{a.review_state if a else ''};".encode()
        )
    return h.hexdigest()[:16]


def dossier(session: Session, e: AuditEngagement) -> IcQciDossier:
    d = session.get(IcQciDossier, e.id)
    if d is None:
        d = IcQciDossier(engagement_id=e.id, reserves=[], snapshot={}, history=[])
        session.add(d)
        session.flush()
    return d


def dossier_state(session: Session, e: AuditEngagement) -> dict[str, Any]:
    d = dossier(session, e)
    changed = d.status == "reviewed" and (d.snapshot or {}).get("fingerprint") != _fingerprint(session, e)
    dash = dashboard(session, e)["counts"]
    return {
        "status": "to_review" if changed else d.status, "status_label": "À revoir après modification" if changed else qr.REVIEW_STATES.get(d.status, d.status),
        "stored_status": d.status, "version": d.version, "reviewer": d.reviewer, "reviewed_at": _iso(d.reviewed_at), "note": d.note, "reserves": d.reserves,
        "history": d.history, "changed_since_review": changed, "open_points": {"needs_review": dash["needs_review"], "open_contradictions": dash["open_contradictions"], "not_filled": dash["not_filled"]},
        "note_scope": "La revue du questionnaire n'est pas la validation du contrôle interne ; les réserves documentées ne transforment jamais une réponse insuffisamment étayée en conclusion positive.",
    }  # fmt: skip


def review_dossier(
    session: Session,
    e: AuditEngagement,
    author: str,
    state: str,
    note: str | None,
    reserves: list[Any] | None,
) -> dict[str, Any]:
    svc.ensure_open(e)
    d = dossier(session, e)
    if state not in {"draft", "in_review", "reviewed"}:
        raise ValidationFailure("État de revue inconnu (brouillon, en revue, revu).")
    res = [
        {
            "text": str(r.get("text") if isinstance(r, dict) else r).strip(),
            "by": author,
            "at": cm.now().isoformat(),
        }
        for r in (reserves or [])
        if str(r.get("text") if isinstance(r, dict) else r).strip()
    ]
    if state == "reviewed":
        if dashboard(session, e)["counts"]["needs_review"]:
            raise ConflictError(
                "Revue refusée : des réponses dont une source a changé n'ont pas été reconfirmées."
            )
        d.version += 1
        d.snapshot = {"fingerprint": _fingerprint(session, e), "counts": dashboard(session, e)["counts"]}
    old = d.status
    d.status, d.reviewer, d.reviewed_at, d.note = state, author, cm.now(), note
    d.reserves = [*d.reserves, *res]
    d.history = [
        *d.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "from": old,
            "to": state,
            "note": note,
            "reserves": len(res),
            "version": d.version,
        },
    ]
    cm.record(
        session,
        e,
        "ic_qci_dossier",
        e.id,
        "review",
        {"status": old},
        {"status": state, "version": d.version},
        author,
        justification=note,
    )
    session.commit()
    return dossier_state(session, e)


# ------------------------------------------------------------------ preparation du LOT C
def lot_c_readiness(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Controles susceptibles de necessiter un test de conformite, avec leur dossier. Aucun test n'est cree, aucune taille
    d'echantillon n'est determinee, aucune conclusion sur le fonctionnement n'est tiree : l'auditeur retient, modifie ou ecarte."""
    rows = _items_answers(session, e)
    ctrls = [c for c in _all(session, IcControl, e) if c.identification_status == "identified"]
    risks = {r.id: r.title for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))}
    objs = {o.id: o.title for o in _all(session, IcObjective, e)}
    decisions = {
        f.control_id: f for f in _all(session, IcQciFollowup, e) if f.kind == "test_need" and f.control_id
    }
    out = []
    for c in ctrls:
        linked = [(i, a) for i, a in rows if a and c.id in (a.control_ids or [])]
        if not linked:
            continue
        contra = [f"{i.code} : contradiction signalée" for i, a in linked if a.contradiction_refs]
        for i, _a in linked:
            for r in qs.knowledge(session, e, i)["by_basis"]["contradictory"]:
                contra.append(f"{i.code} : {r['label']}")
        contra = list(dict.fromkeys(contra))
        missing = list(dict.fromkeys([m for _i, a in linked for m in (a.missing_info or [])]))
        if not c.frequency and "frequency" not in (c.unknown_fields or []):
            missing.append("Fréquence non renseignée")
        if not c.actor_ids and "actor_ids" not in (c.unknown_fields or []):
            missing.append("Responsable non renseigné")
        if not c.expected_documents:
            missing.append("Justificatifs attendus non renseignés")
        why = []
        bases = {a.basis for _i, a in linked if a.value in {"yes", "no"}}
        if bases and bases <= {"declared"}:
            why.append("Réponses uniquement déclaratives : non corroborées")
        if contra:
            why.append("Contradiction ou divergence à lever")
        if any(a.value == "no" for _i, a in linked):
            why.append("Au moins une réponse « Non » : à documenter (sans conclure à une faiblesse)")
        if any(a.flag for _i, a in linked):
            why.append("Investigation ou informations insuffisantes signalées")
        d = decisions.get(c.id)
        out.append({
            "control_id": c.id, "title": c.title, "version": c.version, "risks": [risks.get(r, r) for r in c.risk_ids], "objectives": [objs.get(o, o) for o in c.objective_ids],
            "questions": [{"id": i.id, "code": i.code, "question": i.question, "value": a.value, "value_label": qr.VALUES[a.value], "basis": a.basis, "basis_label": qr.BASES.get(a.basis or "")} for i, a in linked],
            "contradictions": contra, "frequency": c.frequency or "Inconnue", "frequency_known": bool(c.frequency), "owner_known": bool(c.actor_ids),
            "expected_documents": c.expected_documents, "period": f"{e.date_from} → {e.date_to}", "missing": list(dict.fromkeys(missing)),
            "justification": "; ".join(why) or "Contrôle relié à une réponse du questionnaire ; aucune réponse n'établit sa conception, sa mise en œuvre ni son efficacité.",
            "decision": ({"followup_id": d.id, "status": d.status, "note": d.resolution or d.detail} if d else None),
        })  # fmt: skip
    return {
        "proposals": out, "note": "Propositions de préparation : aucun test n'est créé, aucune taille d'échantillon n'est déterminée, aucune conclusion sur le fonctionnement n'est tirée. Le moteur des tests relève du lot C.",
        "count": len(out), "retained": sum(1 for p in out if p["decision"] and p["decision"]["status"] == "open"),
    }  # fmt: skip


def decide_test_need(
    session: Session, e: AuditEngagement, control_id: str, author: str, decision: str, note: str | None
) -> IcQciFollowup:
    """Decision de l'auditeur sur une proposition : retenir (demande de test ouverte), ecarter (motivee), ou remettre a plus tard."""
    svc.ensure_open(e)
    c = _check_ids(session, e, IcControl, [control_id], "Contrôle")[0]
    ctl = session.get(IcControl, c)
    assert ctl is not None
    if decision not in {"retain", "drop"}:
        raise ValidationFailure("Décision inconnue (retenir, écarter).")
    if decision == "drop":
        cm.clean(note, "Motif de l'écartement", 5)
    f = next(
        (x for x in _all(session, IcQciFollowup, e) if x.kind == "test_need" and x.control_id == c), None
    )
    if f is None:
        f = IcQciFollowup(
            engagement_id=e.id,
            kind="test_need",
            title=f"Test de conformité à envisager : {ctl.title}",
            control_id=c,
            created_by=author,
            source_refs=[],
            answer_snapshot={},
        )
        session.add(f)
    f.status, f.detail, f.resolution = (
        ("open", note, None) if decision == "retain" else ("dropped", f.detail, note)
    )
    session.flush()
    cm.record(
        session,
        e,
        "ic_qci_followup",
        f.id,
        "test_need",
        None,
        {"decision": decision, "control": ctl.title},
        author,
        justification=note,
    )
    session.commit()
    return f


def counts_by_value(session: Session, e: AuditEngagement) -> dict[str, int]:
    return dict(Counter((a.value if a else "not_filled") for _i, a in _items_answers(session, e)))


# ------------------------------------------------------------------ association assistee des themes
def link_theme(
    session: Session,
    e: AuditEngagement,
    iid: str,
    author: str,
    kind: str,
    source_id: str,
    ref: str = "",
    note: str | None = None,
) -> IcQciThemeLink:
    """Associe un element de l'etape II non etiquete au theme de la question (decision de l'auditeur, tracee, retirable)."""
    svc.ensure_open(e)
    it = _item(session, e, iid)
    if not it.theme_key:
        raise ValidationFailure(
            "Cette question n'est pas rattachée à un thème : l'association concerne les questions de la bibliothèque."
        )
    if qs.resolve(session, e, kind, source_id, ref) is None or kind not in {
        "interview",
        "observation",
        "procedure",
        "process_node",
        "evidence",
    }:
        raise ValidationFailure("Élément de l'étape II introuvable dans cette mission.")
    row = session.scalars(
        select(IcQciThemeLink).where(
            IcQciThemeLink.engagement_id == e.id,
            IcQciThemeLink.theme_key == it.theme_key,
            IcQciThemeLink.kind == kind,
            IcQciThemeLink.source_id == source_id,
            IcQciThemeLink.ref == ref,
        )
    ).first()
    if row is not None and row.removed_at is None:
        raise ConflictError("Élément déjà associé à ce thème.")
    if row is None:
        row = IcQciThemeLink(
            engagement_id=e.id,
            theme_key=it.theme_key,
            kind=kind,
            source_id=source_id,
            ref=ref,
            created_by=author,
        )
        session.add(row)
    row.removed_at, row.note, row.created_by = None, note, author
    session.flush()
    cm.record(
        session,
        e,
        "ic_qci_theme_link",
        row.id,
        "link",
        None,
        {"theme": it.theme_key, "kind": kind, "source": source_id},
        author,
    )
    session.commit()
    return row


def unlink_theme(session: Session, e: AuditEngagement, link_id: str, author: str) -> None:
    svc.ensure_open(e)
    row: IcQciThemeLink = cm.get_row(session, IcQciThemeLink, link_id, e, "Association")
    row.removed_at = cm.now()
    cm.record(session, e, "ic_qci_theme_link", row.id, "unlink", {"theme": row.theme_key}, None, author)
    session.commit()
