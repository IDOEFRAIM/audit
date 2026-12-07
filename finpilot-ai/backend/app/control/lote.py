"""LOT E — appreciations informatiques par systeme et domaine (kind « it ») et confiance dans un controle automatique (kind « it_auto »),
reutilisant `ic_assessment` ; contrat de consolidation du LOT F ; enrichissement de la matrice.

Aucun score de maturite, aucune conclusion automatique : une conclusion positive exige un travail effectif (test concluant revu ou
enregistrements constates / verifies), un perimetre qui retient le domaine, des limites ; une deficience informatique n'invalide jamais
automatiquement les tests applicatifs, un controle automatique teste positivement n'est jamais presente comme fiable sur tout l'exercice."""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import ctest, evid, itg, lotc, lotd, sod
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnSystem
from app.persistence.lotc_models import IcAssessment, IcException, IcTest
from app.persistence.lote_models import IcItRecord, IcItScope
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanRisk
from app.planning import common as cm

KINDS = {"it": "Appréciation informatique par système et domaine", "it_auto": "Confiance dans un contrôle automatique"}
RESULTS = {"not_assessed": "Non évalué", "adequate": "Adéquat", "partial": "Partiellement adéquat", "inadequate": "Inadéquat", "inconclusive": "Non concluant", "out_of_scope": "Hors périmètre motivé"}
EDITABLE = ["title", "scope", "period_from", "period_to", "risk_ids", "process_ids", "test_ids", "evidence_ids", "limits", "conclusion", "result"]
EXT = ["system_id", "domain", "record_ids", "control_id", "dependencies_ack", "complementary_work", "compensating_notes", "missing_info", "criteria"]
NOTE = (
    "Appréciation PROFESSIONNELLE motivée, sans score de maturité informatique. Un domaine hors périmètre n'est pas « satisfaisant » ; une déficience informatique "
    "n'annule pas automatiquement les tests applicatifs ; un contrôle automatique testé positivement n'est pas fiable sur tout l'exercice sans examen de son périmètre, "
    "de ses versions et de ses dépendances."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def _a(session: Session, e: AuditEngagement, aid: str) -> IcAssessment:
    a: IcAssessment = cm.get_row(session, IcAssessment, aid, e, "Appréciation")
    if a.removed_at is not None or a.kind not in KINDS:
        raise ValidationFailure("Appréciation informatique introuvable.")
    return a


def _norm(session: Session, e: AuditEngagement, kind: str, cur: dict[str, Any], f: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    st = {**cur, **{k: v for k, v in f.items() if k in EDITABLE}}
    ext = {**{"record_ids": [], "dependencies_ack": False, "complementary_work": None, "compensating_notes": None, "missing_info": [], "criteria": []}, **(cur.get("ext") or {}), **{k: f[k] for k in EXT if k in f}}
    for k in ("period_from", "period_to"):
        st[k] = itg._d(st.get(k), k)  # noqa: SLF001
    if st.get("period_from") and st.get("period_to") and st["period_to"] < st["period_from"]:
        raise ValidationFailure("Période incohérente.")
    st["test_ids"] = cm.ids_in_mission(session, IcTest, list(st.get("test_ids") or []), e, "Test")
    st["risk_ids"] = cm.ids_in_mission(session, PlanRisk, list(st.get("risk_ids") or []), e, "Risque")
    ext["record_ids"] = cm.ids_in_mission(session, IcItRecord, list(ext["record_ids"] or []), e, "Enregistrement")
    if st.get("result") not in RESULTS:
        raise ValidationFailure("Résultat inconnu.")
    if kind == "it":
        sid = ext.get("system_id")
        if not sid:
            raise ValidationFailure("Système obligatoire.")
        cm.get_row(session, KnSystem, sid, e, "Système")
        if ext.get("domain") not in itg.DOMAINS and not str(ext.get("domain") or "").startswith("custom:"):
            raise ValidationFailure("Domaine obligatoire (" + ", ".join(itg.DOMAINS) + ").")
    else:
        if not ext.get("control_id"):
            raise ValidationFailure("Contrôle automatique obligatoire.")
        cm.get_row(session, IcControl, ext["control_id"], e, "Contrôle")
    return st, ext


def _check(session: Session, e: AuditEngagement, kind: str, st: dict[str, Any], ext: dict[str, Any]) -> None:
    res = st["result"]
    if res == "not_assessed":
        return
    if len((st.get("conclusion") or "").strip()) < 20:
        raise ValidationFailure("Conclusion motivée obligatoire (20 caractères au moins).")
    if res == "inconclusive":
        return
    sc = session.scalars(select(IcItScope).where(IcItScope.engagement_id == e.id, IcItScope.system_id == ext.get("system_id"), IcItScope.removed_at.is_(None))).first() if kind == "it" else None
    if res == "out_of_scope":
        if kind != "it" or sc is None or not any(o["domain"] == ext["domain"] for o in sc.domains_out or []):
            raise ConflictError("« Hors périmètre motivé » exige que le domaine soit exclu du périmètre du système avec une justification : un domaine exclu n'est jamais présenté comme satisfaisant.")
        return
    if len((st.get("limits") or "").strip()) < 15:
        raise ValidationFailure("Limites obligatoires (15 caractères au moins) pour une conclusion sur le fond.")
    if not (st.get("scope") or "").strip() or not st.get("period_from") or not st.get("period_to"):
        raise ValidationFailure("Périmètre et période obligatoires pour une conclusion sur le fond.")
    tests = [session.get(IcTest, t) for t in st["test_ids"]]
    good = [t for t in tests if t is not None and t.conclusion == "effective" and t.work_state in {"reviewed", "concluded"}]
    recs = [session.get(IcItRecord, r) for r in ext["record_ids"]]
    solid = [r for r in recs if r is not None and r.status in {"observed", "verified"}]
    if kind == "it":
        if sc is None or ext["domain"] not in (sc.domains_in or []):
            raise ConflictError("Le domaine n'est pas retenu dans le périmètre du système : définissez d'abord le périmètre (un domaine non retenu ne peut recevoir une conclusion sur le fond).")
        if res == "adequate" and not (good or solid):
            raise ConflictError("Conclusion « adéquat » refusée : au moins un test concluant revu ou un enregistrement constaté / vérifié est requis (des éléments seulement déclarés ne suffisent pas).")
        if res == "adequate":
            exc = [x for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None))) if x.test_id in st["test_ids"] and x.decision in {"open", "deepen"}]
            if exc:
                raise ConflictError("Conclusion « adéquat » refusée : des exceptions restent ouvertes ou à approfondir.")
        if res in {"partial", "inadequate"} and not (tests or recs):
            raise ConflictError("Rattachez au moins un test ou un enregistrement examiné.")
    else:
        if res == "adequate":
            if not good:
                raise ConflictError("Conclusion « adéquat » refusée : au moins un test concluant revu du contrôle est requis.")
            unassessed = dependencies_unassessed(session, e, ext["control_id"])
            if unassessed and not ext.get("dependencies_ack"):
                raise ConflictError("Dépendances informatiques non évaluées (" + ", ".join(unassessed) + ") : reconnaissez-les explicitement (dependencies_ack) et exposez-les dans les limites ; un contrôle automatique testé n'est pas fiable sur tout l'exercice sans cet examen.")
        if res in {"partial", "inadequate"} and not tests:
            raise ConflictError("Rattachez au moins un test du contrôle.")


