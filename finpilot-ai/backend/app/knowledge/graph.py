"""Etape II (suite) : cartographie des processus, propositions de risque, contrat de donnees QCI, impact, dossier.

La cartographie est UN modele (couloirs, activites, liens) partage par la vue graphique et la vue tabulaire.
Aucun formulaire ni moteur QCI : seulement un contrat de donnees et des liens theme -> informations.
"""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailure
from app.knowledge import reference as ref
from app.knowledge import risks as kr
from app.knowledge import service as ks
from app.persistence.knowledge_models import (
    KnActor,
    KnEvidence,
    KnInterview,
    KnItem,
    KnObservation,
    KnProcedure,
    KnProcess,
    KnRiskLink,
    KnSystem,
)
from app.persistence.models import AuditEngagement, Organization
from app.persistence.planning_models import PlanChecklistItem, PlanRisk
from app.planning import common as cm

NODE_STATUSES = {
    "planned": "Prévu (modèle)",
    "declared": "Déclaré",
    "observed": "Observé",
    "validated": "Validé",
}
NODE_KINDS = {"activity", "decision", "start", "end"}
PC_F = [
    "title",
    "cycle_key",
    "objective",
    "owner_id",
    "scope",
    "version",
    "status",
    "template_key",
    "lanes",
    "nodes",
    "edges",
    "validated_by",
    "validated_at",
]


def process_templates() -> dict[str, Any]:
    return {
        "categories": ref.RESPONSIBILITY_CATEGORIES,
        "templates": {
            k: [{"label": a, "category": b, "theme_key": c} for a, b, c in v]
            for k, v in ref.PROCESS_TEMPLATES.items()
        },
        "node_statuses": NODE_STATUSES,
        "note": ref.TEMPLATE_NOTE,
    }


_SRC_MODELS: dict[str, Any] = {
    "interview": KnInterview,
    "observation": KnObservation,
    "procedure": KnProcedure,
    "evidence": KnEvidence,
}


def _risk_ids(session: Session, e: AuditEngagement, n: dict[str, Any]) -> list[str]:
    out = ks.clist(n.get("risk_ids"))
    for rid in out:
        r = session.get(PlanRisk, rid)
        if r is None or r.engagement_id != e.id:
            raise ValidationFailure("Risque introuvable dans cette mission.")
    return out


def _source_refs(session: Session, e: AuditEngagement, n: dict[str, Any]) -> list[dict[str, str]]:
    """Sources d'une activité (entretien, observation, procédure, preuve) : références vérifiées, jamais recopiées."""
    out: list[dict[str, str]] = []
    for s in ks.clist(n.get("source_refs")):
        model = _SRC_MODELS.get(str(s.get("kind")))
        if model is None:
            raise ValidationFailure("Type de source d'activité inconnu.")
        ks.get(session, model, str(s.get("id")), e, "Source de l'activité")
        out.append({"kind": s["kind"], "id": s["id"]})
    return out


