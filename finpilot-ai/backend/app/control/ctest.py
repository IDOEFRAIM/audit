"""Tests de conformite d'un controle (LOT C) : plan versionne, attributs, echantillon, resultats par element et attribut, regles
deterministes, exceptions, statistiques descriptives, couverture temporelle, conclusion, instantane figé, programme de travail.

Source de verite des travaux : `ic_result` et `ic_exception`. `AuditWorkpaper` ne conserve qu'un instantane date. Aucun resultat
d'efficacite n'est calcule ; aucun taux n'est un seuil ; aucune table normative de tailles n'est codee."""

import hashlib
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.audit import work
from app.control import (
    authrules,  # LOT D : regles d'attributs specialisees (autorisations)
    evid,
)
from app.control import pop as pp
from app.control import registry as rg
from app.control import sampling as sm
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl, IcObjective
from app.persistence.knowledge_models import KnEvidence, KnProcess
from app.persistence.lotc_models import (
    IcException,
    IcPopulation,
    IcResult,
    IcSample,
    IcTest,
    IcTestAttribute,
)
from app.persistence.models import AuditEngagement, AuditProcedure, AuditWorkpaper
from app.persistence.planning_models import PlanRisk, PlanTask
from app.planning import common as cm
from app.planning import library as lib

WORK_STATES = {
    "planned": "Planifié", "preparing": "En préparation", "running": "En cours", "executed": "Exécuté", "submitted": "Soumis à revue", "to_fix": "À corriger", "reviewed": "Revu", "concluded": "Conclu",
}  # fmt: skip
DECISIONS = {
    "retained": "Retenu pour test",
    "postponed": "Test reporté",
    "dropped": "Test écarté (justifié)",
    "info_needed": "Informations complémentaires demandées",
    "other_approach": "Autre démarche choisie",
}
CHECK_TYPES = {
    "presence": "Présence documentaire", "concordance": "Concordance de valeurs", "date_compare": "Comparaison de dates", "amount_compare": "Comparaison de montants",
    "validation": "Présence d'une validation", "inspection": "Inspection manuelle", "field": "Vérification d'un champ", "other": "Autre critère défini par l'auditeur",
}  # fmt: skip
RESULT_VALUES = {
    "not_tested": "Non testé",
    "conforms": "Conforme au critère",
    "exception": "Exception constatée",
    "na": "Non applicable",
    "cannot_test": "Impossible à tester",
}
ABSENCE = {
    "absent": "Document effectivement absent",
    "not_provided": "Document non communiqué",
    "inaccessible": "Document inaccessible",
    "not_examined": "Information non encore examinée",
}
EXC_DECISIONS = {
    "open": "Exception ouverte",
    "confirmed": "Exception confirmée",
    "explained": "Exception expliquée",
    "dismissed": "Exception écartée (justifiée)",
    "deepen": "Approfondissement nécessaire",
}
CONCLUSIONS = {
    "not_concluded": "Non conclu",
    "effective": "Efficace sur le périmètre testé",
    "deficient": "Déficient sur le périmètre testé",
    "inconclusive": "Non concluant",
}
RULE_TYPES = {
    "presence",
    "equals",
    "amount_match",
    "date_order",
    "numeric_threshold",
    "const_equals",
    "numeric_compare",
} | authrules.TYPES
SIZE_PARAMS = {
    "population",
    "control_frequency",
    "associated_risk",
    "test_objective",
    "tolerable_rate",
    "expected_rate",
    "assurance_level",
}
FROZEN = {"submitted", "reviewed", "concluded"}
TEST_EDITABLE = [
    "title", "objective", "risk_ids", "assertions", "cycle_keys", "process_ids", "scope", "period_from", "period_to", "owner", "population_id", "sampling_unit", "exception_criteria", "expected_evidence",
    "limits", "due_date", "plan_task_id", "intermediate_date", "followup_work", "decision", "decision_note", "method_justification", "size_justification", "size_params",
]  # fmt: skip
ENGINE = "lotc-rules-1"
NOTE = (
    "Les statistiques sont DESCRIPTIVES : elles ne sont jamais présentées comme une estimation de la population entière sans méthode statistique "
    "justifiée, et aucun score d'efficacité ni taux maximal d'exception n'est fixé. L'appréciation appartient à l'auditeur."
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


def _t(session: Session, e: AuditEngagement, tid: str) -> IcTest:
    t: IcTest = cm.get_row(session, IcTest, tid, e, "Test")
    if t.removed_at is not None:
        raise ValidationFailure("Test retiré.")
    return t


def attributes_of(session: Session, e: AuditEngagement, tid: str) -> list[IcTestAttribute]:
    return list(
        session.scalars(
            select(IcTestAttribute)
            .where(
                IcTestAttribute.engagement_id == e.id,
                IcTestAttribute.test_id == tid,
                IcTestAttribute.removed_at.is_(None),
            )
            .order_by(IcTestAttribute.position, IcTestAttribute.created_at)
        )
    )


def active_sample(session: Session, e: AuditEngagement, tid: str) -> IcSample | None:
    return session.scalars(
        select(IcSample)
        .where(
            IcSample.engagement_id == e.id,
            IcSample.test_id == tid,
            IcSample.state == "active",
            IcSample.removed_at.is_(None),
        )
        .order_by(IcSample.created_at.desc())
    ).first()


def results_of(session: Session, e: AuditEngagement, tid: str) -> list[IcResult]:
    return list(
        session.scalars(
            select(IcResult).where(
                IcResult.engagement_id == e.id, IcResult.test_id == tid, IcResult.removed_at.is_(None)
            )
        )
    )


def exceptions_of(session: Session, e: AuditEngagement, tid: str | None = None) -> list[IcException]:
    q = (
        select(IcException)
        .where(IcException.engagement_id == e.id, IcException.removed_at.is_(None))
        .order_by(IcException.created_at)
    )
    return [x for x in session.scalars(q) if not tid or x.test_id == tid]


# ------------------------------------------------------------------ plan de test
def _check_test(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in f.items() if k in TEST_EDITABLE}
    for k in ("period_from", "period_to", "due_date", "intermediate_date"):
        if k in out:
            out[k] = _d(out[k], k)
    if out.get("period_from") and out.get("period_to") and out["period_to"] < out["period_from"]:
        raise ValidationFailure("La fin de période précède le début.")
    if "risk_ids" in out:
        for r in out["risk_ids"] or []:
            row = session.get(PlanRisk, r)
            if row is None or row.engagement_id != e.id:
                raise ValidationFailure("Risque introuvable dans cette mission.")
    if "process_ids" in out:
        for r in out["process_ids"] or []:
            row2 = session.get(KnProcess, r)
            if row2 is None or row2.engagement_id != e.id:
                raise ValidationFailure("Processus introuvable dans cette mission.")
    if out.get("population_id"):
        pop = session.get(IcPopulation, out["population_id"])
        if pop is None or pop.engagement_id != e.id or pop.removed_at is not None:
            raise ValidationFailure("Population introuvable dans cette mission.")
    if out.get("plan_task_id"):
        task = session.get(PlanTask, out["plan_task_id"])
        if task is None or task.engagement_id != e.id:
            raise ValidationFailure("Tâche de planification introuvable dans cette mission.")
    if "cycle_keys" in out and any(c not in {x["key"] for x in lib.CYCLES} for c in out["cycle_keys"] or []):
        raise ValidationFailure("Cycle inconnu.")
    if "assertions" in out and (bad := [x for x in out["assertions"] or [] if x not in lib.ASSERTIONS]):
        raise ValidationFailure("Assertion inconnue : " + ", ".join(bad) + ".")
    if "decision" in out and out["decision"] not in DECISIONS:
        raise ValidationFailure("Décision inconnue.")
    if "size_params" in out:
        sp = out["size_params"] or {}
        if not isinstance(sp, dict) or set(sp) - SIZE_PARAMS:
            raise ValidationFailure(
                "Paramètres de taille : seuls les paramètres documentés par l'auditeur sont admis ("
                + ", ".join(sorted(SIZE_PARAMS))
                + ")."
            )
        for k in ("tolerable_rate", "expected_rate", "assurance_level"):
            if sp.get(k) not in (None, ""):
                try:
                    v = Decimal(str(sp[k]))
                except Exception as exc:
                    raise ValidationFailure(f"{k} : nombre décimal attendu.") from exc
                if not (Decimal(0) <= v <= Decimal(100)):
                    raise ValidationFailure(f"{k} : pourcentage compris entre 0 et 100 attendu.")
        tol, exp = sp.get("tolerable_rate"), sp.get("expected_rate")
        if tol not in (None, "") and exp not in (None, "") and Decimal(str(exp)) > Decimal(str(tol)):
            raise ValidationFailure(
                "Incohérence : le taux d'écart attendu dépasse le taux d'écart tolérable choisi."
            )
    return out


def create(session: Session, e: AuditEngagement, author: str, control_id: str, **f: Any) -> IcTest:
    """Cree un test et sa procedure du programme de travail (`AuditProcedure`, source « control_test »)."""
    svc.ensure_open(e)
    c = rg.get_control(session, e, control_id)
    cf = _check_test(session, e, f)
    if cf.get("decision") == "dropped":
        cm.clean(cf.get("decision_note"), "Justification de l'écartement", 5)
    title = cm.clean(cf.get("title") or f"Test de conformité : {c.title}", "Intitulé", 5)[:300]
    objs = [o for oid in c.objective_ids if (o := session.get(IcObjective, oid)) is not None]
    assertions = cf.get("assertions") or sorted({a for o in objs for a in (o.assertions or [])})
    cycles = cf.get("cycle_keys") if "cycle_keys" in cf else list(c.cycle_keys)
    legacy = {
        "existence": "E",
        "occurrence": "E",
        "completeness": "C",
        "accuracy": "A",
        "valuation": "V",
        "cutoff": "S",
        "rights_obligations": "D",
        "classification": "P",
        "presentation": "P",
    }
    codes = list(
        dict.fromkeys(legacy[a] for a in assertions if a in legacy)
    )  # codes d'assertions du programme de travail existant
    p = work.add_procedure(
        session, e, (cycles or ["unassigned"])[0], "[Contrôle interne] " + title, " ".join(codes), None
    )
    p.source = "control_test"
    t = IcTest(
        engagement_id=e.id, control_id=c.id, control_version=c.version, title=title, objective=cf.get("objective"), risk_ids=cf.get("risk_ids", list(c.risk_ids)), assertions=assertions, cycle_keys=cycles,
        process_ids=cf.get("process_ids", list(c.process_ids)), scope=cf.get("scope"), period_from=cf.get("period_from") or e.date_from, period_to=cf.get("period_to") or e.date_to, owner=cf.get("owner"),
        population_id=cf.get("population_id"), sampling_unit=cf.get("sampling_unit"), exception_criteria=cf.get("exception_criteria"), expected_evidence=list(cf.get("expected_evidence") or []), limits=cf.get("limits"),
        due_date=cf.get("due_date"), plan_task_id=cf.get("plan_task_id"), intermediate_date=cf.get("intermediate_date"), followup_work=cf.get("followup_work"), decision=cf.get("decision", "retained"),
        decision_note=cf.get("decision_note"), method_justification=cf.get("method_justification"), size_justification=cf.get("size_justification"), size_params=cf.get("size_params") or {},
        procedure_id=p.id, created_by=author, history=[], coverage=[], reuse_of=[], conclusion_text={}, review={}, workpaper_ids=[],
    )  # fmt: skip
    session.add(t)
    session.flush()
    cm.record(
        session,
        e,
        "ic_test",
        t.id,
        "create",
        None,
        {"title": title, "control": c.title, "control_version": c.version, "procedure": p.id},
        author,
    )
    session.commit()
    return t


def update(
    session: Session, e: AuditEngagement, tid: str, author: str, reason: str | None = None, **f: Any
) -> IcTest:
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError(
            "Test figé (soumis à revue, revu ou conclu) : demandez une correction avant toute modification."
        )
    cf = _check_test(session, e, f)
    if cf.get("decision") == "dropped":
        cm.clean(cf.get("decision_note") or t.decision_note, "Justification de l'écartement", 5)
    changes = {k: {"old": getattr(t, k), "new": v} for k, v in cf.items() if getattr(t, k) != v}
    if not changes:
        return t
    if t.population_id and "population_id" in changes and active_sample(session, e, t.id) is not None:
        raise ConflictError(
            "Un échantillon existe pour cette population : modifiez-le par les opérations d'échantillon historisées."
        )
    t.history = [
        *t.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "version": t.version,
            "reason": reason,
            "changes": {
                k: {"old": str(v["old"])[:120], "new": str(v["new"])[:120]} for k, v in changes.items()
            },
        },
    ]
    for k, v in cf.items():
        setattr(t, k, v)
    t.version += 1
    cm.record(
        session,
        e,
        "ic_test",
        t.id,
        "update",
        None,
        {"changed": sorted(changes), "version": t.version},
        author,
        justification=reason,
    )
    session.commit()
    return t