def dependencies_unassessed(session: Session, e: AuditEngagement, control_id: str) -> list[str]:
    """Dependances confirmees dont le domaine n'a pas d'appreciation informatique du systeme (non evaluees : jamais « sans dependance »)."""
    out = []
    names = {s_.id: s_.name for s_ in session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id))}
    for d in itg.dependencies(session, e):
        if d.control_id == control_id and d.state == "confirmed":
            a = itg.latest_it_assessment(session, e, d.system_id, d.domain)
            if a is None or a.result == "not_assessed":
                out.append(f"{names.get(d.system_id, d.system_id)} / {itg.DEP_DOMAINS.get(d.domain, d.domain)}")
    return out


def _basis(session: Session, e: AuditEngagement, kind: str, st: dict[str, Any], ext: dict[str, Any]) -> dict[str, Any]:
    sid = ext.get("system_id")
    sysrow = session.get(KnSystem, sid) if sid else None
    sc = session.scalars(select(IcItScope).where(IcItScope.engagement_id == e.id, IcItScope.system_id == sid, IcItScope.removed_at.is_(None))).first() if sid else None
    ctl = session.get(IcControl, ext["control_id"]) if kind == "it_auto" else None
    return {
        "scope_version": sc.version if sc else None, "system_fp": itg.system_fingerprint(sysrow) if sysrow else None, "app_version": sc.app_version if sc else None,
        "records": {r.id: r.version for r in session.scalars(select(IcItRecord).where(IcItRecord.engagement_id == e.id)) if r.id in ext["record_ids"]},
        "tests": {t.id: t.version for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id)) if t.id in st["test_ids"]}, "control_version": ctl.version if ctl else None,
    }  # fmt: skip