def _graph_input(
    session: Session, e: AuditEngagement, lanes: list[Any], nodes: list[Any], edges: list[Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    L: list[dict[str, Any]] = []
    N: list[dict[str, Any]] = []
    E: list[dict[str, Any]] = []
    lane_ids: set[str] = set()
    for ln in lanes:
        if not ln.get("id") or ln["id"] in lane_ids:
            raise ValidationFailure("Couloir : identifiant manquant ou en double.")
        lane_ids.add(ln["id"])
        if ln.get("actor_id"):
            ks.get(session, KnActor, ln["actor_id"], e, "Acteur de couloir")
        L.append({"id": ln["id"], "label": str(ln.get("label", "")).strip(), "actor_id": ln.get("actor_id")})
    ids: set[str] = set()
    for n in nodes:
        if not n.get("id") or n["id"] in ids:
            raise ValidationFailure("Activité : identifiant manquant ou en double.")
        ids.add(n["id"])
        if n.get("category") and n["category"] not in ref.RESPONSIBILITY_CATEGORIES:
            raise ValidationFailure("Catégorie de responsabilité inconnue.")
        if n.get("status", "declared") not in NODE_STATUSES or n.get("kind", "activity") not in NODE_KINDS:
            raise ValidationFailure("Statut ou type d'activité inconnu.")
        if n.get("lane_id") and n["lane_id"] not in lane_ids:
            raise ValidationFailure("Couloir inconnu pour une activité.")
        if n.get("actor_id"):
            ks.get(session, KnActor, n["actor_id"], e, "Acteur de l'activité")
        N.append(
            {
                "id": n["id"], "label": str(n.get("label", "")).strip(), "lane_id": n.get("lane_id"), "actor_id": n.get("actor_id"),
                "category": n.get("category"), "kind": n.get("kind", "activity"), "systems": ks.clist(n.get("systems")),
                "documents_in": ks.clist(n.get("documents_in")), "documents_out": ks.clist(n.get("documents_out")),
                "controls": ks.clist(n.get("controls")), "status": n.get("status", "declared"), "theme_keys": ks.themes(n.get("theme_keys")),
                "evidence_ids": ks.ids_ok(session, KnEvidence, ks.clist(n.get("evidence_ids")), e, "Preuve"),
                "procedure_ids": ks.clist(n.get("procedure_ids")), "x": n.get("x"), "y": n.get("y"),
                "risk_ids": _risk_ids(session, e, n),
                "system_ids": ks.ids_ok(session, KnSystem, ks.clist(n.get("system_ids")), e, "Système"),
                "source_refs": _source_refs(session, e, n),
            }
        )  # fmt: skip
    eids: set[str] = set()
    for ed in edges:
        if not ed.get("id") or ed["id"] in eids:
            raise ValidationFailure("Lien : identifiant manquant ou en double.")
        eids.add(ed["id"])
        E.append(
            {"id": ed["id"], "source": ed.get("source"), "target": ed.get("target"), "label": ed.get("label")}
        )  # incohérences signalées par check
    return L, N, E


def process_checks(p: dict[str, Any], live: dict[str, set[str]] | None = None) -> list[dict[str, Any]]:
    """Vérifications structurelles déterministes sur la QUALITÉ DE LA REPRÉSENTATION (jamais l'efficacité d'un contrôle).
    Elles signalent ; le modèle reste enregistrable. Erreurs (bloquent la validation) : connexion invalide, référence
    inexistante ou supprimée. Avertissements : à revoir. Les boucles métier (retour en arrière) restent légitimes.
    `live` = identifiants encore existants {actors, evidence, risks, interviews, observations, procedures}."""
    nodes = {n["id"]: n for n in p["nodes"]}
    out: list[dict[str, Any]] = []

    def add(code: str, node: str | None, msg: str, severity: str = "warning") -> None:
        out.append({"code": code, "node_id": node, "severity": severity, "message": msg})

    outg: dict[str, list[str]] = {i: [] for i in nodes}
    inc: dict[str, list[str]] = {i: [] for i in nodes}
    for ed in p["edges"]:
        s, t = ed.get("source"), ed.get("target")
        if s not in nodes or t not in nodes:
            add("invalid_connection", None, f"Lien {ed['id']} : extrémité inexistante.", "error")
        elif s == t:
            add("invalid_connection", s, f"Lien {ed['id']} : boucle sur la même activité.", "error")
        else:
            outg[s].append(t)
            inc[t].append(s)
            if nodes[s]["kind"] == "decision" and not (ed.get("label") or "").strip():
                add(
                    "condition_missing",
                    s,
                    f"Transition conditionnelle « {nodes[s]['label'] or s} » sans condition renseignée.",
                )
    lane_actor = {ln["id"]: ln.get("actor_id") for ln in p.get("lanes", [])}
    kinds = {"actor_id": "actors", "risk_ids": "risks", "evidence_ids": "evidence", "system_ids": "systems"}
    for i, n in nodes.items():
        lab = n["label"] or i
        if n["kind"] in {"activity", "decision"} and not (
            n.get("actor_id") or lane_actor.get(n.get("lane_id") or "")
        ):
            add(
                "no_known_owner",
                i,
                f"Activité « {lab} » sans responsable connu (information à recueillir, pas une anomalie établie).",
            )
        if not outg[i] and not inc[i] and len(nodes) > 1:
            add("isolated_activity", i, f"Activité « {lab} » isolée (aucun lien).")
        if n["kind"] == "decision" and len(outg[i]) < 2:
            add("branch_incomplete", i, f"Branche « {lab} » sans issue alternative (moins de deux sorties).")
        if n["kind"] == "activity" and not n.get("category"):
            add("no_category", i, f"Activité « {lab} » sans catégorie de responsabilité.", "info")
        if n["status"] == "planned":
            add(
                "unconfirmed_template",
                i,
                f"Activité « {lab} » issue du modèle, non confirmée par une source.",
                "info",
            )
        elif n["kind"] in {"activity", "decision"} and not (
            n.get("evidence_ids") or n.get("procedure_ids") or n.get("source_refs")
        ):
            add(
                "no_source",
                i,
                f"Activité « {lab} » sans source documentée (entretien, observation, procédure, preuve).",
            )
        if live is not None:
            for key, bucket in kinds.items():
                for ref_id in [n.get(key)] if key == "actor_id" else n.get(key) or []:
                    if ref_id and ref_id not in live.get(bucket, set()):
                        add(
                            "dangling_reference",
                            i,
                            f"Activité « {lab} » : référence inexistante ou supprimée ({bucket}).",
                            "error",
                        )
            for sr in n.get("source_refs") or []:
                if sr["id"] not in live.get(sr["kind"] + "s", set()):
                    add(
                        "invalid_source",
                        i,
                        f"Activité « {lab} » : la source citée n'existe plus ou a été retirée.",
                    )
            for pid in n.get("procedure_ids") or []:
                if pid not in live.get("procedures", set()):
                    add("invalid_source", i, f"Activité « {lab} » : procédure citée supprimée.")
    explicit_end = any(n["kind"] == "end" for n in nodes.values())
    terminals = [i for i in nodes if not outg[i] and nodes[i]["kind"] != "end" and (inc[i] or len(nodes) > 1)]
    if nodes and explicit_end:
        for i in terminals:
            add(
                "dead_end",
                i,
                f"Branche « {nodes[i]['label'] or i} » sans suite documentée (aucune sortie ni fin).",
            )
    elif nodes and len(terminals) > 1:
        for i in terminals:
            add(
                "dead_end",
                i,
                f"Branche « {nodes[i]['label'] or i} » sans suite documentée (plusieurs fins implicites).",
            )
    if nodes and not explicit_end and not terminals:
        add("no_end", None, "Aucune fin identifiable (toutes les activités ont une suite : boucle complète).")
    starts = [i for i, n in nodes.items() if n["kind"] == "start"] or [i for i in nodes if not inc[i]]
    if nodes and not starts:
        add("no_start", None, "Aucun point d'entrée identifiable (le graphe est une boucle complète).")
    seen: set[str] = set()
    stack = list(starts)
    while stack:
        x = stack.pop()
        if x not in seen:
            seen.add(x)
            stack.extend(outg.get(x, []))
    for i in nodes:
        if i not in seen and (inc[i] or outg[i]):
            add(
                "unreachable",
                i,
                f"Activité « {nodes[i]['label'] or i} » inaccessible depuis le début du processus.",
            )
    return out


def live_refs(session: Session, e: AuditEngagement) -> dict[str, set[str]]:
    """Identifiants encore existants de la mission (pour détecter les références supprimées)."""

    def ids(model: Any) -> set[str]:
        return {r.id for r in ks.live(session, model, e)}

    return {
        "actors": ids(KnActor),
        "evidence": ids(KnEvidence),
        "interviews": ids(KnInterview),
        "observations": ids(KnObservation),
        "procedures": ids(KnProcedure),
        "risks": {r.id for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))},
        "systems": ids(KnSystem),
    }


