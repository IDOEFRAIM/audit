"""Synthese par cycle, conclusions par cycle, rapport des faiblesses du controle interne (dossier interne / rapport pour la direction),
contrat de lecture vers l'etape IV (LOT F).

La matrice reste une PROJECTION ; aucun score d'efficacite, aucune opinion d'audit, aucune communication automatique. Le contenu d'un
rapport est FIGE a la generation (version, perimetre, date) ; un rapport non revu est identifiable ; un document genere n'est ni une
certification professionnelle ni la preuve d'une transmission. Les inconnues sont signalees, jamais inventees ; aucun montant n'est somme."""

from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import consol, evid, finding, lotc
from app.control import lotd as lotd_mod
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl, IcObjective
from app.persistence.knowledge_models import KnEvidence, KnProcess, KnSystem
from app.persistence.lotc_models import IcException, IcTest
from app.persistence.lotf_models import IcCycleConclusion, IcFinding, IcReport  # noqa: F401
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanRisk
from app.planning import common as cm

SECTIONS = {
    "cover": "Page de garde", "identification": "Identification de l'entité et de la mission", "period": "Exercice et période", "objectives": "Objectifs des travaux", "scope": "Périmètre", "methodology": "Méthodologie mise en œuvre", "work_done": "Travaux réalisés",
    "summary": "Synthèse des principaux résultats", "weaknesses": "Faiblesses confirmées", "recommendations": "Recommandations", "responses": "Réponses de la direction", "limitations": "Limitations des travaux", "missing": "Informations restant à obtenir",
    "further": "Points nécessitant des travaux complémentaires", "annexes": "Annexes et références",
}  # fmt: skip
REPORT_STATES = {"draft": "Brouillon", "in_review": "En revue", "reviewed": "Revu", "prepared": "Préparé pour communication", "communicated": "Version communiquée", "revised": "Version révisée"}
CYCLE_RESULTS = {"not_concluded": "Non conclu", "concluded": "Conclu (appréciation motivée de l'auditeur)", "limited": "Appréciation limitée", "impossible": "Appréciation impossible"}
DISCLAIMER = (
    "Document produit par FinPilot AI, outil d'aide à l'audit : il ne constitue ni une certification professionnelle, ni une opinion d'audit, ni la preuve d'une transmission à la direction. "
    "La trame du rapport est configurable et n'est pas une obligation normative. Les qualifications, appréciations et conclusions sont celles de l'auditeur ; les noms d'auteurs et de réviseurs sont déclaratifs. "
    "L'absence de faiblesse confirmée ne démontre pas que le contrôle interne est efficace."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


# ------------------------------------------------------------------ synthese par cycle
def cycle_keys(session: Session, e: AuditEngagement) -> list[str]:
    ks: set[str] = set()
    for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id)):
        if r.cycle_key:
            ks.add(r.cycle_key)
    for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))):
        ks |= set(c.cycle_keys or [])
    for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None))):
        ks |= set(f.cycle_keys or [])
    return sorted(ks)


