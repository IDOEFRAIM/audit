"""Matrice des risques et des controles (PROJECTION calculee, jamais une seconde source de verite), tableau de bord et reprise
assistee des anciennes saisies (`AuditControl`). Les lacunes sont DOCUMENTAIRES : une lacune n'est pas une faiblesse du controle
interne ; aucune efficacite n'est calculee."""

from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.control import lotc, lotd, lote
from app.control import reference as rf
from app.control import registry as rg
from app.control import sources as src
from app.knowledge import review as rv
from app.knowledge import service as ks
from app.persistence.control_models import IcCandidate, IcControl, IcObjective
from app.persistence.knowledge_models import KnActor, KnProcess, KnSystem
from app.persistence.models import AuditControl, AuditEngagement
from app.persistence.planning_models import PlanRisk
from app.planning import common as cm
from app.planning import library as lib

GAP_LABELS = {
    "risk_no_objective": "Aucun objectif de contrôle retenu pour ce risque",
    "risk_no_control": "Aucun contrôle identifié rattaché à ce risque",
    "objective_no_control": "Aucun contrôle rattaché à cet objectif de contrôle",
    "control_no_risk": "Contrôle non rattaché à un risque",
    "control_no_objective": "Contrôle non rattaché à un objectif de contrôle",
    "control_no_owner": "Responsable du contrôle non renseigné",
    "control_no_frequency": "Fréquence du contrôle non renseignée",
    "control_no_evidence": "Aucune preuve ni documentation attendue rattachée",
    "control_source_alert": "Source modifiée, supprimée ou remplacée non prise en compte",
    "control_not_validated": "Contrôle non validé",
}
GAP_NOTE = (
    "Les lacunes ci-dessous sont des lacunes DOCUMENTAIRES (information à collecter ou à décider) : "
    "ce ne sont pas des faiblesses du contrôle interne, et aucune efficacité n'est calculée."
)
VIEWS = {
    "risk": "Par risque",
    "objective": "Par objectif",
    "control": "Par contrôle",
    "cycle": "Par cycle",
    "process": "Par processus",
}


def _gap(code: str, scope: str, sid: str, title: str) -> dict[str, Any]:
    return {
        "code": code,
        "label": GAP_LABELS[code],
        "scope": scope,
        "id": sid,
        "title": title,
        "kind": "documentary",
    }


def _data(session: Session, e: AuditEngagement) -> dict[str, Any]:
    risks = [
        r
        for r in session.scalars(
            select(PlanRisk).where(PlanRisk.engagement_id == e.id).order_by(PlanRisk.created_at)
        )
        if r.status != "rejected"
    ]
    objs = [o for o in rg._live(session, IcObjective, e) if o.status != "rejected"]  # noqa: SLF001
    ctls = [c for c in rg._live(session, IcControl, e) if c.identification_status == "identified"]  # noqa: SLF001
    by = rg._cand_by_control(session, e)  # noqa: SLF001
    return {"risks": risks, "objs": objs, "ctls": ctls, "by": by}


def _ctl_row(
    session: Session,
    e: AuditEngagement,
    c: IcControl,
    by: dict[str, list[IcCandidate]],
    names: dict[str, str],
) -> dict[str, Any]:
    alerts = rg.source_alerts(c, by.get(c.id, []))
    gaps = []
    if not c.risk_ids:
        gaps.append(_gap("control_no_risk", "control", c.id, c.title))
    if not c.objective_ids:
        gaps.append(_gap("control_no_objective", "control", c.id, c.title))
    if not c.actor_ids and "actor_ids" not in (c.unknown_fields or []):
        gaps.append(_gap("control_no_owner", "control", c.id, c.title))
    if not c.frequency and "frequency" not in (c.unknown_fields or []):
        gaps.append(_gap("control_no_frequency", "control", c.id, c.title))
    if not c.evidence_ids and not c.expected_documents:
        gaps.append(_gap("control_no_evidence", "control", c.id, c.title))
    if alerts:
        gaps.append(_gap("control_source_alert", "control", c.id, c.title))
    if c.review_state != "validated":
        gaps.append(_gap("control_not_validated", "control", c.id, c.title))
    return {
        "id": c.id, "title": c.title, "control_type": c.control_type, "control_type_label": rf.label(rf.CONTROL_TYPES, c.control_type),
        "execution_mode": c.execution_mode, "execution_mode_label": rf.label(rf.EXECUTION_MODES, c.execution_mode),
        "frequency": c.frequency, "frequency_basis": c.frequency_basis, "actors": [names.get(a, a) for a in c.actor_ids or []],
        "cycle_keys": c.cycle_keys, "process_ids": c.process_ids, "review_state": c.review_state,
        "review_state_label": rf.label(rf.REVIEW_STATES, c.review_state), "version": c.version,
        "design_status": c.design_status, "implementation_status": c.implementation_status, "operating_status": c.operating_status,
        "lotc": lotc.control_summary(session, e, c.id),
        "lotd": lotd.control_summary(session, e, c.id),
        "lote": lote.control_summary(session, e, c.id),
        "source_alert": bool(alerts), "alerts": alerts, "origins": sorted({x.basis for x in by.get(c.id, [])}), "gaps": gaps,
    }  # fmt: skip


