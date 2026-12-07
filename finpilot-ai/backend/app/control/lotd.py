"""LOT D — vues transversales et decisions : appreciations de la separation des taches et des autorisations (reutilise `ic_assessment`),
tableau de bord combine, enrichissement de la matrice, actualisation motivee du risque lie au controle (workflow sur `ic_risk_proposal`),
decision explicite sur le caractere provisoire (`ic_risk_basis`), risque partage entre processus, contrats de preparation des lots E et F.

Aucune conclusion automatique, aucun score, aucune modification silencieuse de `PlanRisk.control_level`, aucun risque residuel, aucun
constat de faiblesse cree (consolidation au lot F), aucun moteur ITGC (lot E)."""

from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import authz, ctest, evid, lotc, sod
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnProcess, KnRiskLink, KnSystem
from app.persistence.lotc_models import IcAssessment, IcException, IcRiskProposal, IcTest
from app.persistence.lotd_models import IcAuthRule, IcRiskBasis, IcSodCandidate
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanRisk
from app.planning import common as cm

KINDS = {"sod": "Séparation des tâches", "authorization": "Autorisations et validations"}
RESULTS = {
    "sod": {"not_assessed": "Non évaluée", "no_issue_on_scope": "Aucune incompatibilité retenue sur le périmètre examiné", "issues_identified": "Incompatibilités identifiées sur le périmètre", "inconclusive": "Non concluante"},
    "authorization": {"not_assessed": "Non évaluée", "no_exception_on_scope": "Autorisations conformes aux règles documentées sur le périmètre testé", "exceptions_identified": "Exceptions d'autorisation identifiées sur le périmètre testé", "inconclusive": "Non concluante"},
}  # fmt: skip
POSITIVE = {"sod": "no_issue_on_scope", "authorization": "no_exception_on_scope"}
NEGATIVE = {"sod": "issues_identified", "authorization": "exceptions_identified"}
REVIEW_STATES = {"draft": "Brouillon", "in_review": "En revue", "reviewed": "Revu", "to_review": "À revoir après modification"}
EDITABLE = ["title", "scope", "period_from", "period_to", "risk_ids", "process_ids", "test_ids", "evidence_ids", "limits", "conclusion", "result"]
EXT_KEYS = ["candidate_ids", "auth_rule_ids", "delegation_ids", "control_ids", "exception_ids", "compensating_notes"]
LEVELS = {"low", "moderate", "high"}
NOTE = (
    "Appréciation PROFESSIONNELLE motivée : une conclusion positive ne repose jamais sur la seule absence de candidats ou d'exceptions (une matrice "
    "incomplète peut ne produire aucun candidat ; l'absence d'exception dans un échantillon ne démontre pas l'efficacité globale du contrôle)."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def _d(v: Any, what: str) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError as exc:
        raise ValidationFailure(f"{what} : date invalide (AAAA-MM-JJ).") from exc


def _hist(row: Any, author: str, action: str, **extra: Any) -> None:
    row.history = [*(row.history or []), {"at": cm.now().isoformat(), "by": author, "action": action, **extra}]


# ------------------------------------------------------------------ appreciations (separation des taches / autorisations)
def _a(session: Session, e: AuditEngagement, aid: str) -> IcAssessment:
    a: IcAssessment = cm.get_row(session, IcAssessment, aid, e, "Appréciation")
    if a.removed_at is not None or a.kind not in KINDS:
        raise ValidationFailure("Appréciation introuvable (séparation des tâches / autorisations).")
    return a


def _ids(session: Session, model: Any, ids: Any, e: AuditEngagement, what: str) -> list[str]:
    return cm.ids_in_mission(session, model, list(ids or []), e, what)


def _basis_snapshot(session: Session, e: AuditEngagement, ext: dict[str, Any], test_ids: list[str]) -> dict[str, Any]:
    cands = {c.id: c.input_hash for c in sod.candidates_of(session, e) if c.id in (ext.get("candidate_ids") or [])}
    rules = {r.id: authz.rule_fingerprint(r) for r in authz.rules_of(session, e) if r.id in (ext.get("auth_rule_ids") or [])}
    tests = {t.id: t.version for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id)) if t.id in test_ids}
    return {"candidates": cands, "rules": rules, "tests": tests}


