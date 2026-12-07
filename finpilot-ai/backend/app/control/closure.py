"""Consolidation transversale, validation par cycle et cloture de l'etape III (LOT G).

La validation d'un cycle signifie « dossier revu dans son etat documente », jamais « controles efficaces » ; un dossier peut etre valide avec
une appreciation LIMITEE. Aucun score global, aucune opinion d'audit, aucune communication obligatoire pour la cloture technique. Les
reserves sont classees : blocages d'integrite (a corriger, jamais contournables par une justification), travaux en suspens (traites ou
explicitement conserves) et limitations legitimes. L'instantane de cloture est IMMUABLE (empreinte) et n'est pas une copie modifiable
des donnees metier. Cloture de l'etape III ≠ cloture definitive de la mission (blocages du programme de travail inchanges)."""

from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import consol, evid, finding, hashing, lotc, report
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl, IcQciAnswer, IcQciItem
from app.persistence.knowledge_models import KnEvidence, KnProcess
from app.persistence.lotc_models import IcAssessment, IcException, IcResult, IcTest
from app.persistence.lotf_models import IcCommunication, IcCycleConclusion, IcFinding, IcReport
from app.persistence.lotg_models import (
    IcClosure,
    IcCycleValidation,
    IcEvidenceVersion,
    IcGlobalAppraisal,
    IcMatrixReview,
    IcRegistryAdoption,
)
from app.persistence.models import AuditControl, AuditEngagement
from app.persistence.planning_models import PlanCycle, PlanRisk
from app.planning import common as cm

VALIDATION_STATES = {"draft": "En préparation", "in_review": "Soumis à revue", "to_fix": "À corriger", "validated": "Validé", "reopened": "Réouvert", "to_review": "À revoir après modification"}
APPRAISAL_FIELDS = {
    "scope_of_work": "Étendue des travaux réalisés", "covered_scopes": "Périmètres couverts", "results": "Résultats des cinq sous-étapes", "cycle_appraisals": "Appréciations par cycle", "weaknesses": "Faiblesses identifiées",
    "compensating": "Contrôles compensatoires", "limitations": "Limitations", "contradictions": "Contradictions subsistantes", "it_dependencies": "Dépendances informatiques", "further_work": "Travaux complémentaires nécessaires", "future_consequences": "Conséquences sur les travaux futurs",
}  # fmt: skip
NOTE = (
    "La validation d'un cycle signifie que le dossier a été revu dans son état documenté ; elle ne signifie pas que les contrôles sont efficaces. Aucun score global, aucune opinion d'audit. "
    "La clôture de l'étape III n'est pas la clôture définitive de la mission : les blocages du programme de travail restent applicables."
)


def _h(obj: Any) -> str:
    """Nouvelles empreintes : SHA-256 sur serialisation canonique (anciennes SHA-1 verifiees par `hashing.matches`)."""
    return hashing.sha256(obj)


def _hist(row: Any, author: str, action: str, **extra: Any) -> None:
    row.history = [*(row.history or []), {"at": cm.now().isoformat(), "by": author, "action": action, **extra}]


# ------------------------------------------------------------------ cycles
def plan_cycles(session: Session, e: AuditEngagement) -> list[PlanCycle]:
    return list(session.scalars(select(PlanCycle).where(PlanCycle.engagement_id == e.id).order_by(PlanCycle.key)))


def cycle_scope(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Cycles inclus / exclus selon la PLANIFICATION. Un cycle exclu reste identifiable avec sa justification, n'est jamais compte comme
    evalue et jamais presente comme satisfaisant."""
    out = []
    for c in plan_cycles(session, e):
        inc = c.status == "included"
        out.append({"cycle_key": c.key, "label": c.label, "plan_status": c.status, "included": inc, "excluded": c.status in {"excluded", "not_applicable"}, "justification": c.justification,
                    "note": None if inc else "Cycle non inclus : jamais compté comme évalué ni présenté comme satisfaisant."})  # fmt: skip
    return out


def _risks(session: Session, e: AuditEngagement, cycle: str) -> list[PlanRisk]:
    return list(session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id, PlanRisk.cycle_key == cycle)))


def _controls(session: Session, e: AuditEngagement, cycle: str) -> list[IcControl]:
    return [c for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))) if cycle in (c.cycle_keys or [])]


def _items_for(session: Session, e: AuditEngagement, cycle: str, cids: set[str]) -> list[dict[str, Any]]:
    return [i for i in consol.items(session, e) if cycle in i["cycle_keys"] or (set(i["control_ids"]) & cids)]


def cycle_evidence_ids(session: Session, e: AuditEngagement, fs: list[IcFinding], tests: list[IcTest], cids: set[str]) -> set[str]:
    """Preuves effectivement citees par les objets DU CYCLE (constats, appreciations, resultats, exceptions) : propagation ciblee."""
    ids: set[str] = set()
    for f in fs:
        ids |= set(f.evidence_ids or [])
    for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None))):
        if a.control_id in cids:
            ids |= set(a.evidence_ids or [])
    tids = {t.id for t in tests}
    for r in session.scalars(select(IcResult).where(IcResult.engagement_id == e.id)):
        if r.test_id in tids:
            ids |= set(r.evidence_ids or [])
    for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id)):
        if x.test_id in tids:
            ids |= set(x.evidence_ids or [])
    return ids


def cycle_evidence_versions(session: Session, e: AuditEngagement, fs: list[IcFinding], tests: list[IcTest], cids: set[str]) -> list[tuple[str, int, str]]:
    """Versions de preuves qui changent le contenu probant ou la disponibilite (les metadonnees seules et la version initiale n'invalident rien)."""
    ids = cycle_evidence_ids(session, e, fs, tests, cids)
    if not ids:
        return []
    evid.sync(session, e)
    rows_ = session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id, IcEvidenceVersion.evidence_id.in_(ids), IcEvidenceVersion.kind.in_(["content", "document", "removed", "inaccessible", "restored"])).order_by(IcEvidenceVersion.evidence_id, IcEvidenceVersion.seq))
    return [(v.evidence_id, v.seq, v.kind) for v in rows_]