def matrix(session: Session, e: AuditEngagement, view: str = "risk", **flt: str | None) -> dict[str, Any]:
    d = _data(session, e)
    names = {a.id: a.name for a in ks.live(session, KnActor, e)}
    procs = {p.id: p.title for p in ks.live(session, KnProcess, e)}
    cyc_label = {c["key"]: c["label"] for c in lib.CYCLES}
    crow = {c.id: _ctl_row(session, e, c, d["by"], names) for c in d["ctls"]}
    ctl_by_risk: dict[str, list[str]] = {}
    ctl_by_obj: dict[str, list[str]] = {}
    for c in d["ctls"]:
        for r in c.risk_ids or []:
            ctl_by_risk.setdefault(r, []).append(c.id)
        for o in c.objective_ids or []:
            ctl_by_obj.setdefault(o, []).append(c.id)
    obj_by_risk: dict[str, list[IcObjective]] = {}
    for o in d["objs"]:
        for r in o.risk_ids or []:
            obj_by_risk.setdefault(r, []).append(o)
    retained = {o.id for o in d["objs"] if o.status == "retained"}

    def obj_short(o: IcObjective) -> dict[str, Any]:
        return {
            "id": o.id,
            "title": o.title,
            "status": o.status,
            "status_label": rf.label(rf.OBJECTIVE_STATUSES, o.status),
            "control_ids": ctl_by_obj.get(o.id, []),
        }

    risk_rows: list[dict[str, Any]] = []
    for r in d["risks"]:
        os_ = obj_by_risk.get(r.id, [])
        # un contrôle est rattaché au risque directement OU via un objectif de contrôle du risque
        cids = list(
            dict.fromkeys([*ctl_by_risk.get(r.id, []), *[c for o in os_ for c in ctl_by_obj.get(o.id, [])]])
        )
        gaps = []
        if not any(o.id in retained for o in os_):
            gaps.append(_gap("risk_no_objective", "risk", r.id, r.title))
        if not cids:
            gaps.append(_gap("risk_no_control", "risk", r.id, r.title))
        risk_rows.append({
            "risk": {"id": r.id, "title": r.title, "cycle_key": r.cycle_key, "cycle_label": cyc_label.get(r.cycle_key or "", r.cycle_key),
                     "assertions": r.assertions, "inherent_level": r.inherent_level, "status": r.status, "control_level": r.control_level},
            "objectives": [obj_short(o) for o in os_], "controls": [crow[c] for c in cids if c in crow], "gaps": gaps,
        })  # fmt: skip
    obj_rows: list[dict[str, Any]] = []
    for o in d["objs"]:
        gaps = [] if ctl_by_obj.get(o.id) else [_gap("objective_no_control", "objective", o.id, o.title)]
        obj_rows.append({"objective": obj_short(o) | {"cycle_keys": o.cycle_keys, "assertions": o.assertions, "risk_ids": o.risk_ids},
                         "controls": [crow[c] for c in ctl_by_obj.get(o.id, []) if c in crow], "gaps": gaps})  # fmt: skip
    ctl_rows: list[dict[str, Any]] = list(crow.values())

    # filtres
    def keep_ctl(c: dict[str, Any]) -> bool:
        if flt.get("cycle") and flt["cycle"] not in (c["cycle_keys"] or []):
            return False
        if flt.get("process_id") and flt["process_id"] not in (c["process_ids"] or []):
            return False
        if flt.get("status") and c["review_state"] != flt["status"]:
            return False
        if flt.get("control_type") and c["control_type"] != flt["control_type"]:
            return False
        return not (flt.get("execution_mode") and c["execution_mode"] != flt["execution_mode"])

    if flt.get("risk_id"):
        risk_rows = [x for x in risk_rows if x["risk"]["id"] == flt["risk_id"]]
        obj_rows = [x for x in obj_rows if flt["risk_id"] in x["objective"]["risk_ids"]]
    if flt.get("objective_id"):
        risk_rows = [x for x in risk_rows if any(o["id"] == flt["objective_id"] for o in x["objectives"])]
        obj_rows = [x for x in obj_rows if x["objective"]["id"] == flt["objective_id"]]
    if flt.get("cycle"):
        risk_rows = [x for x in risk_rows if x["risk"]["cycle_key"] == flt["cycle"]]
        obj_rows = [x for x in obj_rows if flt["cycle"] in (x["objective"]["cycle_keys"] or [])]
    ctl_rows = [c for c in ctl_rows if keep_ctl(c)]
    if any(flt.get(k) for k in ("process_id", "status", "control_type", "execution_mode")):
        for x in risk_rows:
            x["controls"] = [c for c in x["controls"] if keep_ctl(c)]
        for x in obj_rows:
            x["controls"] = [c for c in x["controls"] if keep_ctl(c)]
    if flt.get("gap"):
        g = flt["gap"]
        risk_rows = [
            x
            for x in risk_rows
            if any(y["code"] == g for y in x["gaps"])
            or any(any(y["code"] == g for y in c["gaps"]) for c in x["controls"])
        ]
        obj_rows = [
            x
            for x in obj_rows
            if any(y["code"] == g for y in x["gaps"])
            or any(any(y["code"] == g for y in c["gaps"]) for c in x["controls"])
        ]
        ctl_rows = [c for c in ctl_rows if any(y["code"] == g for y in c["gaps"])]

    all_gaps = (
        [g for x in risk_rows for g in x["gaps"]]
        + [g for x in obj_rows for g in x["gaps"]]
        + [g for c in ctl_rows for g in c["gaps"]]
    )
    groups: list[dict[str, Any]] = []
    if view == "cycle":
        for k in sorted(
            {
                *(r["risk"]["cycle_key"] or "" for r in risk_rows),
                *(k for c in ctl_rows for k in (c["cycle_keys"] or [""])),
            }
        ):
            groups.append({"key": k or "none", "label": cyc_label.get(k, k) if k else "Sans cycle", "risks": [r for r in risk_rows if (r["risk"]["cycle_key"] or "") == k],
                           "controls": [c for c in ctl_rows if k in (c["cycle_keys"] or [""])]})  # fmt: skip
    elif view == "process":
        for pid in sorted({p for c in ctl_rows for p in (c["process_ids"] or [""])}):
            groups.append({"key": pid or "none", "label": procs.get(pid, "Sans processus") if pid else "Sans processus",
                           "controls": [c for c in ctl_rows if pid in (c["process_ids"] or [""])]})  # fmt: skip
    return {
        "projection": True,
        "note": "Projection calculée à la demande à partir des risques, objectifs et contrôles : ce n'est pas une source de données.",
        "gap_note": GAP_NOTE, "view": view, "views": VIEWS, "filters": {k: v for k, v in flt.items() if v},
        "by_risk": risk_rows if view == "risk" else [], "by_objective": obj_rows if view == "objective" else [],
        "by_control": ctl_rows if view == "control" else [], "groups": groups,
        "gap_counts": dict(Counter(g["code"] for g in all_gaps)), "gap_labels": GAP_LABELS,
        "totals": {"risks": len(risk_rows), "objectives": len(obj_rows), "controls": len(ctl_rows)},
        "caveats": rf.CAVEATS,
    }  # fmt: skip