def create(session: Session, e: AuditEngagement, author: str, kind: str, **f: Any) -> IcAssessment:
    svc.ensure_open(e)
    if kind not in KINDS:
        raise ValidationFailure("Type inconnu (it, it_auto).")
    cur: dict[str, Any] = {"result": "not_assessed", "period_from": e.date_from, "period_to": e.date_to, "title": KINDS[kind], "risk_ids": [], "process_ids": [], "test_ids": [], "evidence_ids": []}
    st, ext = _norm(session, e, kind, cur, f)
    _check(session, e, kind, st, ext)
    ext["basis"] = _basis(session, e, kind, st, ext)
    a = IcAssessment(engagement_id=e.id, kind=kind, control_id=ext["control_id"] if kind == "it_auto" else "", control_version=0, created_by=author, history=[], ext=ext, **{k: st.get(k) for k in EDITABLE})
    session.add(a)
    session.flush()
    cm.record(session, e, "ic_assessment", a.id, "create", None, {"kind": kind, "result": a.result}, author)
    session.commit()
    return a


def update(session: Session, e: AuditEngagement, aid: str, author: str, reason: str | None = None, **f: Any) -> IcAssessment:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    cur = {k: getattr(a, k) for k in EDITABLE} | {"ext": a.ext}
    st, ext = _norm(session, e, a.kind, cur, f)
    _check(session, e, a.kind, st, ext)
    ch = {k for k in EDITABLE if getattr(a, k) != st[k]} | {k for k in EXT if ext.get(k) != (a.ext or {}).get(k)}
    if not ch:
        return a
    prev = {k: (_iso(getattr(a, k)) if isinstance(getattr(a, k), date) else getattr(a, k)) for k in EDITABLE} | {"ext": dict(a.ext or {})}
    lotd._hist(a, author, "update", version=a.version, reason=reason, previous=prev)  # noqa: SLF001
    for k in EDITABLE:
        setattr(a, k, st[k])
    ext["basis"] = _basis(session, e, a.kind, st, ext)
    a.ext = ext
    a.control_id = ext["control_id"] if a.kind == "it_auto" else ""
    a.version += 1
    if a.review_state in {"reviewed", "in_review"}:
        a.review_state = "to_review"
    cm.record(session, e, "ic_assessment", a.id, "update", None, {"result": a.result, "version": a.version}, author, justification=reason)
    session.commit()
    return a