def dossier(session: Session, e: AuditEngagement, cycle: str) -> dict[str, Any]:
    """Dossier d'evaluation d'un cycle : REFERENCES et synthese (aucune duplication des objets sources)."""
    ctls = _controls(session, e, cycle)
    cids = {c.id for c in ctls}
    syn = report.cycle_synthesis(session, e, cycle)[0] if cycle in report.cycle_keys(session, e) else {}
    items = _items_for(session, e, cycle, cids)
    tests = [t for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None))) if t.control_id in cids]
    fs = [f for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None))) if cycle in (f.cycle_keys or []) or set(f.control_ids or []) & cids]
    risks = _risks(session, e, cycle)
    summ = {c.id: lotc.control_summary(session, e, c.id) for c in ctls}
    qs = [a for a in session.scalars(select(IcQciAnswer).where(IcQciAnswer.engagement_id == e.id, IcQciAnswer.removed_at.is_(None))) if set(a.control_ids or []) & cids or set(a.risk_ids or []) & {r.id for r in risks}]
    c = session.scalars(select(IcCycleConclusion).where(IcCycleConclusion.engagement_id == e.id, IcCycleConclusion.cycle_key == cycle, IcCycleConclusion.removed_at.is_(None))).first()
    d: dict[str, Any] = {
        "cycle_key": cycle, "risks": [{"id": r.id, "title": r.title, "control_level": r.control_level} for r in risks], "controls": [{"id": x.id, "title": x.title, "version": x.version, "design": summ[x.id]["design"]["label"], "implementation": summ[x.id]["implementation"]["label"],
        "functioning": summ[x.id]["functioning"]["label"], "shared": len(x.cycle_keys or []) > 1} for x in ctls], "qci": {"answers": len(qs), "by_value": dict(Counter(a.value for a in qs)), "yes_without_evidence": sum(1 for a in qs if a.value == "yes" and not a.evidence_ids)},
        "tests": [{"id": t.id, "title": t.title, "conclusion": t.conclusion, "control_version": t.control_version, "period": [str(t.period_from), str(t.period_to)]} for t in tests], "findings": [{"id": f.id, "ref": f.ref, "qualification": f.qualification, "version": f.version} for f in fs],
        "items_by_category": dict(Counter(i["category"] for i in items)), "synthesis": syn, "conclusion": report.conclusion_out(c) if c else None,
    }  # fmt: skip
    payload = [[(x["id"], x["version"], x["design"], x["implementation"], x["functioning"]) for x in d["controls"]], [(t["id"], t["conclusion"], t["control_version"]) for t in d["tests"]], [(f["id"], f["version"], f["qualification"]) for f in d["findings"]],
                           c.version if c else None, c.result if c else None, sorted((i["source_kind"], i["source_id"], i["fingerprint"]) for i in items), cycle_evidence_versions(session, e, fs, tests, cids)]  # fmt: skip
    d["fingerprint"], d["fingerprint_algo"], d["fingerprint_inputs"] = _h(payload), "sha256", payload
    return d


# ------------------------------------------------------------------ indicateurs et reserves
def indicators(session: Session, e: AuditEngagement, cycle: str | None = None) -> dict[str, Any]:
    """Indicateurs DESCRIPTIFS, distincts : completude documentaire, avancement, couverture, etat de revue ; AUCUN score d'efficacite."""
    ctls = [c for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))) if not cycle or cycle in (c.cycle_keys or [])]
    cids = {c.id for c in ctls}
    tests = [t for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None))) if not cycle or t.control_id in cids]
    exc = [x for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None))) if not cycle or x.test_id in {t.id for t in tests}]
    items = qi = [i for i in session.scalars(select(IcQciItem).where(IcQciItem.engagement_id == e.id, IcQciItem.removed_at.is_(None)))]
    ans = {a.item_id: a for a in session.scalars(select(IcQciAnswer).where(IcQciAnswer.engagement_id == e.id, IcQciAnswer.removed_at.is_(None)))}
    fs = [f for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None))) if not cycle or cycle in (f.cycle_keys or []) or set(f.control_ids or []) & cids]
    ass = [a for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None))) if not cycle or a.control_id in cids]
    ci = consol.items(session, e)
    evp = evid.alerts(session, e)
    stale_ass = [a for a in ass if a.review_state == "to_review"]
    return {
        "documentary_completeness": {"qci_answered": sum(1 for i in items if ans.get(i.id) and ans[i.id].value != "not_filled"), "qci_total": len(qi), "controls_appraised_design": sum(1 for c in ctls if lotc.control_summary(session, e, c.id)["design"]["result"] != "not_assessed"),
                                    "controls": len(ctls), "missing_evidence": sum(1 for i in ci if i["source_kind"] == "evidence" and i["category"] == "gap")},
        "work_progress": {"tests_planned": len(tests), "tests_executed": sum(1 for t in tests if t.work_state in {"executed", "submitted", "reviewed", "concluded"}), "tests_not_concluded": sum(1 for t in tests if t.conclusion in {"not_concluded", "inconclusive"}),
                          "exceptions_open": sum(1 for x in exc if x.decision in {"open", "deepen"}), "potential_findings": sum(1 for f in fs if f.qualification == "potential"), "confirmed_weaknesses": sum(1 for f in fs if f.qualification == "confirmed")},
        "review_state": {"assessments_to_review": len(stale_ass), "findings_in_review": sum(1 for f in fs if f.review_state in {"in_review", "to_fix", "to_review"})}, "obsolete_sources": len(evp) + sum(1 for f in fs if finding.freshness(session, e, f)["state"] != "ok"),
        "note": "Indicateurs descriptifs : complétude, avancement, couverture et état de revue sont distincts de la conclusion professionnelle ; un dossier complet peut aboutir à une appréciation défavorable ou limitée ; aucun score d'efficacité.",
    }  # fmt: skip