def _normalise(session: Session, e: AuditEngagement, kind: str, cur: dict[str, Any], f: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    st = {**cur, **{k: v for k, v in f.items() if k in EDITABLE}}
    ext = {**{k: [] for k in EXT_KEYS}, **cur.get("ext", {}), **{k: f[k] for k in EXT_KEYS if k in f}}
    for k in ("period_from", "period_to"):
        st[k] = _d(st.get(k), k)
    if st.get("period_from") and st.get("period_to") and st["period_to"] < st["period_from"]:
        raise ValidationFailure("Période incohérente.")
    for k, model, what in (("test_ids", IcTest, "Test"), ("process_ids", KnProcess, "Processus")):
        st[k] = _ids(session, model, st.get(k), e, what)
    st["risk_ids"] = _ids(session, PlanRisk, st.get("risk_ids"), e, "Risque")
    ext["candidate_ids"] = _ids(session, IcSodCandidate, ext["candidate_ids"], e, "Candidat")
    ext["auth_rule_ids"] = _ids(session, IcAuthRule, ext["auth_rule_ids"], e, "Règle d'autorisation")
    ext["control_ids"] = _ids(session, IcControl, ext["control_ids"], e, "Contrôle")
    ext["exception_ids"] = _ids(session, IcException, ext["exception_ids"], e, "Exception")
    if st.get("result") not in RESULTS[kind]:
        raise ValidationFailure("Résultat inconnu pour ce type d'appréciation.")
    return st, ext


def _check_result(session: Session, e: AuditEngagement, kind: str, st: dict[str, Any], ext: dict[str, Any]) -> None:
    res = st["result"]
    if res == "not_assessed":
        return
    if len((st.get("conclusion") or "").strip()) < 20:
        raise ValidationFailure("Conclusion motivée obligatoire (20 caractères au moins).")
    if res == "inconclusive":
        return
    if not (st.get("scope") or "").strip() or not st.get("period_from") or not st.get("period_to"):
        raise ValidationFailure("Périmètre et période obligatoires pour une conclusion positive ou négative.")
    cands = [c for c in sod.candidates_of(session, e) if c.id in ext["candidate_ids"]]
    tests = [session.get(IcTest, t) for t in st["test_ids"]]
    exc = [x for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None))) if x.id in ext["exception_ids"] or x.test_id in st["test_ids"]]
    if res == POSITIVE[kind]:
        if len((st.get("limits") or "").strip()) < 15:
            raise ValidationFailure("Une conclusion positive exige l'exposé des limites (15 caractères au moins) : l'absence de candidats ou d'exceptions ne démontre pas l'efficacité.")
        if kind == "sod":
            bad = [c.rule_key for c in cands if c.state in {"to_examine", "insufficient", "potential", "observed", "comp_to_verify"} or (c.stale or {}).get("needs_reconfirmation")]
            if bad:
                raise ConflictError("Conclusion positive refusée : des candidats restent non décidés, constatés, potentiels ou à reconfirmer (" + ", ".join(sorted(set(bad))) + ").")
            decided = [c for c in cands if c.decided_by and c.state != "obsolete"]
            ok_tests = [t for t in tests if t is not None and t.conclusion == "effective" and t.work_state in {"reviewed", "concluded"}]
            if not decided and not ok_tests:
                raise ConflictError("Conclusion positive refusée : elle ne peut reposer sur la seule absence de candidats détectés (examiner au moins un candidat ou s'appuyer sur un test concluant revu).")
        else:
            ok_tests = [t for t in tests if t is not None and t.conclusion == "effective" and t.work_state in {"reviewed", "concluded"}]
            if not ok_tests:
                raise ConflictError("Conclusion positive refusée : au moins un test d'autorisation concluant et revu est requis (l'absence d'exception dans un échantillon ne suffit pas).")
            rules = [r for r in authz.rules_of(session, e) if r.id in ext["auth_rule_ids"]]
            weak = [r.key for r in rules if authz.rule_status(session, e, r)["status"] != "ready"]
            if weak:
                raise ConflictError("Conclusion positive refusée : règle(s) non prêtes (ambiguës, obsolètes ou incohérentes) : " + ", ".join(weak))
            if any(x.decision in {"open", "deepen"} for x in exc):
                raise ConflictError("Conclusion positive refusée : des exceptions d'autorisation restent ouvertes ou à approfondir.")
    elif res == NEGATIVE[kind] and not cands and not exc:
        raise ConflictError("Conclusion négative : rattachez au moins un candidat examiné ou une exception.")