def assessment_stale(session: Session, e: AuditEngagement, a: IcAssessment) -> dict[str, Any]:
    b = (a.ext or {}).get("basis") or {}
    reasons: list[str] = []
    sid = (a.ext or {}).get("system_id")
    sysrow = session.get(KnSystem, sid) if sid else None
    if sid and sysrow is None:
        reasons.append("Système supprimé")
    if sysrow is not None:
        sc = session.scalars(select(IcItScope).where(IcItScope.engagement_id == e.id, IcItScope.system_id == sid, IcItScope.removed_at.is_(None))).first()
        if b.get("system_fp") and b["system_fp"] != itg.system_fingerprint(sysrow):
            reasons.append("Système modifié (étape II) depuis l'appréciation")
        if sc is not None and b.get("scope_version") is not None and sc.version != b["scope_version"]:
            reasons.append(f"Périmètre ou changements du système modifiés (appréciation établie sur la version de périmètre {b['scope_version']}, courante {sc.version} ; version applicative examinée : {b.get('app_version') or 'inconnue'})")
    for rid, v in (b.get("records") or {}).items():
        r = session.get(IcItRecord, rid)
        if r is None or r.removed_at is not None:
            reasons.append("Enregistrement supprimé")
        elif r.version != v:
            reasons.append(f"Enregistrement « {r.title} » modifié")
    for tid, v in (b.get("tests") or {}).items():
        t = session.get(IcTest, tid)
        if t is None or t.removed_at is not None:
            reasons.append("Test supprimé")
        elif t.version != v or ctest.stale(session, e, t)["stale"]:
            reasons.append(f"Test « {t.title} » modifié ou obsolète")
    reasons += evid.stale_reasons_for(session, e, "assessment", a.id)
    if a.kind == "it_auto":
        c = session.get(IcControl, (a.ext or {}).get("control_id"))
        if c is None or c.removed_at is not None:
            reasons.append("Contrôle supprimé")
        elif b.get("control_version") is not None and c.version != b["control_version"]:
            reasons.append(f"Le contrôle a changé de version (apprécié v{b['control_version']}, courante v{c.version}) : la conclusion n'est pas généralisée à la nouvelle version")
    return {"stale": bool(reasons), "reasons": reasons}


def assessment_brief(session: Session, e: AuditEngagement, a: IcAssessment) -> dict[str, Any]:
    st = assessment_stale(session, e, a)
    return {"id": a.id, "result": a.result, "label": RESULTS.get(a.result), "period": [_iso(a.period_from), _iso(a.period_to)], "limits": a.limits, "stale": st["stale"], "review_state": a.review_state}


def out(session: Session, e: AuditEngagement, a: IcAssessment) -> dict[str, Any]:
    st = assessment_stale(session, e, a)
    eff = "to_review" if st["stale"] and a.review_state in {"reviewed", "in_review"} else a.review_state
    ext = {**{k: None for k in EXT}, **(a.ext or {})}
    d: dict[str, Any] = {
        "id": a.id, "kind": a.kind, "kind_label": KINDS[a.kind], "title": a.title, "scope": a.scope, "period_from": _iso(a.period_from), "period_to": _iso(a.period_to), "risk_ids": a.risk_ids, "process_ids": a.process_ids, "test_ids": a.test_ids,
        "evidence_ids": a.evidence_ids, "limits": a.limits, "conclusion": a.conclusion, "result": a.result, "result_label": RESULTS.get(a.result), "system_id": ext["system_id"], "domain": ext["domain"], "domain_label": itg.DEP_DOMAINS.get(ext["domain"] or ""),
        "record_ids": ext["record_ids"] or [], "control_id": ext["control_id"], "dependencies_ack": bool(ext["dependencies_ack"]), "complementary_work": ext["complementary_work"], "compensating_notes": ext["compensating_notes"], "missing_info": ext["missing_info"] or [],
        "criteria": ext["criteria"] or [], "review_state": a.review_state, "effective_review_state": eff, "effective_review_label": lotd.REVIEW_STATES.get(eff, eff), "review_by": a.review_by, "review_note": a.review_note, "stale": st, "version": a.version, "history": a.history,
        "created_by": a.created_by, "note": NOTE,
    }  # fmt: skip
    if a.kind == "it_auto" and ext["control_id"]:
        d["dependencies_not_evaluated"] = dependencies_unassessed(session, e, ext["control_id"])
    return d


