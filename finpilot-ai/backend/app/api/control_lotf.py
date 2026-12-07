"""API du LOT F : consolidation, constats, recommandations, reponses, revue, communication, matrice, rapports
(`/organizations/{org}/audits/{aid}/control/lotf/...`). Auteurs declaratifs ; corps valides par liste blanche ; aucune qualification,
severite ni communication automatique ; aucune modification de plan_risk."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.knowledge import Body, _mission
from app.control import consol, finding, matrix, report
from app.control import lotf_exports as lx
from app.persistence.db import get_session
from app.persistence.lotf_models import (
    IcCommunication,
    IcCycleConclusion,
    IcFindingLink,
    IcRecommendation,
    IcReport,
)
from app.planning import common as cm

router = APIRouter(tags=["control-lotf"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/control/lotf"
Author = Annotated[str, Query(min_length=1)]


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    note: str | None = None


@router.get("/control/lotf/reference")
def reference() -> dict[str, Any]:
    return {"categories": finding.CATEGORIES, "qualifications": finding.QUALIFICATIONS, "review_states": finding.REVIEW_STATES, "communication_states": finding.COMM_STATES, "cause_states": finding.CAUSE_STATES, "effect_kinds": finding.EFFECT_KINDS,
            "severity": finding.SEVERITY, "response_states": finding.RESPONSE_STATES, "source_kinds": finding.SOURCE_KINDS, "consolidation_categories": consol.CATEGORIES, "consolidation_decisions": consol.DECISIONS, "report_sections": report.SECTIONS,
            "report_states": report.REPORT_STATES, "cycle_results": report.CYCLE_RESULTS, "note": finding.NOTE}  # fmt: skip


# ------------------------------------------------------------------ consolidation
@router.get(f"{Base}/dashboard")
def dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return consol.dashboard(db, _mission(db, org_id, aid))


@router.get(f"{Base}/consolidation/items")
def consolidation_items(org_id: str, aid: str, db: Db, category: str | None = None, state: str | None = None) -> list[dict[str, Any]]:
    return consol.items(db, _mission(db, org_id, aid), category, state)


@router.get(f"{Base}/consolidation/proposals")
def consolidation_proposals(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return consol.proposals(db, _mission(db, org_id, aid))


@router.post(f"{Base}/consolidation/decide", status_code=201)
def consolidation_decide(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["source_kind", "source_id", "decision", "note"])
    d = consol.decide(db, e, body.author, str(f.get("source_kind", "")), str(f.get("source_id", "")), str(f.get("decision", "")), f.get("note"))
    return {"id": d.id, "decision": d.decision, "label": consol.DECISIONS[d.decision], "note": d.note, "source_kind": d.source_kind, "source_id": d.source_id}


# ------------------------------------------------------------------ constats
@router.get(f"{Base}/findings")
def findings(org_id: str, aid: str, db: Db, qualification: str | None = None, cycle_key: str | None = None) -> list[dict[str, Any]]:
    return finding.listing(db, _mission(db, org_id, aid), qualification, cycle_key)


@router.post(f"{Base}/findings", status_code=201)
def create_finding(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["from_sources", *finding.EDITABLE])
    from_sources = f.pop("from_sources", None) or []
    x = finding.create(db, e, body.author, **f)
    for s in from_sources:  # création à partir de résultats : associations motivées, jamais automatiques
        finding.add_link(db, e, body.author, x.id, str(s.get("source_kind")), str(s.get("source_id")), s.get("reason"), s.get("evidence_ids"), s.get("limits"))
    return finding.finding_out(db, e, x)


@router.get(f"{Base}/findings/{{fid}}")
def get_finding(org_id: str, aid: str, fid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return finding.finding_out(db, e, finding._f(db, e, fid))  # noqa: SLF001


@router.patch(f"{Base}/findings/{{fid}}")
def update_finding(org_id: str, aid: str, fid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *finding.EDITABLE])
    reason = f.pop("reason", None)
    return finding.finding_out(db, e, finding.update(db, e, fid, body.author, reason, **f))


@router.post(f"{Base}/findings/{{fid}}/qualify")
def qualify(org_id: str, aid: str, fid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["qualification", "note"])
    return finding.finding_out(db, e, finding.qualify(db, e, fid, body.author, str(f.get("qualification", "")), f.get("note")))


@router.post(f"{Base}/findings/{{fid}}/severity")
def severity(org_id: str, aid: str, fid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["level", "justification", "significant", "significant_note"])
    return finding.finding_out(db, e, finding.set_severity(db, e, fid, body.author, str(f.get("level", "")), f.get("justification"), f.get("significant"), f.get("significant_note")))


@router.post(f"{Base}/findings/{{fid}}/links", status_code=201)
def add_link(org_id: str, aid: str, fid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["source_kind", "source_id", "reason", "evidence_ids", "limits"])
    lk = finding.add_link(db, e, body.author, fid, str(f.get("source_kind", "")), str(f.get("source_id", "")), f.get("reason"), f.get("evidence_ids"), f.get("limits"))
    return finding.link_out(db, e, lk)


@router.post(f"{Base}/links/{{lid}}/dissociate")
def dissociate(org_id: str, aid: str, lid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return finding.link_out(db, e, finding.dissociate(db, e, body.author, lid, body.note))


@router.post(f"{Base}/findings/group")
def group(org_id: str, aid: str, body: Body, db: Db) -> list[dict[str, Any]]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["finding_ids", "issue_key", "note"])
    return [finding.finding_out(db, e, x, False) for x in finding.group(db, e, body.author, list(f.get("finding_ids") or []), str(f.get("issue_key", "")), f.get("note"))]


@router.post(f"{Base}/findings/{{fid}}/ungroup")
def ungroup(org_id: str, aid: str, fid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return finding.finding_out(db, e, finding.ungroup(db, e, body.author, fid, body.note), False)


@router.post(f"{Base}/findings/{{fid}}/review")
def review(org_id: str, aid: str, fid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["action", "note"])
    return finding.finding_out(db, e, finding.review(db, e, fid, body.author, str(f.get("action", "")), f.get("note")))


# ------------------------------------------------------------------ recommandations et reponses
@router.post(f"{Base}/findings/{{fid}}/recommendations", status_code=201)
def add_recommendation(org_id: str, aid: str, fid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["text", "objective", "concerns", "action", "service", "priority", "owner_proposed", "due_proposed", "indicator", "limits"])
    return finding.rec_out(finding.add_recommendation(db, e, body.author, fid, **f))


@router.patch(f"{Base}/recommendations/{{rid}}")
def update_recommendation(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", "text", "objective", "concerns", "action", "service", "priority", "owner_proposed", "due_proposed", "indicator", "limits"])
    reason = f.pop("reason", None)
    return finding.rec_out(finding.update_recommendation(db, e, rid, body.author, reason, **f))


@router.post(f"{Base}/recommendations/{{rid}}/response")
def set_response(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["state", "action_proposed", "already_engaged", "owner", "due", "comments", "document_id", "date", "by"])
    state = str(f.pop("state", ""))
    return finding.rec_out(finding.set_response(db, e, rid, body.author, state, **f))


# ------------------------------------------------------------------ communication
@router.post(f"{Base}/findings/{{fid}}/communications", status_code=201)
def prepare_communication(org_id: str, aid: str, fid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return finding.comm_out(finding.prepare_communication(db, e, fid, body.author))


@router.post(f"{Base}/communications/{{cid}}/communicate")
def communicate(org_id: str, aid: str, cid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return finding.comm_out(finding.communicate(db, e, cid, body.author, body.note))


# ------------------------------------------------------------------ cycles, matrice, contrat
@router.get(f"{Base}/cycles")
def cycles(org_id: str, aid: str, db: Db, cycle_key: str | None = None) -> list[dict[str, Any]]:
    return report.cycle_synthesis(db, _mission(db, org_id, aid), cycle_key)


@router.get(f"{Base}/cycle-conclusions")
def cycle_conclusions(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    e = _mission(db, org_id, aid)
    return [report.conclusion_out(c) for c in db.scalars(select(IcCycleConclusion).where(IcCycleConclusion.engagement_id == e.id, IcCycleConclusion.removed_at.is_(None)))]


@router.put(f"{Base}/cycle-conclusions/{{cycle_key}}")
def set_cycle_conclusion(org_id: str, aid: str, cycle_key: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["result", "text", "open_points"])
    return report.conclusion_out(report.set_cycle_conclusion(db, e, body.author, cycle_key, str(f.get("result", "")), f.get("text"), f.get("open_points")))


@router.get(f"{Base}/matrix")
def full_matrix(org_id: str, aid: str, db: Db, view: str = "control", cycle: str | None = None) -> dict[str, Any]:
    """Matrice complete (projection) : vue du LOT A enrichie des constats ; aucune copie de conclusions."""
    e = _mission(db, org_id, aid)
    m = matrix.matrix(db, e, view=view)
    fs = finding.listing(db, e)
    for row in m.get("by_control", []):
        cid = row.get("control_id") or row.get("id")
        row["findings"] = [{"id": f["id"], "ref": f["ref"], "qualification": f["qualification"], "qualification_label": f["qualification_label"]} for f in fs if cid in f["control_ids"]]
    m["findings_total"] = len(fs)
    m["cycle_synthesis"] = report.cycle_synthesis(db, e, cycle)
    return m


@router.get(f"{Base}/step4-contract")
def step4(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return report.step4_contract(db, _mission(db, org_id, aid))


# ------------------------------------------------------------------ rapports
@router.post(f"{Base}/reports/preview")
def report_preview(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    f = body.fields(["level", "cycle_keys", "finding_ids", "sections"])
    return report.preview(db, e, str(f.get("level", "management")), list(f.get("cycle_keys") or []), list(f.get("finding_ids") or []), list(f.get("sections") or []))


@router.get(f"{Base}/reports")
def reports(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return [report.report_out(r) for r in report.reports(db, _mission(db, org_id, aid))]


@router.post(f"{Base}/reports", status_code=201)
def create_report(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["level", "title", "cycle_keys", "finding_ids", "sections"])
    return report.report_out(report.create_report(db, e, body.author, str(f.get("level", "management")), f.get("title"), f.get("cycle_keys"), f.get("finding_ids"), f.get("sections")), True)


@router.get(f"{Base}/reports/{{rid}}")
def get_report(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return report.report_out(cm.get_row(db, IcReport, rid, e, "Rapport"), True)


@router.get(f"{Base}/reports/{{rid}}/diff")
def report_diff(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    return report.report_diff(db, _mission(db, org_id, aid), rid)


@router.post(f"{Base}/reports/{{rid}}/transition")
def report_transition(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["action", "note"])
    return report.report_out(report.report_transition(db, e, rid, body.author, str(f.get("action", "")), f.get("note")))


@router.post(f"{Base}/reports/{{rid}}/revise", status_code=201)
def revise(org_id: str, aid: str, rid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return report.report_out(report.revise(db, e, rid, body.author, body.note), True)


@router.get(f"{Base}/export.pdf")
def export_pdf(org_id: str, aid: str, db: Db, doc: str = "report", ref_id: str | None = None) -> Response:
    e = _mission(db, org_id, aid)
    data = lx.render_pdf(db, org_id, e, doc, None, ref_id)
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="lot-f-{doc}.pdf"', "X-Content-Type-Options": "nosniff"})


@router.get(f"{Base}/export.xlsx")
def export_xlsx(org_id: str, aid: str, db: Db, doc: str = "report", ref_id: str | None = None) -> Response:
    e = _mission(db, org_id, aid)
    data = lx.build_xlsx(db, e, doc, None, ref_id)
    return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="lot-f-{doc}.xlsx"', "X-Content-Type-Options": "nosniff"})


_ = (IcCommunication, IcFindingLink, IcRecommendation)
