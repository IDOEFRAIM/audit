"""Appreciations du controle (LOT C) : CONCEPTION, MISE EN OEUVRE, FONCTIONNEMENT.

Trois dimensions INDEPENDANTES : aucun champ, aucun statut d'une dimension ne se deduit d'une autre, et aucun resultat n'est un score
calcule (les criteres ne sont jamais comptes pour fixer une adequation). Les resultats sont des appreciations professionnelles
motivees. Un controle peut faire l'objet de plusieurs appreciations (periodes, perimetres). Un changement de version du controle ou
d'une source signale l'appreciation comme obsolete sans jamais la modifier."""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import evid
from app.control import qci_sources as qs
from app.control import registry as rg
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl, IcQciAnswer, IcQciItem
from app.persistence.knowledge_models import KnActor, KnProcedure, KnProcess
from app.persistence.lotc_models import IcAssessment, IcTest
from app.persistence.models import AuditEngagement
from app.planning import common as cm

LIBRARY_VERSION = "lotc-0.1"
LIBRARY_NOTE = (
    "Critères PROPOSÉS par FinPilot, configurables : ils ne constituent pas une grille normative validée. Le nombre de critères satisfaits "
    "ne détermine jamais l'adéquation : l'appréciation est un jugement professionnel motivé de l'auditeur."
)
DESIGN_CRITERIA = {
    "risk_adequacy": "Adéquation entre le contrôle et le risque",
    "responsibilities": "Clarté des responsabilités",
    "frequency": "Fréquence du contrôle",
    "timing": "Moment d'exécution",
    "authority": "Compétence ou autorité du responsable",
    "precision": "Précision du contrôle",
    "information": "Disponibilité des informations nécessaires",
    "evidence_retention": "Conservation d'une preuve d'exécution",
    "exception_handling": "Traitement des exceptions",
    "it_dependency": "Dépendance à un système informatique",
    "complementary_controls": "Existence de contrôles complémentaires",
    "objective_coverage": "Capacité du contrôle à couvrir l'objectif identifié",
}
CRITERION_STATES = {
    "not_examined": "Non examiné",
    "met": "Satisfait",
    "partial": "Partiellement satisfait",
    "not_met": "Non satisfait",
    "excluded": "Exclu (justifié)",
}
RESULTS = {
    "design": {"not_assessed": "Non évaluée", "adequate": "Adéquate", "partial": "Partiellement adéquate", "inadequate": "Inadéquate", "inconclusive": "Non concluante"},
    "implementation": {"not_verified": "Non vérifiée", "established": "Mise en œuvre constatée", "partial": "Mise en œuvre partiellement constatée", "not_established": "Mise en œuvre non constatée", "inconclusive": "Non concluante"},
    "functioning": {"not_assessed": "Non évalué", "effective_on_scope": "Efficace sur le périmètre testé", "deficient_on_scope": "Déficient sur le périmètre testé", "inconclusive": "Non concluant"},
}  # fmt: skip
INITIAL = {"design": "not_assessed", "implementation": "not_verified", "functioning": "not_assessed"}
POSITIVE = {
    "design": {"adequate", "partial", "inadequate"},
    "implementation": {"established", "partial", "not_established"},
    "functioning": {"effective_on_scope", "deficient_on_scope"},
}
METHODS = {
    "interview": "Entretien", "observation": "Observation", "document_inspection": "Inspection documentaire", "operation_review": "Revue d'une opération",
    "walkthrough": "Cheminement d'une transaction (walkthrough)", "it_inspection": "Inspection d'un paramétrage informatique", "other": "Autre méthode motivée",
}  # fmt: skip
REVIEW_STATES = {
    "draft": "Brouillon",
    "in_review": "En revue",
    "reviewed": "Revu",
    "to_review": "À revoir après modification",
}
EDITABLE = [
    "title", "scope", "period_from", "period_to", "risk_ids", "objective_ids", "assertions", "process_ids", "expected", "observed", "criteria", "methods", "verified_on", "people", "operations",
    "documents", "systems", "deviations", "limits", "info_examined", "evidence_ids", "test_ids", "walkthrough_ids", "result", "conclusion",
]  # fmt: skip
INDEPENDENCE_NOTE = (
    "Conception, mise en œuvre et fonctionnement sont trois appréciations indépendantes : aucune ne se déduit d'une autre, et aucune "
    "n'est un score calculé."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def _d(v: Any, what: str) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v))
    except ValueError as exc:
        raise ValidationFailure(f"{what} : date invalide (AAAA-MM-JJ).") from exc