def cycle_synthesis(session: Session, e: AuditEngagement, cycle_key: str | None = None) -> list[dict[str, Any]]:
    """Synthese par cycle : AUCUN score ; un controle partage entre cycles n'est jamais double compte (tests et exceptions comptes une fois)."""
    ctls = [c for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None)))]
    tests = [t for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None)))]
    excs = [x for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None)))]
    findings = [f for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None)))]
    items = consol.items(session, e)
    concl = {c.cycle_key: c for c in session.scalars(select(IcCycleConclusion).where(IcCycleConclusion.engagement_id == e.id, IcCycleConclusion.removed_at.is_(None)))}
    out = []
    for k in [cycle_key] if cycle_key else cycle_keys(session, e):
        my_c = [c for c in ctls if k in (c.cycle_keys or [])]
        cid = {c.id for c in my_c}
        my_t = [t for t in tests if t.control_id in cid and (k in (t.cycle_keys or []) or any(r.get("cycle_key") == k for r in t.reuse_of or []) or len(next((c.cycle_keys for c in my_c if c.id == t.control_id), [])) <= 1)]
        tid = {t.id for t in my_t}
        evaluated = [c for c in my_c if lotc.control_summary(session, e, c.id)["design"]["result"] != "not_assessed"]
        my_f = [f for f in findings if k in (f.cycle_keys or []) or set(f.control_ids or []) & cid]
        shared = [c for c in my_c if len(c.cycle_keys or []) > 1]
        k_conc = concl.get(k)
        out.append({
            "cycle_key": k, "risks": session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id, PlanRisk.cycle_key == k)).all().__len__(), "objectives": len({o for c in my_c for o in c.objective_ids or []}), "controls": len(my_c), "controls_evaluated": len(evaluated),
            "controls_not_evaluated": len(my_c) - len(evaluated), "shared_controls": [{"id": c.id, "title": c.title, "cycles": c.cycle_keys} for c in shared], "tests": len(my_t), "tests_not_concluded": sum(1 for t in my_t if t.conclusion in {"not_concluded", "inconclusive"}),
            "exceptions": sum(1 for x in excs if x.test_id in tid), "potential_findings": sum(1 for f in my_f if f.qualification == "potential"), "confirmed_weaknesses": sum(1 for f in my_f if f.qualification == "confirmed"),
            "limitations": sum(1 for i in items if i["category"] == "limitation" and (k in i["cycle_keys"] or set(i["control_ids"]) & cid)), "gaps": sum(1 for i in items if i["category"] == "gap" and (k in i["cycle_keys"] or set(i["control_ids"]) & cid)),
            "sources_changed": sum(1 for f in my_f if finding.freshness(session, e, f)["state"] != "ok"), "complementary_work": sum(1 for i in items if i["decision"] and i["decision"]["decision"] == "investigation" and set(i["control_ids"]) & cid),
            "conclusion": {"result": k_conc.result, "label": CYCLE_RESULTS[k_conc.result], "review_state": k_conc.review_state} if k_conc else {"result": "not_concluded", "label": CYCLE_RESULTS["not_concluded"], "review_state": "draft"},
            "reading_note": "Aucun score d'efficacité : l'absence de faiblesse confirmée ne démontre pas que le contrôle interne est efficace ; des lacunes nombreuses restent des lacunes.",
        })  # fmt: skip
    return out


def set_cycle_conclusion(session: Session, e: AuditEngagement, author: str, cycle_key: str, result: str, text: str | None, open_points: str | None = None) -> IcCycleConclusion:
    """Appreciation MOTIVEE par cycle (jamais deduite du nombre de controles evalues). « limitee » ou « impossible » sont des conclusions admises."""
    svc.ensure_open(e)
    if result not in CYCLE_RESULTS:
        raise ValidationFailure("Résultat inconnu (" + ", ".join(CYCLE_RESULTS) + ").")
    if cycle_key not in cycle_keys(session, e):
        raise ValidationFailure("Cycle inconnu dans cette mission.")
    if result != "not_concluded":
        cm.clean(text, "Appréciation motivée du cycle", 30)
    c = session.scalars(select(IcCycleConclusion).where(IcCycleConclusion.engagement_id == e.id, IcCycleConclusion.cycle_key == cycle_key, IcCycleConclusion.removed_at.is_(None))).first()
    if c is None:
        c = IcCycleConclusion(engagement_id=e.id, cycle_key=cycle_key, created_by=author, history=[])
        session.add(c)
    else:
        c.history = [*c.history, {"at": cm.now().isoformat(), "by": author, "action": "update", "version": c.version, "previous": {"result": c.result, "text": c.text}}]
        c.version += 1
        c.review_state = "draft" if c.review_state in {"reviewed", "in_review"} else c.review_state
    c.result, c.text, c.open_points = result, text, open_points
    session.flush()
    cm.record(session, e, "ic_cycle_conclusion", c.id, "set", None, {"cycle": cycle_key, "result": result}, author)
    session.commit()
    return c