def create_assessment(session: Session, e: AuditEngagement, author: str, kind: str, **f: Any) -> IcAssessment:
    svc.ensure_open(e)
    if kind not in KINDS:
        raise ValidationFailure("Type inconnu (sod, authorization).")
    cur: dict[str, Any] = {"result": "not_assessed", "period_from": e.date_from, "period_to": e.date_to, "title": KINDS[kind], "risk_ids": [], "process_ids": [], "test_ids": [], "evidence_ids": []}
    st, ext = _normalise(session, e, kind, cur, f)
    _check_result(session, e, kind, st, ext)
    ext["basis"] = _basis_snapshot(session, e, ext, st["test_ids"])
    a = IcAssessment(engagement_id=e.id, kind=kind, control_id="", control_version=0, created_by=author, history=[], ext=ext, **{k: st.get(k) for k in EDITABLE})
    session.add(a)
    session.flush()
    cm.record(session, e, "ic_assessment", a.id, "create", None, {"kind": kind, "result": a.result}, author)
    session.commit()
    return a


def update_assessment(session: Session, e: AuditEngagement, aid: str, author: str, reason: str | None = None, **f: Any) -> IcAssessment:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    cur = {k: getattr(a, k) for k in EDITABLE} | {"ext": a.ext}
    st, ext = _normalise(session, e, a.kind, cur, f)
    _check_result(session, e, a.kind, st, ext)
    ch = {k: v for k, v in st.items() if k in EDITABLE and getattr(a, k) != v} | {k: ext[k] for k in EXT_KEYS if ext.get(k) != (a.ext or {}).get(k)}
    if not ch:
        return a
    prev = {k: (_iso(getattr(a, k)) if isinstance(getattr(a, k), date) else getattr(a, k)) for k in EDITABLE} | {"ext": dict(a.ext or {})}
    _hist(a, author, "update", version=a.version, reason=reason, previous=prev)
    for k in EDITABLE:
        setattr(a, k, st[k])
    ext["basis"] = _basis_snapshot(session, e, ext, st["test_ids"])
    a.ext = ext
    a.version += 1
    if a.review_state in {"reviewed", "in_review"}:
        a.review_state = "to_review"
    cm.record(session, e, "ic_assessment", a.id, "update", None, {"result": a.result, "version": a.version}, author, justification=reason)
    session.commit()
    return a


def stale_reasons(session: Session, e: AuditEngagement, a: IcAssessment) -> dict[str, Any]:
    b = (a.ext or {}).get("basis") or {}
    reasons: list[str] = []
    cands = {c.id: c for c in sod.candidates_of(session, e)}
    for cid, h in (b.get("candidates") or {}).items():
        c = cands.get(cid)
        if c is None:
            reasons.append("Candidat supprimé")
        elif c.input_hash != h or c.state == "obsolete":
            reasons.append(f"Candidat {c.rule_key} modifié ou devenu obsolète depuis l'appréciation")
    rules = {r.id: r for r in authz.rules_of(session, e)}
    for rid, fp in (b.get("rules") or {}).items():
        r = rules.get(rid)
        if r is None:
            reasons.append("Règle d'autorisation supprimée")
        elif authz.rule_fingerprint(r) != fp or authz.check_rule(session, e, r)["stale"]:
            reasons.append(f"Règle {r.key} modifiée ou source modifiée depuis l'appréciation")
    for tid, v in (b.get("tests") or {}).items():
        t = session.get(IcTest, tid)
        if t is None or t.removed_at is not None:
            reasons.append("Test supprimé")
        elif t.version != v or ctest.stale(session, e, t)["stale"]:
            reasons.append(f"Test « {t.title} » modifié ou obsolète depuis l'appréciation")
    reasons += evid.stale_reasons_for(session, e, "assessment", a.id)
    return {"stale": bool(reasons), "reasons": reasons}


def assessment_out(session: Session, e: AuditEngagement, a: IcAssessment) -> dict[str, Any]:
    st = stale_reasons(session, e, a)
    eff = "to_review" if st["stale"] and a.review_state in {"reviewed", "in_review"} else a.review_state
    ext = {**{k: [] for k in EXT_KEYS}, **(a.ext or {})}
    exc = [x for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None))) if x.id in ext["exception_ids"] or x.test_id in (a.test_ids or [])]
    cands = [c for c in sod.candidates_of(session, e) if c.id in ext["candidate_ids"]]
    return {
        "id": a.id, "kind": a.kind, "kind_label": KINDS[a.kind], "title": a.title, "scope": a.scope, "period_from": _iso(a.period_from), "period_to": _iso(a.period_to), "risk_ids": a.risk_ids, "process_ids": a.process_ids, "test_ids": a.test_ids,
        "evidence_ids": a.evidence_ids, "limits": a.limits, "conclusion": a.conclusion, "result": a.result, "result_label": RESULTS[a.kind].get(a.result, a.result), "candidate_ids": ext["candidate_ids"], "auth_rule_ids": ext["auth_rule_ids"],
        "delegation_ids": ext["delegation_ids"], "control_ids": ext["control_ids"], "exception_ids": ext["exception_ids"], "compensating_notes": ext["compensating_notes"],
        "candidates": [{"id": c.id, "rule": c.rule_key, "state": c.state, "state_label": sod.CANDIDATE_STATES.get(c.state)} for c in cands], "exceptions": [{"id": x.id, "item": x.item_ref, "decision": x.decision} for x in exc],
        "review_state": a.review_state, "effective_review_state": eff, "effective_review_label": REVIEW_STATES.get(eff, eff), "review_by": a.review_by, "review_note": a.review_note, "stale": st, "version": a.version, "history": a.history,
        "created_by": a.created_by, "note": NOTE,
    }  # fmt: skip


