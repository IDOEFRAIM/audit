"""Centre de consolidation (LOT F) : rassemble les resultats des cinq sous-etapes susceptibles de necessiter un constat, avec leur CATEGORIE
REELLE, et PROPOSE des rapprochements de problematiques (risques, controles, objectifs, processus, exceptions, sources, systemes,
`issue_key` communs). Le rapprochement reste une proposition : aucune fusion, aucun constat cree automatiquement, aucun registre de
faiblesses confirmees genere. Une limitation reste une limitation ; une lacune reste une lacune."""

from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import evid, finding, lotd
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl, IcQciAnswer, IcQciItem
from app.persistence.lotc_models import IcAssessment, IcException, IcPopulation, IcTest
from app.persistence.lotd_models import IcSodCandidate
from app.persistence.lote_models import IcItDependency, IcItRecon, IcItRecord
from app.persistence.lotf_models import IcConsolDecision, IcFinding, IcFindingLink
from app.persistence.models import AuditEngagement
from app.planning import common as cm

CATEGORIES = {
    "signal": "Signal (investigation éventuelle)", "gap": "Lacune documentaire", "limitation": "Limitation des travaux", "contradiction": "Contradiction", "exception": "Exception", "potential": "Faiblesse potentielle (appréciation requise)",
}  # fmt: skip
DECISIONS = {"dismissed": "Écarté (justifié)", "postponed": "Décision reportée", "limitation": "Classé comme limitation", "gap": "Classé comme lacune documentaire", "investigation": "Investigation complémentaire demandée"}
NOTE = (
    "Le centre de consolidation n'est pas un registre de faiblesses : il présente des résultats avec leur catégorie réelle. Une exception n'est pas une faiblesse, une information manquante "
    "ne démontre pas l'absence d'un contrôle, un contrôle non testé n'est pas inefficace, une limitation reste une limitation."
)


KIND_FR = {"design": "de conception", "implementation": "de mise en œuvre", "functioning": "de fonctionnement", "sod": "de séparation des tâches", "authorization": "des autorisations", "it": "informatique", "it_auto": "informatique (automatisme)"}


def _result_label(kind: str, result: str) -> str:
    """Libelle lisible du resultat d'une appreciation (jamais la valeur technique brute)."""
    from app.control import assess

    return str(assess.RESULTS.get(kind, {}).get(result, result.replace("_", " ")))


def _item(kind: str, sid: str, category: str, label: str, detail: str | None = None, **refs: Any) -> dict[str, Any]:
    return {"source_kind": kind, "source_id": sid, "category": category, "category_label": CATEGORIES[category], "label": label, "detail": detail, "risk_ids": refs.get("risk_ids") or [], "control_ids": refs.get("control_ids") or [],
            "objective_ids": refs.get("objective_ids") or [], "process_ids": refs.get("process_ids") or [], "system_ids": refs.get("system_ids") or [], "cycle_keys": refs.get("cycle_keys") or [], "exception_ids": refs.get("exception_ids") or [],
            "issue_key": refs.get("issue_key"), "evidence_ids": refs.get("evidence_ids") or []}  # fmt: skip


