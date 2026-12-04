"""Fusion et séparation de risques, comparaison avant/après de l'analyse préliminaire.

Règles de prudence (jugement du professionnel, jamais automatique) :
- une fusion exige une JUSTIFICATION et une BASE COMMUNE (assertion, compte ou test/signal partagé) : deux risques ne
  sont jamais fusionnés au seul motif qu'ils concernent le même cycle ;
- les risques sources ne sont pas supprimés : ils passent à « rejeté » avec une filiation (`lineage`), preuves et
  historique intacts ; le risque résultant est « proposé » (à réévaluer) et reprend le niveau le plus élevé ;
- une séparation répartit TOUTES les preuves entre les parties ; les travaux liés sont réassociés explicitement, ou
  rattachés à toutes les parties à défaut (prudence : aucune réponse n'est perdue).
La comparaison ne modifie JAMAIS une évaluation professionnelle : elle désigne ce qui est à réexaminer.
"""

from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailure
from app.persistence.models import AuditEngagement
from app.persistence.planning_models import PlanRisk, PlanTask
from app.planning import common as cm
from app.planning import library as lib
from app.planning import risks as rk

_RANK = {"not_assessed": 0, "low": 1, "moderate": 2, "high": 3}


def _active(session: Session, e: AuditEngagement, ids: list[str]) -> list[PlanRisk]:
    out: list[PlanRisk] = []
    for rid in dict.fromkeys(ids):
        r: PlanRisk = cm.get_row(session, PlanRisk, rid, e, "Risque")
        if r.status == "rejected":
            raise ValidationFailure(f"Risque déjà rejeté, fusionné ou séparé : {r.title}.")
        out.append(r)
    return out


def _signals(r: PlanRisk) -> set[str]:
    return {str(x.get("id")) for x in (r.evidence or []) if x.get("id")}


def common_basis(risks: list[PlanRisk]) -> dict[str, list[str]]:
    """Ce que partagent TOUS les risques : assertions, comptes, signaux/preuves, catégorie."""
    first = risks[0]
    basis = {
        "assertions": sorted(set(first.assertions or []).intersection(*[set(r.assertions or []) for r in risks[1:]])),
        "accounts": sorted(set(first.accounts or []).intersection(*[set(r.accounts or []) for r in risks[1:]])),
        "signals": sorted(_signals(first).intersection(*[_signals(r) for r in risks[1:]])),
        "category": [first.category] if all(r.category == first.category for r in risks) and first.category != "other" else [],
    }
    return {k: v for k, v in basis.items() if v}


