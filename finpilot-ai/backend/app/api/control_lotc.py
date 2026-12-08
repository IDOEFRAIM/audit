"""API du LOT C : appreciations, cheminements, populations, echantillons, tests d'attributs, resultats, exceptions, revue,
propositions d'actualisation du risque (`/organizations/{org}/audits/{aid}/control/lotc/...`).

Auteurs declaratifs. Corps valides par liste blanche. Aucune conclusion automatique, aucun score, aucune modification de plan_risk."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.knowledge import Body, _mission
from app.control import assess, ctest, lotc, walk
from app.control import lotc_exports as lx
from app.control import pop as pp
from app.control import sampling as sm
from app.persistence.db import get_session
from app.persistence.lotc_models import IcTest

router = APIRouter(tags=["control-lotc"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/control/lotc"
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


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    author: str = Field(min_length=1, max_length=100)
    decision: str
    note: str | None = None


def _test_out(db: Session, e: Any, t: IcTest, detail: bool = True) -> dict[str, Any]:
    return ctest.out(db, e, t, detail)


# ------------------------------------------------------------------ reference et vues
@router.get("/control/lotc/reference")
def reference() -> dict[str, Any]:
    return {
        "assessments": assess.library(), "tests": {"work_states": ctest.WORK_STATES, "decisions": ctest.DECISIONS, "check_types": ctest.CHECK_TYPES, "result_values": ctest.RESULT_VALUES, "absence": ctest.ABSENCE,
        "exception_decisions": ctest.EXC_DECISIONS, "conclusions": ctest.CONCLUSIONS, "rule_types": sorted(ctest.RULE_TYPES), "size_params": sorted(ctest.SIZE_PARAMS), "note": ctest.NOTE},
        "sampling": {"methods": sm.METHODS, "kinds": sm.KINDS, "limits": sm.LIMITS, "ops": sorted(sm.OPS)}, "populations": {"source_kinds": pp.SOURCE_KINDS, "verify_states": pp.VERIFY_STATES, "note": pp.LIMIT_NOTE},
    }  # fmt: skip


@router.get(f"{Base}/dashboard")
def dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return lotc.dashboard(db, _mission(db, org_id, aid))


@router.get(f"{Base}/selection")
def selection(org_id: str, aid: str, db: Db, all: bool = False) -> dict[str, Any]:  # noqa: A002
    return lotc.selection(db, _mission(db, org_id, aid), all)


@router.get(f"{Base}/controls/{{cid}}/context")
def context(org_id: str, aid: str, cid: str, db: Db) -> dict[str, Any]:
    return assess.context(db, _mission(db, org_id, aid), cid)


@router.get(f"{Base}/controls/{{cid}}/summary")
def summary(org_id: str, aid: str, cid: str, db: Db) -> dict[str, Any]:
    return lotc.control_summary(db, _mission(db, org_id, aid), cid)


# ------------------------------------------------------------------ appreciations
@router.get(f"{Base}/assessments")
def assessments(
    org_id: str, aid: str, db: Db, control_id: str | None = None, kind: str | None = None
) -> list[dict[str, Any]]:
    return assess.listing(db, _mission(db, org_id, aid), control_id, kind)


@router.post(f"{Base}/assessments", status_code=201)
def create_assessment(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["kind", "control_id", "sources", *assess.EDITABLE])
    kind, cid = f.pop("kind", None), f.pop("control_id", None)
    return assess.out(db, e, assess.create(db, e, body.author, str(kind), str(cid), **f))


@router.get(f"{Base}/assessments/{{xid}}")
def get_assessment(org_id: str, aid: str, xid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return assess.out(db, e, assess._a(db, e, xid))  # noqa: SLF001


@router.patch(f"{Base}/assessments/{{xid}}")
def update_assessment(org_id: str, aid: str, xid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["sources", "reason", *assess.EDITABLE])
    reason = f.pop("reason", None)
    return assess.out(db, e, assess.update(db, e, xid, body.author, reason, **f))


@router.post(f"{Base}/assessments/{{xid}}/reconfirm")
def reconfirm_assessment(org_id: str, aid: str, xid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return assess.out(db, e, assess.reconfirm(db, e, xid, body.author, body.note))


@router.post(f"{Base}/assessments/{{xid}}/review")
def review_assessment(org_id: str, aid: str, xid: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return assess.out(db, e, assess.review(db, e, xid, body.author, body.state, body.note))


@router.delete(f"{Base}/assessments/{{xid}}", status_code=204)
def remove_assessment(org_id: str, aid: str, xid: str, author: Author, db: Db) -> None:
    assess.remove(db, _mission(db, org_id, aid, True), xid, author)


# ------------------------------------------------------------------ cheminements
@router.get(f"{Base}/walkthroughs")
def walkthroughs(org_id: str, aid: str, db: Db, control_id: str | None = None) -> list[dict[str, Any]]:
    return walk.listing(db, _mission(db, org_id, aid), control_id)


@router.post(f"{Base}/walkthroughs", status_code=201)
def create_walkthrough(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["process_id", "transaction_ref", "control_id", "description", "performed_on", "limits"])
    return walk.out(
        db,
        e,
        walk.create(db, e, body.author, str(f.pop("process_id", "")), str(f.pop("transaction_ref", "")), **f),
    )


@router.patch(f"{Base}/walkthroughs/{{wid}}")
def update_walkthrough(org_id: str, aid: str, wid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["steps", "description", "limits", "performed_on", "status"])
    return walk.out(db, e, walk.update(db, e, wid, body.author, f.pop("steps", None), **f))


# ------------------------------------------------------------------ populations
@router.get(f"{Base}/populations")
def populations(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return pp.listing(db, _mission(db, org_id, aid))


@router.post(f"{Base}/populations", status_code=201)
def create_population(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    p = pp.create(db, e, body.author, **body.fields([*pp.EDITABLE, "source_kind", "items"]))
    return pp.out(db, e, p)


@router.post(f"{Base}/populations/from-journal", status_code=201)
def population_from_journal(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    p = pp.from_journal(
        db,
        e,
        body.author,
        **body.fields(
            [
                "title",
                "description",
                "account_prefixes",
                "journal_codes",
                "journal_unit",
                "inclusion",
                "exclusion",
                "declared_count",
                "limits",
            ]
        ),
    )
    return pp.out(db, e, p)


@router.get(f"{Base}/populations/{{pid}}")
def get_population(org_id: str, aid: str, pid: str, db: Db, limit: int = 200) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return pp.out(db, e, pp.get(db, e, pid), True, min(max(limit, 1), 2000))


@router.patch(f"{Base}/populations/{{pid}}")
def update_population(org_id: str, aid: str, pid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return pp.out(db, e, pp.update(db, e, pid, body.author, **body.fields(pp.EDITABLE)))


@router.post(f"{Base}/populations/{{pid}}/items")
def append_items(org_id: str, aid: str, pid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return pp.append_items(db, e, pid, body.author, body.fields(["items"]).get("items"))


@router.post(f"{Base}/populations/{{pid}}/import-csv")
def import_csv(org_id: str, aid: str, pid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["csv", "mapping"])
    return pp.import_csv(db, e, pid, body.author, str(f.get("csv") or ""), dict(f.get("mapping") or {}))


@router.post(f"{Base}/populations/{{pid}}/verify")
def verify_population(org_id: str, aid: str, pid: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return pp.out(db, e, pp.verify(db, e, pid, body.author, body.state, body.note))


@router.delete(f"{Base}/populations/{{pid}}", status_code=204)
def remove_population(org_id: str, aid: str, pid: str, author: Author, db: Db) -> None:
    e = _mission(db, org_id, aid, True)
    used = any(
        t.population_id == pid
        for t in db.query(IcTest).filter(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None))
    )
    pp.remove(db, e, pid, author, used)


# ------------------------------------------------------------------ tests
@router.get(f"{Base}/tests")
def tests(org_id: str, aid: str, db: Db, control_id: str | None = None) -> list[dict[str, Any]]:
    return ctest.listing(db, _mission(db, org_id, aid), control_id)


@router.get(f"{Base}/tests-index")
def tests_index(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    """Index leger des tests (lecture seule) pour le panneau de provenance : evite de charger la liste complete."""
    return ctest.index(db, _mission(db, org_id, aid))


@router.post(f"{Base}/tests", status_code=201)
def create_test(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["control_id", *ctest.TEST_EDITABLE])
    return _test_out(db, e, ctest.create(db, e, body.author, str(f.pop("control_id", "")), **f))


@router.get(f"{Base}/tests/{{tid}}")
def get_test(org_id: str, aid: str, tid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return _test_out(db, e, ctest._t(db, e, tid))  # noqa: SLF001


@router.patch(f"{Base}/tests/{{tid}}")
def update_test(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields([*ctest.TEST_EDITABLE, "reason"])
    reason = f.pop("reason", None)
    return _test_out(db, e, ctest.update(db, e, tid, body.author, reason, **f))


@router.post(f"{Base}/tests/{{tid}}/state")
def set_state(org_id: str, aid: str, tid: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return _test_out(db, e, ctest.set_state(db, e, tid, body.author, body.state))


@router.delete(f"{Base}/tests/{{tid}}", status_code=204)
def remove_test(org_id: str, aid: str, tid: str, author: Author, db: Db) -> None:
    ctest.remove_test(db, _mission(db, org_id, aid, True), tid, author)


@router.post(f"{Base}/tests/{{tid}}/reuse")
def reuse(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["cycle_key", "justification"])
    return _test_out(
        db, e, ctest.add_reuse(db, e, tid, body.author, str(f.get("cycle_key")), f.get("justification"))
    )


@router.post(f"{Base}/tests/{{tid}}/attributes", status_code=201)
def add_attribute(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    a = ctest.add_attribute(
        db,
        e,
        tid,
        body.author,
        **body.fields(
            [
                "key",
                "label",
                "description",
                "criterion",
                "check_type",
                "rule",
                "criterion_source",
                "expected_evidence",
                "applicability",
                "mandatory",
                "position",
            ]
        ),
    )
    return ctest.attribute_out(a)


@router.patch(f"{Base}/attributes/{{xid}}")
def update_attribute(org_id: str, aid: str, xid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(
        [
            "label",
            "description",
            "criterion",
            "check_type",
            "rule",
            "criterion_source",
            "expected_evidence",
            "applicability",
            "mandatory",
            "position",
            "reason",
        ]
    )
    reason = f.pop("reason", None)
    return ctest.attribute_out(ctest.update_attribute(db, e, xid, body.author, reason, **f))


@router.delete(f"{Base}/attributes/{{xid}}", status_code=204)
def remove_attribute(org_id: str, aid: str, xid: str, author: Author, db: Db) -> None:
    ctest.remove_attribute(db, _mission(db, org_id, aid, True), xid, author)


@router.post(f"{Base}/tests/{{tid}}/sample", status_code=201)
def draw(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["method", "params", "reason", "note"])
    s = ctest.draw(
        db,
        e,
        tid,
        body.author,
        str(f.get("method")),
        dict(f.get("params") or {}),
        f.get("reason"),
        f.get("note"),
    )
    return ctest.sample_out(db, e, s)


@router.post(f"{Base}/tests/{{tid}}/sample/modify")
def modify_sample(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["op", "ref", "reason", "replacement_ref", "seq"])
    s = ctest.modify_sample(
        db,
        e,
        tid,
        body.author,
        str(f.get("op")),
        str(f.get("ref")),
        f.get("reason"),
        f.get("replacement_ref"),
        f.get("seq"),
    )
    return ctest.sample_out(db, e, s)


@router.get(f"{Base}/tests/{{tid}}/grid")
def grid(
    org_id: str, aid: str, tid: str, db: Db, q: str | None = None, show: str | None = None
) -> dict[str, Any]:
    return ctest.grid(db, _mission(db, org_id, aid), tid, {"q": q, "show": show})


@router.put(f"{Base}/tests/{{tid}}/results")
def set_result(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(
        [
            "item_ref",
            "item_seq",
            "attribute_id",
            "value",
            "absence_kind",
            "expected_value",
            "observed_value",
            "evidence_ids",
            "document_ref",
            "document_version",
            "comment",
            "explanation",
        ]
    )
    ref, attr, seq = str(f.pop("item_ref", "")), str(f.pop("attribute_id", "")), f.pop("item_seq", None)
    r = ctest.set_result(db, e, tid, body.author, ref, attr, seq, **f)
    return ctest.result_out(r)


@router.post(f"{Base}/tests/{{tid}}/auto")
def auto(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return ctest.run_auto(db, e, tid, body.author, body.fields(["attribute_id"]).get("attribute_id"))


@router.post(f"{Base}/results/{{rid}}/confirm")
def confirm_auto(org_id: str, aid: str, rid: str, body: Note, db: Db) -> dict[str, Any]:
    return ctest.result_out(
        ctest.confirm_auto(db, _mission(db, org_id, aid, True), rid, body.author, False, body.note)
    )


@router.post(f"{Base}/results/{{rid}}/contest")
def contest_auto(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["note", "value"])
    return ctest.result_out(
        ctest.confirm_auto(
            db, _mission(db, org_id, aid, True), rid, body.author, True, f.get("note"), f.get("value")
        )
    )


@router.get(f"{Base}/exceptions")
def exceptions(org_id: str, aid: str, db: Db, test_id: str | None = None) -> list[dict[str, Any]]:
    e = _mission(db, org_id, aid)
    return [ctest.exception_out(db, x) for x in ctest.exceptions_of(db, e, test_id)]


@router.patch(f"{Base}/exceptions/{{xid}}")
def update_exception(org_id: str, aid: str, xid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    x = ctest.update_exception(
        db,
        e,
        xid,
        body.author,
        **body.fields(
            [
                "explanation",
                "cause_known",
                "cause",
                "effect",
                "risk_ids",
                "info_needed",
                "compensating_control_id",
                "decision",
                "decision_note",
                "evidence_ids",
                "source",
            ]
        ),
    )
    return ctest.exception_out(db, x)


@router.get(f"{Base}/tests/{{tid}}/coverage")
def get_coverage(org_id: str, aid: str, tid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return ctest.coverage(db, e, ctest._t(db, e, tid))  # noqa: SLF001


@router.put(f"{Base}/tests/{{tid}}/coverage")
def set_coverage(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["intervals", "intermediate_date", "followup_work"])
    t = ctest.set_coverage(
        db, e, tid, body.author, f.get("intervals"), f.get("intermediate_date"), f.get("followup_work")
    )
    return ctest.coverage(db, e, t)


@router.post(f"{Base}/tests/{{tid}}/conclude")
def conclude(org_id: str, aid: str, tid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["conclusion", "justification", "limits", "evidence", "followup"])
    return _test_out(db, e, ctest.conclude(db, e, tid, body.author, str(f.pop("conclusion", "")), **f))


@router.post(f"{Base}/tests/{{tid}}/submit")
def submit(org_id: str, aid: str, tid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return _test_out(db, e, ctest.submit(db, e, tid, body.author))


@router.post(f"{Base}/tests/{{tid}}/review")
def review_test(org_id: str, aid: str, tid: str, body: ReviewIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return _test_out(db, e, ctest.review_test(db, e, tid, body.author, body.decision, body.note))


@router.post(f"{Base}/tests/{{tid}}/finalize")
def finalize(org_id: str, aid: str, tid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return _test_out(db, e, ctest.finalize(db, e, tid, body.author))


@router.get(f"{Base}/tests/{{tid}}/lot-d-contract")
def lot_d(org_id: str, aid: str, tid: str, db: Db) -> dict[str, Any]:
    return lotc.lot_d_contract(db, _mission(db, org_id, aid), tid)


@router.get(f"{Base}/lot-e-contract")
def lot_e(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return lotc.lot_e_contract(db, _mission(db, org_id, aid))


# ------------------------------------------------------------------ risque
@router.get(f"{Base}/risk-proposals")
def risk_proposals(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return lotc.list_proposals(db, _mission(db, org_id, aid))


@router.post(f"{Base}/risk-proposals", status_code=201)
def propose_risk(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(
        [
            "risk_id",
            "proposed_level",
            "justification",
            "control_ids",
            "test_ids",
            "assessment_ids",
            "evidence_ids",
            "limits",
            "planning_impact",
        ]
    )
    rid, lvl, why = str(f.pop("risk_id", "")), str(f.pop("proposed_level", "")), f.pop("justification", None)
    return lotc.proposal_out(db, lotc.propose_risk(db, e, body.author, rid, lvl, why, **f))


@router.post(f"{Base}/risk-proposals/{{pid}}/withdraw")
def withdraw(org_id: str, aid: str, pid: str, body: Note, db: Db) -> dict[str, Any]:
    return lotc.proposal_out(
        db, lotc.withdraw_proposal(db, _mission(db, org_id, aid, True), pid, body.author, body.note)
    )


@router.get(f"{Base}/risks/{{rid}}/basis")
def risk_basis(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    return lotc.risk_basis(db, _mission(db, org_id, aid), rid)


# ------------------------------------------------------------------ exports
@router.get(f"{Base}/export.pdf")
def export_pdf(
    org_id: str, aid: str, db: Db, doc: str = "program", test_id: str | None = None, ref_id: str | None = None
) -> Response:
    e = _mission(db, org_id, aid)
    data = lx.render_pdf(db, org_id, e, doc, test_id, ref_id)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="lot-c-{doc}.pdf"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(f"{Base}/export.xlsx")
def export_xlsx(
    org_id: str, aid: str, db: Db, doc: str = "program", test_id: str | None = None, ref_id: str | None = None
) -> Response:
    e = _mission(db, org_id, aid)
    data = lx.build_xlsx(db, e, doc, test_id, ref_id)
    return Response(
        content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="lot-c-{doc}.xlsx"', "X-Content-Type-Options": "nosniff"},
    )  # fmt: skip