def _a(session: Session, e: AuditEngagement, aid: str) -> IcAssessment:
    a: IcAssessment = cm.get_row(session, IcAssessment, aid, e, "Appréciation")
    if a.removed_at is not None:
        raise ValidationFailure("Appréciation retirée.")
    return a


def library() -> dict[str, Any]:
    return {
        "version": LIBRARY_VERSION, "note": LIBRARY_NOTE, "criteria": [{"key": k, "label": v} for k, v in DESIGN_CRITERIA.items()], "criterion_states": CRITERION_STATES,
        "results": RESULTS, "methods": METHODS, "independence_note": INDEPENDENCE_NOTE, "review_states": REVIEW_STATES,
    }  # fmt: skip


def _default_criteria() -> list[dict[str, Any]]:
    return [
        {
            "key": k,
            "label": v,
            "origin": "proposed",
            "status": "not_examined",
            "justification": None,
            "comment": None,
        }
        for k, v in DESIGN_CRITERIA.items()
    ]


def _check_criteria(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise ValidationFailure("Critères : liste attendue.")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for c in raw:
        if not isinstance(c, dict) or not str(c.get("label") or "").strip():
            raise ValidationFailure("Critère : intitulé obligatoire.")
        key = str(c.get("key") or "").strip() or f"custom_{len(out) + 1}"
        if key in seen:
            raise ValidationFailure("Critère en double : " + key + ".")
        seen.add(key)
        st = c.get("status", "not_examined")
        if st not in CRITERION_STATES:
            raise ValidationFailure("État de critère inconnu.")
        origin = "proposed" if key in DESIGN_CRITERIA else "custom"
        if st == "excluded" or (origin == "custom"):
            cm.clean(
                c.get("justification") if st == "excluded" else c.get("label"),
                "Justification de l'exclusion" if st == "excluded" else "Critère",
                5,
            )
        out.append(
            {
                "key": key,
                "label": str(c["label"]).strip(),
                "origin": origin,
                "status": st,
                "justification": c.get("justification"),
                "comment": c.get("comment"),
            }
        )
    return out


def _check_refs(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    out = dict(f)
    for k, model_check in (
        ("risk_ids", "risk"),
        ("objective_ids", "objective"),
        ("process_ids", "process"),
        ("evidence_ids", "evidence"),
        ("test_ids", "test"),
        ("walkthrough_ids", "walkthrough"),
    ):
        if k in out:
            ids = out[k] or []
            if not isinstance(ids, list) or any(not isinstance(i, str) for i in ids):
                raise ValidationFailure(f"{k} : liste d'identifiants attendue.")
            from app.persistence.control_models import IcObjective
            from app.persistence.knowledge_models import KnEvidence
            from app.persistence.lotc_models import IcWalkthrough
            from app.persistence.planning_models import PlanRisk

            model: Any = {
                "risk": PlanRisk,
                "objective": IcObjective,
                "process": KnProcess,
                "evidence": KnEvidence,
                "test": IcTest,
                "walkthrough": IcWalkthrough,
            }[model_check]
            for i in ids:
                r = session.get(model, i)
                if r is None or r.engagement_id != e.id or getattr(r, "removed_at", None) is not None:
                    raise ValidationFailure(f"{k} : élément introuvable dans cette mission.")
            out[k] = list(dict.fromkeys(ids))
    for k in ("people", "operations", "documents", "systems", "deviations"):
        if k in out:
            out[k] = [str(x).strip() for x in (out[k] or []) if str(x).strip()]
    for k in ("period_from", "period_to", "verified_on"):
        if k in out:
            out[k] = _d(out[k], k)
    if out.get("period_from") and out.get("period_to") and out["period_to"] < out["period_from"]:
        raise ValidationFailure("La fin de période précède le début.")
    if "methods" in out:
        bad = [m for m in out["methods"] or [] if m not in METHODS]
        if bad:
            raise ValidationFailure("Méthode inconnue : " + ", ".join(bad) + ".")
    if "criteria" in out:
        out["criteria"] = _check_criteria(out["criteria"])
    if "assertions" in out:
        from app.planning import library as lib

        if bad := [x for x in out["assertions"] or [] if x not in lib.ASSERTIONS]:
            raise ValidationFailure("Assertion inconnue : " + ", ".join(bad) + ".")
    return out


# ------------------------------------------------------------------ regles de conclusion (jamais deduites)
def _check_result(
    session: Session, e: AuditEngagement, kind: str, state: dict[str, Any], sources: list[dict[str, Any]]
) -> None:
    res = state["result"]
    if res not in RESULTS[kind]:
        raise ValidationFailure("Résultat inconnu pour ce type d'appréciation.")
    if res == INITIAL[kind]:
        return
    concl = (state.get("conclusion") or "").strip()
    if res == "inconclusive":
        cm.clean(concl, "Motif du caractère non concluant", 10)
        return
    if len(concl) < 20:
        raise ValidationFailure(
            "Conclusion motivée obligatoire (20 caractères au moins) : l'appréciation est un jugement professionnel, pas un calcul."
        )
    if kind == "design":
        if not any(c["status"] not in {"not_examined"} for c in state["criteria"]):
            raise ValidationFailure(
                "Aucun critère examiné : une appréciation de conception ne peut pas être conclue."
            )
        if not (sources or state.get("evidence_ids") or (state.get("info_examined") or "").strip()):
            raise ValidationFailure(
                "Une appréciation de conception cite les informations examinées, des sources ou des preuves."
            )
    elif kind == "implementation":
        meths = set(state.get("methods") or [])
        if not state.get("verified_on"):
            raise ValidationFailure("Date de vérification obligatoire.")
        if not (state.get("observed") or "").strip():
            raise ValidationFailure("Le contrôle effectivement constaté doit être décrit.")
        if res in {"established", "partial"}:
            if not (meths - {"interview"}):
                raise ValidationFailure(
                    "Une déclaration seule ne suffit pas à constater la mise en œuvre : ajoutez une observation, une inspection, une revue d'opération ou un cheminement."
                )
            if not (
                state.get("evidence_ids")
                or state.get("documents")
                or state.get("operations")
                or state.get("walkthrough_ids")
            ):
                raise ValidationFailure(
                    "Mise en œuvre constatée : référencez une preuve, un document, une opération examinée ou un cheminement."
                )
        if "other" in meths and not (state.get("limits") or state.get("observed")):
            raise ValidationFailure("Autre méthode : motivation obligatoire.")
    else:
        tests = [session.get(IcTest, t) for t in state.get("test_ids") or []]
        if not tests:
            raise ValidationFailure(
                "Une appréciation du fonctionnement s'appuie sur au moins un test de conformité du contrôle."
            )
        if any(t is None or t.control_id != state["control_id"] for t in tests):
            raise ValidationFailure("Test étranger au contrôle apprécié.")
        concluded = [t for t in tests if t and t.conclusion != "not_concluded"]
        if not concluded:
            raise ValidationFailure(
                "Aucun test concluant ne fonde l'appréciation : un test non exécuté ou non conclu ne soutient pas de conclusion."
            )
        if res == "effective_on_scope" and not any(t.conclusion == "effective" for t in concluded):
            raise ValidationFailure(
                "Aucun test concluant « efficace sur le périmètre testé » : appréciation positive refusée."
            )
        if (
            res == "effective_on_scope"
            and any(t.conclusion in {"deficient", "inconclusive"} for t in concluded)
            and not (state.get("limits") or "").strip()
        ):
            raise ValidationFailure(
                "Des tests déficients ou non concluants existent : documentez-les dans les limites avant une appréciation positive."
            )
        if res == "deficient_on_scope" and not any(t.conclusion == "deficient" for t in concluded):
            raise ValidationFailure("Aucun test déficient ne fonde l'appréciation « déficient ».")


def _state(a: IcAssessment | None, kind: str, control: IcControl, f: dict[str, Any]) -> dict[str, Any]:
    keys = EDITABLE
    st: dict[str, Any] = {k: getattr(a, k) for k in keys} if a else {k: None for k in keys}
    st.update({"control_id": control.id, "kind": kind})
    if a is None:
        st.update({"result": INITIAL[kind], "criteria": _default_criteria() if kind == "design" else [], "methods": [], "risk_ids": list(control.risk_ids), "objective_ids": list(control.objective_ids),
                   "process_ids": list(control.process_ids), "evidence_ids": [], "test_ids": [], "walkthrough_ids": [], "people": [], "operations": [], "documents": [], "systems": [], "deviations": []})  # fmt: skip
    st.update(f)
    return st


def _snapshot(a: IcAssessment) -> dict[str, Any]:
    return {
        k: (_iso(getattr(a, k)) if isinstance(getattr(a, k), date) else getattr(a, k))
        for k in [*EDITABLE, "control_version", "source_refs", "review_state"]
    }


def create(
    session: Session, e: AuditEngagement, author: str, kind: str, control_id: str, **f: Any
) -> IcAssessment:
    svc.ensure_open(e)
    if kind not in RESULTS:
        raise ValidationFailure("Type d'appréciation inconnu (conception, mise en œuvre, fonctionnement).")
    control = rg.get_control(session, e, control_id)
    sources_in = f.pop("sources", None)
    c = _check_refs(session, e, {k: v for k, v in f.items() if k in EDITABLE})
    sources = qs_resolve_all(session, e, sources_in)
    st = _state(None, kind, control, c)
    st["period_from"] = st.get("period_from") or e.date_from
    st["period_to"] = st.get("period_to") or e.date_to
    _check_result(session, e, kind, st, sources)
    a = IcAssessment(
        engagement_id=e.id,
        kind=kind,
        control_id=control.id,
        control_version=control.version,
        created_by=author,
        history=[],
        source_refs=sources,
        **{k: st[k] for k in EDITABLE},
    )
    session.add(a)
    session.flush()
    cm.record(
        session,
        e,
        "ic_assessment",
        a.id,
        "create",
        None,
        {"kind": kind, "control": control.title, "result": a.result},
        author,
    )
    session.commit()
    return a


def qs_resolve_all(session: Session, e: AuditEngagement, refs: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if refs is None:
        return out
    if not isinstance(refs, list):
        raise ValidationFailure("Sources : liste attendue.")
    for r in refs:
        if not isinstance(r, dict) or not r.get("kind") or not r.get("id"):
            raise ValidationFailure("Source : type et identifiant obligatoires.")
        cur = qs.resolve(session, e, str(r["kind"]), str(r["id"]), str(r.get("ref") or ""))
        if cur is None:
            raise ValidationFailure(f"Source introuvable dans cette mission ({r.get('kind')}).")
        if not any(x["kind"] == cur["kind"] and x["id"] == cur["id"] and x["ref"] == cur["ref"] for x in out):
            out.append(cur)
    return out


def update(
    session: Session, e: AuditEngagement, aid: str, author: str, reason: str | None = None, **f: Any
) -> IcAssessment:
    """Modification historisee : l'etat precedent est conserve ; une appreciation revue repasse « a revoir »."""
    svc.ensure_open(e)
    a = _a(session, e, aid)
    control = rg.get_control(session, e, a.control_id)
    sources_in = f.pop("sources", None)
    c = _check_refs(session, e, {k: v for k, v in f.items() if k in EDITABLE})
    sources = qs_resolve_all(session, e, sources_in) if sources_in is not None else list(a.source_refs)
    st = _state(a, a.kind, control, c)
    _check_result(session, e, a.kind, st, sources)
    changes = {k: {"old": getattr(a, k), "new": st[k]} for k in EDITABLE if st[k] != getattr(a, k)}
    if sources != a.source_refs:
        changes["source_refs"] = {"old": a.source_refs, "new": sources}
    if not changes:
        return a
    a.history = [
        *a.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "version": a.version,
            "reason": reason,
            "previous": _snapshot(a),
        },
    ]
    for k in EDITABLE:
        setattr(a, k, st[k])
    a.source_refs = sources
    a.version += 1
    if a.review_state in {"reviewed", "in_review"}:
        a.review_state = "to_review"
    cm.record(
        session,
        e,
        "ic_assessment",
        a.id,
        "update",
        {k: str(v["old"])[:80] for k, v in changes.items()},
        {"result": a.result, "version": a.version},
        author,
        justification=reason,
    )
    session.commit()
    return a


def stale_reasons(session: Session, e: AuditEngagement, a: IcAssessment) -> dict[str, Any]:
    control = session.get(IcControl, a.control_id)
    out: dict[str, Any] = {
        "control_version_changed": False,
        "alerts": [],
        "control_removed": control is None or control.removed_at is not None,
    }
    if control is not None and control.version != a.control_version:
        out["control_version_changed"] = True
        out["current_control_version"] = control.version
    out["alerts"] = qs.source_alerts(session, e, a.source_refs or [])
    out["evidence_reasons"] = evid.stale_reasons_for(session, e, "assessment", a.id)  # version de preuve fixee ≠ version courante (reexamen explicite requis)
    out["stale"] = bool(out["control_version_changed"] or out["alerts"] or out["control_removed"] or out["evidence_reasons"])
    return out


def out(session: Session, e: AuditEngagement, a: IcAssessment) -> dict[str, Any]:
    st = stale_reasons(session, e, a)
    eff = "to_review" if st["stale"] and a.review_state in {"reviewed", "in_review"} else a.review_state
    control = session.get(IcControl, a.control_id)
    return {
        "id": a.id, "kind": a.kind, "control_id": a.control_id, "control_title": control.title if control else None, "control_version": a.control_version, "title": a.title, "scope": a.scope,
        "period_from": _iso(a.period_from), "period_to": _iso(a.period_to), "risk_ids": a.risk_ids, "objective_ids": a.objective_ids, "assertions": a.assertions, "process_ids": a.process_ids,
        "expected": a.expected, "observed": a.observed, "criteria": a.criteria, "methods": a.methods, "method_labels": [METHODS.get(m, m) for m in a.methods or []],
        "verified_on": _iso(a.verified_on), "people": a.people, "operations": a.operations, "documents": a.documents, "systems": a.systems, "deviations": a.deviations, "limits": a.limits,
        "info_examined": a.info_examined, "source_refs": a.source_refs, "evidence_ids": a.evidence_ids, "contradiction_refs": a.contradiction_refs, "test_ids": a.test_ids,
        "walkthrough_ids": a.walkthrough_ids, "result": a.result, "result_label": RESULTS[a.kind].get(a.result, a.result), "conclusion": a.conclusion, "review_state": a.review_state,
        "effective_review_state": eff, "effective_review_label": REVIEW_STATES.get(eff, eff), "review_by": a.review_by, "review_note": a.review_note, "version": a.version, "history": a.history,
        "stale": st, "created_by": a.created_by, "created_at": _iso(a.created_at), "independence_note": INDEPENDENCE_NOTE,
    }  # fmt: skip


def listing(
    session: Session, e: AuditEngagement, control_id: str | None = None, kind: str | None = None
) -> list[dict[str, Any]]:
    q = (
        select(IcAssessment)
        .where(IcAssessment.engagement_id == e.id, IcAssessment.removed_at.is_(None), IcAssessment.kind.in_(list(RESULTS)))
        .order_by(IcAssessment.created_at)
    )
    return [
        out(session, e, a)
        for a in session.scalars(q)
        if (not control_id or a.control_id == control_id) and (not kind or a.kind == kind)
    ]


def reconfirm(
    session: Session, e: AuditEngagement, aid: str, author: str, justification: str | None
) -> IcAssessment:
    """Reconfirmation motivee apres changement de source ou de version du controle : contenu maintenu, references actualisees,
    ancien etat conserve ; nouvelle revue requise. Refusee si une source est supprimee."""
    svc.ensure_open(e)
    a = _a(session, e, aid)
    just = cm.clean(justification, "Justification de la reconfirmation", 10)
    st = stale_reasons(session, e, a)
    if not st["stale"]:
        raise ConflictError("Aucun changement à prendre en compte.")
    if any(x["state"] == "deleted" for x in st["alerts"]) or st["control_removed"]:
        raise ConflictError(
            "Une source ou le contrôle est supprimé : modifiez l'appréciation au lieu de la reconfirmer."
        )
    control = rg.get_control(session, e, a.control_id)
    refreshed = [
        qs.resolve(session, e, str(r["kind"]), str(r["id"]), str(r.get("ref") or "")) or r
        for r in a.source_refs
    ]
    a.history = [
        *a.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "version": a.version,
            "action": "reconfirm",
            "justification": just,
            "previous": _snapshot(a),
            "stale": st,
        },
    ]
    a.source_refs, a.control_version = refreshed, control.version
    a.version += 1
    if a.review_state in {"reviewed", "to_review"}:
        a.review_state = "in_review"
    cm.record(
        session,
        e,
        "ic_assessment",
        a.id,
        "reconfirm",
        None,
        {"control_version": control.version},
        author,
        justification=just,
    )
    evid.acknowledge_reconfirmation(session, e, "assessment", a.id, author, just)
    session.commit()
    return a


def review(
    session: Session, e: AuditEngagement, aid: str, author: str, state: str, note: str | None
) -> IcAssessment:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    if state not in {"draft", "in_review", "reviewed"}:
        raise ValidationFailure("État de revue inconnu.")
    if state == "reviewed":
        if a.result in {INITIAL[a.kind]}:
            raise ConflictError("Une appréciation non conclue ne peut pas être marquée revue.")
        if stale_reasons(session, e, a)["stale"]:
            raise ConflictError(
                "Revue refusée : une source ou la version du contrôle a changé ; reconfirmez l'appréciation d'abord."
            )
    old = a.review_state
    a.review_state, a.review_by, a.review_note = state, author, note
    a.history = [
        *a.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "action": "review",
            "from": old,
            "to": state,
            "note": note,
        },
    ]
    cm.record(
        session,
        e,
        "ic_assessment",
        a.id,
        "review",
        {"review_state": old},
        {"review_state": state},
        author,
        justification=note,
    )
    session.commit()
    return a