def merge(
    session: Session, e: AuditEngagement, ids: list[str], title: str, justification: str, author: str
) -> PlanRisk:
    h = cm.ensure_editable(session, e)
    cm.clean(author, "Auteur")
    why = cm.clean(justification, "Justification", 10)
    risks = _active(session, e, ids)
    if len(risks) < 2:
        raise ValidationFailure("Une fusion exige au moins deux risques distincts.")
    if len({r.cycle_key for r in risks}) > 1:
        raise ValidationFailure("Des risques de cycles différents ne se fusionnent pas : séparez les périmètres d'abord.")
    basis = common_basis(risks)
    if not basis:
        raise ValidationFailure(
            "Fusion refusée : ces risques ne partagent ni assertion, ni compte, ni signal, ni catégorie. "
            "Le seul cycle commun ne justifie pas une fusion."
        )
    level = max((r.inherent_level for r in risks), key=lambda v: _RANK.get(v, 0))
    ev: list[dict[str, Any]] = []
    seen: set[str] = set()
    for r in risks:
        for x in r.evidence or []:
            k = str(x.get("id")) + "|" + str(x.get("title"))
            if k not in seen:
                seen.add(k)
                ev.append(x)
    merged = PlanRisk(
        engagement_id=e.id,
        cycle_key=risks[0].cycle_key,
        title=cm.clean(title, "Titre"),
        description="Risque issu de la fusion de : " + " ; ".join(r.title for r in risks) + ".",
        category=risks[0].category if basis.get("category") else "other",
        accounts=sorted({a for r in risks for a in (r.accounts or [])}),
        assertions=sorted({a for r in risks for a in (r.assertions or [])}),
        objective_ids=sorted({o for r in risks for o in (r.objective_ids or [])}),
        factors=sorted({f for r in risks for f in (r.factors or [])}),
        origin="manual",
        evidence=ev,
        fact=" / ".join(x for x in (r.fact for r in risks) if x) or None,
        hypothesis=" / ".join(x for x in (r.hypothesis for r in risks) if x) or None,
        inherent_level=level,
        control_level="not_assessed",
        detection_level="not_assessed",
        rationale=f"Fusion justifiée par l'auditeur : {why} (niveau inhérent = le plus élevé des sources ; à réévaluer).",
        missing_info=sorted({m for r in risks for m in (r.missing_info or [])}),
        status="proposed",
        response=" / ".join(x for x in (r.response for r in risks) if x) or None,
        data_version_id=cm.current_version_id(session, e),
        lineage={"merged_from": [r.id for r in risks], "basis": basis},
        created_by=author,
    )
    session.add(merged)
    session.flush()
    src_ids = {r.id for r in risks}
    for r in risks:
        r.lineage = {**(r.lineage or {}), "merged_into": merged.id}
        r.status = "rejected"
    for t in session.scalars(select(PlanTask).where(PlanTask.engagement_id == e.id)):
        if src_ids & set(t.risk_ids or []):
            t.risk_ids = sorted((set(t.risk_ids) - src_ids) | {merged.id})  # travaux réassociés, rien n'est perdu
    cm.touch_status(h)
    cm.record(
        session, e, "risk", merged.id, "merge", {"sources": sorted(src_ids)}, {"id": merged.id, "basis": basis}, author,
        justification=why,
    )
    session.commit()
    return merged


def split(
    session: Session, e: AuditEngagement, rid: str, parts: list[dict[str, Any]], justification: str, author: str
) -> list[PlanRisk]:
    """parts : [{title, assertions, accounts, evidence_indexes: [i], task_ids?: [id]}]. Chaque preuve est affectée à
    exactement une partie ; les travaux non répartis sont rattachés à toutes les parties."""
    h = cm.ensure_editable(session, e)
    cm.clean(author, "Auteur")
    why = cm.clean(justification, "Justification", 10)
    src = _active(session, e, [rid])[0]
    if len(parts) < 2:
        raise ValidationFailure("Une séparation exige au moins deux parties.")
    ev = list(src.evidence or [])
    used = [i for p in parts for i in p.get("evidence_indexes", [])]
    if sorted(used) != list(range(len(ev))):
        raise ValidationFailure("Chaque preuve du risque doit être affectée à exactement une partie.")
    tasks = [t for t in session.scalars(select(PlanTask).where(PlanTask.engagement_id == e.id)) if src.id in (t.risk_ids or [])]
    chosen = {tid for p in parts for tid in p.get("task_ids", [])}
    unknown = chosen - {t.id for t in tasks}
    if unknown:
        raise ValidationFailure("Travail non lié à ce risque : " + ", ".join(sorted(unknown)))
    created: list[PlanRisk] = []
    for p in parts:
        bad = [a for a in p.get("assertions", []) if a not in lib.ASSERTIONS]
        if bad:
            raise ValidationFailure("Assertion inconnue : " + ", ".join(bad) + ".")
        accounts = list(p.get("accounts", src.accounts or []))
        n = PlanRisk(
            engagement_id=e.id,
            cycle_key=src.cycle_key,
            title=cm.clean(p.get("title"), "Titre de la partie"),
            description=f"Issu de la séparation de : {src.title}.",
            category=src.category,
            accounts=accounts,
            assertions=list(p.get("assertions") or src.assertions or []),
            objective_ids=list(src.objective_ids or []),
            factors=list(src.factors or []),
            origin="manual",
            evidence=[ev[i] for i in p.get("evidence_indexes", [])],
            fact=src.fact,
            hypothesis=src.hypothesis,
            inherent_level=src.inherent_level,
            control_level="not_assessed",
            detection_level="not_assessed",
            rationale=f"Séparation justifiée par l'auditeur : {why} (niveau inhérent hérité du risque d'origine, à réévaluer).",
            missing_info=list(src.missing_info or []),
            status="proposed",
            response=src.response,
            data_version_id=src.data_version_id,
            lineage={"split_from": src.id},
            created_by=author,
        )
        session.add(n)
        created.append(n)
    session.flush()
    src.lineage = {**(src.lineage or {}), "split_into": [n.id for n in created]}
    src.status = "rejected"
    for t in tasks:
        owners = [n for n, p in zip(created, parts, strict=True) if t.id in p.get("task_ids", [])]
        targets = owners or created  # non réparti : toutes les parties (aucune réponse perdue)
        t.risk_ids = sorted((set(t.risk_ids) - {src.id}) | {n.id for n in targets})
    cm.touch_status(h)
    cm.record(session, e, "risk", src.id, "split", None, {"into": [n.id for n in created]}, author, justification=why)
    session.commit()
    return created