def integrity(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """BLOCAGES d'integrite (a corriger ; jamais contournables par une justification) : references invalides ou inter-missions, versions
    historiques incoherentes, conclusion positive sans element probant."""
    out: list[dict[str, Any]] = []
    models: dict[str, Any] = {"risk_ids": PlanRisk, "control_ids": IcControl, "process_ids": KnProcess, "evidence_ids": KnEvidence}
    for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None))):
        for fld, model in models.items():
            for rid in getattr(f, fld) or []:
                r = session.get(model, rid)
                if r is None:
                    out.append({"code": "invalid_reference", "label": f"Constat {f.ref} : référence {fld} introuvable ({rid[:8]})", "object": f.ref})
                elif getattr(r, "engagement_id", e.id) != e.id:
                    out.append({"code": "cross_mission", "label": f"Constat {f.ref} : {fld} désigne un objet d'une autre mission", "object": f.ref})
                elif fld == "control_ids" and getattr(r, "removed_at", None) is not None:
                    out.append({"code": "removed_reference", "label": f"Constat {f.ref} : contrôle retiré référencé (référence historique à reconfirmer)", "object": f.ref})
    for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None))):
        c = session.get(IcControl, t.control_id)
        if c is None or c.engagement_id != e.id:
            out.append({"code": "invalid_reference", "label": f"Test « {t.title} » : contrôle introuvable ou d'une autre mission", "object": t.id})
        elif t.control_version > c.version:
            out.append({"code": "inconsistent_version", "label": f"Test « {t.title} » : version de contrôle testée ({t.control_version}) supérieure à la version courante ({c.version})", "object": t.id})
    positive = {"adequate", "effective_on_scope", "no_issue_on_scope", "no_exception_on_scope", "established"}
    for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None))):
        ext = a.ext or {}
        backed = bool(a.test_ids or a.evidence_ids or ext.get("record_ids") or ext.get("candidate_ids") or a.walkthrough_ids or (a.kind == "design" and a.info_examined) or (a.kind == "implementation" and (a.operations or a.documents or a.observed)))
        if a.result in positive and not backed:
            out.append({"code": "positive_without_evidence", "label": f"Appréciation {a.kind} « {a.result} » sans élément probant rattaché", "object": a.id})
        for tid in a.test_ids or []:
            tt = session.get(IcTest, tid)
            if tt is None or tt.engagement_id != e.id:
                out.append({"code": "cross_mission" if tt is not None else "invalid_reference", "label": f"Appréciation {a.kind} : test référencé invalide", "object": a.id})
    for cm_ in session.scalars(select(IcCommunication).where(IcCommunication.engagement_id == e.id, IcCommunication.removed_at.is_(None))):
        ff = session.get(IcFinding, cm_.finding_id)
        if ff is None or cm_.finding_version > ff.version:
            out.append({"code": "inconsistent_version", "label": "Communication : version communiquée postérieure au constat ou constat introuvable", "object": cm_.id})
    for r in session.scalars(select(IcReport).where(IcReport.engagement_id == e.id, IcReport.removed_at.is_(None), IcReport.state.in_(["reviewed", "prepared", "communicated"]))):
        if not r.content:
            out.append({"code": "report_without_content", "label": f"Rapport v{r.version} approuvé sans contenu figé", "object": r.id})
    return out


def reserves(session: Session, e: AuditEngagement, cycle: str | None = None) -> dict[str, Any]:
    ctls = {c.id for c in (_controls(session, e, cycle) if cycle else [])}
    its = _items_for(session, e, cycle, ctls) if cycle else consol.items(session, e)
    pending = [{"source_kind": i["source_kind"], "source_id": i["source_id"], "label": i["label"], "category": i["category_label"], "decided": bool(i["decision"])} for i in its if i["category"] in {"exception", "contradiction", "signal", "potential", "gap"} and not i["decision"] and i["state"] != "linked"]
    limits = [{"source_kind": i["source_kind"], "source_id": i["source_id"], "label": i["label"], "decision": i["decision"]["label"] if i["decision"] else None} for i in its if i["category"] == "limitation"]
    stale = [f"Constat {f.ref} : {finding.freshness(session, e, f)['label']}" for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None))) if (not cycle or cycle in (f.cycle_keys or []) or set(f.control_ids or []) & ctls) and finding.freshness(session, e, f)["state"] != "ok"]
    blockers = integrity(session, e)
    return {"integrity_blockers": blockers, "pending_work": pending, "pending_stale_sources": stale, "legitimate_limitations": limits,
            "note": "Les blocages d'intégrité doivent être corrigés (aucune justification ne les contourne) ; les travaux en suspens sont traités ou conservés explicitement comme travaux ouverts ; les limitations légitimes se documentent dans une appréciation limitée."}  # fmt: skip


# ------------------------------------------------------------------ validation par cycle
def _val(session: Session, e: AuditEngagement, cycle: str) -> IcCycleValidation | None:
    return session.scalars(select(IcCycleValidation).where(IcCycleValidation.engagement_id == e.id, IcCycleValidation.cycle_key == cycle, IcCycleValidation.removed_at.is_(None))).first()


def validation_out(session: Session, e: AuditEngagement, cycle: str, v: IcCycleValidation | None = None) -> dict[str, Any]:
    v = v or _val(session, e, cycle)
    scope = next((c for c in cycle_scope(session, e) if c["cycle_key"] == cycle), None)
    state, stale = "draft", False
    if v is not None:
        state = v.state
        if v.state == "validated" and not hashing.matches(v.validated_fp, dossier(session, e, cycle)["fingerprint_inputs"]):
            state, stale = "to_review", True
    return {"cycle_key": cycle, "included": bool(scope and scope["included"]), "excluded": bool(scope and scope["excluded"]), "exclusion_justification": scope["justification"] if scope and scope["excluded"] else None, "state": state, "state_label": VALIDATION_STATES[state],
            "modified_since_validation": stale, "version": v.version if v else 0, "prepared_by": v.prepared_by if v else None, "reviewer": v.reviewer if v else None, "review_note": v.review_note if v else None, "reserves": v.reserves if v else [], "history": v.history if v else [],
            "note": NOTE}  # fmt: skip