def raw_items(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    ctl = {c.id: c for c in session.scalars(select(IcControl).where(IcControl.engagement_id == e.id, IcControl.removed_at.is_(None)))}
    # appreciations negatives ou limitees (tous types)
    neg = {"inadequate", "partial", "not_established", "deficient_on_scope", "issues_identified", "exceptions_identified"}
    lim = {"inconclusive", "out_of_scope"}
    for a in session.scalars(select(IcAssessment).where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None))):
        c = ctl.get(a.control_id)
        refs = {"risk_ids": a.risk_ids, "control_ids": [a.control_id] if a.control_id else [], "process_ids": a.process_ids, "cycle_keys": list(c.cycle_keys) if c else [], "system_ids": [(a.ext or {}).get("system_id")] if (a.ext or {}).get("system_id") else [], "evidence_ids": a.evidence_ids}
        if a.result in neg:
            it_ = _item("assessment", a.id, "potential", f"Appréciation {KIND_FR.get(a.kind, a.kind)} : {_result_label(a.kind, a.result)}", a.conclusion, **refs)
            it_["_fpl"] = f"Appréciation {a.kind} : résultat « {a.result} »"  # empreinte historique : les decisions deja prises restent rattachees
            items.append(it_)
        elif a.result in lim:
            it_ = _item("assessment", a.id, "limitation", f"Appréciation {KIND_FR.get(a.kind, a.kind)} non concluante ou hors périmètre", a.conclusion, **refs)
            it_["_fpl"] = f"Appréciation {a.kind} non concluante ou hors périmètre"
            items.append(it_)
    # tests
    for t in session.scalars(select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None))):
        c = ctl.get(t.control_id)
        refs = {"risk_ids": t.risk_ids, "control_ids": [t.control_id], "process_ids": t.process_ids, "cycle_keys": t.cycle_keys or (list(c.cycle_keys) if c else [])}
        if t.conclusion == "deficient":
            items.append(_item("test", t.id, "potential", f"Test déficient sur le périmètre testé : {t.title}", None, **refs))
        elif t.conclusion == "inconclusive":
            items.append(_item("test", t.id, "limitation", f"Test non concluant : {t.title}", None, **refs))
        elif t.conclusion == "not_concluded" and t.decision == "retained":
            items.append(_item("test", t.id, "gap", f"Test non conclu (contrôle non encore apprécié) : {t.title}", "Un contrôle non testé ou non conclu n'est pas un contrôle inefficace.", **refs))
    # exceptions
    for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None))):
        xt = session.get(IcTest, x.test_id)
        c = ctl.get(xt.control_id) if xt else None
        refs = {"risk_ids": x.risk_ids or (xt.risk_ids if xt else []), "control_ids": [xt.control_id] if xt else [], "cycle_keys": list(c.cycle_keys) if c else [], "exception_ids": [x.id], "evidence_ids": x.evidence_ids}
        if x.decision in {"confirmed", "open", "deepen"}:
            items.append(_item("exception", x.id, "exception", f"Exception {x.item_ref} ({x.decision})", x.observed_value, **refs))
    # candidats de separation des taches
    for s in session.scalars(select(IcSodCandidate).where(IcSodCandidate.engagement_id == e.id, IcSodCandidate.removed_at.is_(None))):
        if s.state in {"observed", "potential", "comp_to_verify"}:
            items.append(_item("sod_candidate", s.id, "potential", f"Cumul {s.rule_key} ({s.state})", s.explanation, risk_ids=s.risk_ids, process_ids=[s.process_id] if s.process_id else [], cycle_keys=[s.cycle_key] if s.cycle_key else [], issue_key=s.issue_key, evidence_ids=s.evidence_ids))
        elif s.state in {"insufficient", "to_examine"}:
            items.append(_item("sod_candidate", s.id, "signal", f"Candidat de cumul à examiner {s.rule_key}", s.explanation, risk_ids=s.risk_ids, process_ids=[s.process_id] if s.process_id else [], issue_key=s.issue_key))
    # QCI : reponses negatives et contradictions
    qi = {i.id: i for i in session.scalars(select(IcQciItem).where(IcQciItem.engagement_id == e.id))}
    for q in session.scalars(select(IcQciAnswer).where(IcQciAnswer.engagement_id == e.id, IcQciAnswer.removed_at.is_(None))):
        item = qi.get(q.item_id)
        label = f"QCI {getattr(item, 'code', '?')} : {getattr(item, 'text', '')[:120]}"
        if q.value == "no":
            items.append(_item("qci_answer", q.id, "signal", label + " — réponse « Non »", q.observation, risk_ids=q.risk_ids, control_ids=q.control_ids, objective_ids=q.objective_ids, evidence_ids=q.evidence_ids))
        if q.contradiction_refs:
            items.append(_item("qci_answer", q.id, "contradiction", label + " — contradiction ouverte", None, risk_ids=q.risk_ids, control_ids=q.control_ids, objective_ids=q.objective_ids))
        if q.value == "yes" and not q.evidence_ids and q.basis in (None, "declared"):
            items.append(_item("qci_answer", q.id, "gap", label + " — « Oui » sans preuve", "Une réponse « Oui » n'établit pas l'existence du contrôle.", risk_ids=q.risk_ids, control_ids=q.control_ids))
    # lot E : informatique
    for r in session.scalars(select(IcItRecon).where(IcItRecon.engagement_id == e.id, IcItRecon.removed_at.is_(None))):
        conf = [d for d in r.decisions or [] if d.get("decision") == "confirmed"]
        if conf:
            items.append(_item("recon", r.id, "potential", f"Rapprochement : {len(conf)} écart(s) confirmé(s) par l'auditeur", None))
    for d in session.scalars(select(IcItDependency).where(IcItDependency.engagement_id == e.id, IcItDependency.removed_at.is_(None), IcItDependency.state == "confirmed")):
        from app.control import lote

        if lote.dependencies_unassessed(session, e, d.control_id):
            c = ctl.get(d.control_id)
            items.append(_item("dependency", d.id, "gap", f"Dépendance informatique non évaluée : {c.title if c else d.control_id}", "Non évaluée n'est pas « sans dépendance ».", control_ids=[d.control_id], system_ids=[d.system_id]))
    for rec in session.scalars(select(IcItRecord).where(IcItRecord.engagement_id == e.id, IcItRecord.removed_at.is_(None), IcItRecord.kind == "report")):
        if (rec.data or {}).get("manual_changes") in {None, "unknown", "yes"}:
            items.append(_item("it_record", rec.id, "limitation", f"Fiabilité du rapport informatique « {rec.title} » non établie", None, system_ids=[rec.system_id], control_ids=list(rec.control_ids or [])))
    for p in session.scalars(select(IcPopulation).where(IcPopulation.engagement_id == e.id, IcPopulation.removed_at.is_(None), IcPopulation.verification_state != "verified")):
        items.append(_item("population", p.id, "limitation", f"Complétude de la population « {p.title} » non établie", None))
    # preuves manquantes / sources modifiees
    for al in evid.alerts(session, e):
        items.append(_item("evidence", al["evidence_id"], "gap" if al["state"] != "modified" else "signal", f"{al['state_label']} : {al['evidence']}", "Preuve à réexaminer ; aucune conclusion modifiée.", control_ids=[c["id"] for c in al["impacted"]["controls"]]))
    return items