def set_state(session: Session, e: AuditEngagement, tid: str, author: str, state: str) -> IcTest:
    """Etats de travail non contraints par la revue : planifie, en preparation, en cours, execute. Les etats « soumis », « revu » et
    « conclu » ne s'obtiennent que par la soumission, la revue et la finalisation."""
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if state not in {"planned", "preparing", "running", "executed"}:
        raise ValidationFailure("État non modifiable directement (soumission et revue : opérations dédiées).")
    if t.work_state in FROZEN:
        raise ConflictError("Test figé : demandez une correction.")
    if state == "executed" and not (active_sample(session, e, t.id) and results_of(session, e, t.id)):
        raise ConflictError("Un test sans échantillon ni résultat ne peut pas être marqué exécuté.")
    t.work_state = state
    cm.record(session, e, "ic_test", t.id, "state", None, {"state": state}, author)
    _sync_procedure(session, t)
    session.commit()
    return t


def _sync_procedure(session: Session, t: IcTest) -> None:
    p = session.get(AuditProcedure, t.procedure_id) if t.procedure_id else None
    if p is None:
        return
    target = (
        "not_started"
        if t.work_state in {"planned", "preparing"}
        else ("done" if t.work_state in {"submitted", "reviewed", "concluded"} else "in_progress")
    )
    if p.status != target:
        p.status = target
    if target == "done":
        p.conclusion = (
            f"{CONCLUSIONS[t.conclusion]} — {(t.conclusion_text or {}).get('justification') or ''}"[:2000]
        )
    elif target != "done":
        p.prepared_by = p.prepared_at = p.reviewed_by = p.reviewed_at = None


# ------------------------------------------------------------------ attributs
def _check_rule(check_type: str, rule: Any) -> dict[str, Any]:
    if not rule:
        return {}
    if not isinstance(rule, dict) or rule.get("type") not in RULE_TYPES:
        raise ValidationFailure("Règle déterministe inconnue (" + ", ".join(sorted(RULE_TYPES)) + ").")
    t = rule["type"]
    if t in authrules.TYPES:
        return authrules.check_static(rule)
    need = {
        "presence": ["field"],
        "equals": ["left", "right"],
        "amount_match": ["left", "right"],
        "date_order": ["earlier", "later"],
        "numeric_threshold": ["field", "op", "value"],
        "numeric_compare": ["left", "op", "right"],
        "const_equals": ["field", "value"],
    }[t]
    if miss := [k for k in need if rule.get(k) in (None, "")]:
        raise ValidationFailure("Règle incomplète : " + ", ".join(miss) + ".")
    if t in {"numeric_threshold", "numeric_compare"}:
        if rule["op"] not in {"gte", "lte", "gt", "lt", "eq", "ne"}:
            raise ValidationFailure("Opérateur inconnu.")
        if t == "numeric_threshold" and pp.parse_amount(rule["value"]) is None:
            raise ValidationFailure(
                "Valeur numérique explicite obligatoire : aucun seuil n'est fixé par défaut."
            )
    if t == "amount_match" and pp.parse_amount(rule.get("tolerance", "0")) is None:
        raise ValidationFailure("Tolérance numérique invalide.")
    return dict(rule)


def add_attribute(session: Session, e: AuditEngagement, tid: str, author: str, **f: Any) -> IcTestAttribute:
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé.")
    ct = f.get("check_type", "inspection")
    if ct not in CHECK_TYPES:
        raise ValidationFailure("Type de vérification inconnu.")
    pos = len(attributes_of(session, e, tid)) + 1
    a = IcTestAttribute(
        engagement_id=e.id, test_id=tid, key=f.get("key") or f"A{pos}", label=cm.clean(f.get("label"), "Intitulé", 3)[:300], description=f.get("description"), criterion=cm.clean(f.get("criterion"), "Critère attendu", 3),
        check_type=ct, rule=_check_rule(ct, f.get("rule")), criterion_source=f.get("criterion_source"), expected_evidence=f.get("expected_evidence"), applicability=f.get("applicability"),
        mandatory=bool(f.get("mandatory", True)), position=int(f.get("position") or pos), created_by=author, history=[],
    )  # fmt: skip
    if any(x.key == a.key for x in attributes_of(session, e, tid)):
        raise ConflictError("Un attribut porte déjà cet identifiant dans ce test.")
    session.add(a)
    session.flush()
    cm.record(session, e, "ic_test_attribute", a.id, "create", None, {"test": t.title, "key": a.key}, author)
    session.commit()
    return a


def update_attribute(
    session: Session, e: AuditEngagement, aid: str, author: str, reason: str | None = None, **f: Any
) -> IcTestAttribute:
    svc.ensure_open(e)
    a: IcTestAttribute = cm.get_row(session, IcTestAttribute, aid, e, "Attribut")
    t = _t(session, e, a.test_id)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé.")
    ed = {
        k: f[k]
        for k in (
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
        )
        if k in f
    }
    if "check_type" in ed and ed["check_type"] not in CHECK_TYPES:
        raise ValidationFailure("Type de vérification inconnu.")
    if "rule" in ed:
        ed["rule"] = _check_rule(ed.get("check_type", a.check_type), ed["rule"])
    changes = {k: v for k, v in ed.items() if getattr(a, k) != v}
    if not changes:
        return a
    a.history = [
        *a.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "version": a.version,
            "reason": reason,
            "previous": {k: getattr(a, k) for k in ed},
        },
    ]
    for k, v in changes.items():
        setattr(a, k, v)
    a.version += 1
    cm.record(
        session,
        e,
        "ic_test_attribute",
        a.id,
        "update",
        None,
        {"changed": sorted(changes), "version": a.version},
        author,
        justification=reason,
    )
    session.commit()
    return a


def remove_attribute(session: Session, e: AuditEngagement, aid: str, author: str) -> None:
    svc.ensure_open(e)
    a: IcTestAttribute = cm.get_row(session, IcTestAttribute, aid, e, "Attribut")
    if any(r.attribute_id == aid and r.value != "not_tested" for r in results_of(session, e, a.test_id)):
        raise ConflictError(
            "Des résultats existent pour cet attribut : il ne peut pas être retiré (conservation des travaux)."
        )
    a.removed_at = cm.now()
    cm.record(session, e, "ic_test_attribute", a.id, "remove", {"label": a.label}, None, author)
    session.commit()