def _include_check(session: Session, e: AuditEngagement, cycle: str) -> None:
    sc = next((c for c in cycle_scope(session, e) if c["cycle_key"] == cycle), None)
    if sc is None:
        raise ValidationFailure("Cycle inconnu dans la planification de cette mission.")
    if not sc["included"]:
        raise ConflictError("Cycle non inclus par la planification : il ne se valide pas (il reste identifiable avec sa justification d'exclusion, jamais compté comme évalué).")


def prepare(session: Session, e: AuditEngagement, author: str, cycle: str) -> dict[str, Any]:
    svc.ensure_open(e)
    _include_check(session, e, cycle)
    v = _val(session, e, cycle)
    if v is None:
        v = IcCycleValidation(engagement_id=e.id, cycle_key=cycle, prepared_by=author, created_by=author, history=[])
        session.add(v)
        session.flush()
        _hist(v, author, "prepare")
    session.commit()
    return validation_out(session, e, cycle, v)


def submit(session: Session, e: AuditEngagement, author: str, cycle: str) -> dict[str, Any]:
    svc.ensure_open(e)
    _include_check(session, e, cycle)
    v = _val(session, e, cycle) or IcCycleValidation(engagement_id=e.id, cycle_key=cycle, created_by=author, history=[])
    session.add(v)
    c = session.scalars(select(IcCycleConclusion).where(IcCycleConclusion.engagement_id == e.id, IcCycleConclusion.cycle_key == cycle, IcCycleConclusion.removed_at.is_(None))).first()
    if c is None or c.result == "not_concluded":
        raise ConflictError("Soumission refusée : l'appréciation motivée du cycle (conclue, limitée ou impossible) doit d'abord être enregistrée ; un dossier non terminé ne peut pas être présenté comme terminé.")
    if v.state not in {"draft", "to_fix", "reopened"} and v.id is not None and v.state != "validated":
        raise ConflictError("Soumission impossible depuis cet état.")
    v.state, v.prepared_by = "in_review", v.prepared_by or author
    session.flush()
    _hist(v, author, "submit", version=v.version, conclusion_version=c.version)
    cm.record(session, e, "ic_cycle_validation", v.id, "submit", None, {"cycle": cycle}, author)
    session.commit()
    return validation_out(session, e, cycle, v)


def to_fix(session: Session, e: AuditEngagement, author: str, cycle: str, note: str | None) -> dict[str, Any]:
    svc.ensure_open(e)
    v = _val(session, e, cycle)
    if v is None or v.state != "in_review":
        raise ConflictError("Seul un dossier en revue peut être renvoyé à corriger.")
    v.state, v.review_note, v.reviewer = "to_fix", cm.clean(note, "Demande de correction motivée", 10), author
    _hist(v, author, "to_fix", note=note)
    session.commit()
    return validation_out(session, e, cycle, v)


def validate(session: Session, e: AuditEngagement, author: str, cycle: str, note: str | None, reserves_in: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Valide le dossier de cycle dans son etat documente. Refuse : cycle exclu, auto-validation, blocage d'integrite, travaux en suspens ni
    traites ni explicitement conserves comme travaux ouverts. N'implique JAMAIS l'efficacite des controles."""
    svc.ensure_open(e)
    _include_check(session, e, cycle)
    v = _val(session, e, cycle)
    if v is None or v.state != "in_review":
        raise ConflictError("Seul un dossier soumis à revue peut être validé.")
    if author.strip().casefold() == (v.prepared_by or "").strip().casefold():
        raise ConflictError("Le validateur doit être une autre personne que le préparateur (l'identité reste déclarative).")
    why = cm.clean(note, "Note de validation", 15)
    r = reserves(session, e, cycle)
    if r["integrity_blockers"]:
        raise ConflictError("Validation refusée : blocages d'intégrité à corriger (" + "; ".join(b["label"] for b in r["integrity_blockers"][:3]) + ").")
    kept = []
    for x in reserves_in or []:
        if not str(x.get("label") or "").strip() or len(str(x.get("note") or "").strip()) < 15:
            raise ValidationFailure("Réserve : intitulé et justification (15 caractères) obligatoires.")
        kept.append({"label": x["label"], "note": x["note"]})
    covered = {k["label"] for k in kept}
    open_items = [p["label"] for p in r["pending_work"]] + r["pending_stale_sources"]
    missing = [lbl for lbl in open_items if lbl not in covered]
    if missing:
        raise ConflictError("Validation refusée : travaux en suspens ni traités (décision de consolidation) ni explicitement conservés comme réserves : " + "; ".join(missing[:4]) + (" …" if len(missing) > 4 else ""))
    c = session.scalars(select(IcCycleConclusion).where(IcCycleConclusion.engagement_id == e.id, IcCycleConclusion.cycle_key == cycle, IcCycleConclusion.removed_at.is_(None))).first()
    if c is None or c.result == "not_concluded":
        raise ConflictError("Validation refusée : appréciation motivée du cycle absente.")
    d = dossier(session, e, cycle)
    v.state, v.reviewer, v.review_note, v.reserves, v.validated_fp, v.validated_snapshot = "validated", author, why, kept, d["fingerprint"], {k: d[k] for k in ("cycle_key", "synthesis", "conclusion", "findings", "fingerprint")}
    v.version += 0
    _hist(v, author, "validate", note=why, fingerprint=d["fingerprint"], conclusion=c.result, reserves=len(kept))
    cm.record(session, e, "ic_cycle_validation", v.id, "validate", None, {"cycle": cycle, "conclusion": c.result}, author, justification=why)
    session.commit()
    return validation_out(session, e, cycle, v)


def reopen_cycle(session: Session, e: AuditEngagement, author: str, cycle: str, reason: str | None) -> dict[str, Any]:
    svc.ensure_open(e)
    v = _val(session, e, cycle)
    if v is None or v.state not in {"validated"}:
        raise ConflictError("Seul un dossier validé peut être rouvert.")
    why = cm.clean(reason, "Motif de la réouverture", 15)
    v.state, v.version = "reopened", v.version + 1
    _hist(v, author, "reopen", reason=why, previous_fingerprint=v.validated_fp)
    cm.record(session, e, "ic_cycle_validation", v.id, "reopen", None, {"cycle": cycle}, author, justification=why)
    session.commit()
    return validation_out(session, e, cycle, v)


# ------------------------------------------------------------------ synthese globale, appreciation, cloture
def shared_controls(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [{"id": c.id, "title": c.title, "cycles": c.cycle_keys} for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))) if len(c.cycle_keys or []) > 1]


def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Tableau de bord transversal : identifiants stables, aucun double comptage, aucun score global."""
    sc = cycle_scope(session, e)
    vs = {c["cycle_key"]: validation_out(session, e, c["cycle_key"])["state"] for c in sc if c["included"]}
    fs = [f for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None)))]
    res = reserves(session, e)
    reps = report.reports(session, e)
    comms = [c for c in session.scalars(select(IcCommunication).where(IcCommunication.engagement_id == e.id, IcCommunication.removed_at.is_(None))) if c.state == "communicated"]
    from app.persistence.lotc_models import IcRiskProposal

    risks_update = {p.risk_id for p in session.scalars(select(IcRiskProposal).where(IcRiskProposal.engagement_id == e.id, IcRiskProposal.removed_at.is_(None))) if p.status in {"proposed", "examining", "more_info", "accepted"}}
    cl = status(session, e)
    return {
        "cycles": {"included": [c["cycle_key"] for c in sc if c["included"]], "excluded": [{"cycle_key": c["cycle_key"], "justification": c["justification"]} for c in sc if c["excluded"]], "to_review_in_plan": [c["cycle_key"] for c in sc if c["plan_status"] == "to_review"],
                   "by_state": dict(Counter(vs.values())), "states": vs}, "unfinished_work": {"pending": len(res["pending_work"]), "stale_sources": len(res["pending_stale_sources"]), "integrity_blockers": len(res["integrity_blockers"])},
        "findings": {"confirmed": [f.ref for f in fs if f.qualification == "confirmed"], "potential": [f.ref for f in fs if f.qualification == "potential"]}, "limitations": len(res["legitimate_limitations"]), "shared_controls": shared_controls(session, e),
        "risks_needing_update": sorted(risks_update), "reports": {"generated": len(reps), "reviewed": sum(1 for r in reps if r.state in {"reviewed", "prepared", "communicated"})}, "communications_recorded": len(comms), "step3": cl,
        "reading_note": "Indicateurs distincts (avancement, revue, conclusion) sans double comptage ; aucun score global d'efficacité du contrôle interne. " + NOTE,
    }  # fmt: skip