def list_assessments(session: Session, e: AuditEngagement, kind: str | None = None) -> list[dict[str, Any]]:
    q = select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None), IcAssessment.kind.in_(list(KINDS))).order_by(IcAssessment.created_at)
    return [assessment_out(session, e, a) for a in session.scalars(q) if not kind or a.kind == kind]


def review_assessment(session: Session, e: AuditEngagement, aid: str, author: str, state: str, note: str | None) -> IcAssessment:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    if state not in {"draft", "in_review", "reviewed"}:
        raise ValidationFailure("État de revue inconnu.")
    if state == "reviewed":
        if a.result == "not_assessed":
            raise ConflictError("Une appréciation non conclue ne peut pas être marquée revue.")
        if stale_reasons(session, e, a)["stale"]:
            raise ConflictError("Revue refusée : une source ou un candidat a changé ; reconfirmez l'appréciation d'abord.")
        editors = {a.created_by, *(h["by"] for h in a.history or [] if h.get("action") in {"update", "reconfirm"})}
        if author.strip().casefold() in {x.strip().casefold() for x in editors if x}:
            raise ConflictError("Le réviseur doit être une autre personne que les rédacteurs de l'appréciation (visas déclaratifs).")
    old = a.review_state
    a.review_state, a.review_by, a.review_note = state, author, note
    _hist(a, author, "review", **{"from": old, "to": state, "note": note})
    cm.record(session, e, "ic_assessment", a.id, "review", {"review_state": old}, {"review_state": state}, author, justification=note)
    session.commit()
    return a


def reconfirm_assessment(session: Session, e: AuditEngagement, aid: str, author: str, justification: str | None) -> IcAssessment:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    st = stale_reasons(session, e, a)
    if not st["stale"]:
        raise ConflictError("Aucun changement à prendre en compte.")
    if any("supprimé" in r for r in st["reasons"]):
        raise ConflictError("Une source est supprimée : modifiez l'appréciation au lieu de la reconfirmer.")
    why = cm.clean(justification, "Justification de la reconfirmation", 20)
    _check_result(session, e, a.kind, {**{k: getattr(a, k) for k in EDITABLE}, "test_ids": a.test_ids}, {**{k: [] for k in EXT_KEYS}, **(a.ext or {})})
    _hist(a, author, "reconfirm", note=why, stale=st)
    ext = dict(a.ext or {})
    ext["basis"] = _basis_snapshot(session, e, ext, a.test_ids or [])
    a.ext = ext
    a.version += 1
    a.review_state = "in_review"
    cm.record(session, e, "ic_assessment", a.id, "reconfirm", None, None, author, justification=why)
    evid.acknowledge_reconfirmation(session, e, "assessment", a.id, author, why)
    session.commit()
    return a


def remove_assessment(session: Session, e: AuditEngagement, aid: str, author: str) -> None:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    a.removed_at = cm.now()
    cm.record(session, e, "ic_assessment", a.id, "remove", {"kind": a.kind}, None, author)
    session.commit()


# ------------------------------------------------------------------ tableau de bord combine et matrice
def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    ass = list_assessments(session, e)
    return {
        "sod": sod.dashboard(session, e), "authorization": authz.dashboard(session, e),
        "assessments": {k: dict(Counter(a["result"] for a in ass if a["kind"] == k)) for k in KINDS} | {"stale": sum(1 for a in ass if a["stale"]["stale"]), "to_review": sum(1 for a in ass if a["effective_review_state"] in {"in_review", "to_review"})},
        "risk_proposals": dict(Counter(p["status"] for p in lotc.list_proposals(session, e))), "risk_basis": dict(Counter(b.decision for b in basis_of(session, e) if b.state == "current")),
        "reading_note": "Avancement documentaire uniquement : aucun score global, aucune mesure du niveau réel de maîtrise du contrôle interne.",
    }  # fmt: skip