def attribute_out(a: IcTestAttribute) -> dict[str, Any]:
    return {"id": a.id, "key": a.key, "label": a.label, "description": a.description, "criterion": a.criterion, "check_type": a.check_type, "check_type_label": CHECK_TYPES.get(a.check_type), "rule": a.rule,
            "criterion_source": a.criterion_source, "expected_evidence": a.expected_evidence, "applicability": a.applicability, "mandatory": a.mandatory, "position": a.position, "version": a.version, "history": a.history}  # fmt: skip


# ------------------------------------------------------------------ echantillon
def _pop_items(session: Session, e: AuditEngagement, pop: IcPopulation) -> list[dict[str, Any]]:
    return pp.item_dicts(pp.items_of(session, e, pop.id))


def draw(
    session: Session,
    e: AuditEngagement,
    tid: str,
    author: str,
    method: str,
    params: dict[str, Any],
    reason: str | None = None,
    note: str | None = None,
) -> IcSample:
    """Arrete l'echantillon. Un echantillon actif existant n'est remplace que par une decision documentee ; il est conserve (superseded)."""
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé.")
    if not t.population_id:
        raise ConflictError("Aucune population rattachée au test.")
    pop = pp.get(session, e, t.population_id)
    if pop.verification_state == "rejected":
        raise ConflictError("Population écartée par l'auditeur : échantillonnage refusé.")
    items = _pop_items(session, e, pop)
    chosen, norm = sm.select(method, items, params or {})
    if method == "random" or method == "systematic":
        cm.clean(t.size_justification, "Justification de la taille (à renseigner dans le plan de test)", 10)
    cm.clean(t.method_justification, "Justification de la méthode (à renseigner dans le plan de test)", 10)
    prev = active_sample(session, e, tid)
    if prev is not None:
        cm.clean(reason, "Décision documentée de remplacement de l'échantillon", 10)
        prev.state = "superseded"
        prev.history = [
            *prev.history,
            {"at": cm.now().isoformat(), "by": author, "action": "superseded", "reason": reason},
        ]
    kind = sm.KIND_OF[method]
    s = IcSample(
        engagement_id=e.id, test_id=tid, population_id=pop.id, population_fingerprint=pop.fingerprint, population_version=pop.version, method=method, kind=kind, params=norm, seed=norm.get("seed"), population_count=len(items),
        items=[{"ref": c["ref"], "seq": c["seq"], "order": i + 1, "status": "selected", "reason": None} for i, c in enumerate(chosen)], note=note, limits=sm.LIMITS[method], state="active", created_by=author,
        history=[{"at": cm.now().isoformat(), "by": author, "action": "draw", "method": method, "params": norm, "reason": reason}],
    )  # fmt: skip
    session.add(s)
    t.method, t.sample_size = method, len(chosen)
    t.history = [
        *t.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "version": t.version,
            "reason": "échantillon arrêté",
            "changes": {
                "method": {"old": None, "new": method},
                "sample_size": {"old": None, "new": len(chosen)},
            },
        },
    ]
    if t.work_state == "planned":
        t.work_state = "preparing"
    session.flush()
    cm.record(
        session,
        e,
        "ic_sample",
        s.id,
        "draw",
        None,
        {
            "test": t.title,
            "method": method,
            "size": len(chosen),
            "seed": norm.get("seed"),
            "population": pop.id,
            "fingerprint": pop.fingerprint,
        },
        author,
        justification=reason,
    )
    session.commit()
    return s


def modify_sample(
    session: Session,
    e: AuditEngagement,
    tid: str,
    author: str,
    op: str,
    ref: str,
    reason: str | None,
    replacement_ref: str | None = None,
    seq: int | None = None,
) -> IcSample:
    """Ajout, remplacement ou « non testable » d'un element : decision documentee ; aucun element ne disparait ; un element presentant une
    exception ne peut pas etre remplace silencieusement."""
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé.")
    s = active_sample(session, e, tid)
    if s is None:
        raise ConflictError("Aucun échantillon actif.")
    why = cm.clean(reason, "Décision documentée", 10)
    items = [dict(i) for i in s.items]
    pop = pp.get(session, e, s.population_id)
    pops = {(x["ref"], x["seq"]): x for x in _pop_items(session, e, pop)}
    target = next(
        (
            i
            for i in items
            if i["ref"] == ref and (seq is None or i["seq"] == seq) and i["status"] != "replaced"
        ),
        None,
    )

    def find_pop(r: str) -> dict[str, Any]:
        m = next((x for (rr, _s2), x in pops.items() if rr == r), None)
        if m is None:
            raise ValidationFailure("Élément absent de la population.")
        return m

    if op == "add":
        new = find_pop(ref)
        if any(i["ref"] == ref and i["status"] != "replaced" for i in items):
            raise ConflictError("Élément déjà présent dans l'échantillon.")
        items.append(
            {"ref": new["ref"], "seq": new["seq"], "order": len(items) + 1, "status": "added", "reason": why}
        )
    elif op == "replace":
        if target is None or not replacement_ref:
            raise ValidationFailure("Élément à remplacer et élément de remplacement obligatoires.")
        if any(x.item_ref == ref and x.value == "exception" for x in results_of(session, e, tid)):
            raise ConflictError(
                "Remplacement silencieux interdit : cet élément présente une exception (elle est conservée ; ajoutez un élément sans remplacer)."
            )
        if any(i["ref"] == replacement_ref and i["status"] != "replaced" for i in items):
            raise ConflictError("L'élément de remplacement est déjà dans l'échantillon.")
        new = find_pop(replacement_ref)
        target["status"], target["reason"], target["replaced_by"] = "replaced", why, replacement_ref
        items.append(
            {
                "ref": new["ref"],
                "seq": new["seq"],
                "order": len(items) + 1,
                "status": "replacement",
                "reason": why,
                "replaces": ref,
            }
        )
    elif op == "untestable":
        if target is None:
            raise ValidationFailure("Élément absent de l'échantillon.")
        target["status"], target["reason"] = (
            "untestable",
            why,
        )  # l'element reste dans l'echantillon et dans les statistiques
    else:
        raise ValidationFailure("Opération inconnue (ajout, remplacement, non testable).")
    s.items = items
    s.history = [
        *s.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "action": op,
            "ref": ref,
            "replacement": replacement_ref,
            "reason": why,
        },
    ]
    cm.record(
        session,
        e,
        "ic_sample",
        s.id,
        op,
        None,
        {"ref": ref, "replacement": replacement_ref},
        author,
        justification=why,
    )
    session.commit()
    return s


def sample_out(session: Session, e: AuditEngagement, s: IcSample) -> dict[str, Any]:
    pop = session.get(IcPopulation, s.population_id)
    changed = bool(pop is not None and pop.fingerprint != s.population_fingerprint)
    return {
        "id": s.id, "test_id": s.test_id, "population_id": s.population_id, "population_fingerprint": s.population_fingerprint, "population_version": s.population_version, "method": s.method, "method_label": sm.METHODS[s.method],
        "kind": s.kind, "kind_label": sm.KINDS[s.kind], "params": s.params, "seed": s.seed, "population_count": s.population_count, "items": s.items, "note": s.note, "limits": s.limits, "state": s.state, "history": s.history,
        "population_changed": changed, "created_by": s.created_by, "created_at": _iso(s.created_at),
        "representativeness": "Sélection discrétionnaire : non représentative de la population." if s.kind == "judgmental" else ("Sélection exhaustive." if s.kind == "exhaustive" else "Sélection probabiliste sous réserve de complétude de la population et de choix statistique documenté."),
    }  # fmt: skip


# ------------------------------------------------------------------ regles deterministes
def _field(item: dict[str, Any], f: str) -> Any:
    if f in {"amount", "date", "ref"}:
        return item.get(f)
    return (item.get("data") or {}).get(f)


def evaluate_rule(rule: dict[str, Any], item: dict[str, Any]) -> tuple[str, dict[str, Any], str | None]:
    """Retourne (resultat, donnees utilisees, motif d'indetermination). Une donnee absente donne « undetermined », JAMAIS une exception."""
    t = rule["type"]
    fields = {
        "presence": ["field"],
        "equals": ["left", "right"],
        "amount_match": ["left", "right"],
        "date_order": ["earlier", "later"],
        "numeric_threshold": ["field"],
        "numeric_compare": ["left", "right"],
        "const_equals": ["field"],
    }[t]
    used = {rule[k]: _field(item, rule[k]) for k in fields}
    if t == "presence":
        present = used[rule["field"]] not in (None, "")
        return (
            ("conform" if present else "undetermined"),
            used,
            None
            if present
            else "champ absent des données de la population (ne signifie pas l'absence effective du document)",
        )
    if any(v in (None, "") for v in used.values()):
        return (
            "undetermined",
            used,
            "donnée absente de la population : vérification impossible (n'est pas une exception)",
        )
    if t == "equals":
        a, b = (str(v).strip().casefold() for v in used.values())
        return ("conform" if a == b else "exception"), used, None
    if t == "const_equals":
        return (
            (
                "conform"
                if str(used[rule["field"]]).strip().casefold() == str(rule["value"]).strip().casefold()
                else "exception"
            ),
            used,
            None,
        )
    if t == "numeric_compare":
        x, y = (pp.parse_amount(used[rule[k]]) for k in ("left", "right"))
        if x is None or y is None:
            return "undetermined", used, "valeur non interprétable"
        ok_ = {"gte": x >= y, "lte": x <= y, "gt": x > y, "lt": x < y, "eq": x == y, "ne": x != y}[rule["op"]]
        return ("conform" if ok_ else "exception"), used, None
    if t == "amount_match":
        x, y = (pp.parse_amount(v) for v in used.values())
        tol = pp.parse_amount(rule.get("tolerance", "0")) or Decimal(0)
        if x is None or y is None:
            return "undetermined", used, "montant non interprétable"
        used["difference"] = str(abs(x - y))
        return ("conform" if abs(x - y) <= tol else "exception"), used, None
    if t == "date_order":
        d1, d2 = pp.parse_date(used[rule["earlier"]]), pp.parse_date(used[rule["later"]])
        if d1 is None or d2 is None:
            return "undetermined", used, "date non interprétable"
        ok = d1 <= d2 if rule.get("allow_equal", True) else d1 < d2
        return ("conform" if ok else "exception"), used, None
    v = pp.parse_amount(used[rule["field"]])
    lim = pp.parse_amount(rule["value"])
    if v is None or lim is None:
        return "undetermined", used, "valeur non interprétable"
    res = {"gte": v >= lim, "lte": v <= lim, "gt": v > lim, "lt": v < lim, "eq": v == lim, "ne": v != lim}[
        rule["op"]
    ]
    return ("conform" if res else "exception"), used, None