def global_appraisal(session: Session, e: AuditEngagement) -> dict[str, Any]:
    g = session.scalars(select(IcGlobalAppraisal).where(IcGlobalAppraisal.engagement_id == e.id, IcGlobalAppraisal.removed_at.is_(None))).first()
    return {"fields": APPRAISAL_FIELDS, "content": g.content if g else {}, "version": g.version if g else 0, "history": g.history if g else [], "note": "Appréciation documentée par l'auditeur : aucune opinion d'audit n'est générée ; aucune opinion sur les états financiers."}


def set_global_appraisal(session: Session, e: AuditEngagement, author: str, content: dict[str, Any]) -> dict[str, Any]:
    svc.ensure_open(e)
    bad = set(content) - set(APPRAISAL_FIELDS)
    if bad:
        raise ValidationFailure("Champ(s) non admis : " + ", ".join(sorted(bad)) + ".")
    g = session.scalars(select(IcGlobalAppraisal).where(IcGlobalAppraisal.engagement_id == e.id, IcGlobalAppraisal.removed_at.is_(None))).first()
    if g is None:
        g = IcGlobalAppraisal(engagement_id=e.id, created_by=author, history=[], content={})
        session.add(g)
        session.flush()
    else:
        _hist(g, author, "update", version=g.version, previous=g.content)
        g.version += 1
    g.content = {k: str(v) for k, v in content.items()}
    session.commit()
    return global_appraisal(session, e)


def status(session: Session, e: AuditEngagement) -> dict[str, Any]:
    last = session.scalars(select(IcClosure).where(IcClosure.engagement_id == e.id, IcClosure.removed_at.is_(None)).order_by(IcClosure.seq.desc())).first()
    return {"state": "open" if last is None else ("closed" if last.kind == "closed" else "reopened"), "state_label": {"open": "Étape III ouverte", "closed": "Étape III clôturée techniquement", "reopened": "Étape III rouverte"}["open" if last is None else last.kind if last.kind != "closed" else "closed"] if last else "Étape III ouverte",
            "last_seq": last.seq if last else 0, "snapshot_hash": last.snapshot_hash if last else None, "reason": last.reason if last else None, "author": last.author if last else None}  # fmt: skip


def matrix_fp(session: Session, e: AuditEngagement) -> str:
    """Empreinte de la matrice (projection du dossier courant) : controles et versions, appreciations, tests, exceptions, constats, appreciations de cycle."""
    ctl = [(c.id, c.version, lotc.control_summary(session, e, c.id)["design"]["label"], lotc.control_summary(session, e, c.id)["implementation"]["label"], lotc.control_summary(session, e, c.id)["functioning"]["label"]) for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None)))]
    tests = [(t.id, t.version, t.conclusion, t.control_version) for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None)))]
    exc = [(x.id, x.decision) for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None)))]
    fs = [(f.id, f.version, f.qualification, f.review_state) for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None)))]
    cc = [(c.cycle_key, c.version, c.result) for c in session.scalars(select(IcCycleConclusion).where(IcCycleConclusion.engagement_id == e.id, IcCycleConclusion.removed_at.is_(None)))]
    return _h([sorted(ctl), sorted(tests), sorted(exc), sorted(fs), sorted(cc)])


def matrix_status(session: Session, e: AuditEngagement) -> dict[str, Any]:
    last = session.scalars(select(IcMatrixReview).where(IcMatrixReview.engagement_id == e.id, IcMatrixReview.removed_at.is_(None)).order_by(IcMatrixReview.created_at.desc())).first()
    cur = matrix_fp(session, e)
    state = "not_reviewed" if last is None else ("current" if last.fp == cur else "to_review")
    return {"state": state, "label": {"not_reviewed": "Matrice non revue", "current": "Matrice revue et à jour", "to_review": "Matrice modifiée depuis la revue : à revoir"}[state], "reviewer": last.reviewer if last else None, "note": last.note if last else None, "reviewed_at": last.created_at.isoformat() if last else None}