# ---------- comparaison avant / après ----------

_WATCH = ("closing_n", "closing_n1", "delta", "pct", "exception_rate_pct", "exceptions", "amount", "population")


def _same(a: Any, b: Any) -> bool:
    """Égalité numérique (« 825 » = « 825.0000 ») : une différence de format n'est pas une variation."""
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except (InvalidOperation, ValueError):
        return bool(a == b)


def _sig_index(res: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    return {s["id"]: s for s in (res or {}).get("signals", [])}


def compare(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Compare la dernière analyse enregistrée à la précédente : nouveaux signaux, signaux disparus, signaux modifiés,
    risques et travaux à réexaminer. Lecture seule : aucune évaluation validée n'est modifiée."""
    h = cm.header(session, e)
    st = h.settings or {}
    cur, prev = st.get("prelim"), st.get("prelim_previous")
    if not cur or not prev:
        return {"available": False, "reason": "Moins de deux analyses enregistrées : rien à comparer."}
    a, b = _sig_index(prev["result"]), _sig_index(cur["result"])
    new = [b[i] for i in b if i not in a]
    gone = [a[i] for i in a if i not in b]
    changed: list[dict[str, Any]] = []
    for i in a.keys() & b.keys():
        fa, fb = a[i].get("facts", {}), b[i].get("facts", {})
        diffs = {k: {"old": fa.get(k), "new": fb.get(k)} for k in _WATCH if not _same(fa.get(k), fb.get(k))}
        if diffs or a[i].get("level") != b[i].get("level"):
            changed.append({"id": i, "title": b[i]["title"], "cycle": b[i].get("cycle"), "changes": diffs,
                            "level": {"old": a[i].get("level"), "new": b[i].get("level")}})
    touched = {s["id"] for s in gone} | {c["id"] for c in changed}
    risks = [r for r in rk.risks(session, e) if r.status != "rejected" and (_signals(r) & touched)]
    risk_ids = {r.id for r in risks}
    tasks = [t for t in session.scalars(select(PlanTask).where(PlanTask.engagement_id == e.id))
             if t.status != "cancelled" and risk_ids & set(t.risk_ids or [])]
    th_a, th_b = prev["result"].get("thresholds"), cur["result"].get("thresholds")
    return {
        "available": True,
        "previous": {"ran_at": prev["ran_at"], "data_version_id": prev["data_version_id"]},
        "current": {"ran_at": cur["ran_at"], "data_version_id": cur["data_version_id"]},
        "causes": {
            "data_changed": prev["data_version_id"] != cur["data_version_id"],
            "thresholds_changed": th_a != th_b,
            "thresholds": {"old": th_a, "new": th_b},
            "mapping_changed": prev.get("mapping_sig") != cur.get("mapping_sig"),
        },
        "new": [{"id": s["id"], "title": s["title"], "cycle": s.get("cycle"), "level": s.get("level")} for s in new],
        "disappeared": [{"id": s["id"], "title": s["title"], "cycle": s.get("cycle")} for s in gone],
        "changed": changed,
        "risks_to_review": [{"id": r.id, "title": r.title, "status": r.status, "assessed_by": r.assessed_by} for r in risks],
        "tasks_to_review": [{"id": t.id, "title": t.title, "status": t.status} for t in tasks],
        "note": "Comparaison indicative : aucune évaluation validée n'est modifiée ; les risques et travaux listés sont à "
        "réexaminer par le professionnel.",
    }