def run_auto(
    session: Session, e: AuditEngagement, tid: str, author: str, attribute_id: str | None = None
) -> dict[str, Any]:
    """Applique les regles deterministes aux elements de l'echantillon. Ne remplace JAMAIS un resultat saisi par l'auditeur ; conserve
    regle, donnees, provenance, version et limites ; les resultats restent « a confirmer » jusqu'a confirmation ou contestation."""
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé.")
    s = active_sample(session, e, tid)
    if s is None:
        raise ConflictError("Aucun échantillon actif.")
    pop = pp.get(session, e, s.population_id)
    pops = {(x["ref"], x["seq"]): x for x in _pop_items(session, e, pop)}
    attrs = [
        a for a in attributes_of(session, e, tid) if a.rule and (not attribute_id or a.id == attribute_id)
    ]
    existing = {(r.item_ref, r.item_seq, r.attribute_id): r for r in results_of(session, e, tid)}
    counts = {"computed": 0, "conform": 0, "exception": 0, "undetermined": 0, "skipped_manual": 0}
    directory: authrules.Directory | None = None
    now = cm.now()
    for it in s.items:
        if it["status"] == "replaced":
            continue
        item = pops.get((it["ref"], it["seq"]))
        if item is None:
            continue
        for a in attrs:
            r = existing.get((it["ref"], it["seq"], a.id))
            if (
                r is not None
                and r.value != "not_tested"
                and (
                    r.auto_state is None
                    or (
                        r.auto_state in {"confirmed", "contested"}
                        and r.attribute_version == a.version
                        and not authrules.basis_changed(session, e, (r.auto or {}).get("auth_basis"))
                    )
                )
            ):
                counts["skipped_manual"] += 1
                continue
            auth_basis: dict[str, Any] | None = None
            if a.rule["type"] in authrules.TYPES:
                directory = directory or authrules.Directory(session, e)
                res, used, why, auth_basis = authrules.evaluate(session, e, a.rule, item, directory, pop.currency)
            else:
                res, used, why = evaluate_rule(a.rule, item)
            payload = {"rule": a.rule, "inputs": used, "population": {"id": pop.id, "version": pop.version, "fingerprint": pop.fingerprint, "data_version_id": pop.data_version_id}, "result": res, "undetermined_reason": why,
                       "computed_at": now.isoformat(), "engine": ENGINE, "attribute_version": a.version,
                       "limits": "Résultat d'une règle déterministe appliquée aux données de la population : ce n'est pas une conclusion professionnelle ; une donnée absente ne signifie pas l'absence effective d'un document ou d'un contrôle."}  # fmt: skip
            if auth_basis is not None:
                payload["auth_basis"] = auth_basis
            if r is None:
                r = IcResult(
                    engagement_id=e.id,
                    test_id=tid,
                    sample_id=s.id,
                    item_ref=it["ref"],
                    item_seq=it["seq"],
                    attribute_id=a.id,
                    attribute_version=a.version,
                    history=[],
                    created_by=author,
                )
                session.add(r)
                session.flush()
            elif r.value != "not_tested" or r.auto:
                r.history = [
                    *r.history,
                    {
                        "at": now.isoformat(),
                        "by": author,
                        "action": "auto_recompute",
                        "previous": {"value": r.value, "auto": r.auto},
                    },
                ]
            r.sample_id, r.attribute_version, r.auto = s.id, a.version, payload
            if res == "undetermined":
                r.value, r.auto_state = "not_tested", "undetermined"
            else:
                r.value, r.auto_state = ("conforms" if res == "conform" else "exception"), "computed"
                r.observed_value = json_inputs(used)
                r.expected_value = a.criterion
                if res == "exception":
                    _ensure_exception(session, e, t, r, a, author)
            counts["computed"] += 1
            counts[res] += 1
    cm.record(session, e, "ic_result", None, "auto", None, {"test": t.title, **counts}, author)
    session.commit()
    return counts


def json_inputs(used: dict[str, Any]) -> str:
    return "; ".join(f"{k}={v}" for k, v in used.items())


def confirm_auto(
    session: Session,
    e: AuditEngagement,
    rid: str,
    author: str,
    contest: bool = False,
    note: str | None = None,
    value: str | None = None,
) -> IcResult:
    """Confirmation ou contestation MOTIVEE d'un resultat calcule ; le calcul d'origine est conserve."""
    svc.ensure_open(e)
    r: IcResult = cm.get_row(session, IcResult, rid, e, "Résultat")
    if r.auto_state != "computed":
        raise ConflictError("Résultat non calculé ou déjà traité.")
    t = _t(session, e, r.test_id)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé.")
    prev_value = r.value
    if contest:
        cm.clean(note, "Motif de la contestation", 10)
        if value not in RESULT_VALUES or value == "not_tested":
            raise ValidationFailure("Nouvelle valeur du résultat obligatoire.")
        r.auto_state, r.auto_note = "contested", note
        _apply(session, e, t, r, author, {"value": value, "explanation": note})
    else:
        r.auto_state, r.auto_note = "confirmed", note
        if r.value == "not_tested":
            raise ConflictError("Résultat indéterminé : saisissez un résultat motivé ou contestez.")
        r.tested_by, r.tested_at = author, cm.now()
    r.history = [
        *r.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "action": "contest" if contest else "confirm",
            "note": note,
            "previous_value": prev_value,
        },
    ]
    cm.record(
        session,
        e,
        "ic_result",
        r.id,
        "contest" if contest else "confirm",
        None,
        {"value": r.value},
        author,
        justification=note,
    )
    session.commit()
    return r


# ------------------------------------------------------------------ resultats
def _apply(
    session: Session, e: AuditEngagement, t: IcTest, r: IcResult, author: str, f: dict[str, Any]
) -> None:
    attrs = {a.id: a for a in attributes_of(session, e, t.id)}
    a = attrs.get(r.attribute_id)
    new = {
        k: f.get(k, getattr(r, k))
        for k in (
            "value",
            "absence_kind",
            "expected_value",
            "observed_value",
            "evidence_ids",
            "document_ref",
            "document_version",
            "comment",
            "explanation",
        )
    }
    if "absence_kind" not in f and new["value"] in {"conforms", "na", "not_tested"}:
        new["absence_kind"] = (
            None  # la nature de l'absence d'un resultat precedent ne suit pas un nouveau resultat
        )
    v = new["value"] or "not_tested"
    if v not in RESULT_VALUES:
        raise ValidationFailure("Résultat inconnu.")
    if new["absence_kind"] not in (None, *ABSENCE):
        raise ValidationFailure("Nature de l'absence inconnue.")
    for i in new["evidence_ids"] or []:
        ev = session.get(KnEvidence, i)
        if ev is None or ev.engagement_id != e.id:
            raise ValidationFailure("Preuve introuvable dans cette mission.")
    if v == "na":
        cm.clean(new["explanation"] or new["comment"], "Justification de la non-applicabilité", 5)
        if (
            a is not None
            and a.mandatory
            and not (a.applicability or "").strip()
            and not (new["explanation"] or "").strip()
        ):
            raise ValidationFailure("Attribut obligatoire : la non-applicabilité doit être expliquée.")
    if v == "exception":
        if new["absence_kind"] in {"not_provided", "inaccessible", "not_examined"}:
            raise ValidationFailure(
                "Un document non communiqué, inaccessible ou non encore examiné n'est pas une exception : utilisez « impossible à tester » ou « non testé »."
            )
        if not (new["observed_value"] or "").strip() and not (new["comment"] or "").strip():
            raise ValidationFailure("Exception : la situation constatée est obligatoire.")
    if v == "cannot_test":
        if new["absence_kind"] not in {"not_provided", "inaccessible"}:
            raise ValidationFailure(
                "Impossible à tester : précisez si le document est non communiqué ou inaccessible (un document effectivement absent est une exception)."
            )
        cm.clean(new["explanation"] or new["comment"], "Explication de l'impossibilité de tester", 5)
    if v in {"conforms", "not_tested"} and new["absence_kind"] == "absent":
        raise ValidationFailure("Document effectivement absent : le résultat est une exception.")
    prev = {
        k: getattr(r, k)
        for k in (
            "value",
            "absence_kind",
            "expected_value",
            "observed_value",
            "evidence_ids",
            "document_ref",
            "document_version",
            "comment",
            "explanation",
        )
    }
    if prev != {k: new[k] for k in prev} or (r.value != v):
        r.history = [
            *r.history,
            {"at": cm.now().isoformat(), "by": author, "action": "set", "previous": prev},
        ]
    for k, val in new.items():
        setattr(r, k, val)
    r.value = v
    if v != "not_tested":
        r.tested_by, r.tested_at = author, cm.now()
    if v == "exception" and a is not None:
        _ensure_exception(session, e, t, r, a, author)