def review_matrix(session: Session, e: AuditEngagement, author: str, note: str | None) -> dict[str, Any]:
    """Revue DOCUMENTEE de la matrice : enregistre l'empreinte de la projection au moment de la revue. Toute modification ulterieure du
    dossier la rend « a revoir » ; la revue n'affirme pas l'efficacite des controles."""
    svc.ensure_open(e)
    why = cm.clean(note, "Note de revue de la matrice", 15)
    session.add(IcMatrixReview(engagement_id=e.id, fp=matrix_fp(session, e), note=why, reviewer=author, created_by=author))
    cm.record(session, e, "ic_matrix_review", e.id, "review", None, {"note": why}, author, justification=why)
    session.commit()
    return matrix_status(session, e)


def report_status(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Dernier rapport : revu documente ? conforme aux constats effectivement retenus ? (differences = modification significative apres revue)."""
    reps = report.reports(session, e)
    if not reps:
        return {"state": "none", "label": "Aucun rapport généré", "ok": False, "diff": None}
    last = max(reps, key=lambda r: (r.version, r.created_at))
    reviewed = last.state in {"reviewed", "prepared", "communicated"}
    d = report.report_diff(session, e, last.id)
    differs = bool(d["modified_findings"] or d["no_longer_confirmed"] or d["newly_confirmed"] or d.get("evidence_changed"))
    label = "Rapport non revu" if not reviewed else ("Rapport revu mais non conforme à l'état courant des constats : à réviser" if differs else "Rapport revu et conforme aux constats retenus")
    return {"state": "current" if reviewed and not differs else ("stale" if reviewed else "not_reviewed"), "label": label, "ok": reviewed and not differs, "version": last.version, "report_state": last.state, "diff": d}


def evidence_alert_status(session: Session, e: AuditEngagement) -> dict[str, Any]:
    probs = evid.evidence_problems(session, e)
    unexamined = [p for p in probs if p["last_review"] is None]
    return {"total": len(probs), "unexamined": len(unexamined), "examined_open": len(probs) - len(unexamined), "items": [{"evidence": p["evidence"], "holder": p["holder_label"], "state": p["state_label"], "decision": (p["last_review"] or {}).get("label")} for p in probs[:50]]}


def readiness(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Conditions de cloture technique de l'etape III (pas la cloture definitive de la mission ; communication du rapport non exigee)."""
    sc = cycle_scope(session, e)
    included = [c["cycle_key"] for c in sc if c["included"]]
    vstates = {k: validation_out(session, e, k)["state"] for k in included}
    res = reserves(session, e)
    ga = global_appraisal(session, e)
    ev_alerts, mx, rp = evidence_alert_status(session, e), matrix_status(session, e), report_status(session, e)
    conds = [
        {"key": "perimeter", "label": "Cohérence du périmètre (cycles de la planification)", "ok": bool(sc) and not any(c["plan_status"] == "to_review" for c in sc), "detail": f"{len(included)} cycle(s) inclus ; {sum(1 for c in sc if c['excluded'])} exclu(s)"},
        {"key": "integrity", "label": "Intégrité référentielle", "ok": not res["integrity_blockers"], "detail": f"{len(res['integrity_blockers'])} blocage(s)"},
        {"key": "cycles_validated", "label": "Revue des cycles inclus", "ok": bool(included) and all(s == "validated" for s in vstates.values()), "detail": "; ".join(f"{next((c['label'] for c in sc if c['cycle_key'] == k), k)} : {VALIDATION_STATES[v].lower()}" for k, v in vstates.items()) or "aucun cycle inclus"},
        {"key": "appraisal", "label": "Appréciation globale documentée", "ok": any(str(v).strip() for v in ga["content"].values()), "detail": f"version {ga['version']}"},
        {"key": "pending", "label": "Travaux en suspens traités ou explicitement conservés (réserves de cycle)", "ok": all(s == "validated" for s in vstates.values()) and bool(included), "detail": f"{len(res['pending_work'])} élément(s) ouvert(s) au niveau mission"},
        {"key": "limitations", "label": "Limitations documentées", "ok": True, "detail": f"{len(res['legitimate_limitations'])} limitation(s) visibles : " + (" ; ".join(x["label"] for x in res["legitimate_limitations"][:5]) or "aucune")},
        {"key": "evidence", "label": "Preuves et sources : aucune modification, suppression ou inaccessibilité sans réexamen explicite", "ok": ev_alerts["unexamined"] == 0 and not res["pending_stale_sources"], "detail": f"{ev_alerts['unexamined']} alerte(s) non réexaminée(s) ; {ev_alerts['examined_open']} réexaminée(s) restée(s) ouverte(s) ; {len(res['pending_stale_sources'])} constat(s) à source modifiée"},
        {"key": "matrix", "label": "Matrice des risques et contrôles revue et conforme à l'état courant", "ok": mx["state"] == "current", "detail": mx["label"]},
        {"key": "report", "label": "Rapport des faiblesses revu et conforme aux constats retenus (communication non exigée)", "ok": rp["ok"], "detail": rp["label"]},
        {"key": "step4", "label": "Contrat de transmission vers l'étape IV disponible", "ok": True, "detail": "GET /control/lotg/step4-contract"},
    ]
    return {"conditions": conds, "ready": all(c["ok"] for c in conds), "state": status(session, e), "note": "Clôture technique de l'étape III ≠ clôture définitive de la mission ; la communication effective du rapport n'est pas exigée ; les blocages du programme de travail restent applicables."}


def _snapshot(session: Session, e: AuditEngagement) -> dict[str, Any]:
    sc = cycle_scope(session, e)
    included = [c["cycle_key"] for c in sc if c["included"]]
    ctl = [{"id": c.id, "version": c.version} for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None)))]
    tests = [{"id": t.id, "version": t.version, "conclusion": t.conclusion} for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None)))]
    fs = [{"id": f.id, "ref": f.ref, "version": f.version, "qualification": f.qualification, "review_state": f.review_state} for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None)))]
    reps = [{"id": r.id, "version": r.version, "state": r.state, "level": r.level} for r in report.reports(session, e)]
    risks = [{"id": r.id, "control_level": r.control_level, "inherent_level": r.inherent_level} for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))]
    cycles = {k: {"fingerprint": dossier(session, e, k)["fingerprint"], "validation": validation_out(session, e, k)["state"], "conclusion": (dossier(session, e, k)["conclusion"] or {}).get("result")} for k in included}
    res = reserves(session, e)
    return {"mission": {"id": e.id, "title": e.title, "period": f"{e.date_from} → {e.date_to}", "currency": e.currency}, "scope": {"included": included, "excluded": [c["cycle_key"] for c in sc if c["excluded"]]}, "captured_at": cm.now().isoformat(), "controls": ctl, "tests": tests,
            "findings": fs, "reports": reps, "risks": risks, "cycles": cycles, "global_appraisal": global_appraisal(session, e)["content"], "reserves": {"pending": len(res["pending_work"]), "limitations": len(res["legitimate_limitations"])}, "limitations": [x["label"] for x in res["legitimate_limitations"]], "matrix_fp": matrix_fp(session, e), "report_status": report_status(session, e)["label"], "evidence_refs": evid.refs_of(session, e, sorted({i for h in evid.holders_of(session, e) for i in h["evidence_ids"]})), "evidence_versions": [(v.evidence_id, v.seq, v.kind) for v in session.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id).order_by(IcEvidenceVersion.evidence_id, IcEvidenceVersion.seq))]}  # fmt: skip


