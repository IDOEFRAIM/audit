"""API du LOT E : appreciation des controles informatiques (`/organizations/{org}/audits/{aid}/control/lote/...`).

Les tests, resultats, exceptions, populations et echantillons passent par les routes du LOT C (un seul moteur) ; `kn_system` reste le
referentiel des systemes. Auteurs declaratifs, corps valides par liste blanche, aucune conclusion automatique."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.knowledge import Body, _mission
from app.control import itg, lote, recon
from app.control import lote_exports as lx
from app.persistence.db import get_session

router = APIRouter(tags=["control-lote"])
Db = Annotated[Session, Depends(get_session)]
Base = "/organizations/{org_id}/audits/{aid}/control/lote"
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


@router.get("/control/lote/reference")
def reference() -> dict[str, Any]:
    return {"domains": itg.DOMAINS, "dependency_domains": itg.DEP_DOMAINS, "account_kinds": itg.ACCOUNT_KINDS, "account_status": itg.ACCOUNT_STATUS, "verification": itg.VERIFICATION, "record_kinds": itg.RECORD_KINDS, "change_kinds": itg.CHANGE_KINDS,
            "presence": itg.PRESENCE, "record_fields": itg.DATA_FIELDS, "assessment_kinds": lote.KINDS, "assessment_results": lote.RESULTS, "recon_categories": recon.CATEGORIES, "recon_decisions": recon.DECISIONS, "field_kinds": recon.FIELD_KINDS, "note": itg.NOTE}  # fmt: skip


@router.get(f"{Base}/dashboard")
def dashboard(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return itg.dashboard(db, _mission(db, org_id, aid))


# ------------------------------------------------------------------ systemes et perimetre
@router.get(f"{Base}/systems")
def systems(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return itg.systems(db, _mission(db, org_id, aid))


@router.put(f"{Base}/systems/{{sid}}/scope")
def set_scope(org_id: str, aid: str, sid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", "domains_out", *itg.SCOPE_EDITABLE])
    reason = f.pop("reason", None)
    sc = itg.set_scope(db, e, body.author, sid, reason, **f)
    return itg.scope_out(db, e, sc, itg._system(db, e, sid))  # noqa: SLF001


@router.post(f"{Base}/systems/{{sid}}/significance")
def significance(org_id: str, aid: str, sid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["significant", "note"])
    sc = itg.decide_significance(db, e, body.author, sid, bool(f.get("significant")), f.get("note"))
    return itg.scope_out(db, e, sc, itg._system(db, e, sid))  # noqa: SLF001


@router.post(f"{Base}/systems/{{sid}}/changes", status_code=201)
def system_change(org_id: str, aid: str, sid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["kind", "date", "date_unknown_note", "description", "version_from", "version_to", "evidence_ids"])
    sc = itg.add_system_change(db, e, body.author, sid, **f)
    return itg.scope_out(db, e, sc, itg._system(db, e, sid))  # noqa: SLF001


# ------------------------------------------------------------------ acces
@router.get(f"{Base}/accounts")
def accounts(org_id: str, aid: str, db: Db, system_id: str | None = None) -> list[dict[str, Any]]:
    return itg.accounts(db, _mission(db, org_id, aid), system_id)


@router.post(f"{Base}/accounts", status_code=201)
def create_account(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["system_id", *itg.ACCOUNT_EDITABLE])
    sid = str(f.pop("system_id", ""))
    return itg.account_out(db, itg.create_account(db, e, body.author, sid, **f))


@router.patch(f"{Base}/accounts/{{xid}}")
def update_account(org_id: str, aid: str, xid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *itg.ACCOUNT_EDITABLE])
    reason = f.pop("reason", None)
    return itg.account_out(db, itg.update_account(db, e, xid, body.author, reason, **f))


@router.delete(f"{Base}/accounts/{{xid}}", status_code=204)
def remove_account(org_id: str, aid: str, xid: str, author: Author, db: Db) -> None:
    itg.remove_account(db, _mission(db, org_id, aid, True), xid, author)


@router.get(f"{Base}/access-candidates")
def access_candidates(org_id: str, aid: str, db: Db, system_id: str | None = None) -> dict[str, Any]:
    return itg.access_candidates(db, _mission(db, org_id, aid), system_id)


# ------------------------------------------------------------------ enregistrements d'examen
@router.get(f"{Base}/records")
def records(org_id: str, aid: str, db: Db, kind: str | None = None, system_id: str | None = None) -> list[dict[str, Any]]:
    return itg.records(db, _mission(db, org_id, aid), kind, system_id)


@router.post(f"{Base}/records", status_code=201)
def create_record(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["system_id", "kind", *itg.RECORD_EDITABLE])
    sid, kind = str(f.pop("system_id", "")), str(f.pop("kind", ""))
    return itg.record_out(db, e, itg.create_record(db, e, body.author, sid, kind, **f))


@router.patch(f"{Base}/records/{{xid}}")
def update_record(org_id: str, aid: str, xid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *itg.RECORD_EDITABLE])
    reason = f.pop("reason", None)
    return itg.record_out(db, e, itg.update_record(db, e, xid, body.author, reason, **f))


@router.delete(f"{Base}/records/{{xid}}", status_code=204)
def remove_record(org_id: str, aid: str, xid: str, author: Author, db: Db) -> None:
    itg.remove_record(db, _mission(db, org_id, aid, True), xid, author)


@router.get(f"{Base}/systems/{{sid}}/backup-status")
def backup_status(org_id: str, aid: str, sid: str, db: Db) -> dict[str, Any]:
    return itg.backup_status(db, _mission(db, org_id, aid), sid)


# ------------------------------------------------------------------ interfaces et rapprochements
@router.get(f"{Base}/interfaces/map")
def interfaces_map(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return itg.interfaces_map(db, _mission(db, org_id, aid))


@router.post(f"{Base}/interfaces", status_code=201)
def create_interface(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return itg.interface_out(db, itg.create_interface(db, e, body.author, **body.fields(itg.IFACE_EDITABLE)))


@router.patch(f"{Base}/interfaces/{{xid}}")
def update_interface(org_id: str, aid: str, xid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *itg.IFACE_EDITABLE])
    reason = f.pop("reason", None)
    return itg.interface_out(db, itg.update_interface(db, e, xid, body.author, reason, **f))


@router.get(f"{Base}/recon")
def recon_list(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return recon.listing(db, _mission(db, org_id, aid))


@router.post(f"{Base}/recon", status_code=201)
def recon_run(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["source_population_id", "dest_population_id", "params", "interface_id"])
    r = recon.run(db, e, body.author, str(f.get("source_population_id", "")), str(f.get("dest_population_id", "")), f.get("params"), f.get("interface_id"))
    return recon.out(db, e, r)


@router.get(f"{Base}/recon/{{rid}}")
def recon_get(org_id: str, aid: str, rid: str, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid)
    return recon.out(db, e, cm_get(db, e, rid))


def cm_get(db: Session, e: Any, rid: str) -> Any:
    from app.persistence.lote_models import IcItRecon
    from app.planning import common as cm

    return cm.get_row(db, IcItRecon, rid, e, "Rapprochement")


@router.post(f"{Base}/recon/{{rid}}/decide")
def recon_decide(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["category", "key", "decision", "note"])
    return recon.out(db, e, recon.decide(db, e, rid, body.author, str(f.get("category", "")), str(f.get("key", "")), str(f.get("decision", "")), f.get("note")))


@router.post(f"{Base}/recon/{{rid}}/to-population")
def recon_population(org_id: str, aid: str, rid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["categories"])
    return recon.out(db, e, recon.to_population(db, e, rid, body.author, f.get("categories")))


# ------------------------------------------------------------------ dependances, alertes, appreciations
@router.get(f"{Base}/dependencies/matrix")
def dependency_matrix(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return itg.dependency_matrix(db, _mission(db, org_id, aid))


@router.post(f"{Base}/dependencies", status_code=201)
def add_dependency(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["control_id", "system_id", "domain", "state", "note"])
    d = itg.add_dependency(db, e, body.author, str(f.get("control_id", "")), str(f.get("system_id", "")), str(f.get("domain", "")), str(f.get("state", "")), f.get("note"))
    return {"id": d.id, "control_id": d.control_id, "system_id": d.system_id, "domain": d.domain, "state": d.state, "note": d.note, "decided_by": d.decided_by, "history": d.history}


@router.get(f"{Base}/alerts")
def alerts(org_id: str, aid: str, db: Db) -> list[dict[str, Any]]:
    return itg.alerts(db, _mission(db, org_id, aid))


@router.get(f"{Base}/assessments")
def assessments(org_id: str, aid: str, db: Db, kind: str | None = None, system_id: str | None = None) -> list[dict[str, Any]]:
    return lote.listing(db, _mission(db, org_id, aid), kind, system_id)


@router.post(f"{Base}/assessments", status_code=201)
def create_assessment(org_id: str, aid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["kind", *lote.EDITABLE, *lote.EXT])
    kind = str(f.pop("kind", ""))
    return lote.out(db, e, lote.create(db, e, body.author, kind, **f))


@router.patch(f"{Base}/assessments/{{xid}}")
def update_assessment(org_id: str, aid: str, xid: str, body: Body, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    f = body.fields(["reason", *lote.EDITABLE, *lote.EXT])
    reason = f.pop("reason", None)
    return lote.out(db, e, lote.update(db, e, xid, body.author, reason, **f))


@router.post(f"{Base}/assessments/{{xid}}/review")
def review_assessment(org_id: str, aid: str, xid: str, body: StateIn, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return lote.out(db, e, lote.review(db, e, xid, body.author, body.state, body.note))


@router.post(f"{Base}/assessments/{{xid}}/reconfirm")
def reconfirm_assessment(org_id: str, aid: str, xid: str, body: Note, db: Db) -> dict[str, Any]:
    e = _mission(db, org_id, aid, True)
    return lote.out(db, e, lote.reconfirm(db, e, xid, body.author, body.note))


@router.get(f"{Base}/lot-f-contract")
def lot_f(org_id: str, aid: str, db: Db) -> dict[str, Any]:
    return lote.lot_f_contract(db, _mission(db, org_id, aid))


@router.get(f"{Base}/export.pdf")
def export_pdf(org_id: str, aid: str, db: Db, doc: str = "systems", test_id: str | None = None, ref_id: str | None = None) -> Response:
    e = _mission(db, org_id, aid)
    data = lx.render_pdf(db, org_id, e, doc, test_id, ref_id)
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="lot-e-{doc}.pdf"', "X-Content-Type-Options": "nosniff"})


@router.get(f"{Base}/export.xlsx")
def export_xlsx(org_id: str, aid: str, db: Db, doc: str = "systems", test_id: str | None = None, ref_id: str | None = None) -> Response:
    e = _mission(db, org_id, aid)
    data = lx.build_xlsx(db, e, doc, test_id, ref_id)
    return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="lot-e-{doc}.xlsx"', "X-Content-Type-Options": "nosniff"})