def _ensure_exception(
    session: Session, e: AuditEngagement, t: IcTest, r: IcResult, a: IcTestAttribute, author: str
) -> IcException:
    ex = session.scalars(
        select(IcException).where(IcException.result_id == r.id, IcException.removed_at.is_(None))
    ).first()
    if ex is None:
        ex = IcException(
            engagement_id=e.id, test_id=t.id, result_id=r.id, item_ref=r.item_ref, attribute_id=a.id, expected_value=r.expected_value or a.criterion, observed_value=r.observed_value, evidence_ids=list(r.evidence_ids or []),
            risk_ids=list(t.risk_ids or []), source=f"Test « {t.title} », élément {r.item_ref}", decision="open", created_by=author, history=[],
            raw={"value": "exception", "expected": r.expected_value or a.criterion, "observed": r.observed_value, "comment": r.comment, "recorded_at": cm.now().isoformat(), "recorded_by": author, "auto": r.auto or None},
        )  # fmt: skip
        session.add(ex)
        session.flush()
    return ex


def set_result(
    session: Session,
    e: AuditEngagement,
    tid: str,
    author: str,
    item_ref: str,
    attribute_id: str,
    item_seq: int | None = None,
    **f: Any,
) -> IcResult:
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError("Feuille figée (soumise à revue, revue ou conclue) : demandez une correction.")
    s = active_sample(session, e, tid)
    if s is None:
        raise ConflictError("Aucun échantillon actif : sélectionnez d'abord les éléments.")
    it = next(
        (
            i
            for i in s.items
            if i["ref"] == item_ref
            and (item_seq is None or i["seq"] == item_seq)
            and i["status"] != "replaced"
        ),
        None,
    )
    if it is None:
        raise ValidationFailure("Élément absent de l'échantillon actif.")
    a = next((x for x in attributes_of(session, e, tid) if x.id == attribute_id), None)
    if a is None:
        raise ValidationFailure("Attribut inconnu dans ce test.")
    r = session.scalars(
        select(IcResult).where(
            IcResult.test_id == tid,
            IcResult.item_ref == it["ref"],
            IcResult.item_seq == it["seq"],
            IcResult.attribute_id == attribute_id,
        )
    ).first()
    if r is None:
        r = IcResult(
            engagement_id=e.id,
            test_id=tid,
            sample_id=s.id,
            item_ref=it["ref"],
            item_seq=it["seq"],
            attribute_id=a.id,
            attribute_version=a.version,
            history=[],
            created_by=author,
        )
        session.add(r)
        session.flush()
    if r.auto_state == "computed":
        raise ConflictError(
            "Résultat calculé en attente : confirmez-le ou contestez-le avant de le modifier."
        )
    _apply(session, e, t, r, author, f)
    r.attribute_version, r.sample_id = a.version, s.id
    if t.work_state in {"planned", "preparing"}:
        t.work_state = "running"
        _sync_procedure(session, t)
    cm.record(
        session,
        e,
        "ic_result",
        r.id,
        "set",
        None,
        {"item": it["ref"], "attribute": a.key, "value": r.value},
        author,
    )
    session.commit()
    return r


def result_out(r: IcResult) -> dict[str, Any]:
    return {"id": r.id, "item_ref": r.item_ref, "item_seq": r.item_seq, "attribute_id": r.attribute_id, "attribute_version": r.attribute_version, "value": r.value, "value_label": RESULT_VALUES[r.value], "absence_kind": r.absence_kind,
            "absence_label": ABSENCE.get(r.absence_kind or ""), "expected_value": r.expected_value, "observed_value": r.observed_value, "evidence_ids": r.evidence_ids, "document_ref": r.document_ref,
            "document_version": r.document_version, "comment": r.comment, "explanation": r.explanation, "auto": r.auto, "auto_state": r.auto_state, "auto_note": r.auto_note, "tested_by": r.tested_by,
            "tested_at": _iso(r.tested_at), "history": r.history}  # fmt: skip


def grid(
    session: Session, e: AuditEngagement, tid: str, flt: dict[str, str | None] | None = None
) -> dict[str, Any]:
    t = _t(session, e, tid)
    flt = flt or {}
    s = active_sample(session, e, tid)
    attrs = attributes_of(session, e, tid)
    res = {(r.item_ref, r.item_seq, r.attribute_id): r for r in results_of(session, e, tid)}
    pops = {}
    if s is not None:
        pops = {(x["ref"], x["seq"]): x for x in _pop_items(session, e, pp.get(session, e, s.population_id))}
    exc = {x.result_id: x for x in exceptions_of(session, e, tid)}
    rows = []
    for it in s.items if s else []:
        item = pops.get((it["ref"], it["seq"]), {})
        cells = {}
        for a in attrs:
            r = res.get((it["ref"], it["seq"], a.id))
            cells[a.id] = (
                result_out(r)
                | {
                    "exception_id": exc[r.id].id if r and r.id in exc else None,
                    "attribute_changed": bool(r and r.attribute_version != a.version),
                }
                if r
                else {"value": "not_tested", "value_label": RESULT_VALUES["not_tested"], "id": None}
            )
        vals = [c["value"] for c in cells.values()]
        row = {"ref": it["ref"], "seq": it["seq"], "order": it["order"], "status": it["status"], "reason": it.get("reason"), "date": item.get("date"), "amount": item.get("amount"), "data": item.get("data") or {}, "cells": cells,
               "has_exception": "exception" in vals, "untested": sum(1 for v in vals if v == "not_tested"), "cannot_test": "cannot_test" in vals, "auto_pending": any(c.get("auto_state") == "computed" for c in cells.values())}  # fmt: skip
        if flt.get("q") and cm.fold(flt["q"]) not in cm.fold(f"{it['ref']} {item.get('data')}"):
            continue
        if flt.get("show") == "exceptions" and not row["has_exception"]:
            continue
        if flt.get("show") == "untested" and not row["untested"]:
            continue
        if flt.get("show") == "cannot_test" and not row["cannot_test"]:
            continue
        rows.append(row)
    return {
        "test_id": t.id,
        "attributes": [attribute_out(a) for a in attrs],
        "rows": rows,
        "frozen": t.work_state in FROZEN,
        "stats": stats(session, e, t),
        "note": NOTE,
    }


# ------------------------------------------------------------------ exceptions
def update_exception(session: Session, e: AuditEngagement, xid: str, author: str, **f: Any) -> IcException:
    svc.ensure_open(e)
    x: IcException = cm.get_row(session, IcException, xid, e, "Exception")
    t = _t(session, e, x.test_id)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé.")
    ed = {
        k: f[k]
        for k in (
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
        )
        if k in f
    }
    if "decision" in ed and ed["decision"] not in EXC_DECISIONS:
        raise ValidationFailure("Décision inconnue.")
    if ed.get("decision") in {"explained", "dismissed", "confirmed"}:
        cm.clean(ed.get("decision_note") or x.decision_note, "Justification de la décision", 10)
    if ed.get("decision") == "explained" and not ((ed.get("explanation") or x.explanation) or "").strip():
        raise ValidationFailure("Exception expliquée : l'explication reçue est obligatoire.")
    if ed.get("compensating_control_id"):
        c = session.get(IcControl, ed["compensating_control_id"])
        if c is None or c.engagement_id != e.id:
            raise ValidationFailure("Contrôle compensatoire introuvable dans cette mission.")
    if "risk_ids" in ed:
        for r in ed["risk_ids"] or []:
            row = session.get(PlanRisk, r)
            if row is None or row.engagement_id != e.id:
                raise ValidationFailure("Risque introuvable dans cette mission.")
    x.history = [
        *x.history,
        {"at": cm.now().isoformat(), "by": author, "previous": {k: getattr(x, k) for k in ed}},
    ]
    for k, v in ed.items():
        setattr(x, k, v)
    if "decision" in ed:
        x.decided_by = author
    cm.record(
        session,
        e,
        "ic_exception",
        x.id,
        "update",
        None,
        {"decision": x.decision},
        author,
        justification=ed.get("decision_note"),
    )
    session.commit()
    return x


def exception_out(session: Session, x: IcException) -> dict[str, Any]:
    r = session.get(IcResult, x.result_id)
    return {"id": x.id, "test_id": x.test_id, "result_id": x.result_id, "item_ref": x.item_ref, "attribute_id": x.attribute_id, "expected_value": x.expected_value, "observed_value": x.observed_value, "source": x.source,
            "evidence_ids": x.evidence_ids, "explanation": x.explanation, "cause_known": x.cause_known, "cause": x.cause, "effect": x.effect, "risk_ids": x.risk_ids, "info_needed": x.info_needed,
            "compensating_control_id": x.compensating_control_id, "decision": x.decision, "decision_label": EXC_DECISIONS[x.decision], "decision_note": x.decision_note, "decided_by": x.decided_by, "review_state": x.review_state,
            "raw": x.raw, "history": x.history, "current_result_value": r.value if r else None, "result_changed_since": bool(r and r.value != "exception"),
            "note": "Le résultat brut est conservé même si l'exception est expliquée ou écartée ; une exception n'est pas automatiquement une faiblesse du contrôle interne."}  # fmt: skip