def conclusion_out(c: IcCycleConclusion) -> dict[str, Any]:
    return {"id": c.id, "cycle_key": c.cycle_key, "result": c.result, "label": CYCLE_RESULTS[c.result], "text": c.text, "open_points": c.open_points, "review_state": c.review_state, "version": c.version, "history": c.history}


# ------------------------------------------------------------------ rapport
def _names(session: Session, e: AuditEngagement) -> dict[str, dict[str, str]]:
    return {
        "risk": {r.id: r.title for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))}, "control": {c.id: c.title for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id))},
        "process": {p.id: p.title for p in session.scalars(select(KnProcess).where(KnProcess.engagement_id == e.id))}, "system": {s.id: s.name for s in session.scalars(select(KnSystem).where(KnSystem.engagement_id == e.id))},
        "evidence": {v.id: v.title for v in session.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id))}, "objective": {o.id: o.title for o in session.scalars(select(IcObjective).where(IcObjective.engagement_id == e.id))},
    }  # fmt: skip


def _weakness(session: Session, e: AuditEngagement, x: IcFinding, names: dict[str, dict[str, str]], internal: bool) -> dict[str, Any]:
    d = finding.finding_out(session, e, x, True)
    cause = d["cause"] or {}
    cause_txt = cause.get("text") if cause.get("state") in {"confirmed", "declared"} or internal else None
    row: dict[str, Any] = {
        "ref": d["ref"], "title": d["title"], "categories": d["category_labels"], "cycles": d["cycle_keys"], "processes": [names["process"].get(p, p) for p in d["process_ids"]], "severity": d["severity_label"], "significant": bool((d["severity"] or {}).get("significant")),
        "criterion": (d["criterion"] or {}).get("text") or "Non renseigné", "criterion_source": (d["criterion"] or {}).get("source"), "condition": (d["condition"] or {}).get("text") or "Non renseigné", "cause_state": d["cause_label"],
        "cause": cause_txt or ("Cause inconnue à ce stade" if cause.get("state", "unknown") == "unknown" else "Cause non établie"), "effects": d["effect"].get("text") or "Non renseigné", "effect_kinds": [finding.EFFECT_KINDS[k] for k in d["effect"].get("kinds") or []],
        "amounts": [f"{a['amount']} {a['currency']} ({'observé' if a['nature'] == 'observed' else 'estimation'}) — source : {a['source']}" for a in d["effect"].get("amounts") or []] or ["Impact financier non quantifié"],
        "risks": [names["risk"].get(r, r) for r in d["risk_ids"]], "controls": [names["control"].get(c, c) for c in d["control_ids"]], "evidence": [names["evidence"].get(v, v) for v in d["evidence_ids"]], "compensating": [f"{names['control'].get(c['control_id'], c['control_id'])} — {c.get('note') or ''}" for c in d["compensating"]],
        "scope": d["scope_text"] or "Non renseigné", "period": f"{d['period_from'] or '?'} → {d['period_to'] or '?'}", "limits": d["limits"] or "Non renseignées", "version": d["version"], "review": d["review_label"], "freshness": d["freshness"]["label"],
        "recommendations": [{"ref": r["ref"], "text": r["text"], "service": r["service"], "priority": r["priority"], "owner_proposed": r["owner_proposed"], "due_proposed": r["due_proposed"], "response_state": r["response"]["state_label"], "response_comments": r["response"].get("comments"), "accepted": r["accepted_by_management"]} for r in d["recommendations"]],
    }  # fmt: skip
    row["evidence_refs"] = evid.refs_of(session, e, d["evidence_ids"])  # versions de preuves figees dans le rapport
    if internal:
        row["contradictions"] = d["contradictions"]
        row["qualification_note"] = d["qualification_note"]
        row["links"] = [f"{lk['source_kind_label']} : {lk['label']} ({lk['freshness']})" for lk in d["links"]]
        row["review_note"] = d["review_note"]
    return row