def _fp(it: dict[str, Any]) -> str:
    return finding._h([it["source_kind"], it["source_id"], it["category"], it.get("_fpl", it["label"]), it["detail"]])  # noqa: SLF001


def items(session: Session, e: AuditEngagement, category: str | None = None, state: str | None = None) -> list[dict[str, Any]]:
    decisions = {(d.source_kind, d.source_id, d.fingerprint): d for d in session.scalars(select(IcConsolDecision).where(IcConsolDecision.engagement_id == e.id, IcConsolDecision.removed_at.is_(None)))}
    by_src: dict[tuple[str, str], list[IcFinding]] = {}
    for lk in session.scalars(select(IcFindingLink).where(IcFindingLink.engagement_id == e.id, IcFindingLink.removed_at.is_(None), IcFindingLink.state == "active")):
        f = session.get(IcFinding, lk.finding_id)
        if f is not None and f.removed_at is None:
            by_src.setdefault((lk.source_kind, lk.source_id), []).append(f)
    out = []
    for it in raw_items(session, e):
        fp = _fp(it)
        dec = decisions.get((it["source_kind"], it["source_id"], fp))
        fs = by_src.get((it["source_kind"], it["source_id"]), [])
        st = "decided" if dec else ("linked" if fs else "new")
        row = {**{k: v for k, v in it.items() if k != "_fpl"}, "fingerprint": fp, "state": st, "decision": {"decision": dec.decision, "label": DECISIONS[dec.decision], "note": dec.note} if dec else None, "findings": [{"id": f.id, "ref": f.ref, "qualification": f.qualification} for f in fs]}
        if (not category or row["category"] == category) and (not state or row["state"] == state):
            out.append(row)
    return out