# ------------------------------------------------------------------ tableau de bord
def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    d = _data(session, e)
    m = matrix(session, e, "risk")
    cands = list(
        session.scalars(
            select(IcCandidate).where(IcCandidate.engagement_id == e.id, IcCandidate.removed_at.is_(None))
        )
    )
    all_ctl = rg._live(session, IcControl, e)  # noqa: SLF001
    alerts = [
        a | {"control_id": c.id, "control": c.title}
        for c in all_ctl
        for a in rg.source_alerts(c, d["by"].get(c.id, []))
    ]
    legacy = [x for x in cands if x.kind == "legacy_control"]
    st = rv.state(session, e)
    n_risk = len(m["by_risk"])
    return {
        "step2_dossier": {k: st[k] for k in ("status", "version", "needs_review", "changed_modules")},
        "pending_sync": src.pending(session, e),
        "risks": {"total": n_risk, "with_objective": sum(1 for x in m["by_risk"] if not any(g["code"] == "risk_no_objective" for g in x["gaps"])),
                  "with_control": sum(1 for x in m["by_risk"] if x["controls"])},  # fmt: skip
        "objectives": dict(Counter(o.status for o in rg._live(session, IcObjective, e))),  # noqa: SLF001
        "controls": {"total": len(all_ctl), "by_review_state": dict(Counter(c.review_state for c in all_ctl)),
                     "by_identification": dict(Counter(c.identification_status for c in all_ctl)),
                     "by_type": dict(Counter(c.control_type for c in all_ctl)), "by_mode": dict(Counter(c.execution_mode for c in all_ctl)),
                     "design_not_assessed": sum(1 for c in all_ctl if c.design_status == "not_assessed"),
                     "implementation_not_verified": sum(1 for c in all_ctl if c.implementation_status == "not_verified"),
                     "operating_not_tested": sum(1 for c in all_ctl if c.operating_status == "not_tested")},  # fmt: skip
        "candidates": {"by_state": dict(Counter(x.state for x in cands)), "by_kind": dict(Counter(x.kind for x in cands)),
                       "by_source_state": dict(Counter(x.source_state for x in cands)),
                       "unlinked_source_changes": sum(1 for x in cands if x.control_id is None and x.state != "rejected" and x.source_state != "up_to_date")},  # fmt: skip
        "alerts": alerts,
        "legacy": {"total": len(legacy), "pending": sum(1 for x in legacy if x.state == "candidate"),
                   "resumed": sum(1 for x in legacy if x.state == "linked"), "rejected": sum(1 for x in legacy if x.state == "rejected"),
                   "positive_historical": sum(1 for x in legacy if (x.context or {}).get("legacy_design") == "effective" or (x.context or {}).get("legacy_operating") == "effective")},  # fmt: skip
        "gap_counts": m["gap_counts"], "gap_labels": GAP_LABELS, "gap_note": GAP_NOTE, "caveats": rf.CAVEATS,
        "referential": {"version": rf.REFERENTIAL_VERSION, "status": rf.REFERENTIAL_STATUS},
    }  # fmt: skip