def remove(session: Session, e: AuditEngagement, aid: str, author: str) -> None:
    svc.ensure_open(e)
    a = _a(session, e, aid)
    a.removed_at = cm.now()
    cm.record(session, e, "ic_assessment", a.id, "remove", {"kind": a.kind}, None, author)
    session.commit()


# ------------------------------------------------------------------ contexte (aucune ressaisie)
def context(session: Session, e: AuditEngagement, control_id: str) -> dict[str, Any]:
    """Tout ce qui est deja connu du controle : origines, risques, objectifs, procedures, activites, responsabilites, reponses du
    QCI, observations, preuves, contradictions, sources obsoletes, appreciations et tests existants."""
    c = rg.get_control(session, e, control_id)
    co = rg.control_out(session, e, c)
    from app.persistence.control_models import IcObjective
    from app.persistence.planning_models import PlanRisk

    risks = [
        {
            "id": r.id,
            "title": r.title,
            "cycle_key": r.cycle_key,
            "inherent_level": r.inherent_level,
            "control_level": r.control_level,
        }
        for rid in c.risk_ids
        if (r := session.get(PlanRisk, rid)) is not None
    ]
    objs = [
        {"id": o.id, "title": o.title}
        for oid in c.objective_ids
        if (o := session.get(IcObjective, oid)) is not None
    ]
    procs, acts, resp_ = [], [], []
    for o in co["origins"]:
        ctx = o.get("context") or {}
        if (
            o["kind"] == "procedure_step"
            and (p := session.get(KnProcedure, ctx.get("procedure_id") or "")) is not None
        ):
            procs.append(
                {
                    "id": p.id,
                    "title": p.title,
                    "version": p.version,
                    "status": p.status,
                    "step": ctx.get("activity"),
                }
            )
    for ref in c.activity_refs or []:
        pc = session.get(KnProcess, ref.get("process_id") or "")
        n = next((x for x in (pc.nodes if pc else []) if x.get("id") == ref.get("node_id")), None)
        if pc and n:
            acts.append(
                {
                    "process_id": pc.id,
                    "process": pc.title,
                    "process_version": pc.version,
                    "node_id": n.get("id"),
                    "label": n.get("label"),
                    "documents_out": n.get("documents_out") or [],
                    "controls": n.get("controls") or [],
                }
            )
    for aid_ in c.actor_ids or []:
        ac = session.get(KnActor, aid_)
        if ac:
            resp_.append(
                {"id": ac.id, "name": ac.name, "kind": ac.kind, "responsibilities": ac.responsibilities}
            )
    answers: list[dict[str, Any]] = []
    for ans in session.scalars(
        select(IcQciAnswer).where(IcQciAnswer.engagement_id == e.id, IcQciAnswer.removed_at.is_(None))
    ):
        if c.id in (ans.control_ids or []):
            it = session.get(IcQciItem, ans.item_id)
            alerts = qs.source_alerts(session, e, ans.source_refs or [])
            answers.append({"answer_id": ans.id, "item_code": it.code if it else None, "question": it.question if it else None, "value": ans.value, "basis": ans.basis, "observation": ans.observation, "contradictions": ans.contradiction_refs, "alerts": alerts,
                            "source_ref": qs.resolve(session, e, "qci_answer", ans.id)})  # fmt: skip
    contradictions = [
        {"from": f"QCI {a_['item_code']}", "refs": a_["contradictions"]}
        for a_ in answers
        if a_["contradictions"]
    ]
    contradictions += [
        {"from": "origine du contrôle", "text": o["text"], "state": o["source_state"]}
        for o in co["origins"]
        if o["source_state"] in {"modified", "deleted", "replaced"}
    ]
    return {
        "control": co, "risks": risks, "objectives": objs, "procedures": procs, "activities": acts, "responsibilities": resp_, "qci_answers": answers, "evidence_ids": c.evidence_ids, "contradictions": contradictions,
        "obsolete_sources": co["source_alerts"] + [x for a_ in answers for x in a_["alerts"]], "assessments": listing(session, e, control_id), "note": "Informations déjà saisies aux étapes II et III : aucune ressaisie.",
    }  # fmt: skip
