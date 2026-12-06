"""Sources des controles candidats : enumeration des formulations de controle de l'etape II (cartographies, procedures,
observations, entretiens, systemes) et des anciennes saisies, EMPREINTE par formulation et SYNCHRONISATION idempotente.
Les donnees de l'etape II ne sont JAMAIS modifiees : seules des copies tracees (candidats) sont stockees. Un changement de
source n'est jamais silencieux : la source passe a « modifiee / supprimee / inaccessible / remplacee » jusqu'a prise en compte."""

import hashlib
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.knowledge import service as ks
from app.persistence.control_models import IcCandidate
from app.persistence.knowledge_models import (
    KnActor,
    KnInterview,
    KnObservation,
    KnProcedure,
    KnProcess,
    KnSystem,
)
from app.persistence.models import AuditControl, AuditEngagement
from app.planning import common as cm


def fp(*parts: Any) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(("" if p is None else str(p)).strip().encode())
        h.update(b"\x1f")
    return h.hexdigest()[:16]


def text_fp(text: str) -> str:
    return fp(cm.fold(text))


def _item(
    key: str, kind: str, basis: str, text: str, cycle: str | None, ctx: dict[str, Any], ref: dict[str, Any]
) -> dict[str, Any]:
    ctx = {k: v for k, v in ctx.items() if v not in (None, [], "")}
    return {
        "source_key": key,
        "kind": kind,
        "basis": basis,
        "text": text.strip(),
        "cycle_key": cycle,
        "context": ctx,
        "source_ref": {**ref, "kind": kind, "fingerprint": fp(text, sorted(ctx.items(), key=lambda x: x[0]))},
    }