# ------------------------------------------------------------------ reprise assistee de l'historique
def legacy_view(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Anciennes saisies (`audit_control`) : conservées intactes ; reprise PAR CONFIRMATION de l'auditeur, jamais automatique."""
    cands = [
        x
        for x in session.scalars(
            select(IcCandidate).where(
                IcCandidate.engagement_id == e.id,
                IcCandidate.kind == "legacy_control",
                IcCandidate.removed_at.is_(None),
            )
        )
    ]
    ctl_pool = [(c.id, c.title) for c in rg._live(session, IcControl, e)]  # noqa: SLF001
    risks = [
        r
        for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))
        if r.status != "rejected"
    ]
    risk_pool = [(r.id, r.title) for r in risks]
    rows = []
    for x in cands:
        ctx = x.context or {}
        positive = ctx.get("legacy_design") == "effective" or ctx.get("legacy_operating") == "effective"
        rows.append({
            **rg.candidate_out(x),
            "legacy": {"risk_text": ctx.get("legacy_risk_text"), "risk_level": ctx.get("legacy_risk_level"), "design": ctx.get("legacy_design"),
                       "operating": ctx.get("legacy_operating"), "comment": ctx.get("legacy_comment")},
            "historical_positive": positive,
            "reconfirmation": "Appréciation historique non reprise : à refaire sur les preuves actuelles." if positive else None,
            "similar_controls": rg.similar(x.text, ctl_pool) if x.state == "candidate" else [],
            "similar_risks": rg.similar(str(ctx.get("legacy_risk_text") or ""), risk_pool) if x.state == "candidate" else [],
        })  # fmt: skip
    total_rows = session.scalars(select(AuditControl).where(AuditControl.engagement_id == e.id)).all()
    return {
        "legacy_total": len(total_rows), "items": rows,
        "strategy": [
            "Les anciennes saisies restent lisibles et intactes (aucune donnée supprimée ni convertie).",
            "Chaque ancien contrôle devient un CANDIDAT ; l'auditeur le confirme, l'associe à un contrôle existant ou l'écarte.",
            "Le risque en texte libre de l'ancienne saisie n'est jamais converti en risque ; les rapprochements proposés sont indicatifs.",
            "Une ancienne appréciation « efficace » n'est jamais reprise comme validée : elle est signalée « à reconfirmer ».",
            "Le niveau de risque lié au contrôle de la planification continue de dépendre des anciennes saisies (compatibilité conservée) tant que la bascule n'est pas décidée.",
        ],
        "note_cm": cm.DECLARATIVE_NOTE,
    }  # fmt: skip


def systems_for_picker(session: Session, e: AuditEngagement) -> list[dict[str, str]]:
    return [{"id": s.id, "name": s.name} for s in ks.live(session, KnSystem, e)]