# ------------------------------------------------------------------ statistiques descriptives
def stats(session: Session, e: AuditEngagement, t: IcTest) -> dict[str, Any]:
    s = active_sample(session, e, t.id)
    attrs = attributes_of(session, e, t.id)
    items = [i for i in (s.items if s else []) if i["status"] != "replaced"]
    res = {(r.item_ref, r.item_seq, r.attribute_id): r for r in results_of(session, e, t.id)}
    pop = session.get(IcPopulation, t.population_id) if t.population_id else None
    pop_size = pp.compute_quality(pop, pp.items_of(session, e, pop.id))["count"] if pop else 0
    cells = [(it, a, res.get((it["ref"], it["seq"], a.id))) for it in items for a in attrs]

    def val(c: tuple[dict[str, Any], IcTestAttribute, IcResult | None]) -> str:
        return c[2].value if c[2] else "not_tested"

    n = {k: sum(1 for c in cells if val(c) == k) for k in RESULT_VALUES}
    per_attr = {}
    for a in attrs:
        ac = [c for c in cells if c[1].id == a.id]
        conf, exc = sum(1 for c in ac if val(c) == "conforms"), sum(1 for c in ac if val(c) == "exception")
        per_attr[a.id] = {"key": a.key, "label": a.label, "tested": conf + exc, "conforms": conf, "exceptions": exc, "na": sum(1 for c in ac if val(c) == "na"), "cannot_test": sum(1 for c in ac if val(c) == "cannot_test"),
                          "not_tested": sum(1 for c in ac if val(c) == "not_tested"), "exception_rate": _rate(exc, conf + exc), "denominator": conf + exc}  # fmt: skip
    by_item: dict[tuple[str, int], list[str]] = {}
    for it, _a, r in cells:
        by_item.setdefault((it["ref"], it["seq"]), []).append(r.value if r else "not_tested")
    examined = [k for k, v in by_item.items() if any(x != "not_tested" for x in v)]
    with_exc = [k for k, v in by_item.items() if "exception" in v]
    full = [k for k, v in by_item.items() if v and all(x in {"conforms", "exception", "na"} for x in v)]
    partial = [k for k in examined if k not in full]
    non_testable = [k for k, v in by_item.items() if "cannot_test" in v] + [
        (i["ref"], i["seq"]) for i in items if i["status"] == "untestable"
    ]
    applicable = n["conforms"] + n["exception"] + n["cannot_test"] + n["not_tested"]
    exc_rows = exceptions_of(session, e, t.id)
    return {
        "population_size": pop_size, "selected": len(items), "examined": len(examined), "fully_tested": len(full), "partially_tested": len(partial), "not_testable_items": len(set(non_testable)),
        "items_with_exception": len(with_exc), "cells": len(cells), "attribute_results": n, "exception_results": n["exception"], "na_results": n["na"], "unconcluded_results": n["not_tested"] + n["cannot_test"],
        "auto_pending": sum(1 for c in cells if c[2] and c[2].auto_state == "computed"),
        "rates": {
            "exception_rate_by_attribute": {k: {"rate": v["exception_rate"], "numerator": v["exceptions"], "denominator": v["denominator"], "label": v["label"]} for k, v in per_attr.items()},
            "items_with_exception_rate": {"rate": _rate(len(with_exc), len(examined)), "numerator": len(with_exc), "denominator": len(examined), "basis": "éléments examinés"},
            "completeness_rate": {"rate": _rate(applicable - n["not_tested"] - n["cannot_test"], applicable), "numerator": applicable - n["not_tested"] - n["cannot_test"], "denominator": applicable, "basis": "résultats applicables (hors non applicables)"},
        },
        "per_attribute": per_attr, "exceptions_by_decision": {k: sum(1 for x in exc_rows if x.decision == k) for k in EXC_DECISIONS}, "exceptions_registered": len(exc_rows),
        "descriptive_only": True, "note": NOTE,
    }  # fmt: skip


def _rate(num: int, den: int) -> str | None:
    return None if den == 0 else str((Decimal(num) * 100 / Decimal(den)).quantize(Decimal("0.01")))


# ------------------------------------------------------------------ couverture temporelle (D8)
def _merge(iv: list[tuple[date, date]]) -> list[tuple[date, date]]:
    out: list[tuple[date, date]] = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + timedelta(days=1):
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _control_spans(session: Session, c: IcControl) -> list[dict[str, Any]]:
    starts: list[tuple[int, date | None]] = [(1, c.created_at.date() if c.created_at else None)]
    for h in c.history or []:
        if "changes" in h and h.get("version") is not None and h.get("at"):
            starts.append((int(h["version"]) + 1, date.fromisoformat(str(h["at"])[:10])))
    spans = []
    for i, (v, d0) in enumerate(starts):
        spans.append(
            {
                "version": v,
                "from": _iso(d0),
                "to": _iso(nxt - timedelta(days=1))
                if (nxt := (starts[i + 1][1] if i + 1 < len(starts) else None))
                else None,
            }
        )
    return spans


def set_coverage(
    session: Session,
    e: AuditEngagement,
    tid: str,
    author: str,
    intervals: Any,
    intermediate_date: Any = None,
    followup: str | None = None,
) -> IcTest:
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé.")
    if not isinstance(intervals, list):
        raise ValidationFailure("Intervalles : liste attendue.")
    clean = []
    for iv in intervals:
        a, b = _d((iv or {}).get("from"), "Début"), _d((iv or {}).get("to"), "Fin")
        if a is None or b is None or b < a:
            raise ValidationFailure("Intervalle de couverture invalide (début ≤ fin obligatoires).")
        clean.append(
            {
                "from": a.isoformat(),
                "to": b.isoformat(),
                "basis": (iv or {}).get("basis"),
                "note": (iv or {}).get("note"),
            }
        )
    t.history = [
        *t.history,
        {
            "at": cm.now().isoformat(),
            "by": author,
            "version": t.version,
            "reason": "couverture",
            "changes": {"coverage": {"old": str(t.coverage)[:200], "new": str(clean)[:200]}},
        },
    ]
    t.coverage = clean
    if intermediate_date is not None:
        t.intermediate_date = _d(intermediate_date, "Date intermédiaire")
    if followup is not None:
        t.followup_work = followup
    t.version += 1
    cm.record(session, e, "ic_test", t.id, "coverage", None, {"intervals": len(clean)}, author)
    session.commit()
    return t


def coverage(session: Session, e: AuditEngagement, t: IcTest) -> dict[str, Any]:
    mission = (e.date_from, e.date_to)
    target = (t.period_from or e.date_from, t.period_to or e.date_to)
    ivs = [(date.fromisoformat(i["from"]), date.fromisoformat(i["to"])) for i in t.coverage or []]
    outside = [
        {"from": a.isoformat(), "to": b.isoformat()} for a, b in ivs if a < mission[0] or b > mission[1]
    ]
    clipped = [
        (max(a, target[0]), min(b, target[1])) for a, b in ivs if max(a, target[0]) <= min(b, target[1])
    ]
    merged = _merge(clipped)
    gaps, cur = [], target[0]
    for a, b in merged:
        if a > cur:
            gaps.append((cur, a - timedelta(days=1)))
        cur = max(cur, b + timedelta(days=1))
    if cur <= target[1]:
        gaps.append((cur, target[1]))

    def days(p: tuple[date, date]) -> int:
        return (p[1] - p[0]).days + 1

    c = session.get(IcControl, t.control_id)
    spans = _control_spans(session, c) if c else []
    return {
        "mission_period": {"from": mission[0].isoformat(), "to": mission[1].isoformat()}, "target_period": {"from": target[0].isoformat(), "to": target[1].isoformat()},
        "intervals": [{"from": a.isoformat(), "to": b.isoformat()} for a, b in sorted(ivs)], "covered": [{"from": a.isoformat(), "to": b.isoformat()} for a, b in merged],
        "uncovered": [{"from": a.isoformat(), "to": b.isoformat()} for a, b in gaps], "covered_days": sum(days(p) for p in merged), "target_days": days(target), "uncovered_days": sum(days(p) for p in gaps),
        "outside_exercise": outside, "intermediate_date": _iso(t.intermediate_date), "followup_work": t.followup_work, "control_versions": spans, "tested_control_version": t.control_version,
        "control_changed_during_period": len([s for s in spans if s["from"] and date.fromisoformat(s["from"]) > target[0]]) > 0,
        "note": "Une période représentée dans la population ou l'échantillon n'est pas une période sur laquelle le fonctionnement est démontré ; une conclusion intermédiaire n'est jamais prolongée automatiquement jusqu'à la fin de l'exercice.",
    }  # fmt: skip


# ------------------------------------------------------------------ obsolescence
def stale(session: Session, e: AuditEngagement, t: IcTest) -> dict[str, Any]:
    c = session.get(IcControl, t.control_id)
    reasons: list[str] = []
    if c is None or c.removed_at is not None:
        reasons.append("Contrôle retiré.")
    elif c.version != t.control_version:
        reasons.append(
            f"Le contrôle a changé de version (testé : v{t.control_version}, courante : v{c.version}) : le test reste consultable mais peut être insuffisant pour la nouvelle version."
        )
    s = active_sample(session, e, t.id)
    pop = session.get(IcPopulation, t.population_id) if t.population_id else None
    if s is not None and pop is not None and pop.fingerprint != s.population_fingerprint:
        reasons.append("La population a été modifiée depuis l'échantillonnage.")
    if pop is not None:
        reasons += pp.out(session, e, pop)["alerts"]
    changed = [
        a.label
        for a in attributes_of(session, e, t.id)
        if any(
            r.attribute_version != a.version and r.attribute_id == a.id for r in results_of(session, e, t.id)
        )
    ]
    if changed:
        reasons.append("Attribut modifié après saisie de résultats : " + ", ".join(changed) + ".")
    for r in results_of(session, e, t.id):
        ch = authrules.basis_changed(session, e, (r.auto or {}).get("auth_basis"))
        if ch:
            reasons.append("Calcul d'autorisation devenu obsolète (" + "; ".join(ch) + ") : à recalculer pour une nouvelle appréciation (l'ancien calcul est conservé).")
            break
    for r in results_of(session, e, t.id):
        reasons += evid.stale_reasons_for(session, e, "result", r.id)
    for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.test_id == t.id, IcException.removed_at.is_(None))):
        reasons += evid.stale_reasons_for(session, e, "exception", x.id)
    fp = results_fingerprint(session, e, t)
    if t.conclusion != "not_concluded" and (t.conclusion_text or {}).get("results_fingerprint") not in (
        None,
        fp,
    ):
        reasons.append("Les résultats ont changé depuis la conclusion.")
    return {"stale": bool(reasons), "reasons": reasons}