def control_summary(session: Session, e: AuditEngagement, control_id: str) -> dict[str, Any]:
    """Projection pour la matrice risques–controles (LOT D) : jamais de stockage parallele des conclusions."""
    c = session.get(IcControl, control_id)
    risks = set(c.risk_ids or []) if c else set()
    tests = [t for t in ctest.listing(session, e, control_id) if any((a.rule or {}).get("type", "").startswith("auth_") for a in ctest.attributes_of(session, e, t["id"]))]
    rules = [r for r in authz.rules_of(session, e) if any(a["actor_id"] for a in r.authorities or [])]
    ass = [a for a in list_assessments(session, e) if risks & set(a["risk_ids"]) or control_id in a["control_ids"]]
    return {
        "sod": sod.control_summary(session, e, control_id),
        "authorization": {"tests": [{"id": t["id"], "title": t["title"], "conclusion": t["conclusion_label"], "exceptions": t["stats"]["exception_results"], "period": [t["period_from"], t["period_to"]], "stale": t["stale"]["stale"]} for t in tests],
                          "rules": [{"id": r.id, "key": r.key, "title": r.title, "status": authz.rule_status(session, e, r)["status"]} for r in rules if r.process_id and c and r.process_id in (c.process_ids or [])]},
        "assessments": [{"id": a["id"], "kind": a["kind"], "result": a["result_label"], "review": a["effective_review_label"], "stale": a["stale"]["stale"], "period": [a["period_from"], a["period_to"]], "limits": a["limits"]} for a in ass],
    }  # fmt: skip


# ------------------------------------------------------------------ actualisation motivee du risque lie au controle (backlog R10)
def _p(session: Session, e: AuditEngagement, pid: str) -> IcRiskProposal:
    p: IcRiskProposal = cm.get_row(session, IcRiskProposal, pid, e, "Proposition")
    if p.removed_at is not None:
        raise ValidationFailure("Proposition retirée.")
    return p


def _p_hist(p: IcRiskProposal, author: str, action: str, **extra: Any) -> None:
    p.history = [*(p.history or []), {"at": cm.now().isoformat(), "by": author, "action": action, **extra}]


def proposal_examine(session: Session, e: AuditEngagement, pid: str, author: str, note: str | None) -> IcRiskProposal:
    svc.ensure_open(e)
    p = _p(session, e, pid)
    if p.status not in {"proposed", "more_info"}:
        raise ConflictError("Seule une proposition nouvelle ou en attente de complément peut être mise à l'examen.")
    old = p.status
    p.status = "examining"
    _p_hist(p, author, "examine", **{"from": old, "note": note})
    cm.record(session, e, "ic_risk_proposal", p.id, "examine", None, None, author, justification=note)
    session.commit()
    return p


def proposal_decide(session: Session, e: AuditEngagement, pid: str, author: str, decision: str, note: str | None, retained_level: str | None = None) -> IcRiskProposal:
    """Acceptation (niveau retenu explicite), refus motive ou demande de complement. N'ecrit JAMAIS dans `plan_risk` : voir `proposal_apply`."""
    svc.ensure_open(e)
    p = _p(session, e, pid)
    if decision not in {"accept", "refuse", "more_info"}:
        raise ValidationFailure("Décision inconnue (accept, refuse, more_info).")
    if p.status not in {"proposed", "examining", "more_info"}:
        raise ConflictError("Cette proposition n'est plus décidable (déjà acceptée, refusée, appliquée ou retirée).")
    why = cm.clean(note, "Motivation de la décision", 15)
    if decision == "accept":
        if retained_level not in LEVELS:
            raise ValidationFailure("Niveau retenu explicite obligatoire (low, moderate, high) : il peut différer du niveau proposé.")
        p.retained_level, p.status = retained_level, "accepted"
    else:
        p.status = "refused" if decision == "refuse" else "more_info"
    p.decision_note, p.decided_by, p.decided_at = why, author, cm.now()
    _p_hist(p, author, decision, note=why, retained_level=retained_level)
    cm.record(session, e, "ic_risk_proposal", p.id, decision, None, {"retained": retained_level}, author, justification=why)
    session.commit()
    return p