def build_content(session: Session, e: AuditEngagement, level: str, cycle_keys_sel: list[str], finding_ids: list[str], sections: list[str]) -> dict[str, Any]:
    names = _names(session, e)
    internal = level == "internal"
    sel = [x for x in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None)).order_by(IcFinding.created_at)) if x.id in finding_ids]
    weak = [_weakness(session, e, x, names, internal) for x in sel if x.qualification == "confirmed"]
    potentials = [_weakness(session, e, x, names, True) for x in sel if x.qualification == "potential"] if internal else []
    lims = [i for i in consol.items(session, e) if i["category"] == "limitation" and (not cycle_keys_sel or not i["cycle_keys"] or set(i["cycle_keys"]) & set(cycle_keys_sel))]
    gaps = [i for i in consol.items(session, e) if i["category"] == "gap"]
    syn = cycle_synthesis(session, e)
    syn = [s for s in syn if not cycle_keys_sel or s["cycle_key"] in cycle_keys_sel]
    content: dict[str, Any] = {
        "level": level, "mission": e.title, "period": f"{e.date_from} → {e.date_to}", "currency": e.currency, "cycles": cycle_keys_sel, "sections": sections, "weaknesses": weak, "potential_findings": potentials,
        "recommendations": [r for w in weak for r in w["recommendations"]], "responses": [{"recommendation": r["ref"], "state": r["response_state"], "comments": r["response_comments"]} for w in weak for r in w["recommendations"]],
        "limitations": [{"label": i["label"], "detail": i["detail"]} for i in lims], "missing": [{"label": i["label"], "detail": i["detail"]} for i in gaps], "cycle_synthesis": syn,
        "summary": {"confirmed_weaknesses": len(weak), "potential_findings": len([x for x in sel if x.qualification == "potential"]), "limitations": len(lims), "gaps": len(gaps), "note": "Aucun score global ; l'absence de faiblesse confirmée ne démontre pas l'efficacité du contrôle interne."},
        "methodology": "Évaluation du contrôle interne : questionnaire, tests de conformité, séparation des tâches, autorisations et validations, contrôles informatiques (outil FinPilot AI ; qualifications par l'auditeur).",
        "disclaimer": DISCLAIMER,
    }  # fmt: skip
    if internal:
        content["alerts"] = [{"label": a["label"]} for a in consol.items(session, e) if a["source_kind"] == "evidence"]
        content["contradictions"] = [{"label": i["label"]} for i in consol.items(session, e) if i["category"] == "contradiction"]
    return content


def create_report(session: Session, e: AuditEngagement, author: str, level: str, title: str | None, cycle_keys_sel: list[str] | None, finding_ids: list[str] | None, sections: list[str] | None) -> IcReport:
    svc.ensure_open(e)
    if level not in {"internal", "management"}:
        raise ValidationFailure("Niveau inconnu (internal, management).")
    secs = sections or list(SECTIONS)
    bad = [s for s in secs if s not in SECTIONS]
    if bad:
        raise ValidationFailure("Section inconnue : " + ", ".join(bad) + ".")
    fids = cm.ids_in_mission(session, IcFinding, list(finding_ids or []), e, "Constat")
    r = IcReport(engagement_id=e.id, level=level, title=cm.clean(title or f"Rapport des faiblesses du contrôle interne — {e.title}", "Titre", 5), scope={"cycle_keys": cycle_keys_sel or [], "finding_ids": fids, "sections": secs}, state="draft", created_by=author, history=[])
    r.content = build_content(session, e, level, cycle_keys_sel or [], fids, secs)
    r.generated_at = cm.now()
    session.add(r)
    session.flush()
    r.history = [{"at": cm.now().isoformat(), "by": author, "action": "generate", "version": 1}]
    cm.record(session, e, "ic_report", r.id, "generate", None, {"level": level}, author)
    session.commit()
    return r