def results_fingerprint(session: Session, e: AuditEngagement, t: IcTest) -> str:
    h = hashlib.sha256()
    for r in sorted(results_of(session, e, t.id), key=lambda x: (x.item_ref, x.item_seq, x.attribute_id)):
        h.update(
            f"{r.item_ref}|{r.item_seq}|{r.attribute_id}|{r.value}|{r.absence_kind}|{r.observed_value};".encode()
        )
    for x in sorted(exceptions_of(session, e, t.id), key=lambda x: x.id):
        h.update(f"{x.id}|{x.decision};".encode())
    return h.hexdigest()[:16]


# ------------------------------------------------------------------ conclusion
def conclude(
    session: Session, e: AuditEngagement, tid: str, author: str, conclusion: str, **f: Any
) -> IcTest:
    """Conclusion de l'auditeur. Aucune conclusion positive sans resultats testes, sans elements probants, sans periode documentee et
    sans justification ; aucun seuil d'exception n'est impose."""
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError("Test figé : demandez une correction avant de modifier la conclusion.")
    if conclusion not in CONCLUSIONS:
        raise ValidationFailure("Conclusion inconnue.")
    just = (f.get("justification") or "").strip()
    st = stats(session, e, t)
    exc = exceptions_of(session, e, t.id)
    if conclusion != "not_concluded":
        cm.clean(just, "Justification de la conclusion", 10 if conclusion == "inconclusive" else 20)
    if conclusion in {"effective", "deficient"}:
        s = active_sample(session, e, t.id)
        if s is None or st["selected"] == 0:
            raise ConflictError("Aucun échantillon : un test non exécuté ne peut pas être conclu.")
        if st["examined"] == 0:
            raise ConflictError("Aucun résultat saisi : un test non exécuté ne peut pas être conclu.")
        if not (t.coverage or []):
            raise ConflictError(
                "Période couverte non documentée : une conclusion « sur le périmètre testé » exige les intervalles couverts."
            )
        if st["auto_pending"]:
            raise ConflictError("Des résultats calculés n'ont pas été confirmés ou contestés.")
    if conclusion == "effective":
        if st["attribute_results"]["not_tested"]:
            raise ConflictError(
                f"{st['attribute_results']['not_tested']} résultat(s) non testé(s) : un test incomplet ne peut pas être conclu efficace."
            )
        if st["attribute_results"]["cannot_test"] and not (f.get("limits") or t.limits or "").strip():
            raise ConflictError(
                "Éléments impossibles à tester : documentez-les dans les limites avant une conclusion positive."
            )
        if any(x.decision in {"open", "deepen"} for x in exc):
            raise ConflictError(
                "Des exceptions ne sont pas traitées (ouvertes ou à approfondir) : décidez-les avant une conclusion positive."
            )
        rs = results_of(session, e, t.id)
        if not any(r.value == "conforms" and (r.evidence_ids or r.document_ref) for r in rs):
            raise ConflictError(
                "Aucun élément probant (preuve ou document) ne soutient les résultats conformes : l'absence de preuve interdit une conclusion positive."
            )
        pop = session.get(IcPopulation, t.population_id) if t.population_id else None
        if pop is not None and pop.verification_state == "rejected":
            raise ConflictError("Population écartée : conclusion positive impossible.")
    if conclusion == "deficient" and not any(x.decision == "confirmed" for x in exc):
        raise ConflictError(
            "Aucune exception confirmée par l'auditeur : conclusion « déficient » refusée (une exception n'est pas automatiquement une déficience)."
        )
    snap = {
        "objective": t.objective, "scope": t.scope, "period": {"from": _iso(t.period_from), "to": _iso(t.period_to)}, "control_version": t.control_version, "method": t.method, "sample_size": t.sample_size,
        "results": {"stats": {k: st[k] for k in ("population_size", "selected", "examined", "fully_tested", "partially_tested", "not_testable_items", "items_with_exception", "exception_results", "unconcluded_results")}},
        "exceptions": [{"id": x.id, "item": x.item_ref, "decision": x.decision} for x in exc], "limits": f.get("limits") or t.limits, "evidence": f.get("evidence"), "justification": just, "followup": f.get("followup") or t.followup_work,
        "results_fingerprint": results_fingerprint(session, e, t), "concluded_version": t.version,
    }  # fmt: skip
    if t.conclusion != conclusion or t.conclusion_text.get("justification") != just:
        t.history = [
            *t.history,
            {
                "at": cm.now().isoformat(),
                "by": author,
                "version": t.version,
                "reason": "conclusion",
                "changes": {"conclusion": {"old": t.conclusion, "new": conclusion}},
            },
        ]
    t.conclusion, t.conclusion_text, t.conclusion_by, t.conclusion_at = conclusion, snap, author, cm.now()
    if t.work_state in {"planned", "preparing", "running"} and conclusion != "not_concluded":
        t.work_state = "executed"
        _sync_procedure(session, t)
    cm.record(
        session, e, "ic_test", t.id, "conclude", None, {"conclusion": conclusion}, author, justification=just
    )
    session.commit()
    return t


# ------------------------------------------------------------------ soumission, revue, instantane
def submit(session: Session, e: AuditEngagement, tid: str, author: str) -> IcTest:
    """Soumission a revue : fige un instantane date (`AuditWorkpaper`), termine la procedure du programme et vise le preparateur."""
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN:
        raise ConflictError("Test déjà soumis.")
    if t.conclusion == "not_concluded":
        raise ConflictError("Test non conclu : concluez (y compris « non concluant ») avant la soumission.")
    ver = cm.current_version_id(session, e)
    if ver is None:
        raise ConflictError("Aucune donnée importée : l'instantané de travail ne peut pas être figé.")
    if stale(session, e, t)["reasons"] and any(
        "résultats ont changé" in r for r in stale(session, e, t)["reasons"]
    ):
        raise ConflictError(
            "Les résultats ont changé depuis la conclusion : reconfirmez la conclusion avant la soumission."
        )
    c = rg.get_control(session, e, t.control_id)
    sample = active_sample(session, e, t.id)
    pop = session.get(IcPopulation, t.population_id) if t.population_id else None
    snapshot = {
        "kind": "control_test", "test": {"id": t.id, "title": t.title, "version": t.version, "objective": t.objective, "scope": t.scope, "period": [_iso(t.period_from), _iso(t.period_to)], "method": t.method, "sample_size": t.sample_size,
        "method_justification": t.method_justification, "size_justification": t.size_justification, "size_params": t.size_params, "exception_criteria": t.exception_criteria, "limits": t.limits},
        "control": {"id": c.id, "title": c.title, "version": c.version, "tested_version": t.control_version}, "population": pp.out(session, e, pop) if pop else None,
        "sample": sample_out(session, e, sample) if sample else None, "attributes": [attribute_out(a) for a in attributes_of(session, e, t.id)], "results": [result_out(r) for r in results_of(session, e, t.id)],
        "exceptions": [exception_out(session, x) for x in exceptions_of(session, e, t.id)], "statistics": stats(session, e, t), "coverage": coverage(session, e, t), "conclusion": {"value": t.conclusion, **(t.conclusion_text or {})},
        "frozen_by": author, "frozen_at": cm.now().isoformat(),
    }  # fmt: skip
    p = session.get(AuditProcedure, t.procedure_id) if t.procedure_id else None
    t.work_state = "submitted"
    t.review = {
        "submitted_by": author,
        "submitted_at": cm.now().isoformat(),
        "state": "submitted",
        "snapshot": _jsonable(
            snapshot
        ),  # instantane fige ; la feuille de travail est creee a l'approbation (jamais de feuille orpheline)
        "history": list((t.review or {}).get("history") or []),
    }
    _sync_procedure(session, t)
    session.flush()
    if p is not None:
        work.sign(session, e, p, "preparer", author)
    cm.record(
        session,
        e,
        "ic_test",
        t.id,
        "submit",
        None,
        {"frozen_results": len(results_of(session, e, t.id))},
        author,
    )
    session.commit()
    return t


def _jsonable(o: Any) -> Any:
    import json

    return json.loads(json.dumps(o, default=str))