def proposal_apply(session: Session, e: AuditEngagement, pid: str, author: str, comment: str | None = None) -> IcRiskProposal:
    """Applique une proposition ACCEPTEE par le mecanisme de planification existant (`planning.risks.update`) : refuse si la planification est
    validee (ouvrir une revision). Conserve le niveau precedent et le niveau retenu."""
    from app.planning import risks as pr

    svc.ensure_open(e)
    p = _p(session, e, pid)
    if p.status != "accepted" or p.retained_level not in LEVELS:
        raise ConflictError("Seule une proposition acceptée (niveau retenu explicite) peut être appliquée à la planification.")
    r = session.get(PlanRisk, p.risk_id)
    if r is None or r.engagement_id != e.id:
        raise ValidationFailure("Risque introuvable dans cette mission.")
    before = r.control_level
    rationale = cm.clean(f"{p.decision_note or ''} — {comment or ''} (proposition {p.id[:8]})", "Justification", 10)
    pr.update(session, e, r.id, author, control_level=p.retained_level, rationale=rationale)  # planification validee -> ConflictError (revision requise)
    p = _p(session, e, pid)
    p.status = "applied"
    _p_hist(p, author, "apply", previous_level=before, applied_level=p.retained_level, comment=comment)
    cm.record(session, e, "ic_risk_proposal", p.id, "apply", {"control_level": before}, {"control_level": p.retained_level}, author, justification=comment)
    session.commit()
    return p


# ------------------------------------------------------------------ caractere provisoire du risque lie au controle (transition de `control_provisional`)
def basis_of(session: Session, e: AuditEngagement, risk_id: str | None = None) -> list[IcRiskBasis]:
    rows = session.scalars(select(IcRiskBasis).where(IcRiskBasis.engagement_id == e.id, IcRiskBasis.removed_at.is_(None)).order_by(IcRiskBasis.created_at))
    return [b for b in rows if not risk_id or b.risk_id == risk_id]


def effective_provisional(session: Session, risk: PlanRisk, legacy: bool) -> dict[str, Any]:
    """Caractere provisoire EFFECTIF : historique (`legacy`) tant que la mission n'a pas adopte le nouveau mecanisme pour CE risque ;
    en transition (decision non revue) l'historique est preserve ; apres decision revue, la decision explicite prevaut."""
    rows = [b for b in session.scalars(select(IcRiskBasis).where(IcRiskBasis.engagement_id == risk.engagement_id, IcRiskBasis.risk_id == risk.id, IcRiskBasis.removed_at.is_(None), IcRiskBasis.state == "current"))]
    if not rows:
        return {"mode": "legacy", "provisional": legacy, "label": "Mécanisme historique"}
    b = rows[-1]
    if b.review_state != "reviewed":
        return {"mode": "transition", "provisional": legacy, "label": "En transition : décision non revue, comportement historique conservé", "basis_id": b.id}
    return {"mode": "new", "provisional": b.decision == "provisional", "label": "Décision explicite revue", "basis_id": b.id}


def basis_out(b: IcRiskBasis) -> dict[str, Any]:
    return {"id": b.id, "risk_id": b.risk_id, "decision": b.decision, "decision_label": "Provisoire" if b.decision == "provisional" else "Non provisoire", "justification": b.justification, "assessment_ids": b.assessment_ids, "test_ids": b.test_ids,
            "proposal_ids": b.proposal_ids, "limits": b.limits, "review_state": b.review_state, "review_by": b.review_by, "review_note": b.review_note, "state": b.state, "created_by": b.created_by, "history": b.history}  # fmt: skip


def set_basis(session: Session, e: AuditEngagement, author: str, risk_id: str, decision: str, justification: str | None, **f: Any) -> IcRiskBasis:
    """Decision EXPLICITE et tracable. « Non provisoire » exige une appreciation revue (conception, mise en oeuvre, fonctionnement, separation
    des taches ou autorisations) ou une proposition acceptee portant sur CE risque, des limites et une justification : jamais deduit de
    l'existence d'un controle, d'une reponse QCI, d'une conception, d'un test isole, de l'absence de candidat ou d'exception."""
    svc.ensure_open(e)
    r = session.get(PlanRisk, risk_id)
    if r is None or r.engagement_id != e.id:
        raise ValidationFailure("Risque introuvable dans cette mission.")
    if decision not in {"provisional", "non_provisional"}:
        raise ValidationFailure("Décision inconnue (provisional, non_provisional).")
    why = cm.clean(justification, "Justification de la décision", 30)
    ass_ids = _ids(session, IcAssessment, f.get("assessment_ids"), e, "Appréciation")
    test_ids = _ids(session, IcTest, f.get("test_ids"), e, "Test")
    prop_ids = _ids(session, IcRiskProposal, f.get("proposal_ids"), e, "Proposition")
    if decision == "non_provisional":
        if len((f.get("limits") or "").strip()) < 15:
            raise ValidationFailure("Limites obligatoires (15 caractères au moins) pour lever le caractère provisoire.")
        reviewed = [a for a in (session.get(IcAssessment, i) for i in ass_ids) if a is not None and a.review_state == "reviewed" and risk_id in (a.risk_ids or [])]
        accepted = [p for p in (session.get(IcRiskProposal, i) for i in prop_ids) if p is not None and p.risk_id == risk_id and p.status in {"accepted", "applied"}]
        if not reviewed and not accepted:
            raise ConflictError("Lever le caractère provisoire exige au moins une appréciation REVUE portant sur ce risque ou une proposition ACCEPTÉE : l'existence d'un contrôle, une réponse au QCI, une conception, un test isolé, l'absence de candidat ou d'exception ne suffisent jamais.")
    for old in basis_of(session, e, risk_id):
        if old.state == "current":
            old.state = "superseded"
            _hist(old, author, "superseded")
    b = IcRiskBasis(engagement_id=e.id, risk_id=risk_id, decision=decision, justification=why, assessment_ids=ass_ids, test_ids=test_ids, proposal_ids=prop_ids, limits=f.get("limits"), created_by=author, history=[])
    session.add(b)
    session.flush()
    _hist(b, author, "create")
    cm.record(session, e, "ic_risk_basis", b.id, "create", None, {"risk": r.title, "decision": decision}, author, justification=why)
    session.commit()
    return b