def close(session: Session, e: AuditEngagement, author: str, note: str | None) -> dict[str, Any]:
    svc.ensure_open(e)
    st = status(session, e)
    if st["state"] == "closed":
        raise ConflictError("Étape III déjà clôturée : rouvrez-la (réouverture motivée) avant une nouvelle clôture.")
    rd = readiness(session, e)
    if not rd["ready"]:
        raise ConflictError("Clôture refusée : " + "; ".join(c["label"] for c in rd["conditions"] if not c["ok"]) + ".")
    why = cm.clean(note, "Note de clôture", 15)
    snap = _snapshot(session, e)
    h = _h(snap)
    seq = st["last_seq"] + 1
    row = IcClosure(engagement_id=e.id, seq=seq, kind="closed", snapshot=snap, snapshot_hash=h, reason=why, author=author, created_by=author)
    session.add(row)
    session.flush()
    cm.record(session, e, "ic_closure", row.id, "close", None, {"seq": seq, "hash": h}, author, justification=why)
    session.commit()
    return closure_out(row)


def reopen(session: Session, e: AuditEngagement, author: str, reason: str | None, cycles: list[str]) -> dict[str, Any]:
    """Reouverture MOTIVEE et CIBLEE : l'ancien instantane est conserve ; seuls les cycles designes sont rouverts."""
    svc.ensure_open(e)
    st = status(session, e)
    if st["state"] != "closed":
        raise ConflictError("Seule une étape III clôturée peut être rouverte.")
    why = cm.clean(reason, "Motif de la réouverture", 15)
    known = {c["cycle_key"] for c in cycle_scope(session, e) if c["included"]}
    if not cycles or set(cycles) - known:
        raise ValidationFailure("Désignez les cycles inclus réellement concernés (la réouverture n'est jamais automatique pour tous les cycles).")
    for k in cycles:
        v = _val(session, e, k)
        if v is not None and v.state == "validated":
            v.state, v.version = "reopened", v.version + 1
            _hist(v, author, "reopen_step3", reason=why)
    row = IcClosure(engagement_id=e.id, seq=st["last_seq"] + 1, kind="reopened", snapshot={"previous_hash": st["snapshot_hash"]}, snapshot_hash=None, cycles=cycles, reason=why, author=author, created_by=author)
    session.add(row)
    session.flush()
    cm.record(session, e, "ic_closure", row.id, "reopen", None, {"cycles": cycles}, author, justification=why)
    session.commit()
    return closure_out(row)


def closure_out(c: IcClosure) -> dict[str, Any]:
    return {"id": c.id, "seq": c.seq, "kind": c.kind, "snapshot_hash": c.snapshot_hash, "snapshot": c.snapshot, "cycles": c.cycles, "reason": c.reason, "author": c.author, "at": c.created_at.isoformat() if c.created_at else None,
            "hash_algo": hashing.algo_of(c.snapshot_hash), "immutable_check": "ok" if c.kind != "closed" or hashing.matches(c.snapshot_hash, c.snapshot) else "ALTÉRÉ"}  # fmt: skip


def closures(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [closure_out(c) for c in session.scalars(select(IcClosure).where(IcClosure.engagement_id == e.id, IcClosure.removed_at.is_(None)).order_by(IcClosure.seq))]


# ------------------------------------------------------------------ contrat final vers l'etape IV et reprise historique
def step4_contract(session: Session, e: AuditEngagement) -> dict[str, Any]:
    base = report.step4_contract(session, e)
    plan = {r.id: r for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))}
    for rk in base["risks"]:  # niveau inherent tel que fixe en planification (jamais modifie par l'etape III)
        pr = plan.get(rk["risk_id"])
        rk["inherent_level"] = pr.inherent_level if pr is not None else None
    sc = cycle_scope(session, e)
    ass = [a for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None)))]
    st = status(session, e)
    d = {
        "identification": {"mission_id": e.id, "title": e.title, "fiscal_year": f"{e.date_from} → {e.date_to}", "currency": e.currency, "accounting_framework": "non renseigné dans la mission (information à fournir)", "cycles": sc, "dossier_version": st["last_seq"], "snapshot_hash": st["snapshot_hash"], "step3_state": st["state_label"]},
        "risks": base["risks"], "cycles_validation": {c["cycle_key"]: validation_out(session, e, c["cycle_key"])["state_label"] for c in sc if c["included"]},
        "semantics": {"current_vs_historical": "Une conclusion « actuelle » est celle de la dernière version non obsolète ; une appréciation obsolète est signalée ; une appréciation non concluante n'est jamais convertie en conclusion favorable ou défavorable.",
                      "obsolete_assessments": [{"id": a.id, "kind": a.kind, "result": a.result, "stale": True} for a in ass if a.review_state == "to_review"], "inconclusive_assessments": [{"id": a.id, "kind": a.kind} for a in ass if a.result == "inconclusive"]},
        "future_work": {"pending": reserves(session, e)["pending_work"][:50], "limitations": reserves(session, e)["legitimate_limitations"][:50], "uncovered_scopes": [c["cycle_key"] for c in sc if not c["included"]], "judgement_points": "Décisions de nature, calendrier, étendue des tests et tailles d'échantillon : à l'auditeur (étape IV, hors périmètre)."},
        "limits": ["Contrat de lecture : aucun test substantif, aucune décision automatique, aucun risque résiduel, aucune opinion.", "Les identités des visas sont déclaratives."], "status": base["status"],
    }  # fmt: skip
    d["fingerprint"], d["fingerprint_algo"] = _h([d["identification"], [r["risk_id"] for r in d["risks"]], d["cycles_validation"]]), "sha256"
    return d