def preview(session: Session, e: AuditEngagement, level: str, cycle_keys_sel: list[str], finding_ids: list[str], sections: list[str]) -> dict[str, Any]:
    """Previsualisation AVANT generation : aucune ecriture, aucun envoi."""
    return {"preview": True, "state_label": "Prévisualisation (non enregistrée)", **build_content(session, e, level, cycle_keys_sel, cm.ids_in_mission(session, IcFinding, finding_ids, e, "Constat"), sections or list(SECTIONS))}


def report_out(r: IcReport, detail: bool = False) -> dict[str, Any]:
    d: dict[str, Any] = {"id": r.id, "level": r.level, "title": r.title, "scope": r.scope, "state": r.state, "state_label": REPORT_STATES[r.state], "review_by": r.review_by, "review_note": r.review_note, "version": r.version, "generated_at": _iso(r.generated_at),
         "reviewed": r.state in {"reviewed", "prepared", "communicated"}, "mention": "" if r.state in {"reviewed", "prepared", "communicated"} else "DOCUMENT NON REVU — " + REPORT_STATES[r.state].upper(), "created_by": r.created_by}  # fmt: skip
    if detail:
        d["content"], d["history"] = r.content, r.history
    return d


def report_transition(session: Session, e: AuditEngagement, rid: str, author: str, action: str, note: str | None) -> IcReport:
    svc.ensure_open(e)
    r: IcReport = cm.get_row(session, IcReport, rid, e, "Rapport")
    old = r.state
    if action == "submit" and r.state in {"draft", "revised"}:
        r.state = "in_review"
    elif action == "approve" and r.state == "in_review":
        if author.strip().casefold() == (r.created_by or "").strip().casefold():
            raise ConflictError("Le réviseur doit être une autre personne que le rédacteur du rapport (identité déclarative).")
        r.state = "reviewed"
    elif action == "to_fix" and r.state == "in_review":
        cm.clean(note, "Demande de correction motivée", 10)
        r.state = "draft"
    elif action == "prepare" and r.state == "reviewed":
        r.state = "prepared"
    elif action == "communicate" and r.state == "prepared":
        cm.clean(note, "Modalité de communication effective", 10)
        r.state = "communicated"
    else:
        raise ConflictError("Transition impossible depuis l'état « " + REPORT_STATES[r.state] + " » (submit → approve → prepare → communicate ; to_fix depuis « en revue »).")
    r.review_by, r.review_note = author, note
    r.history = [*r.history, {"at": cm.now().isoformat(), "by": author, "action": action, "from": old, "to": r.state, "note": note, "version": r.version}]
    cm.record(session, e, "ic_report", r.id, action, {"state": old}, {"state": r.state}, author, justification=note)
    session.commit()
    return r


def revise(session: Session, e: AuditEngagement, rid: str, author: str, reason: str | None) -> IcReport:
    """Nouvelle VERSION d'un rapport (l'ancienne est conservee et jamais reecrite) ; le contenu est regenere avec le perimetre d'origine."""
    svc.ensure_open(e)
    old: IcReport = cm.get_row(session, IcReport, rid, e, "Rapport")
    why = cm.clean(reason, "Motif de la révision", 10)
    sc = old.scope or {}
    new = IcReport(engagement_id=e.id, level=old.level, title=old.title, scope=sc, state="revised", version=old.version + 1, created_by=author, history=[])
    new.content = build_content(session, e, old.level, sc.get("cycle_keys", []), sc.get("finding_ids", []), sc.get("sections", list(SECTIONS)))
    new.generated_at = cm.now()
    session.add(new)
    session.flush()
    new.history = [{"at": cm.now().isoformat(), "by": author, "action": "revise", "from_report": old.id, "from_version": old.version, "reason": why}]
    cm.record(session, e, "ic_report", new.id, "revise", None, {"from": old.id}, author, justification=why)
    session.commit()
    return new