def _out(r: KnProcess, live: dict[str, set[str]] | None = None) -> dict[str, Any]:
    d = {"id": r.id, **ks.snap(r, PC_F)}
    d["checks"] = process_checks(d, live)
    lane = {ln["id"]: ln["label"] for ln in r.lanes or []}
    d["table"] = [  # vue tabulaire dérivée du MÊME modèle : aucune seconde saisie
        {
            "order": i + 1,
            "node_id": n["id"],
            "activity": n["label"],
            "lane": lane.get(n.get("lane_id") or ""),
            "category": n.get("category"),
            "status": n.get("status"),
            "systems": n.get("systems"),
            "documents_in": n.get("documents_in"),
            "documents_out": n.get("documents_out"),
            "controls": n.get("controls"),
            "risk_ids": n.get("risk_ids", []),
            "sources": n.get("source_refs", []),
        }
        for i, n in enumerate(r.nodes or [])
    ]
    return d


def processes(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    live = live_refs(session, e)
    return [_out(r, live) for r in ks.live(session, KnProcess, e)]


def get_process(session: Session, e: AuditEngagement, rid: str) -> dict[str, Any]:
    return _out(ks.get(session, KnProcess, rid, e, "Processus"), live_refs(session, e))


def create_process(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    title: str,
    cycle_key: str | None = None,
    template_key: str | None = None,
    objective: str | None = None,
    owner_id: str | None = None,
    scope: str | None = None,
) -> dict[str, Any]:
    ks.open_(e)
    if template_key and template_key not in ref.PROCESS_TEMPLATES:
        raise ValidationFailure("Modèle de processus inconnu.")
    if owner_id:
        ks.get(session, KnActor, owner_id, e, "Responsable")
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    for i, (lab, cat, th) in enumerate(ref.PROCESS_TEMPLATES.get(template_key or "", []), start=1):
        nodes.append(
            {
                "id": f"n{i}",
                "label": lab,
                "lane_id": None,
                "actor_id": None,
                "category": cat,
                "kind": "activity",
                "systems": [],
                "documents_in": [],
                "documents_out": [],
                "controls": [],
                "status": "planned",
                "theme_keys": [th],
                "evidence_ids": [],
                "procedure_ids": [],
                "risk_ids": [],
                "system_ids": [],
                "source_refs": [],
                "x": None,
                "y": None,
            }
        )
        if i > 1:
            edges.append({"id": f"e{i - 1}", "source": f"n{i - 1}", "target": f"n{i}", "label": None})
    ck = cycle_key or (template_key if template_key and template_key != "accounting" else None)
    r = KnProcess(
        engagement_id=e.id,
        created_by=cm.clean(author, "Auteur"),
        title=cm.clean(title, "Intitulé"),
        cycle_key=ks.cycle(ck),
        objective=objective,
        owner_id=owner_id,
        scope=scope,
        template_key=template_key,
        lanes=[],
        nodes=nodes,
        edges=edges,
    )
    session.add(r)
    session.flush()
    ks.log(session, e, "process", r.id, "create", None, {"title": r.title, "template": template_key}, author)
    session.commit()
    return _out(r, live_refs(session, e))


def business_signature(
    nodes: list[dict[str, Any]], edges: list[dict[str, Any]], lanes: list[dict[str, Any]]
) -> str:
    """Empreinte du CONTENU MÉTIER d'une cartographie : la disposition graphique (x, y) est exclue, de sorte qu'un simple
    déplacement ne modifie ni les données métier, ni la version, ni la validation, ni l'empreinte du dossier."""
    import hashlib
    import json

    clean = [{k: v for k, v in n.items() if k not in {"x", "y"}} for n in nodes]
    blob = json.dumps({"n": clean, "e": edges, "l": lanes}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def save_process(
    session: Session,
    e: AuditEngagement,
    rid: str,
    author: str,
    *,
    lanes: list[Any] | None = None,
    nodes: list[Any] | None = None,
    edges: list[Any] | None = None,
    **meta: Any,
) -> dict[str, Any]:
    """Enregistre le modèle (éditeur graphique OU vue tabulaire : mêmes données). Modifier un processus validé archive sa
    version et le repasse en brouillon."""
    ks.open_(e)
    r = ks.get(session, KnProcess, rid, e, "Processus")
    L, N, E = _graph_input(
        session,
        e,
        lanes if lanes is not None else r.lanes,
        nodes if nodes is not None else r.nodes,
        edges if edges is not None else r.edges,
    )
    layout_only = business_signature(N, E, L) == business_signature(
        r.nodes or [], r.edges or [], r.lanes or []
    ) and not any(v is not None for v in meta.values())
    if (
        layout_only
    ):  # déplacement seul : positions mises à jour sans toucher au contenu, à la version ni au statut
        r.nodes = N
        ks.log(session, e, "process", rid, "layout", None, {"nodes": len(N)}, author)
        session.commit()
        return _out(r, live_refs(session, e))
    if r.status == "validated":
        r.history = [
            *(r.history or []),
            {
                "version": r.version,
                "nodes": r.nodes,
                "edges": r.edges,
                "lanes": r.lanes,
                "validated_by": r.validated_by,
                "archived_at": ks.now().isoformat(),
            },
        ]
        r.version += 1
        r.status = "draft"
        r.validated_by = None
        r.validated_at = None
    old = {"nodes": len(r.nodes or []), "edges": len(r.edges or [])}
    r.lanes, r.nodes, r.edges = L, N, E
    for k in ("title", "objective", "scope"):
        if meta.get(k) is not None:
            setattr(r, k, meta[k])
    if meta.get("owner_id"):
        ks.get(session, KnActor, meta["owner_id"], e, "Responsable")
        r.owner_id = meta["owner_id"]
    if "cycle_key" in meta:
        r.cycle_key = ks.cycle(meta["cycle_key"])
    ks.log(session, e, "process", rid, "save", old, {"nodes": len(N), "edges": len(E)}, author)
    session.commit()
    return _out(r, live_refs(session, e))


def validate_process(
    session: Session, e: AuditEngagement, rid: str, author: str, justification: str
) -> dict[str, Any]:
    ks.open_(e)
    r = ks.get(session, KnProcess, rid, e, "Processus")
    errs = [
        c
        for c in process_checks(
            {"nodes": r.nodes or [], "edges": r.edges or [], "lanes": r.lanes or []}, live_refs(session, e)
        )
        if c["severity"] == "error"
    ]
    if errs:
        raise ValidationFailure("Validation impossible : " + "; ".join(c["message"] for c in errs))
    if len((justification or "").strip()) < 10:
        raise ValidationFailure(
            "Justification obligatoire (10 caractères au moins) : validation déclarative de l'auditeur."
        )
    r.status = "validated"
    r.validated_by = cm.clean(author, "Auteur")
    r.validated_at = ks.now()
    ks.log(session, e, "process", rid, "validate", None, {"version": r.version}, author, justification)
    session.commit()
    return _out(r, live_refs(session, e))


def procedure_impact(session: Session, e: AuditEngagement, pid: str) -> dict[str, Any]:
    """Analyse d'impact INDICATIVE d'une procédure (nouvelle version, obsolescence) sur les cartographies et les risques qui
    la citent. Rien n'est modifié : l'auditeur décide de revoir ou non."""
    p = ks.get(session, KnProcedure, pid, e, "Procédure")
    procs = [
        {"id": x.id, "title": x.title, "version": x.version, "status": x.status}
        for x in ks.live(session, KnProcess, e)
        if any(
            pid in (n.get("procedure_ids") or [])
            or any(r.get("kind") == "procedure" and r.get("id") == pid for r in n.get("source_refs") or [])
            for n in x.nodes or []
        )
    ]
    titles = {r.id: r.title for r in session.scalars(select(PlanRisk).where(PlanRisk.engagement_id == e.id))}
    risks = [
        {"risk_id": ln.risk_id, "title": titles.get(ln.risk_id)}
        for ln in ks.live(session, KnRiskLink, e)
        if any(r.get("kind") == "procedure" and r.get("id") == pid for r in ln.sources or [])
    ]
    return {
        "procedure_id": pid,
        "version": p.version,
        "status": p.status,
        "previous_versions": len(p.history or []),
        "obsolete": p.status == "obsolete",
        "processes": procs,
        "validated_processes_to_review": [x for x in procs if x["status"] == "validated"],
        "risks": risks,
        "review_suggested": bool(procs or risks) and (p.status == "obsolete" or bool(p.history)),
        "note": "Indicatif : aucune cartographie ni aucun risque n'est modifié automatiquement.",
    }


def process_comparison(session: Session, e: AuditEngagement, rid: str) -> dict[str, Any]:
    """Prévu (modèle) / déclaré / observé / validé, par activité."""
    r = ks.get(session, KnProcess, rid, e, "Processus")
    by: dict[str, list[str]] = {k: [] for k in NODE_STATUSES}
    for n in r.nodes or []:
        by[n["status"]].append(n["label"])
    return {
        "process_id": rid,
        "by_status": by,
        "counts": {k: len(v) for k, v in by.items()},
        "note": "Une activité « prévue » n'est pas confirmée ; « validée » est une validation déclarative de l'auditeur.",
    }


# ---------------- conversion d'information et risques ----------------


def propose_risk(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    title: str,
    description: str | None,
    cycle_key: str | None,
    sources: list[dict[str, Any]],
    theme_keys: list[str],
    **more: Any,
) -> dict[str, Any]:
    """PROPOSITION dans le registre unique (voir app.knowledge.risks) : aucun niveau ni évaluation posés."""
    return kr.propose(
        session,
        e,
        author,
        title=title,
        description=description,
        cycle_key=cycle_key,
        sources=sources,
        theme_keys=theme_keys,
        **more,
    )


def convert_info(
    session: Session,
    e: AuditEngagement,
    source: dict[str, str],
    target: str,
    title: str,
    author: str,
    detail: str | None = None,
    cycle_key: str | None = None,
) -> dict[str, Any]:
    """Transforme une information recueillie en acteur / procédure à documenter / demande / observation / point / risque,
    sans ressaisie : le lien vers la source (entretien + question) est conservé."""
    ks.open_(e)
    th: list[str] = []
    if source.get("kind") == "interview":
        iv = ks.get(session, KnInterview, source["id"], e, "Entretien")
        q = next((x for x in iv.questions or [] if x["id"] == source.get("ref")), None)
        if q is None:
            raise ValidationFailure("Question introuvable dans cet entretien.")
        th = q.get("theme_keys", [])
        detail = detail or q.get("answer")
        cycle_key = cycle_key or (iv.cycle_keys[0] if iv.cycle_keys else None)
    src = [{"kind": source.get("kind", ""), "id": source.get("id", ""), "ref": source.get("ref")}]
    if target == "actor":
        a = ks.create_actor(
            session, e, author, name=title, kind="person", provenance={"source": src, "status": "declared"}
        )
        return {"target": "actor", "id": a.id}
    kinds = {
        "procedure": "procedure_todo",
        "doc_request": "doc_request",
        "observation": "observation_todo",
        "to_deepen": "to_deepen",
        "signal": "risk_signal",
    }
    if target in kinds:
        it = ks.create_item(
            session,
            e,
            author,
            kind=kinds[target],
            title=title,
            detail=detail,
            sources=src,
            theme_keys=th,
            cycle_key=cycle_key,
        )
        return {"target": target, "id": it.id}
    if target == "risk":
        return propose_risk(
            session,
            e,
            author,
            title=title,
            description=detail,
            cycle_key=cycle_key,
            sources=src,
            theme_keys=th,
        )
    raise ValidationFailure("Cible de conversion inconnue.")


# ---------------- contrat de données QCI (étape III) ----------------


def qci_contract(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Par thème : état de la future réponse et informations liées. AUCUN formulaire ni moteur QCI. États : not_filled |
    declarative | corroborated | from_control_test (réservé à l'étape III, jamais produit ici) | not_applicable."""
    marks = ks.sheet_row(session, e).theme_marks or {}
    cyc = ks.cycle_statuses(session, e)
    org = session.get(Organization, e.organization_id)
    declared: dict[str, list[dict[str, str]]] = {}
    corrob: dict[str, list[dict[str, str]]] = {}
    contr: dict[str, list[str]] = {}

    def add(d: dict[str, list[dict[str, str]]], keys: list[str], kind: str, rid: str) -> None:
        for k in keys:
            d.setdefault(k, []).append({"kind": kind, "id": rid})

    for iv in ks.live(session, KnInterview, e):
        for q in iv.questions or []:
            if q.get("status") == "declared":
                add(declared, q.get("theme_keys", []), "interview", iv.id)
    for ob in ks.live(session, KnObservation, e):
        if ob.comparison == "match" and (ob.observed_practice or "").strip():
            add(corrob, ob.theme_keys or [], "observation", ob.id)
        elif ob.comparison in {"divergence", "partial"}:
            for k in ob.theme_keys or []:
                contr.setdefault(k, []).append(ob.id)
    for ev in ks.live(session, KnEvidence, e):
        if ev.status == "corroborated":
            add(corrob, ev.theme_keys or [], "evidence", ev.id)
        elif ev.status in {"declared", "documented", "observed"}:
            add(declared, ev.theme_keys or [], "evidence", ev.id)
        elif ev.status == "contradictory":
            for k in ev.theme_keys or []:
                contr.setdefault(k, []).append(ev.id)
    for it in ks.live(session, KnItem, e):
        if it.kind == "contradiction" and it.status in {"open", "in_progress"}:
            for k in it.theme_keys or []:
                contr.setdefault(k, []).append(it.id)
    mapped: dict[
        str, list[dict[str, str]]
    ] = {}  # liens plusieurs-à-plusieurs : thème -> éléments de connaissance
    for pr in ks.live(session, KnProcedure, e):
        add(mapped, pr.theme_keys or [], "procedure", pr.id)
    for pc in ks.live(session, KnProcess, e):
        for n in pc.nodes or []:
            if (
                n.get("status") != "planned"
            ):  # une activité issue d'un modèle non confirmée n'est pas une information
                add(mapped, n.get("theme_keys", []), "process", pc.id)
    for it in ks.live(session, KnItem, e):
        add(mapped, it.theme_keys or [], "item", it.id)
    rows = []
    for t in ref.THEMES:
        k = t["key"]
        state = (
            "not_applicable"
            if k in marks
            else "corroborated"
            if corrob.get(k)
            else "declarative"
            if declared.get(k)
            else "not_filled"
        )
        row = {
            **{x: t[x] for x in ("key", "number", "group", "group_label", "cycle_key", "information", "open_question", "source")},
            "answer_state": state, "state_label": ref.ANSWER_STATES[state],
            "linked": {"declared": declared.get(k, []), "corroborated": corrob.get(k, [])},
            "mapped": mapped.get(k, []),
            "missing": k not in marks and not (declared.get(k) or corrob.get(k) or mapped.get(k)),
            "contradictions_open": contr.get(k, []),
            "control_effectiveness": "not_assessed", "qci_answer": None, "qci_risk_ref": None,
            "cycle_status_in_plan": cyc.get(t["cycle_key"]) if t["cycle_key"] else None,
            "not_applicable_justification": (marks.get(k) or {}).get("justification"),
        }  # fmt: skip
        if k == "G6":
            row["context"] = ref.accounting_framework_question(org.chart_of_accounts if org else None)
        rows.append(row)
    counts = {s: sum(1 for r in rows if r["answer_state"] == s) for s in ref.ANSWER_STATES}
    return {
        "columns": ref.QCI_COLUMNS,
        "states": ref.ANSWER_STATES,
        "themes": rows,
        "counts": counts,
        "source": ref.SOURCE,
        "note": ref.NOTE,
        "illustrative": ref.ILLUSTRATIVE_NOTE,
        "reminder": ks.UNKNOWN_NOTE,
    }


def mark_theme(
    session: Session, e: AuditEngagement, key: str, applicable: bool, justification: str | None, author: str
) -> dict[str, Any]:
    ks.open_(e)
    if key not in ref.THEME_KEYS:
        raise ValidationFailure("Thème inconnu.")
    s = ks.sheet_row(session, e)
    marks = dict(s.theme_marks or {})
    if applicable:
        marks.pop(key, None)
    else:
        txt = (justification or "").strip()
        if len(txt) < 10:
            raise ValidationFailure("Un thème non applicable se justifie (10 caractères au moins).")
        marks[key] = {"state": "not_applicable", "justification": txt, "by": author}
    s.theme_marks = marks
    ks.log(session, e, "sheet", key, "theme_mark", None, marks.get(key), author)
    session.commit()
    return {"theme": key, "applicable": applicable}


# ---------------- impact sur la planification & dossier ----------------


def planning_impact(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Analyse d'impact INDICATIVE : la planification n'est jamais modifiée sans décision de l'auditeur."""
    cyc = ks.cycle_statuses(session, e)
    touched: dict[str, int] = {}
    for r in [
        *ks.live(session, KnObservation, e),
        *ks.live(session, KnProcedure, e),
        *ks.live(session, KnProcess, e),
    ]:
        if r.cycle_key:
            touched[r.cycle_key] = touched.get(r.cycle_key, 0) + 1
    for iv in ks.live(session, KnInterview, e):
        for ck in iv.cycle_keys or []:
            touched[ck] = touched.get(ck, 0) + 1
    excluded = [
        {
            "cycle_key": k,
            "status": cyc.get(k),
            "items": n,
            "message": "Des travaux de prise de connaissance concernent un cycle exclu de la planification : réexaminer son inclusion.",
        }
        for k, n in touched.items()
        if cyc.get(k) in {"excluded", "not_applicable"}
    ]
    not_in_plan = [k for k in touched if k not in cyc and k != "accounting"]
    wanted = {d for iv in ks.live(session, KnInterview, e) for d in (iv.documents_requested or []) if d}
    checklist = {
        c.title.casefold()
        for c in session.scalars(select(PlanChecklistItem).where(PlanChecklistItem.engagement_id == e.id))
    }
    missing_docs = sorted(d for d in wanted if d.casefold() not in checklist)
    pending = [
        r.id
        for r in session.scalars(
            select(PlanRisk).where(
                PlanRisk.engagement_id == e.id, PlanRisk.origin == "knowledge", PlanRisk.status == "proposed"
            )
        )
    ]
    sh = ks.sheet(session, e)
    return {
        "cycles_excluded_but_worked": excluded,
        "cycles_not_in_plan": not_in_plan,
        "documents_requested_not_in_checklist": missing_docs,
        "risk_proposals_to_examine": pending,
        "significant_changes": next(
            (f["value"] for f in sh["fields"] if f["key"] == "significant_changes"), None
        ),
        "review_suggested": bool(excluded or not_in_plan or pending or missing_docs),
        "note": "Indicatif : la planification n'est jamais modifiée automatiquement ; une révision (avec justification) reste la décision de l'auditeur.",
    }


def dossier(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Dossier de prise de connaissance : synthèse déterministe, lacunes explicites, aucune conclusion de contrôle interne."""
    sh = ks.sheet(session, e)
    q = qci_contract(session, e)
    ivs = ks.live(session, KnInterview, e)
    prs = ks.live(session, KnProcedure, e)
    pcs = ks.live(session, KnProcess, e)
    its = ks.live(session, KnItem, e)
    open_items = [i for i in its if i.status in {"open", "in_progress"}]
    gaps = list(sh["missing"])
    if not ivs:
        gaps.append("Aucun entretien enregistré")
    if not pcs:
        gaps.append("Aucun processus cartographié")
    return {
        "sheet": sh,
        "counts": {
            "actors": len(ks.live(session, KnActor, e)),
            "evidence": len(ks.live(session, KnEvidence, e)),
            "interviews": len(ivs),
            "interviews_held": sum(1 for i in ivs if i.status in {"held", "reviewed"}),
            "observations": len(ks.live(session, KnObservation, e)),
            "procedures": len(prs),
            "procedures_by_status": {s: sum(1 for p in prs if p.status == s) for s in ks.PROC_STATUSES},
            "processes": len(pcs),
            "processes_validated": sum(1 for p in pcs if p.status == "validated"),
            "open_items": len(open_items),
            "contradictions_open": sum(1 for i in open_items if i.kind == "contradiction"),
            "risk_proposals": sum(1 for i in its if i.kind == "risk_proposal"),
        },  # fmt: skip
        "themes": q["counts"],
        "divergences": ks.divergence_register(session, e),
        "procedure_gaps": ks.matrix_gaps(session, e),
        "interview_conflicts": ks.interview_conflicts(session, e),
        "open_items": [{"id": i.id, "kind": i.kind, "title": i.title} for i in open_items],
        "gaps": gaps,
        "planning_impact": planning_impact(session, e),
        "note": "Dossier de prise de connaissance : structure et consolide les informations recueillies ; il ne conclut ni sur l'efficacité du contrôle interne (étape III) ni sur le niveau de risque. "
        + ks.UNKNOWN_NOTE,
        "generated_on": date.today().isoformat(),
    }