def proposals(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Propositions de rapprochement DETERMINISTES (idempotentes) : elements partageant un controle, un risque, un objectif, un systeme,
    une exception, un processus ou une `issue_key`. Jamais appliquees automatiquement ; deux resultats sur le meme controle peuvent
    correspondre a des faiblesses differentes."""
    its = [i for i in items(session, e) if i["category"] in {"potential", "exception", "signal", "contradiction"}]
    keys = ("control_ids", "risk_ids", "objective_ids", "system_ids", "process_ids", "exception_ids")
    labels = {"control_ids": "contrôle", "risk_ids": "risque", "objective_ids": "objectif", "system_ids": "système", "process_ids": "processus", "exception_ids": "exception"}
    groups: dict[tuple[str, str], set[int]] = {}
    for idx, it in enumerate(its):
        for k in keys:
            for v in it[k]:
                groups.setdefault((k, v), set()).add(idx)
        if it["issue_key"]:
            groups.setdefault(("issue_key", it["issue_key"]), set()).add(idx)
    out = []
    seen: set[frozenset[int]] = set()
    for (_k, _v), idxs in sorted(groups.items()):
        if len(idxs) < 2 or frozenset(idxs) in seen:
            continue
        seen.add(frozenset(idxs))
        members = [its[i] for i in sorted(idxs)]
        shared = [{"basis": labels.get(kk, "issue_key"), "value": vv} for (kk, vv), ii in groups.items() if idxs <= ii]
        out.append({"proposal_id": finding._h(sorted((m["source_kind"], m["source_id"]) for m in members))[:16], "basis": shared, "items": [{"source_kind": m["source_kind"], "source_id": m["source_id"], "label": m["label"], "category": m["category_label"]} for m in members],
                    "count": len(members), "state": "proposition", "note": "Proposition de rapprochement : aucune fusion ; l'auditeur décide (même problématique ou problématiques distinctes)."})  # fmt: skip
    return out


def decide(session: Session, e: AuditEngagement, author: str, source_kind: str, source_id: str, decision: str, note: str | None) -> IcConsolDecision:
    """Decision de l'auditeur sur un element (ecarte, reporte, limitation, lacune, investigation). Conservee ; l'element source n'est pas modifie."""
    svc.ensure_open(e)
    if decision not in DECISIONS:
        raise ValidationFailure("Décision inconnue (" + ", ".join(DECISIONS) + ").")
    why = cm.clean(note, "Justification", 15)
    it = next((i for i in raw_items(session, e) if i["source_kind"] == source_kind and i["source_id"] == source_id), None)
    if it is None:
        raise ConflictError("Élément introuvable dans le centre de consolidation.")
    d = IcConsolDecision(engagement_id=e.id, source_kind=source_kind, source_id=source_id, fingerprint=_fp(it), decision=decision, note=why, created_by=author, history=[])
    session.add(d)
    session.flush()
    d.history = [{"at": cm.now().isoformat(), "by": author, "action": decision, "note": why}]
    cm.record(session, e, "ic_consol_decision", d.id, decision, None, {"kind": source_kind}, author, justification=why)
    session.commit()
    return d


def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    its = items(session, e)
    fs = list(session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None))))
    return {
        "items": {"total": len(its), "by_category": dict(Counter(i["category"] for i in its)), "by_state": dict(Counter(i["state"] for i in its))}, "proposals": len(proposals(session, e)),
        "findings": {"total": len(fs), "by_qualification": dict(Counter(f.qualification for f in fs)), "to_review": sum(1 for f in fs if f.review_state in {"in_review", "to_review", "to_fix"})},
        "reading_note": "Aucun score global, aucune faiblesse confirmée générée automatiquement : " + NOTE,
    }  # fmt: skip


_ = lotd