def reports(session: Session, e: AuditEngagement) -> list[IcReport]:
    return list(session.scalars(select(IcReport).where(IcReport.engagement_id == e.id, IcReport.removed_at.is_(None)).order_by(IcReport.created_at)))


def report_diff(session: Session, e: AuditEngagement, rid: str) -> dict[str, Any]:
    """Differences entre le contenu fige du rapport et l'etat COURANT des constats (modifications posterieures ; rien n'est reecrit)."""
    r: IcReport = cm.get_row(session, IcReport, rid, e, "Rapport")
    sc = r.scope or {}
    cur = build_content(session, e, r.level, sc.get("cycle_keys", []), sc.get("finding_ids", []), sc.get("sections", list(SECTIONS)))
    old_w = {w["ref"]: w for w in r.content.get("weaknesses", [])}
    new_w = {w["ref"]: w for w in cur["weaknesses"]}
    changed = [k for k in old_w if k in new_w and (old_w[k]["version"] != new_w[k]["version"] or old_w[k]["freshness"] != new_w[k]["freshness"])]

    def sig(w: dict[str, Any]) -> list[Any]:
        return [(r.get("id"), r.get("fp"), r.get("doc_sha")) for r in w.get("evidence_refs", [])]

    ev_changed = [k for k in old_w if k in new_w and "evidence_refs" in old_w[k] and sig(old_w[k]) != sig(new_w[k])]
    return {"report_id": r.id, "version": r.version, "generated_at": _iso(r.generated_at), "modified_findings": changed, "evidence_changed": ev_changed, "no_longer_confirmed": [k for k in old_w if k not in new_w], "newly_confirmed": [k for k in new_w if k not in old_w],
            "note": "Le rapport figé n'est jamais réécrit : révisez-le (nouvelle version) pour intégrer ces différences."}  # fmt: skip


# ------------------------------------------------------------------ contrat vers l'etape IV
def step4_contract(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Contrat de LECTURE destine aux futurs tests d'audit (etape IV, hors perimetre) : aucun test substantif cree, aucun programme modifie,
    aucune nature / calendrier / etendue decides."""
    from app.persistence.lotd_models import IcRiskBasis

    risks = []
    for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id)):
        ctls = [c for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None))) if r.id in (c.risk_ids or [])]
        basis = [b for b in session.scalars(select(IcRiskBasis).where(IcRiskBasis.engagement_id == e.id, IcRiskBasis.risk_id == r.id, IcRiskBasis.state == "current"))]
        fs = [f for f in session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None))) if r.id in (f.risk_ids or [])]
        risks.append({
            "risk_id": r.id, "title": r.title, "cycle_key": r.cycle_key, "assertions": r.assertions, "control_level": r.control_level, "risk_basis": {"decision": basis[-1].decision, "review_state": basis[-1].review_state, "justification": basis[-1].justification} if basis else None,
            "controls": [{"id": c.id, "title": c.title, "version": c.version, "summary": lotc.control_summary(session, e, c.id), "lotd": lotd_mod.control_summary(session, e, c.id)} for c in ctls],
            "confirmed_weaknesses": [f.ref for f in fs if f.qualification == "confirmed"], "potential_findings": [f.ref for f in fs if f.qualification == "potential"], "limitations": [i["label"] for i in consol.items(session, e) if i["category"] == "limitation" and r.id in i["risk_ids"]],
            "points_to_deepen": [i["label"] for i in consol.items(session, e) if i["decision"] and i["decision"]["decision"] == "investigation" and r.id in i["risk_ids"]],
        })  # fmt: skip
    return {"risks": risks, "status": "contrat de lecture : aucun test substantif, aucune modification du programme de travail, aucune décision automatique sur la nature, le calendrier ou l'étendue des tests (étape IV hors périmètre)", "counts": dict(Counter(r["cycle_key"] or "-" for r in risks))}
