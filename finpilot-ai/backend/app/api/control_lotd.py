"""API du LOT D : separation des taches, autorisations et validations, delegations, resolution des autorites, appreciations, decisions sur
le risque lie au controle (`/organizations/{org}/audits/{aid}/control/lotd/...`).

Auteurs declaratifs. Corps valides par liste blanche. Les tests, resultats et exceptions d'autorisation passent par les routes du LOT C
(un seul moteur de tests). Aucune conclusion automatique, aucune modification silencieuse de plan_risk."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.knowledge import Body, _mission
from app.control import authrules, authz, ctest, lotc, lotd, org, sod
from app.control import lotd_exports as lx
from app.control import sod_reference as sref
from app.persistence.db import get_session

router = APIRouter(tags=["control-lotd"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/control/lotd"
Author = Annotated[str, Query(min_length=1)]


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    note: str | None = None


class StateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    state: str
    note: str | None = None


# ------------------------------------------------------------------ reference
@router.get("/control/lotd/reference")
def reference() -> dict[str, Any]:
    return {
        "sod": {"library": sref.library(), "natures": org.NATURES, "routes": org.ROUTE_LABELS, "candidate_states": sod.CANDIDATE_STATES, "rule_states": sod.RULE_STATES, "review_states": sod.REVIEW_STATES, "note": sod.NOTE},
        "authorization": {"modes": authz.MODES, "resolution_states": authz.STATES, "rule_status": authz.STATUS_LABELS, "condition_ops": sorted(authz.COND_OPS), "attribute_rules": authrules.LABELS, "attribute_required": authrules.REQUIRED, "note": authz.NOTE},
        "assessments": {"kinds": lotd.KINDS, "results": lotd.RESULTS, "review_states": lotd.REVIEW_STATES, "note": lotd.NOTE},
    }  # fmt: skip


@router.get(f"{Base}/dashboard")
def dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return lotd.dashboard(db, _mission(db, org_id, aid))


# ------------------------------------------------------------------ separation des taches : regles
@router.get(f"{Base}/sod/library")
def sod_library(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return sod.library(db, _mission(db, org_id, aid))


@router.get(f"{Base}/sod/rules")
def sod_rules(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return [sod.rule_out(r) for r in sod.rules_of(db, _mission(db, org_id, aid))]


@router.post(f"{Base}/sod/rules/adopt", status_code=201)
def sod_adopt(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["key"])
    return sod.rule_out(sod.adopt(db, e, body.author, str(f.get("key", ""))))


@router.post(f"{Base}/sod/rules", status_code=201)
def sod_create_rule(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sod.rule_out(sod.create_rule(db, e, body.author, **body.fields(sod.RULE_EDITABLE)))


@router.patch(f"{Base}/sod/rules/{{rid}}")
def sod_update_rule(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *sod.RULE_EDITABLE])
    reason = f.pop("reason", None)
    return sod.rule_out(sod.update_rule(db, e, rid, body.author, reason, **f))


@router.post(f"{Base}/sod/rules/{{rid}}/state")
def sod_rule_state(org_id: str, aid: str, rid: str, body: StateIn, db: Db) -> dict[str, Any]:
    return sod.rule_out(sod.set_rule_state(db, _mission(db, org_id, aid, True), rid, body.author, body.state, body.note))


# ------------------------------------------------------------------ separation des taches : analyse et candidats
@router.post(f"{Base}/sod/analyse")
def sod_analyse(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["scope", "preview"])
    return sod.run(db, e, body.author, f.get("scope"), persist=not f.get("preview"))


@router.get(f"{Base}/sod/candidates")
def sod_candidates(org_id: str, aid: str, db: Db, state: str | None = None, rule_key: str | None = None, subject_id: str | None = None) -> list[dict[str, Any]]:
    return sod.listing(db, _mission(db, org_id, aid), state, rule_key, subject_id)


@router.get(f"{Base}/sod/candidates/{{cid}}")
def sod_candidate(org_id: str, aid: str, cid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return sod.cand_out(db, e, sod._cand(db, e, cid))  # noqa: SLF001


@router.put(f"{Base}/sod/candidates/{{cid}}/file")
def sod_file(org_id: str, aid: str, cid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sod.cand_out(db, e, sod.update_file(db, e, cid, body.author, **body.fields(sod.FILE_FIELDS)))


@router.post(f"{Base}/sod/candidates/{{cid}}/decide")
def sod_decide(org_id: str, aid: str, cid: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sod.cand_out(db, e, sod.decide(db, e, cid, body.author, body.state, body.note))


@router.post(f"{Base}/sod/candidates/{{cid}}/reconfirm")
def sod_reconfirm(org_id: str, aid: str, cid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sod.cand_out(db, e, sod.reconfirm(db, e, cid, body.author, body.note))


@router.post(f"{Base}/sod/candidates/{{cid}}/review")
def sod_review(org_id: str, aid: str, cid: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return sod.cand_out(db, e, sod.review(db, e, cid, body.author, body.state, body.note))


@router.post(f"{Base}/sod/candidates/{{cid}}/compensating", status_code=201)
def sod_comp_add(org_id: str, aid: str, cid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["control_id", "note"])
    return sod.cand_out(db, e, sod.add_compensating(db, e, cid, body.author, str(f.get("control_id", "")), f.get("note")))


@router.post(f"{Base}/sod/candidates/{{cid}}/compensating/remove")
def sod_comp_remove(org_id: str, aid: str, cid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["control_id"])
    return sod.cand_out(db, e, sod.remove_compensating(db, e, cid, body.author, str(f.get("control_id", ""))))


@router.get(f"{Base}/sod/compensating/{{control_id}}")
def sod_comp_view(org_id: str, aid: str, control_id: str, db: Db) -> dict[str, Any]:
    return sod.compensating_view(db, _mission(db, org_id, aid), control_id)


@router.get(f"{Base}/sod/candidates/{{cid}}/tests")
def sod_tests(org_id: str, aid: str, cid: str, db: Db) -> list[dict[str, Any]]:
    return sod.linked_tests(db, _mission(db, org_id, aid), cid)


@router.post(f"{Base}/sod/candidates/{{cid}}/tests", status_code=201)
def sod_create_test(org_id: str, aid: str, cid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["control_id", *ctest.TEST_EDITABLE])
    control_id = str(f.pop("control_id", ""))
    return sod.create_test(db, e, cid, body.author, control_id, **f)


@router.post(f"{Base}/sod/candidates/{{cid}}/link-test")
def sod_link_test(org_id: str, aid: str, cid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["test_id"])
    return sod.cand_out(db, e, sod.link_test(db, e, cid, body.author, str(f.get("test_id", ""))))


@router.post(f"{Base}/sod/candidates/{{cid}}/lot-f")
def sod_lot_f(org_id: str, aid: str, cid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["flag", "note", "issue_key"])
    return sod.cand_out(db, e, sod.flag_lot_f(db, e, cid, body.author, bool(f.get("flag")), f.get("note"), f.get("issue_key")))


@router.get(f"{Base}/sod/matrix")
def sod_matrix(org_id: str, aid: str, db: Db, view: str = "person", nature: str | None = None, origin: str | None = None, state: str | None = None, at: str | None = None) -> dict[str, Any]:
    return sod.matrix(db, _mission(db, org_id, aid), view, nature, origin, state, at)


@router.get(f"{Base}/sod/dashboard")
def sod_dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return sod.dashboard(db, _mission(db, org_id, aid))


# ------------------------------------------------------------------ autorisations : regles
@router.get(f"{Base}/auth/dashboard")
def auth_dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return authz.dashboard(db, _mission(db, org_id, aid))


@router.get(f"{Base}/auth/source-rules")
def auth_source_rules(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return authz.source_rules(db, _mission(db, org_id, aid))


@router.get(f"{Base}/auth/source-delegations")
def auth_source_delegations(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return authz.source_delegations(db, _mission(db, org_id, aid))


@router.get(f"{Base}/auth/rules")
def auth_rules(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return authz.listing(db, _mission(db, org_id, aid))


@router.post(f"{Base}/auth/rules", status_code=201)
def auth_structure(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["procedure_id", "rule_index", *authz.RULE_EDITABLE])
    pid, idx = f.pop("procedure_id", None), f.pop("rule_index", None)
    return authz.rule_out(db, e, authz.structure_rule(db, e, body.author, pid, int(idx) if idx is not None else None, **f))


@router.patch(f"{Base}/auth/rules/{{rid}}")
def auth_update(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *authz.RULE_EDITABLE])
    reason = f.pop("reason", None)
    return authz.rule_out(db, e, authz.update_rule(db, e, rid, body.author, reason, **f))


@router.post(f"{Base}/auth/rules/{{rid}}/state")
def auth_rule_state(org_id: str, aid: str, rid: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return authz.rule_out(db, e, authz.set_rule_state(db, e, rid, body.author, body.state, body.note))


@router.post(f"{Base}/auth/rules/{{rid}}/reconfirm")
def auth_rule_reconfirm(org_id: str, aid: str, rid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return authz.rule_out(db, e, authz.reconfirm_rule(db, e, rid, body.author, body.note))


@router.post(f"{Base}/auth/rules/{{rid}}/conflict")
def auth_rule_conflict(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["other_rule_id", "decision", "note"])
    return authz.rule_out(db, e, authz.decide_conflict(db, e, rid, body.author, str(f.get("other_rule_id", "")), str(f.get("decision", "")), f.get("note")))


@router.get(f"{Base}/auth/rule-checks")
def auth_rule_checks(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return authz.rule_set_checks(db, _mission(db, org_id, aid))


# ------------------------------------------------------------------ autorisations : delegations
@router.get(f"{Base}/auth/delegations")
def auth_delegations(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    e = _mission(db, org_id, aid)
    return [authz.delegation_out(db, e, d) for d in authz.delegations_of(db, e)]


@router.post(f"{Base}/auth/delegations", status_code=201)
def auth_delegation_create(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["source_actor_id", "source_index", *authz.DEL_EDITABLE])
    sa, si = f.pop("source_actor_id", None), f.pop("source_index", None)
    return authz.delegation_out(db, e, authz.structure_delegation(db, e, body.author, sa, int(si) if si is not None else None, **f))


@router.patch(f"{Base}/auth/delegations/{{did}}")
def auth_delegation_update(org_id: str, aid: str, did: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *authz.DEL_EDITABLE])
    reason = f.pop("reason", None)
    return authz.delegation_out(db, e, authz.update_delegation(db, e, did, body.author, reason, **f))


@router.post(f"{Base}/auth/delegations/{{did}}/state")
def auth_delegation_state(org_id: str, aid: str, did: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return authz.delegation_out(db, e, authz.set_delegation_state(db, e, did, body.author, body.state, body.note))


@router.get(f"{Base}/auth/delegation-checks")
def auth_delegation_checks(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return authz.delegation_set_checks(db, _mission(db, org_id, aid))


# ------------------------------------------------------------------ autorisations : resolution et tests
@router.post(f"{Base}/auth/resolve")
def auth_resolve(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    f = body.fields(["operation", "amount", "currency", "date", "process_id", "cycle_key", "org_scope", "context"])
    return authz.resolve(db, e, operation=f.get("operation"), amount=f.get("amount"), currency=f.get("currency"), on_date=f.get("date"), process_id=f.get("process_id"), cycle_key=f.get("cycle_key"), org_scope=f.get("org_scope"), context=f.get("context"))


@router.get(f"{Base}/auth/tests")
def auth_tests(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    e = _mission(db, org_id, aid)
    return [t for t in ctest.listing(db, e) if any((a.rule or {}).get("type", "").startswith("auth_") for a in ctest.attributes_of(db, e, t["id"]))]


# ------------------------------------------------------------------ appreciations
@router.get(f"{Base}/assessments")
def assessments(org_id: str, aid: str, db: Db, kind: str | None = None) -> list[dict[str, Any]]:
    return lotd.list_assessments(db, _mission(db, org_id, aid), kind)


@router.post(f"{Base}/assessments", status_code=201)
def create_assessment(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["kind", *lotd.EDITABLE, *lotd.EXT_KEYS])
    kind = str(f.pop("kind", ""))
    return lotd.assessment_out(db, e, lotd.create_assessment(db, e, body.author, kind, **f))


@router.patch(f"{Base}/assessments/{{xid}}")
def update_assessment(org_id: str, aid: str, xid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *lotd.EDITABLE, *lotd.EXT_KEYS])
    reason = f.pop("reason", None)
    return lotd.assessment_out(db, e, lotd.update_assessment(db, e, xid, body.author, reason, **f))


@router.post(f"{Base}/assessments/{{xid}}/review")
def review_assessment(org_id: str, aid: str, xid: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return lotd.assessment_out(db, e, lotd.review_assessment(db, e, xid, body.author, body.state, body.note))


@router.post(f"{Base}/assessments/{{xid}}/reconfirm")
def reconfirm_assessment(org_id: str, aid: str, xid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return lotd.assessment_out(db, e, lotd.reconfirm_assessment(db, e, xid, body.author, body.note))


@router.delete(f"{Base}/assessments/{{xid}}", status_code=204)
def remove_assessment(org_id: str, aid: str, xid: str, author: Author, db: Db) -> None:
    lotd.remove_assessment(db, _mission(db, org_id, aid, True), xid, author)


# ------------------------------------------------------------------ risque lie au controle
@router.post(f"{Base}/risk-proposals/{{pid}}/examine")
def proposal_examine(org_id: str, aid: str, pid: str, body: Note, db: Db) -> dict[str, Any]:
    return lotc.proposal_out(db, lotd.proposal_examine(db, _mission(db, org_id, aid, True), pid, body.author, body.note))


@router.post(f"{Base}/risk-proposals/{{pid}}/decide")
def proposal_decide(org_id: str, aid: str, pid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["decision", "note", "retained_level"])
    return lotc.proposal_out(db, lotd.proposal_decide(db, e, pid, body.author, str(f.get("decision", "")), f.get("note"), f.get("retained_level")))


@router.post(f"{Base}/risk-proposals/{{pid}}/apply")
def proposal_apply(org_id: str, aid: str, pid: str, body: Note, db: Db) -> dict[str, Any]:
    return lotc.proposal_out(db, lotd.proposal_apply(db, _mission(db, org_id, aid, True), pid, body.author, body.note))


@router.get(f"{Base}/risks/{{rid}}/basis-decisions")
def basis_decisions(org_id: str, aid: str, rid: str, db: Db) -> list[dict[str, Any]]:
    return [lotd.basis_out(b) for b in lotd.basis_of(db, _mission(db, org_id, aid), rid)]


@router.post(f"{Base}/risks/{{rid}}/basis-decisions", status_code=201)
def set_basis(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["decision", "justification", "assessment_ids", "test_ids", "proposal_ids", "limits"])
    dec, why = str(f.pop("decision", "")), f.pop("justification", None)
    return lotd.basis_out(lotd.set_basis(db, e, body.author, rid, dec, why, **f))


@router.post(f"{Base}/basis-decisions/{{bid}}/review")
def review_basis(org_id: str, aid: str, bid: str, body: StateIn, db: Db) -> dict[str, Any]:
    return lotd.basis_out(lotd.review_basis(db, _mission(db, org_id, aid, True), bid, body.author, body.state, body.note))


@router.get(f"{Base}/risks/{{rid}}/processes")
def risk_processes(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    return lotd.risk_processes(db, _mission(db, org_id, aid), rid)


# ------------------------------------------------------------------ contrats et exports
@router.get(f"{Base}/lot-e-contract")
def lot_e(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return lotd.lot_e_contract(db, _mission(db, org_id, aid))


@router.get(f"{Base}/lot-f-contract")
def lot_f(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return lotd.lot_f_contract(db, _mission(db, org_id, aid))


@router.get(f"{Base}/export.pdf")
def export_pdf(org_id: str, aid: str, db: Db, doc: str = "summary", test_id: str | None = None, ref_id: str | None = None) -> Response:
    e = _mission(db, org_id, aid)
    data = lx.render_pdf(db, org_id, e, doc, test_id, ref_id)
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="lot-d-{doc}.pdf"', "X-Content-Type-Options": "nosniff"})


@router.get(f"{Base}/export.xlsx")
def export_xlsx(org_id: str, aid: str, db: Db, doc: str = "summary", test_id: str | None = None, ref_id: str | None = None) -> Response:
    e = _mission(db, org_id, aid)
    data = lx.build_xlsx(db, e, doc, test_id, ref_id)
    return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="lot-d-{doc}.xlsx"', "X-Content-Type-Options": "nosniff"})