def listing(session: Session, e: AuditEngagement, kind: str | None = None, system_id: str | None = None) -> list[dict[str, Any]]:
    q = select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None), IcAssessment.kind.in_(list(KINDS))).order_by(IcAssessment.created_at)
    return [out(session, e, a) for a in session.scalars(q) if (not kind or a.kind == kind) and (not system_id or (a.ext or {}).get("system_id") == system_id)]


def review(session: Session, e: AuditEngagement, aid: str, author: str, state: str, note: str | None) -> IcAssessment:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    if state not in {"draft", "in_review", "reviewed"}:
        raise ValidationFailure("État de revue inconnu.")
    if state == "reviewed":
        if a.result == "not_assessed":
            raise ConflictError("Une appréciation non conclue ne peut pas être marquée revue.")
        if assessment_stale(session, e, a)["stale"]:
            raise ConflictError("Revue refusée : une source a changé ; reconfirmez l'appréciation d'abord.")
        editors = {a.created_by, *(h["by"] for h in a.history or [] if h.get("action") in {"update", "reconfirm"})}
        if author.strip().casefold() in {x.strip().casefold() for x in editors if x}:
            raise ConflictError("Le réviseur doit être une autre personne que les rédacteurs de l'appréciation (visas déclaratifs).")
    old = a.review_state
    a.review_state, a.review_by, a.review_note = state, author, note
    lotd._hist(a, author, "review", **{"from": old, "to": state, "note": note})  # noqa: SLF001
    cm.record(session, e, "ic_assessment", a.id, "review", {"review_state": old}, {"review_state": state}, author, justification=note)
    session.commit()
    return a


def reconfirm(session: Session, e: AuditEngagement, aid: str, author: str, justification: str | None) -> IcAssessment:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    st = assessment_stale(session, e, a)
    if not st["stale"]:
        raise ConflictError("Aucun changement à prendre en compte.")
    if any("supprimé" in r for r in st["reasons"]):
        raise ConflictError("Une source est supprimée : modifiez l'appréciation au lieu de la reconfirmer.")
    why = cm.clean(justification, "Justification de la reconfirmation", 20)
    cur = {k: getattr(a, k) for k in EDITABLE} | {"ext": a.ext}
    sti, ext = _norm(session, e, a.kind, cur, {})
    _check(session, e, a.kind, sti, ext)
    lotd._hist(a, author, "reconfirm", note=why, stale=st)  # noqa: SLF001
    ext["basis"] = _basis(session, e, a.kind, sti, ext)
    a.ext = ext
    a.version += 1
    a.review_state = "in_review"
    cm.record(session, e, "ic_assessment", a.id, "reconfirm", None, None, author, justification=why)
    evid.acknowledge_reconfirmation(session, e, "assessment", a.id, author, why)
    session.commit()
    return a


# ------------------------------------------------------------------ enrichissement de la matrice risques-controles
def control_summary(session: Session, e: AuditEngagement, control_id: str) -> dict[str, Any]:
    c = session.get(IcControl, control_id)
    if c is None:
        return {}
    sysnames = {s_.id: s_.name for s_ in session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id))}
    deps = [d for d in itg.dependencies(session, e) if d.control_id == control_id]
    ass = [a for a in listing(session, e) if a["control_id"] == control_id or (a["system_id"] in (c.system_ids or []))]
    return {
        "systems": [{"id": s, "name": sysnames.get(s, s)} for s in c.system_ids or []], "declared_mode": c.execution_mode, "is_application_control": bool(c.system_ids or c.execution_mode in {"automatic", "system_dependent"}),
        "dependencies": [{"system": sysnames.get(d.system_id), "domain": itg.DEP_DOMAINS.get(d.domain), "state": d.state} for d in deps], "dependencies_not_evaluated": dependencies_unassessed(session, e, control_id),
        "assessments": [{"id": a["id"], "kind": a["kind"], "domain": a["domain_label"], "result": a["result_label"], "stale": a["stale"]["stale"], "period": [a["period_from"], a["period_to"]], "limits": a["limits"]} for a in ass],
        "note": "Les dépendances informatiques sont confirmées par l'auditeur ; « non évaluée » n'est pas « sans dépendance ».",
    }  # fmt: skip