def review_test(
    session: Session, e: AuditEngagement, tid: str, reviewer: str, decision: str, note: str | None
) -> IcTest:
    """Revue (visas declaratifs) : le reviseur doit etre une autre personne que le preparateur. La revue ne transforme jamais une
    conclusion insuffisamment etayee en conclusion valide : elle est independante du resultat professionnel."""
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state != "submitted":
        raise ConflictError("Le test n'est pas soumis à revue.")
    p = session.get(AuditProcedure, t.procedure_id) if t.procedure_id else None
    if decision == "correct":
        cm.clean(note, "Motif de la demande de correction", 5)
        t.work_state = "to_fix"
        t.review = {
            **t.review,
            "state": "to_fix",
            "snapshot": None,
            "reviewer": reviewer,
            "note": note,
            "at": cm.now().isoformat(),
            "history": [
                *(t.review.get("history") or []),
                {
                    "at": cm.now().isoformat(),
                    "by": reviewer,
                    "action": "correct",
                    "note": note,
                    "workpaper_id": t.review.get("workpaper_id"),
                },
            ],
        }
        _sync_procedure(session, t)
        session.flush()
    elif decision == "approve":
        if p is None:
            raise ConflictError("Procédure du programme introuvable.")
        work.sign(session, e, p, "reviewer", reviewer)
        ver = cm.current_version_id(session, e)
        if ver is None:
            raise ConflictError("Aucune donnée importée : l'instantané de travail ne peut pas être figé.")
        w = AuditWorkpaper(
            engagement_id=e.id,
            organization_id=e.organization_id,
            data_version_id=ver,
            kind="control_test",
            code=f"CT-{t.id[:8]}",
            title=t.title,
            result=t.review.get("snapshot") or {},
            engine_version=ENGINE,
            created_by=str(t.review.get("submitted_by") or reviewer),
        )
        session.add(w)
        session.flush()
        t.workpaper_ids = [*t.workpaper_ids, w.id]
        if p is not None:
            p.workpaper_ids = [*list(p.workpaper_ids or []), w.id]
        if w is not None:
            raw = [x for x in exceptions_of(session, e, t.id)]
            status = {
                "effective": "no_exception" if not raw else "explained",
                "deficient": "unresolved",
                "inconclusive": "not_concluded",
            }.get(t.conclusion, "not_concluded")
            svc.add_review(
                session, e, w, status, f"{CONCLUSIONS[t.conclusion]} — {note or 'revu'}", reviewer, None
            )
        t.work_state = "reviewed"
        t.review = {
            **t.review,
            "state": "reviewed",
            "reviewer": reviewer,
            "note": note,
            "at": cm.now().isoformat(),
            "history": [
                *(t.review.get("history") or []),
                {
                    "at": cm.now().isoformat(),
                    "by": reviewer,
                    "action": "approve",
                    "note": note,
                    "workpaper_id": t.review.get("workpaper_id"),
                },
            ],
        }
    else:
        raise ValidationFailure("Décision de revue inconnue (approuver, corriger).")
    cm.record(
        session, e, "ic_test", t.id, "review", None, {"decision": decision}, reviewer, justification=note
    )
    session.commit()
    return t


def finalize(session: Session, e: AuditEngagement, tid: str, author: str) -> IcTest:
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state != "reviewed":
        raise ConflictError("Seul un test revu peut être finalisé (conclu).")
    t.work_state = "concluded"
    cm.record(session, e, "ic_test", t.id, "finalize", None, None, author)
    session.commit()
    return t


# ------------------------------------------------------------------ sortie
def out(session: Session, e: AuditEngagement, t: IcTest, detail: bool = False) -> dict[str, Any]:
    c = session.get(IcControl, t.control_id)
    p = session.get(AuditProcedure, t.procedure_id) if t.procedure_id else None
    task = session.get(PlanTask, t.plan_task_id) if t.plan_task_id else None
    pop = session.get(IcPopulation, t.population_id) if t.population_id else None
    s = active_sample(session, e, t.id)
    st = stats(session, e, t)
    d = {
        "id": t.id, "control_id": t.control_id, "control_title": c.title if c else None, "control_version": t.control_version, "current_control_version": c.version if c else None, "title": t.title, "objective": t.objective,
        "risk_ids": t.risk_ids, "assertions": t.assertions, "cycle_keys": t.cycle_keys, "process_ids": t.process_ids, "scope": t.scope, "period_from": _iso(t.period_from), "period_to": _iso(t.period_to), "owner": t.owner,
        "population_id": t.population_id, "population_title": pop.title if pop else None, "sampling_unit": t.sampling_unit, "method": t.method, "method_label": sm.METHODS.get(t.method or ""), "sample_size": t.sample_size,
        "method_justification": t.method_justification, "size_justification": t.size_justification, "size_params": t.size_params, "exception_criteria": t.exception_criteria, "expected_evidence": t.expected_evidence,
        "limits": t.limits, "due_date": _iso(t.due_date), "plan_task_id": t.plan_task_id, "plan_task": {"title": task.title, "owner_id": task.owner_id, "start_date": _iso(task.start_date), "end_date": _iso(task.end_date), "status": task.status} if task else None,
        "procedure": {"id": p.id, "status": p.status, "prepared_by": p.prepared_by, "reviewed_by": p.reviewed_by, "nature": "Test du contrôle interne (distinct d'un test substantif)"} if p else None, "reuse_of": t.reuse_of,
        "work_state": t.work_state, "work_state_label": WORK_STATES[t.work_state], "decision": t.decision, "decision_label": DECISIONS[t.decision], "decision_note": t.decision_note, "conclusion": t.conclusion,
        "conclusion_label": CONCLUSIONS[t.conclusion], "conclusion_text": t.conclusion_text, "conclusion_by": t.conclusion_by, "workpaper_ids": t.workpaper_ids, "review": t.review, "version": t.version, "stale": stale(session, e, t),
        "stats": {k: st[k] for k in ("population_size", "selected", "examined", "fully_tested", "partially_tested", "not_testable_items", "items_with_exception", "exception_results", "unconcluded_results", "auto_pending")},
        "sample": {"method": s.method, "kind": s.kind, "count": len([i for i in s.items if i["status"] != "replaced"])} if s else None, "attribute_count": len(attributes_of(session, e, t.id)),
        "incomplete": bool(st["attribute_results"]["not_tested"]) and t.conclusion != "not_concluded", "created_by": t.created_by, "history": t.history,
    }  # fmt: skip
    if detail:
        d.update({"attributes": [attribute_out(a) for a in attributes_of(session, e, t.id)], "sample_detail": sample_out(session, e, s) if s else None, "statistics": st, "coverage": coverage(session, e, t),
                  "exceptions": [exception_out(session, x) for x in exceptions_of(session, e, t.id)], "population": pp.out(session, e, pop) if pop else None, "note": NOTE})  # fmt: skip
    return d


def listing(session: Session, e: AuditEngagement, control_id: str | None = None) -> list[dict[str, Any]]:
    q = (
        select(IcTest)
        .where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None))
        .order_by(IcTest.created_at)
    )
    return [out(session, e, t) for t in session.scalars(q) if not control_id or t.control_id == control_id]


def index(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Index LEGER des tests (lecture seule, presentation) : identifiants, liens et exceptions, sans echantillon ni statistiques.
    Sert au panneau de provenance, qui n'a pas besoin des quelque 300 Ko par test de la liste complete. Aucune ecriture, aucune
    synchronisation : les memes lignes que `listing`, projetees plus simplement."""
    exc: dict[str, list[IcException]] = {}
    for x in session.scalars(select(IcException).where(IcException.engagement_id == e.id, IcException.removed_at.is_(None))):
        exc.setdefault(x.test_id, []).append(x)
    q = select(IcTest).where(IcTest.engagement_id == e.id, IcTest.removed_at.is_(None)).order_by(IcTest.created_at)
    return [
        {
            "id": t.id, "title": t.title, "control_id": t.control_id, "risk_ids": t.risk_ids, "work_state": t.work_state, "work_state_label": WORK_STATES.get(t.work_state, t.work_state),
            "conclusion": t.conclusion, "conclusion_label": CONCLUSIONS.get(t.conclusion, t.conclusion), "period_from": _iso(t.period_from), "period_to": _iso(t.period_to),
            "objective": t.objective, "limits": t.limits,
            "exceptions": [{"id": x.id, "item_ref": x.item_ref, "decision": x.decision, "decision_label": EXC_DECISIONS.get(x.decision, x.decision), "evidence_ids": x.evidence_ids, "risk_ids": x.risk_ids,
                            "expected_value": x.expected_value, "observed_value": x.observed_value, "explanation": x.explanation, "decision_note": x.decision_note} for x in exc.get(t.id, [])],
        }
        for t in session.scalars(q)
    ]


def add_reuse(
    session: Session, e: AuditEngagement, tid: str, author: str, cycle_key: str, justification: str | None
) -> IcTest:
    """Reutilisation EXPLICITE et justifiee d'un test pour un autre cycle d'usage du meme controle (controle partage)."""
    svc.ensure_open(e)
    t = _t(session, e, tid)
    c = rg.get_control(session, e, t.control_id)
    why = cm.clean(
        justification, "Justification de la réutilisation (périmètre, période, version du contrôle)", 10
    )
    if cycle_key not in rg.affected_cycles(session, e, c):
        raise ValidationFailure("Ce cycle n'est pas un usage du contrôle.")
    if cycle_key in (t.cycle_keys or []) or any(r["cycle_key"] == cycle_key for r in t.reuse_of):
        raise ConflictError("Cycle déjà couvert par ce test.")
    if t.control_version != c.version:
        raise ConflictError(
            "Le contrôle a changé de version depuis le test : la réutilisation exige une décision préalable sur la nouvelle version."
        )
    t.reuse_of = [
        *t.reuse_of,
        {
            "cycle_key": cycle_key,
            "justification": why,
            "by": author,
            "at": cm.now().isoformat(),
            "control_version": c.version,
        },
    ]
    cm.record(session, e, "ic_test", t.id, "reuse", None, {"cycle": cycle_key}, author, justification=why)
    session.commit()
    return t


def remove_test(session: Session, e: AuditEngagement, tid: str, author: str) -> None:
    svc.ensure_open(e)
    t = _t(session, e, tid)
    if t.work_state in FROZEN or results_of(session, e, tid):
        raise ConflictError(
            "Test comportant des résultats ou figé : il ne peut pas être retiré (conservation des travaux)."
        )
    t.removed_at = cm.now()
    cm.record(session, e, "ic_test", t.id, "remove", {"title": t.title}, None, author)
    session.commit()