def review_basis(session: Session, e: AuditEngagement, bid: str, author: str, state: str, note: str | None) -> IcRiskBasis:
    svc.ensure_open(e)
    b: IcRiskBasis = cm.get_row(session, IcRiskBasis, bid, e, "Décision")
    if state not in {"draft", "reviewed"}:
        raise ValidationFailure("État de revue inconnu.")
    if b.state != "current":
        raise ConflictError("Décision remplacée : seule la décision courante est revue.")
    if state == "reviewed" and author.strip().casefold() == (b.created_by or "").strip().casefold():
        raise ConflictError("Le réviseur doit être une autre personne que l'auteur de la décision (visas déclaratifs).")
    old = b.review_state
    b.review_state, b.review_by, b.review_note = state, author, note
    _hist(b, author, "review", **{"from": old, "to": state, "note": note})
    cm.record(session, e, "ic_risk_basis", b.id, "review", {"review_state": old}, {"review_state": state}, author, justification=note)
    session.commit()
    return b


# ------------------------------------------------------------------ risque partage entre plusieurs processus (backlog R12)
def risk_processes(session: Session, e: AuditEngagement, risk_id: str) -> dict[str, Any]:
    """Lecture du lien existant `kn_risk_link.process_ids` (aucune copie du risque) et de ses consequences sur les autres modules."""
    r = session.get(PlanRisk, risk_id)
    if r is None or r.engagement_id != e.id:
        raise ValidationFailure("Risque introuvable dans cette mission.")
    ln = session.scalars(select(KnRiskLink).where(KnRiskLink.engagement_id == e.id, KnRiskLink.risk_id == risk_id, KnRiskLink.removed_at.is_(None))).first()
    pids = list(ln.process_ids) if ln else []
    procs = {p.id: p.title for p in session.scalars(select(KnProcess).where(KnProcess.engagement_id == e.id, KnProcess.removed_at.is_(None)))}
    ctrls = [c for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))) if risk_id in (c.risk_ids or [])]
    cands = [c for c in sod.candidates_of(session, e) if risk_id in (c.risk_ids or []) or (c.process_id and c.process_id in pids)]
    rules = [r2 for r2 in authz.rules_of(session, e) if r2.process_id in pids]
    tests = [t for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None))) if risk_id in (t.risk_ids or [])]
    return {
        "risk_id": risk_id, "risk_title": r.title, "process_ids": pids, "processes": [{"id": p, "title": procs.get(p, "(supprimé)")} for p in pids], "link_endpoint": "PUT /knowledge/risks/{rid}/link (process_ids)",
        "impact": {"controls": [{"id": c.id, "title": c.title} for c in ctrls], "sod_candidates": [{"id": c.id, "rule": c.rule_key, "state": c.state} for c in cands], "auth_rules": [{"id": x.id, "key": x.key, "process_id": x.process_id} for x in rules],
                   "shared_tests": [{"id": t.id, "title": t.title, "process_ids": t.process_ids} for t in tests]},
        "note": "Un même risque est relié à plusieurs processus sans copie : la matrice, l'analyse de séparation des tâches, les règles d'autorisation et les tests partagés le retrouvent par ce lien ; une modification de la liste des processus est tracée par l'étape II.",
    }  # fmt: skip