def enumerate_sources(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Toutes les formulations de controle presentes dans l'etape II (lignes non retirees) et dans l'historique."""
    names = {a.id: a.name for a in ks.live(session, KnActor, e)}
    out: list[dict[str, Any]] = []
    freq: dict[str, str | None] = {}
    for p in ks.live(session, KnProcedure, e):
        for r in p.rules or []:
            if r.get("kind") == "frequency":
                freq[p.id] = r.get("value") or r.get("text")
    for pc in ks.live(session, KnProcess, e):
        lane_actor = {ln["id"]: ln.get("actor_id") for ln in pc.lanes or []}
        for n in pc.nodes or []:
            actor = n.get("actor_id") or lane_actor.get(n.get("lane_id") or "")
            basis = {"observed": "observed", "planned": "planned"}.get(n.get("status", ""), "declared")
            for i, c in enumerate(n.get("controls") or []):
                if not str(c).strip():
                    continue
                out.append(
                    _item(
                        f"process_node:{pc.id}:{n['id']}:{i}", "process_node", basis, str(c), pc.cycle_key,
                        {
                            "process_id": pc.id, "process_title": pc.title, "node_id": n["id"],
                            "activity": n.get("label"), "actor_id": actor, "actor": names.get(actor or ""),
                            "documents_out": n.get("documents_out") or [],
                            "frequency": next((freq[x] for x in n.get("procedure_ids", []) if x in freq), None),
                            "system_ids": n.get("system_ids") or [],
                        },
                        {"id": pc.id, "ref": n["id"], "version": f"v{pc.version}", "label": f"{pc.title} › {n.get('label')}"},
                    )
                )  # fmt: skip
    for p in ks.live(session, KnProcedure, e):
        for s in p.steps or []:
            if not str(s.get("control") or "").strip():
                continue
            out.append(
                _item(
                    f"procedure_step:{p.id}:{s.get('order')}", "procedure_step", "planned", str(s["control"]), p.cycle_key,
                    {
                        "procedure_id": p.id, "procedure_title": p.title, "procedure_version": p.version,
                        "process_id": p.process_id, "activity": s.get("activity"), "actor_id": s.get("actor_id"),
                        "actor": names.get(s.get("actor_id") or ""), "frequency": freq.get(p.id),
                        "documents_out": [s["output_doc"]] if s.get("output_doc") else [],
                    },
                    {"id": p.id, "ref": f"étape {s.get('order')}", "version": p.version or "", "label": f"{p.title} › étape {s.get('order')}"},
                )
            )  # fmt: skip
    for o in ks.live(session, KnObservation, e):
        for i, c in enumerate(o.controls_observed or []):
            if not str(c).strip():
                continue
            out.append(
                _item(
                    f"observation:{o.id}:{i}", "observation", "observed", str(c), o.cycle_key,
                    {
                        "observation_id": o.id, "observation_title": o.title, "process_id": o.process_id,
                        "activity": o.activity, "documents_out": o.documents_seen or [], "limits": o.limits,
                    },
                    {"id": o.id, "ref": f"constat {i + 1}", "version": o.updated_at.isoformat() if o.updated_at else "", "label": o.title},
                )
            )  # fmt: skip
    for iv in ks.live(session, KnInterview, e):
        cyc = (iv.cycle_keys or [None])[0]
        for q in iv.questions or []:
            for i, c in enumerate((q.get("structured") or {}).get("controls_declared") or []):
                if not str(c).strip():
                    continue
                out.append(
                    _item(
                        f"interview:{iv.id}:{q.get('id')}:{i}", "interview", "declared", str(c), cyc,
                        {
                            "interview_id": iv.id, "interview_title": iv.title, "question_id": q.get("id"),
                            "activity": q.get("text"), "actor_id": iv.interviewee_id,
                            "actor": names.get(iv.interviewee_id or ""),
                        },
                        {"id": iv.id, "ref": q.get("id") or "", "version": iv.updated_at.isoformat() if iv.updated_at else "", "label": f"{iv.title} › {q.get('text') or ''}"[:200]},
                    )
                )  # fmt: skip
    for sy in ks.live(session, KnSystem, e):
        for i, c in enumerate(sy.controls or []):
            if not str(c.get("text", "")).strip():
                continue
            out.append(
                _item(
                    f"system:{sy.id}:{i}", "system", {"planned": "planned", "observed": "observed"}.get(c.get("origin", ""), "declared"),
                    str(c["text"]), (sy.cycle_keys or [None])[0],
                    {"system_id": sy.id, "system": sy.name, "nature": c.get("nature", "unknown"), "process_ids": sy.process_ids or []},
                    {"id": sy.id, "ref": f"contrôle {i + 1}", "version": sy.updated_at.isoformat() if sy.updated_at else "", "label": f"{sy.name} › contrôle SI"},
                )
            )  # fmt: skip
    for lc in session.scalars(select(AuditControl).where(AuditControl.engagement_id == e.id)):
        out.append(
            _item(
                f"legacy_control:{lc.id}", "legacy_control", "historical", lc.control, lc.cycle,
                {
                    "legacy_id": lc.id, "legacy_risk_text": lc.risk, "legacy_risk_level": lc.risk_level,
                    "legacy_design": lc.design, "legacy_operating": lc.operating, "legacy_comment": lc.comment,
                    "procedure_id": lc.procedure_id,
                },
                {"id": lc.id, "ref": "", "version": lc.updated_at.isoformat() if lc.updated_at else "", "label": f"Ancienne saisie · {lc.cycle}"},
            )
        )  # fmt: skip
    return out


def _row_state(session: Session, c: IcCandidate) -> str:
    """Etat de la source absente de l'enumeration : supprimee (retiree / formulation disparue) ou inaccessible (ligne introuvable)."""
    from app.persistence.models import AuditControl as Legacy

    model: Any = {
        "process_node": KnProcess, "procedure_step": KnProcedure, "observation": KnObservation,
        "interview": KnInterview, "system": KnSystem, "legacy_control": Legacy,
    }.get(c.kind)  # fmt: skip
    rid = (c.source_ref or {}).get("id")
    row = session.get(model, rid) if model and rid else None
    if row is None:
        return "inaccessible" if c.kind != "legacy_control" else "deleted"
    return "deleted"


def sync(session: Session, e: AuditEngagement, author: str) -> dict[str, Any]:
    """Synchronisation IDEMPOTENTE : cree les candidats nouveaux, detecte modifications / suppressions / remplacements.
    Rejouer la synchronisation sans changement de source ne cree et ne modifie rien."""
    svc.ensure_open(e)
    now = cm.now()
    cur = enumerate_sources(session, e)
    by_key = {c["source_key"]: c for c in cur}
    rows = {
        r.source_key: r for r in session.scalars(select(IcCandidate).where(IcCandidate.engagement_id == e.id))
    }
    counts = {
        "created": 0,
        "modified": 0,
        "deleted": 0,
        "inaccessible": 0,
        "replaced": 0,
        "restored": 0,
        "unchanged": 0,
    }
    new_rows: list[IcCandidate] = []
    for k, it in by_key.items():
        r = rows.get(k)
        if r is None:
            nr = IcCandidate(
                engagement_id=e.id, source_key=k, kind=it["kind"], basis=it["basis"], text=it["text"],
                context=it["context"], source_ref=it["source_ref"], cycle_key=it["cycle_key"], state="candidate",
                created_by=author, last_synced_at=now, link_history=[], text_history=[],
            )  # fmt: skip
            session.add(nr)
            new_rows.append(nr)
            counts["created"] += 1
            continue
        r.last_synced_at = now
        if (r.source_ref or {}).get("fingerprint") != it["source_ref"]["fingerprint"]:
            r.text_history = [
                *(r.text_history or []),
                {"text": r.text, "fingerprint": (r.source_ref or {}).get("fingerprint"), "version": (r.source_ref or {}).get("version"), "replaced_at": now.isoformat()},
            ]  # fmt: skip
            r.text, r.context, r.source_ref, r.basis, r.cycle_key = (
                it["text"],
                it["context"],
                it["source_ref"],
                it["basis"],
                it["cycle_key"],
            )
            r.source_state, r.source_changed_at, r.replaced_by_key = "modified", now, None
            counts["modified"] += 1
        elif r.source_state in {"deleted", "inaccessible", "replaced"}:
            r.source_state, r.replaced_by_key, r.source_changed_at = "modified", None, now
            counts["restored"] += 1
        else:
            counts["unchanged"] += 1
    fresh = {r.source_key: r for r in new_rows}
    taken: set[str] = set()
    for k, r in rows.items():
        if k in by_key or r.source_state in {"deleted", "inaccessible", "replaced"}:
            continue
        twin = next(
            (n for nk, n in fresh.items() if nk not in taken and text_fp(n.text) == text_fp(r.text)), None
        )
        if twin is not None:
            taken.add(twin.source_key)
            r.source_state, r.replaced_by_key = "replaced", twin.source_key
            counts["replaced"] += 1
        else:
            st = _row_state(session, r)
            r.source_state = st
            counts[st] += 1
        r.source_changed_at = now
        r.last_synced_at = now
    changed = (
        counts["created"]
        + counts["modified"]
        + counts["deleted"]
        + counts["inaccessible"]
        + counts["replaced"]
        + counts["restored"]
    )
    if changed:
        cm.record(
            session, e, "ic_candidate", None, "sync", None, {k: v for k, v in counts.items() if v}, author
        )
    session.commit()
    return {**counts, "total": len(by_key), "changed": changed}


def pending(session: Session, e: AuditEngagement) -> dict[str, int]:
    """Lecture SEULE : ecart entre l'etape II (etat courant) et les candidats memorises. Rien n'est modifie ni cree."""
    cur = {c["source_key"]: c for c in enumerate_sources(session, e)}
    rows = {
        r.source_key: r for r in session.scalars(select(IcCandidate).where(IcCandidate.engagement_id == e.id))
    }
    new = sum(1 for k in cur if k not in rows)
    changed = sum(
        1
        for k, r in rows.items()
        if k in cur and (r.source_ref or {}).get("fingerprint") != cur[k]["source_ref"]["fingerprint"]
    )
    missing = sum(
        1
        for k, r in rows.items()
        if k not in cur and r.source_state not in {"deleted", "inaccessible", "replaced"}
    )
    return {"new": new, "changed": changed, "missing": missing, "total": new + changed + missing}


def acknowledge(session: Session, e: AuditEngagement, cid: str, author: str, note: str | None) -> IcCandidate:
    """Prise en compte d'un changement de source par l'auditeur (jamais automatique)."""
    svc.ensure_open(e)
    r: IcCandidate = cm.get_row(session, IcCandidate, cid, e, "Candidat")
    if r.source_state == "up_to_date":
        return r
    old = r.source_state
    r.source_state = "up_to_date" if old in {"modified", "replaced"} else old
    r.link_history = [
        *(r.link_history or []),
        {"action": "acknowledge", "state": old, "by": author, "at": cm.now().isoformat(), "note": note},
    ]
    cm.record(session, e, "ic_candidate", r.id, "acknowledge", {"source_state": old}, {"note": note}, author)
    session.commit()
    return r


def stamp(d: datetime | None) -> str | None:
    return d.isoformat() if d else None
