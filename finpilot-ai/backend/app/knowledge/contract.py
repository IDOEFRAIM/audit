"""Etape II : contrats de donnees pour la future etape III (lecture seule + demande d'actualisation).

Interface metier : cycles, processus, activites, acteurs, responsabilites, regles internes, controles IDENTIFIES, documents,
preuves, divergences, risques. Identifiants stables, versions, references (aucune recopie). Aucun formulaire QCI, aucun
moteur de separation des taches, aucun test, aucune notation : un controle identifie n'est pas un controle evalue.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.knowledge import graph as gr
from app.knowledge import review as rv
from app.knowledge import risks as kr
from app.knowledge import service as ks
from app.knowledge import structure as st3
from app.persistence.knowledge_models import (
    KnActor,
    KnEvidence,
    KnInterview,
    KnItem,
    KnObservation,
    KnProcedure,
    KnProcess,
)
from app.persistence.models import AuditEngagement

NOTE = (
    "Contrat de lecture pour l'étape III. Les contrôles listés sont identifiés (prévus, déclarés ou observés) et NON "
    "évalués ; les matrices sont des données préparatoires (aucune détection d'incompatibilité, aucun test, aucune note)."
)


def _name(actors: dict[str, str], aid: str | None) -> str | None:
    return actors.get(aid) if aid else None


def step3_contract(session: Session, e: AuditEngagement) -> dict[str, Any]:
    actors = ks.live(session, KnActor, e)
    names = {a.id: a.name for a in actors}
    procs = ks.live(session, KnProcedure, e)
    pcs = ks.live(session, KnProcess, e)
    live = gr.live_refs(session, e)
    freq: dict[str, str | None] = {}
    rules: list[dict[str, Any]] = []
    for p in procs:
        for r in p.rules or []:
            rules.append({"procedure_id": p.id, "procedure": p.title, "version": p.version, **r})
            if r.get("kind") == "frequency":
                freq[p.id] = r.get("value") or r.get("text")
    risks_by_node: dict[tuple[str, str], list[str]] = {}
    links = kr.register(session, e)
    for r in links["risks"]:
        for ref in (r["link"] or {}).get("node_refs", []):
            risks_by_node.setdefault((ref["process_id"], ref["node_id"]), []).append(r["id"])
    controls: list[dict[str, Any]] = []
    matrix: list[dict[str, Any]] = []
    processes: list[dict[str, Any]] = []
    for pc in pcs:
        checks = gr.process_checks(
            {"nodes": pc.nodes or [], "edges": pc.edges or [], "lanes": pc.lanes or []}, live
        )
        lane_actor = {ln["id"]: ln.get("actor_id") for ln in pc.lanes or []}
        processes.append(
            {
                "id": pc.id,
                "title": pc.title,
                "cycle_key": pc.cycle_key,
                "version": pc.version,
                "status": pc.status,
                "validated_by": pc.validated_by,
                "structural_errors": sum(1 for c in checks if c["severity"] == "error"),
                "nodes": pc.nodes,
                "edges": pc.edges,
                "lanes": pc.lanes,
            }
        )
        for n in pc.nodes or []:
            actor = n.get("actor_id") or lane_actor.get(n.get("lane_id") or "")
            if n.get("category"):
                matrix.append(
                    {
                        "process_id": pc.id,
                        "node_id": n["id"],
                        "activity": n["label"],
                        "actor_id": actor,
                        "actor": _name(names, actor),
                        "category": n["category"],
                        "node_status": n["status"],
                    }
                )
            origin = {"observed": "observed", "planned": "planned"}.get(n["status"], "declared")
            for c in n.get("controls") or []:
                controls.append(
                    {
                        "origin": origin,
                        "text": c,
                        "process_id": pc.id,
                        "node_id": n["id"],
                        "activity": n["label"],
                        "declared_owner_id": actor,
                        "declared_owner": _name(names, actor),
                        "declared_frequency": next(
                            (freq[i] for i in n.get("procedure_ids", []) if i in freq), None
                        ),
                        "expected_evidence": n.get("documents_out") or [],
                        "risk_ids": risks_by_node.get((pc.id, n["id"]), []),
                        "theme_keys": n.get("theme_keys", []),
                        "evaluated": False,
                    }
                )
    for p in procs:
        for s in p.steps or []:
            if s.get("control"):
                controls.append(
                    {
                        "origin": "planned",
                        "text": s["control"],
                        "procedure_id": p.id,
                        "activity": s.get("activity"),
                        "declared_owner_id": s.get("actor_id"),
                        "declared_owner": _name(names, s.get("actor_id")),
                        "declared_frequency": freq.get(p.id),
                        "expected_evidence": [s["output_doc"]] if s.get("output_doc") else [],
                        "theme_keys": s.get("theme_keys", []),
                        "risk_ids": [],
                        "evaluated": False,
                    }
                )
    for o in ks.live(session, KnObservation, e):
        for c in o.controls_observed or []:
            controls.append(
                {
                    "origin": "observed",
                    "text": c,
                    "observation_id": o.id,
                    "activity": o.activity,
                    "declared_owner_id": None,
                    "declared_owner": None,
                    "declared_frequency": None,
                    "expected_evidence": o.documents_seen or [],
                    "theme_keys": o.theme_keys or [],
                    "risk_ids": [],
                    "evaluated": False,
                }
            )
    for iv in ks.live(session, KnInterview, e):
        for q in iv.questions or []:
            for c in (q.get("structured") or {}).get("controls_declared") or []:
                controls.append(
                    {
                        "origin": "declared",
                        "text": c,
                        "interview_id": iv.id,
                        "activity": q.get("text"),
                        "declared_owner_id": iv.interviewee_id,
                        "declared_owner": _name(names, iv.interviewee_id),
                        "declared_frequency": None,
                        "expected_evidence": [],
                        "theme_keys": q.get("theme_keys", []),
                        "risk_ids": [],
                        "evaluated": False,
                    }
                )
    by_actor: dict[str, set[str]] = {}
    for m in matrix:
        if m["actor_id"]:
            by_actor.setdefault(m["actor_id"], set()).add(m["category"])
    st = rv.state(session, e)
    items = ks.live(session, KnItem, e)
    q = gr.qci_contract(session, e)
    return {
        "dossier": {
            k: st[k] for k in ("status", "version", "fingerprint", "needs_review", "changed_modules")
        },
        "cycles": ks.cycle_statuses(session, e),
        "actors": [
            {
                "id": a.id,
                "name": a.name,
                "kind": a.kind,
                "parent_id": a.parent_id,
                "role": a.role,
                "responsibilities": a.responsibilities,
                "delegations": a.delegations,
                "status": (a.provenance or {}).get("status"),
            }
            for a in actors
        ],
        "processes": processes,
        "responsibility_matrix": matrix,
        "responsibilities_by_actor": [
            {"actor_id": k, "actor": names.get(k), "categories": sorted(v)}
            for k, v in sorted(by_actor.items())
        ],
        "internal_rules": rules,
        "controls_identified": controls,
        "documents": [
            {"id": x["id"], "title": x["title"], "status": x["status"], "document_id": x.get("document_id")}
            for x in ks.evidences(session, e)
        ],
        "evidence_ids": [x.id for x in ks.live(session, KnEvidence, e)],
        "divergences": ks.divergence_register(session, e),
        "procedure_gaps": ks.matrix_gaps(session, e),
        "risks": {
            "retained": [r for r in links["risks"] if r["stage"] == "retained"],
            "to_examine": [r for r in links["risks"] if r["stage"] == "proposal"],
            "signals": links["signals"],
        },
        "for_step3": [
            {"id": i.id, "kind": i.kind, "title": i.title, "status": i.status} for i in items if i.for_step3
        ],
        "theme_mapping": [
            {
                k: t[k]
                for k in (
                    "key",
                    "number",
                    "answer_state",
                    "linked",
                    "mapped",
                    "contradictions_open",
                    "missing",
                    "not_applicable_justification",
                )
            }
            for t in q["themes"]
        ],
        "update_requests": ks.items(session, e, "update_request"),
        "responsibilities": st3.responsibility_matrix(session, e),
        "delegations": st3.delegations(session, e),
        "authorisation_rules": st3.authorisation_rules(session, e),
        "systems": st3.systems(session, e),
        "it_controls": [
            {"system_id": x["id"], "system": x["name"], **c, "evaluated": False}
            for x in st3.systems(session, e)
            for c in x["controls"]
        ],
        "note": NOTE,
    }


def reference_check(session: Session, e: AuditEngagement, version: int, fingerprint: str) -> dict[str, Any]:
    """L'étape III mémorise (version, empreinte) du dossier validé qu'elle a consulté : ceci indique si la source a changé."""
    st = rv.state(session, e)
    stale = st["version"] != version or st["fingerprint"] != fingerprint or st["needs_review"]
    return {
        "stale": stale,
        "current_version": st["version"],
        "current_fingerprint": st["fingerprint"],
        "dossier_status": st["status"],
        "changed_modules": st["changed_modules"],
        "message": "Le dossier de connaissance a changé depuis la dernière consultation : revue ou actualisation à envisager."
        if stale
        else "Dossier inchangé depuis la dernière consultation.",
    }


def request_update(
    session: Session,
    e: AuditEngagement,
    author: str,
    *,
    title: str,
    detail: str | None,
    sources: list[dict[str, Any]],
    cycle_key: str | None = None,
) -> dict[str, Any]:
    """Besoin d'actualisation signalé par l'étape III : simple demande de revue (rien n'est modifié)."""
    it = ks.create_item(
        session,
        e,
        author,
        kind="update_request",
        title=title,
        detail=detail,
        sources=sources,
        cycle_key=cycle_key,
        for_step3=True,
    )
    return {"id": it.id, "status": it.status}


def step3_coverage(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Couverture STRUCTURELLE des cinq sous-étapes de l'étape III : données disponibles et manques légitimes. Ne confond
    jamais absence d'information, absence de contrôle et inefficacité du contrôle (aucune évaluation ici)."""
    c = step3_contract(session, e)
    q = gr.qci_contract(session, e)
    ctl = c["controls_identified"]
    resp = c["responsibilities"]
    rules = c["authorisation_rules"]
    systems = c["systems"]
    actors = ks.live(session, KnActor, e)
    return {
        "qci": {
            "themes": len(q["themes"]),
            "states": q["counts"],
            "missing": sum(1 for t in q["themes"] if t["missing"]),
            "mapped": sum(1 for t in q["themes"] if t["mapped"]),
            "contradictions_open": sum(len(t["contradictions_open"]) for t in q["themes"]),
            "to_collect_in_step3": "réponses Oui / Non / N-A, observations, risque associé, résultats de tests",
            "legitimate_missing": "un thème sans information est « non renseigné », jamais « Non »",
        },
        "compliance_tests": {
            "controls_identified": len(ctl),
            "by_origin": {
                o: sum(1 for x in ctl if x["origin"] == o) for o in ("planned", "declared", "observed")
            },
            "with_declared_owner": sum(1 for x in ctl if x.get("declared_owner")),
            "with_declared_frequency": sum(1 for x in ctl if x.get("declared_frequency")),
            "with_expected_evidence": sum(1 for x in ctl if x.get("expected_evidence")),
            "procedure_gaps": len(c["procedure_gaps"]),
            "divergences": len(c["divergences"]),
            "evaluated": 0,
            "to_collect_in_step3": "populations, échantillons, pièces testées, résultats, exceptions",
            "legitimate_missing": "fréquence ou preuve attendue inconnue ≠ contrôle inexistant",
        },
        "segregation_of_duties": {
            "responsibility_rows": len(resp["rows"]),
            "by_basis": {b: sum(1 for r in resp["rows"] if r["basis"] == b) for b in st3.BASES},
            "actors_with_responsibilities": len(resp["by_actor"]),
            "persons_with_several_functions": sum(
                1 for a in actors if a.kind == "person" and len(a.function_ids or []) > 1
            ),
            "shared_responsibilities": sum(1 for r in resp["rows"] if r["shared"]),
            "temporary_assignments": sum(1 for r in resp["rows"] if r["valid_from"] or r["valid_to"]),
            "incompatibility_detection": "non développée (étape III)",
            "to_collect_in_step3": "règles d'incompatibilité retenues, droits d'accès effectifs, constats",
            "legitimate_missing": "responsabilité inconnue ≠ absence de séparation",
        },
        "authorisations": {
            "rules": len(rules),
            "by_basis": {b: sum(1 for r in rules if r["basis"] == b) for b in st3.RULE_BASES},
            "with_authority": sum(1 for r in rules if r.get("authority_id")),
            "with_threshold": sum(1 for r in rules if str(r.get("value") or "").strip()),
            "with_validity": sum(1 for r in rules if r.get("valid_from") or r.get("valid_to")),
            "stale_procedure_version": sum(1 for r in rules if r["stale_version"]),
            "delegations": len(c["delegations"]),
            "delegations_without_source": sum(1 for d in c["delegations"] if d["without_source"]),
            "temporary_delegations": sum(1 for d in c["delegations"] if d["temporary"]),
            "conformity_tests": "non développés (étape III)",
            "to_collect_in_step3": "autorisations effectives, seuils réellement appliqués, population à tester",
            "legitimate_missing": "aucun seuil n'est inventé : seuil absent = inconnu",
        },
        "it_controls": {
            "systems": len(systems),
            "systems_with_controls": sum(1 for s in systems if s["controls"]),
            "controls_identified": len(c["it_controls"]),
            "automatic_controls": sum(1 for x in c["it_controls"] if x.get("nature") == "automatic"),
            "interfaces": sum(len(s["interfaces"]) for s in systems),
            "missing_fields": sum(len(s["missing"]) for s in systems),
            "declared_unknown_fields": sum(len(s["declared_unknown_labels"]) for s in systems),
            "evaluated": 0,
            "to_collect_in_step3": "accès, changements, sauvegardes, contrôles automatiques réellement paramétrés, exceptions",
            "legitimate_missing": "information manquante ou inconnue ≠ contrôle informatique absent ou inefficace",
        },
        "change_detection": {
            "dossier": c["dossier"],
            "mechanism": "empreinte par module (contenu métier ; la disposition graphique est exclue) + reference-check",
            "modules": sorted(rv.MODULE_LABELS),
        },
    }