# ------------------------------------------------------------------ contrats de donnees (lots E et F)
def lot_e_contract(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Situations necessitant un examen informatique (aucun moteur ITGC) : profils sensibles, creation+validation possibles, droits inconnus."""
    systems = list(session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id, KnSystem.removed_at.is_(None))))
    items: list[dict[str, Any]] = []
    for s in systems:
        profiles = s.user_profiles or []
        items.append({"system_id": s.id, "system": s.name, "declared_profiles": [{"profile": p.get("profile"), "users": p.get("users")} for p in profiles], "access_rights_known": bool(profiles), "person_level_rights_known": False,
                      "situation": "droits par personne inconnus (l'étape II ne relie pas les profils aux personnes) : examen informatique requis (lot E)"})  # fmt: skip
    cands = [{"id": c.id, "rule": c.rule_key, "state": c.state, "subject_id": c.subject_id, "it_rights": c.it_rights, "needs_it_examination": bool((c.it_rights or "").strip()) or c.state in {"potential", "observed", "comp_to_verify"}}
             for c in sod.candidates_of(session, e) if c.state != "obsolete"]  # fmt: skip
    comp_it = [{"candidate_id": c.id, "control_id": x["control_id"]} for c in sod.candidates_of(session, e) for x in c.compensating or [] if (ctl := session.get(IcControl, x["control_id"])) is not None and (ctl.system_ids or ctl.execution_mode in {"automatic", "system_dependent"})]
    return {"systems": items, "candidates": cands, "compensating_controls_dependent_on_systems": comp_it, "delegations_in_software": "à examiner au lot E si une délégation est paramétrée dans un logiciel",
            "status": "contrat de données : aucun moteur d'appréciation des contrôles généraux informatiques n'est implémenté (lot E)"}  # fmt: skip


def lot_f_contract(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Donnees transmissibles au lot F (consolidation des faiblesses) : situations potentielles, exceptions confirmees et lacunes
    documentaires distinguees. AUCUNE faiblesse n'est creee ; les regroupements par problematique (`issue_key`) restent une proposition."""
    potentials, confirmed, gaps = [], [], []
    for c in sod.candidates_of(session, e):
        row = {"kind": "sod_candidate", "id": c.id, "rule": f"{c.rule_key} v{c.rule_version}", "subject": c.subject_id, "state": c.state, "risks": c.risk_ids, "criteria": c.rule_title if hasattr(c, "rule_title") else c.rule_key, "conditions_found": c.identified_situation,
               "causes": c.explanations, "effects": None, "evidence_ids": c.evidence_ids, "explanations": c.explanations, "limits": c.limits, "decision": {"by": c.decided_by, "note": c.decision_note, "at": _iso(c.decided_at)},
               "compensating_controls": [x["control_id"] for x in c.compensating or []], "tests": c.test_ids, "issue_key": c.issue_key, "flagged": c.lot_f_flag}  # fmt: skip
        if c.state == "observed":
            confirmed.append(row)
        elif c.state in {"potential", "comp_to_verify", "comp_identified"}:
            potentials.append(row)
        elif c.state in {"insufficient", "to_examine"} or c.missing:
            gaps.append({**row, "missing": c.missing})
    exc_rows = []
    for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None))):
        t = session.get(IcTest, x.test_id)
        if t is None:
            continue
        attrs = {a.id: a for a in ctest.attributes_of(session, e, t.id)}
        a = attrs.get(x.attribute_id)
        if a is not None and a.rule and a.rule.get("type", "").startswith("auth_"):
            exc_rows.append({"kind": "authorization_exception", "id": x.id, "test_id": t.id, "item": x.item_ref, "attribute": a.label, "criterion": a.criterion, "expected": x.expected_value, "observed": x.observed_value, "cause_known": x.cause_known, "cause": x.cause,
                             "effect": x.effect, "risks": x.risk_ids, "evidence_ids": x.evidence_ids, "explanation": x.explanation, "decision": x.decision, "decision_note": x.decision_note, "raw": x.raw, "limits": t.limits, "issue_key": None})  # fmt: skip
    confirmed += [x for x in exc_rows if x["decision"] == "confirmed"]
    potentials += [x for x in exc_rows if x["decision"] in {"open", "deepen"}]
    gaps += [x for x in exc_rows if x["decision"] in {"explained", "dismissed"} and False]
    return {
        "potential_situations": potentials, "confirmed": confirmed, "documentary_gaps": gaps, "assessments": [{"id": a["id"], "kind": a["kind"], "result": a["result"], "conclusion": a["conclusion"], "limits": a["limits"], "review": a["review_state"]} for a in list_assessments(session, e)],
        "status": "contrat de données : aucune faiblesse du contrôle interne n'est créée automatiquement (consolidation et communication : lot F)",
    }  # fmt: skip
