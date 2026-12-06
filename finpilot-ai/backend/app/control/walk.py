"""Cheminement d'une transaction (walkthrough) : lecture de la cartographie de l'etape II (jamais modifiee), saisie des constats
par activite, conservation datee associee a la VERSION de la cartographie. Aucun second editeur de processus."""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import qci_sources as qs
from app.core.errors import ConflictError, ValidationFailure
from app.knowledge import graph as gr
from app.knowledge import service as ks
from app.persistence.control_models import IcControl
from app.persistence.knowledge_models import KnActor, KnEvidence, KnProcess
from app.persistence.lotc_models import IcWalkthrough
from app.persistence.models import AuditEngagement
from app.planning import common as cm

STEP_EDITABLE = [
    "actual_actor",
    "actual_action",
    "found_doc",
    "observed_control",
    "validation",
    "exception",
    "evidence_ids",
    "comment",
    "state",
]
STEP_STATES = {"todo": "À examiner", "done": "Examinée", "skipped": "Non réalisée dans cette transaction"}
NOTE = (
    "Travail d'audit daté associé à la version de la cartographie ; la description du processus de l'étape II n'est jamais modifiée. "
    "Une observation ponctuelle ne démontre pas le fonctionnement du contrôle sur l'exercice."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def _process(session: Session, e: AuditEngagement, pid: str) -> KnProcess:
    pc = session.get(KnProcess, pid)
    if pc is None or pc.engagement_id != e.id or pc.removed_at is not None:
        raise ValidationFailure("Cartographie introuvable dans cette mission.")
    return pc


def _fp(pc: KnProcess) -> str:
    return gr.business_signature(pc.nodes or [], pc.edges or [], pc.lanes or [])


def _ordered_nodes(pc: KnProcess) -> list[dict[str, Any]]:
    """Ordre de parcours : du depart vers la fin en suivant les liens ; les noeuds non atteints suivent dans l'ordre de saisie."""
    nodes = {n["id"]: n for n in pc.nodes or []}
    out: list[str] = []
    nxt: dict[str, list[str]] = {}
    for ed in pc.edges or []:
        nxt.setdefault(ed["source"], []).append(ed["target"])
    starts = [n["id"] for n in pc.nodes or [] if n.get("kind") == "start"] or [
        n["id"] for n in (pc.nodes or [])[:1]
    ]
    stack = list(reversed(starts))
    while stack:
        i = stack.pop()
        if i in out or i not in nodes:
            continue
        out.append(i)
        stack.extend(reversed(nxt.get(i, [])))
    out += [i for i in nodes if i not in out]
    return [nodes[i] for i in out if nodes[i].get("kind") not in {"start", "end"}]


def _blank_steps(session: Session, e: AuditEngagement, pc: KnProcess) -> list[dict[str, Any]]:
    actors = {a.id: a.name for a in ks.live(session, KnActor, e)}
    lane_actor = {ln["id"]: ln.get("actor_id") for ln in pc.lanes or []}
    steps = []
    for n in _ordered_nodes(pc):
        aid = n.get("actor_id") or lane_actor.get(n.get("lane_id") or "")
        steps.append({
            "node_id": n["id"], "label": n.get("label"), "expected_actor": actors.get(aid or ""), "actual_actor": None, "expected_action": n.get("label"), "actual_action": None,
            "expected_doc": ", ".join(n.get("documents_out") or []) or None, "found_doc": None, "expected_control": "; ".join(n.get("controls") or []) or None, "observed_control": None,
            "validation": None, "exception": None, "evidence_ids": [], "comment": None, "state": "todo",
        })  # fmt: skip
    return steps


def out(session: Session, e: AuditEngagement, w: IcWalkthrough) -> dict[str, Any]:
    pc = session.get(KnProcess, w.process_id)
    changed = bool(pc is not None and pc.removed_at is None and _fp(pc) != w.process_fingerprint)
    gone = pc is None or pc.removed_at is not None
    nodes_status = {s["node_id"]: ("exception" if s.get("exception") else s["state"]) for s in w.steps}
    return {
        "id": w.id, "process_id": w.process_id, "process_title": pc.title if pc else None, "process_version": w.process_version, "current_process_version": pc.version if pc else None,
        "control_id": w.control_id, "transaction_ref": w.transaction_ref, "description": w.description, "performed_on": _iso(w.performed_on), "steps": w.steps, "limits": w.limits,
        "status": w.status, "history": w.history, "process_changed": changed, "process_removed": gone, "nodes_status": nodes_status, "note": NOTE, "created_by": w.created_by,
        "counts": {"steps": len(w.steps), "done": sum(1 for s in w.steps if s["state"] == "done"), "exceptions": sum(1 for s in w.steps if s.get("exception"))},
    }  # fmt: skip


def create(
    session: Session, e: AuditEngagement, author: str, process_id: str, transaction_ref: str, **f: Any
) -> IcWalkthrough:
    svc.ensure_open(e)
    pc = _process(session, e, process_id)
    ref = cm.clean(transaction_ref, "Référence de la transaction", 2)[:120]
    if f.get("control_id"):
        c = session.get(IcControl, f["control_id"])
        if c is None or c.engagement_id != e.id or c.removed_at is not None:
            raise ValidationFailure("Contrôle introuvable dans cette mission.")
    w = IcWalkthrough(
        engagement_id=e.id, process_id=pc.id, process_version=pc.version, process_fingerprint=_fp(pc), control_id=f.get("control_id"), transaction_ref=ref, description=f.get("description"),
        performed_on=date.fromisoformat(f["performed_on"]) if f.get("performed_on") else None, steps=_blank_steps(session, e, pc), limits=f.get("limits"), created_by=author, history=[],
    )  # fmt: skip
    session.add(w)
    session.flush()
    cm.record(
        session,
        e,
        "ic_walkthrough",
        w.id,
        "create",
        None,
        {"process": pc.title, "transaction": ref, "process_version": pc.version},
        author,
    )
    session.commit()
    return w


def update(
    session: Session, e: AuditEngagement, wid: str, author: str, steps: Any = None, **f: Any
) -> IcWalkthrough:
    svc.ensure_open(e)
    w: IcWalkthrough = cm.get_row(session, IcWalkthrough, wid, e, "Cheminement")
    snap = {
        "steps": w.steps,
        "description": w.description,
        "limits": w.limits,
        "performed_on": _iso(w.performed_on),
        "status": w.status,
    }
    if steps is not None:
        if not isinstance(steps, list):
            raise ValidationFailure("Étapes : liste attendue.")
        by = {s["node_id"]: s for s in w.steps}
        new = [dict(s) for s in w.steps]
        idx = {s["node_id"]: i for i, s in enumerate(new)}
        for x in steps:
            nid = (x or {}).get("node_id")
            if nid not in by:
                raise ValidationFailure("Activité inconnue dans ce cheminement.")
            for k, v in x.items():
                if k in {"node_id"}:
                    continue
                if k not in STEP_EDITABLE:
                    raise ValidationFailure("Champ d'étape non modifiable : " + k + ".")
                if k == "state" and v not in STEP_STATES:
                    raise ValidationFailure("État d'étape inconnu.")
                if k == "evidence_ids":
                    for i in v or []:
                        r = session.get(KnEvidence, i)
                        if r is None or r.engagement_id != e.id:
                            raise ValidationFailure("Preuve introuvable dans cette mission.")
                new[idx[nid]][k] = v
            if new[idx[nid]]["state"] == "todo" and any(
                x.get(k)
                for k in (
                    "actual_actor",
                    "actual_action",
                    "found_doc",
                    "observed_control",
                    "validation",
                    "exception",
                )
            ):
                new[idx[nid]]["state"] = "done"
        w.steps = new
    for k in ("description", "limits"):
        if k in f:
            setattr(w, k, f[k])
    if f.get("performed_on"):
        w.performed_on = date.fromisoformat(f["performed_on"])
    if f.get("status"):
        if f["status"] not in {"draft", "done"}:
            raise ValidationFailure("Statut inconnu.")
        if f["status"] == "done" and not any(s["state"] != "todo" for s in w.steps):
            raise ConflictError("Cheminement sans aucune activité examinée : il ne peut pas être clos.")
        w.status = f["status"]
    after = {
        "steps": w.steps,
        "description": w.description,
        "limits": w.limits,
        "performed_on": _iso(w.performed_on),
        "status": w.status,
    }
    if after != snap:
        w.history = [*w.history, {"at": cm.now().isoformat(), "by": author, "previous": snap}]
        cm.record(session, e, "ic_walkthrough", w.id, "update", None, {"status": w.status}, author)
    session.commit()
    return w


def listing(session: Session, e: AuditEngagement, control_id: str | None = None) -> list[dict[str, Any]]:
    q = (
        select(IcWalkthrough)
        .where(IcWalkthrough.engagement_id == e.id, IcWalkthrough.removed_at.is_(None))
        .order_by(IcWalkthrough.created_at)
    )
    return [out(session, e, w) for w in session.scalars(q) if not control_id or w.control_id == control_id]


def resolve_evidence(session: Session, e: AuditEngagement, eid: str) -> dict[str, Any] | None:
    return qs.resolve(session, e, "evidence", eid)