# ------------------------------------------------------------------ contrat de consolidation (LOT F)
def lot_f_contract(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Contrat TRANSVERSAL pour le lot F : distingue faiblesse potentielle, exception confirmee, cumul constate, controle insuffisamment evalue,
    information manquante, limitation des travaux et conclusion professionnelle. Aucun constat definitif n'est cree ; les references permettent
    de rapprocher une meme problematique (`issue_key`) SANS fusion automatique."""
    d = lotd.lot_f_contract(session, e)
    potential = list(d["potential_situations"])
    confirmed = list(d["confirmed"])
    gaps = list(d["documentary_gaps"])
    limitations: list[dict[str, Any]] = []
    for c in lotc_controls(session, e):
        summ = lotc.control_summary(session, e, c.id)
        for k in ("design", "implementation", "functioning"):
            if summ[k]["result"] in {"not_assessed", "not_verified"} and (c.system_ids or c.execution_mode in {"automatic", "system_dependent"}):
                gaps.append({"kind": "control_not_assessed", "control_id": c.id, "control": c.title, "dimension": k, "note": "Contrôle (applicatif) insuffisamment évalué : aucune appréciation sur cette dimension."})
        for dep in dependencies_unassessed(session, e, c.id):
            gaps.append({"kind": "dependency_not_evaluated", "control_id": c.id, "control": c.title, "dependency": dep})
    for a in listing(session, e):
        row = {"kind": "it_assessment", "id": a["id"], "assessment_kind": a["kind"], "system_id": a["system_id"], "domain": a["domain"], "control_id": a["control_id"], "result": a["result"], "conclusion": a["conclusion"], "limits": a["limits"], "review": a["review_state"], "stale": a["stale"]["stale"], "tests": a["test_ids"], "records": a["record_ids"]}
        if a["result"] in {"inadequate", "partial"}:
            potential.append(row)
        if a["result"] in {"out_of_scope", "inconclusive"} or a["limits"]:
            limitations.append(row)
    for r in itg.records(session, e):
        if r["kind"] == "report" and (r["data"].get("manual_changes") in {"yes", "unknown", None} or not r["data"].get("completeness_control")):
            limitations.append({"kind": "report_reliability", "id": r["id"], "title": r["title"], "note": "Fiabilité du rapport informatique non établie : travaux utilisant ce rapport à signaler (aucune conclusion modifiée).", "tests": r["data"].get("used_by_tests", [])})
    for cand in itg.access_candidates(session, e)["candidates"]:
        potential.append({"kind": "it_access_candidate", **cand})
    return {
        "potential_weaknesses": potential, "confirmed_exceptions": confirmed, "observed_cumuls": [{"id": x.id, "rule": x.rule_key, "subject": x.subject_id, "issue_key": x.issue_key} for x in sod.candidates_of(session, e) if x.state == "observed"],
        "insufficiently_assessed": [g for g in gaps if g.get("kind") in {"control_not_assessed", "dependency_not_evaluated"}], "missing_information": gaps, "work_limitations": limitations, "alerts": itg.alerts(session, e),
        "grouping": "Références `issue_key` des candidats de séparation des tâches et clés d'exception : rapprochement manuel au lot F, sans fusion automatique.",
        "status": "contrat de données : aucun constat définitif ni rapport des faiblesses n'est créé (lot F)",
    }  # fmt: skip


def lotc_controls(session: Session, e: AuditEngagement) -> list[IcControl]:
    return list(session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))))