def adoption(session: Session, e: AuditEngagement) -> IcRegistryAdoption | None:
    return session.scalars(select(IcRegistryAdoption).where(IcRegistryAdoption.engagement_id == e.id, IcRegistryAdoption.removed_at.is_(None))).first()


def ensure_legacy_writable(session: Session, e: AuditEngagement) -> None:
    """Les ecritures `AuditControl` sont BLOQUEES pour une mission qui a explicitement adopte le registre consolide (consultation intacte).
    Une mission ancienne non reprise conserve son fonctionnement."""
    a = adoption(session, e)
    if a is not None:
        raise ConflictError("Cette mission a adopté le registre consolidé des contrôles (décision du " + a.created_at.date().isoformat() + ") : les anciennes saisies (AuditControl) restent consultables mais ne sont plus modifiables ; utilisez le registre de l'évaluation du contrôle interne.")


def adopt_registry(session: Session, e: AuditEngagement, author: str, reason: str | None) -> dict[str, Any]:
    """Adoption EXPLICITE du registre consolide (D2) : exige que chaque ancienne saisie soit traitee (confirmee, associee ou ecartee) ;
    conserve un instantane haché des decisions historiques ; non revocable au LOT G. Ne convertit aucune appreciation ancienne."""
    from app.persistence.control_models import IcCandidate

    svc.ensure_open(e)
    if adoption(session, e) is not None:
        raise ConflictError("Cette mission a déjà adopté le registre consolidé.")
    why = cm.clean(reason, "Motif de l'adoption du registre consolidé", 15)
    open_c = [c for c in session.scalars(select(IcCandidate).where(IcCandidate.engagement_id == e.id, IcCandidate.kind == "legacy_control", IcCandidate.removed_at.is_(None))) if c.state == "candidate"]
    if open_c:
        raise ConflictError(f"Adoption refusée : {len(open_c)} ancienne(s) saisie(s) AuditControl restent à traiter (confirmer, associer à un contrôle existant ou écarter) dans la reprise de l'historique.")
    snap = [{"id": c.id, "cycle": c.cycle, "risk": c.risk, "risk_level": c.risk_level, "control": c.control, "design": c.design, "operating": c.operating, "comment": c.comment, "procedure_id": c.procedure_id, "created_by": c.created_by, "created_at": c.created_at.isoformat()}
            for c in session.scalars(select(AuditControl).where(AuditControl.engagement_id == e.id).order_by(AuditControl.created_at, AuditControl.id))]  # fmt: skip
    row = IcRegistryAdoption(engagement_id=e.id, reason=why, adopted_by=author, legacy_snapshot=snap, legacy_hash=_h(snap), created_by=author)
    session.add(row)
    session.flush()
    cm.record(session, e, "ic_registry_adoption", row.id, "adopt", None, {"legacy_controls": len(snap), "hash": row.legacy_hash}, author, justification=why)
    session.commit()
    return legacy_status(session, e)


def legacy_status(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Strategie D2 : usages historiques d'`AuditControl`, controles du nouveau registre, adoption explicite et blocage des ecritures concurrentes.
    Aucune ancienne appreciation n'est transformee en conclusion validee ; aucune table historique n'est supprimee."""
    from app.persistence.lotd_models import IcRiskBasis

    old = list(session.scalars(select(AuditControl).where(AuditControl.engagement_id == e.id)))
    new = session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))).all()
    basis = session.scalars(select(IcRiskBasis).where(IcRiskBasis.engagement_id == e.id, IcRiskBasis.removed_at.is_(None))).all()
    a = adoption(session, e)
    mode = "adopted" if a is not None else ("legacy" if old and not new else ("new" if new and not old else ("transition" if old and new else "none")))
    return {"mode": mode, "mode_label": {"adopted": "Registre consolidé adopté (AuditControl en lecture seule)", "legacy": "Mission historique (AuditControl)", "new": "Nouveau registre consolidé", "transition": "Mission en transition", "none": "Aucun contrôle saisi"}[mode],
            "legacy_controls": len(old), "legacy_with_design": sum(1 for x in old if x.design != "not_assessed"), "registry_controls": len(new), "risk_basis_decisions": len(basis),
            "adoption": None if a is None else {"adopted_by": a.adopted_by, "reason": a.reason, "at": a.created_at.isoformat(), "legacy_hash": a.legacy_hash, "legacy_hash_ok": hashing.matches(a.legacy_hash, a.legacy_snapshot), "legacy_snapshot": a.legacy_snapshot},
            "legacy_writes_blocked": a is not None, "reference_source": "registre consolidé (ic_control)" if a is not None else "AuditControl pour le calcul historique du risque lié au contrôle jusqu'à décision explicite (ic_risk_basis)",
            "note": "AuditControl reste en lecture historique ; aucune ancienne appréciation n'est convertie en conclusion professionnelle validée ; aucune table historique n'est supprimée ; une mission ancienne non reprise conserve son fonctionnement."}  # fmt: skip
