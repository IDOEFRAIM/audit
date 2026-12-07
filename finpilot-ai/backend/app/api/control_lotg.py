"""API du LOT G : validation par cycle, indicateurs, reserves, appreciation globale, cloture technique de l'etape III, reouverture ciblee,
historique des versions de preuves, contrat final vers l'etape IV (`/organizations/{org}/audits/{aid}/control/lotg/...`).
Auteurs declaratifs ; aucune validation, cloture ni conclusion automatique ; aucune modification de plan_risk."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.knowledge import Body, _mission
from app.control import closure, evid
from app.persistence.db import get_session
from app.persistence.knowledge_models import KnEvidence
from app.persistence.lotg_models import IcEvidenceVersion

router = APIRouter(tags=["control-lotg"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/control/lotg"


@router.get("/control/lotg/reference")
def reference() -> dict[str, Any]:
    return {"validation_states": closure.VALIDATION_STATES, "appraisal_fields": closure.APPRAISAL_FIELDS, "evidence_kinds": evid.VERSION_KINDS, "reexam_decisions": evid.DECISIONS, "note": closure.NOTE}


@router.get(f"{Base}/dashboard")
def dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return closure.dashboard(db, _mission(db, org_id, aid))


@router.get(f"{Base}/scope")
def scope(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return closure.cycle_scope(db, _mission(db, org_id, aid))


@router.get(f"{Base}/indicators")
def indicators(org_id: str, aid: str, db: Db, cycle_key: str | None = None) -> dict[str, Any]:
    return closure.indicators(db, _mission(db, org_id, aid), cycle_key)


@router.get(f"{Base}/reserves")
def reserves(org_id: str, aid: str, db: Db, cycle_key: str | None = None) -> dict[str, Any]:
    return closure.reserves(db, _mission(db, org_id, aid), cycle_key)


@router.get(f"{Base}/cycles/{{cycle_key}}")
def cycle(org_id: str, aid: str, cycle_key: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return {"validation": closure.validation_out(db, e, cycle_key), "dossier": closure.dossier(db, e, cycle_key), "reserves": closure.reserves(db, e, cycle_key), "indicators": closure.indicators(db, e, cycle_key)}


@router.post(f"{Base}/cycles/{{cycle_key}}/prepare")
def prepare(org_id: str, aid: str, cycle_key: str, body: Body, db: Db) -> dict[str, Any]:
    return closure.prepare(db, _mission(db, org_id, aid, True), body.author, cycle_key)


@router.post(f"{Base}/cycles/{{cycle_key}}/submit")
def submit(org_id: str, aid: str, cycle_key: str, body: Body, db: Db) -> dict[str, Any]:
    return closure.submit(db, _mission(db, org_id, aid, True), body.author, cycle_key)


@router.post(f"{Base}/cycles/{{cycle_key}}/to-fix")
def to_fix(org_id: str, aid: str, cycle_key: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["note"])
    return closure.to_fix(db, _mission(db, org_id, aid, True), body.author, cycle_key, f.get("note"))


@router.post(f"{Base}/cycles/{{cycle_key}}/validate")
def validate(org_id: str, aid: str, cycle_key: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["note", "reserves"])
    return closure.validate(db, _mission(db, org_id, aid, True), body.author, cycle_key, f.get("note"), f.get("reserves"))


@router.post(f"{Base}/cycles/{{cycle_key}}/reopen")
def reopen_cycle(org_id: str, aid: str, cycle_key: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["reason"])
    return closure.reopen_cycle(db, _mission(db, org_id, aid, True), body.author, cycle_key, f.get("reason"))


@router.get(f"{Base}/appraisal")
def appraisal(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return closure.global_appraisal(db, _mission(db, org_id, aid))


@router.put(f"{Base}/appraisal")
def set_appraisal(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    return closure.set_global_appraisal(db, _mission(db, org_id, aid, True), body.author, body.fields(list(closure.APPRAISAL_FIELDS)))


@router.get(f"{Base}/closure")
def closure_status(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return {"readiness": closure.readiness(db, e), "history": closure.closures(db, e)}


@router.post(f"{Base}/closure/close", status_code=201)
def close(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["note"])
    return closure.close(db, _mission(db, org_id, aid, True), body.author, f.get("note"))


@router.post(f"{Base}/closure/reopen", status_code=201)
def reopen(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["reason", "cycles"])
    return closure.reopen(db, _mission(db, org_id, aid, True), body.author, f.get("reason"), list(f.get("cycles") or []))


@router.get(f"{Base}/evidence-history")
def evidence_history(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    e = _mission(db, org_id, aid)
    hs = evid.histories(db, e)
    return [{"evidence_id": ev.id, "title": ev.title, "versions": hs[ev.id]} for ev in db.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id)) if ev.id in hs]


@router.get(f"{Base}/evidence-versions/count")
def evidence_versions_count(org_id: str, aid: str, db: Db) -> dict[str, int]:
    e = _mission(db, org_id, aid)
    return {"count": len(db.scalars(select(IcEvidenceVersion).where(IcEvidenceVersion.engagement_id == e.id)).all())}


@router.get(f"{Base}/step4-contract")
def step4_contract(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return closure.step4_contract(db, _mission(db, org_id, aid))


@router.get(f"{Base}/legacy-status")
def legacy_status(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return closure.legacy_status(db, _mission(db, org_id, aid))


# ------------------------------------------------------------------ reexamen explicite des preuves
@router.get(f"{Base}/evidence-alerts")
def evidence_alerts(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return {"status": closure.evidence_alert_status(db, e), "problems": evid.evidence_problems(db, e), "decisions": evid.DECISIONS}


@router.get(f"{Base}/evidence-reviews")
def evidence_reviews(org_id: str, aid: str, db: Db, evidence_id: str | None = None, holder_id: str | None = None) -> list[dict[str, Any]]:
    return evid.reviews(db, _mission(db, org_id, aid), evidence_id, holder_id)


@router.get(f"{Base}/evidence-differences")
def evidence_differences(org_id: str, aid: str, db: Db, holder_kind: str, holder_id: str, evidence_id: str) -> dict[str, Any]:
    """Apercu AVANT decision : version utilisee, version courante, differences, travaux concernes (lecture seule)."""
    e = _mission(db, org_id, aid)
    probs = evid.evidence_problems(db, e)
    mine = [p for p in probs if p["holder_kind"] == holder_kind and p["holder_id"] == holder_id and p["evidence_id"] == evidence_id]
    if not mine:
        return {"alert": False, "note": "Aucune alerte pour ce travail et cette preuve."}
    from app.persistence.knowledge_models import KnEvidence

    pin = evid._pin_rows(db, e).get((mine[0]["holder_table"], holder_id, evidence_id))  # noqa: SLF001
    ev = db.get(KnEvidence, evidence_id)
    return {"alert": True, "problem": mine[0], "differences": evid.differences(pin, ev, db), "impacted": evid.impacts(db, e, [p for p in probs if p["evidence_id"] == evidence_id])}


@router.post(f"{Base}/evidence-reexamine", status_code=201)
def evidence_reexamine(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["holder_kind", "holder_id", "evidence_id", "decision", "justification", "impact", "needs_review"])
    return evid.reexamine(db, _mission(db, org_id, aid, True), body.author, str(f.get("holder_kind", "")), str(f.get("holder_id", "")), str(f.get("evidence_id", "")), str(f.get("decision", "")), f.get("justification"), f.get("impact"), bool(f.get("needs_review", False)))


# ------------------------------------------------------------------ livrables : matrice et rapport
@router.get(f"{Base}/deliverables")
def deliverables(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return {"matrix": closure.matrix_status(db, e), "report": closure.report_status(db, e)}


@router.post(f"{Base}/matrix/review", status_code=201)
def matrix_review(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["note"])
    return closure.review_matrix(db, _mission(db, org_id, aid, True), body.author, f.get("note"))


# ------------------------------------------------------------------ adoption du registre consolide (D2)
@router.post(f"{Base}/legacy/adopt", status_code=201)
def legacy_adopt(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    f = body.fields(["reason"])
    return closure.adopt_registry(db, _mission(db, org_id, aid, True), body.author, f.get("reason"))
