"""Autorisations et validations (LOT D) : regles d'autorisation STRUCTUREES, delegations, coherence, resolution deterministe des autorites.

Les regles et delegations de l'etape II (`kn_procedure.rules`, `kn_actor.delegations`) restent la source : ce module les STRUCTURE sur
decision de l'auditeur (texte original, source, version et decision conserves), sans jamais convertir automatiquement un texte ambigu.
Tous les calculs monetaires utilisent `Decimal`. Une devise differente donne un etat NON RESOLU (aucune conversion). « Aucune regle
documentee » n'est pas « aucune autorisation requise ». Une contradiction reste non resolue tant que l'auditeur ne l'a pas tranchee par
decision motivee : le moteur ne choisit jamais la regle la plus restrictive ni la plus permissive. Aucun LLM, aucune conclusion."""

import hashlib
import json
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import evid, org
from app.control import pop as pp
from app.core.errors import ConflictError, ValidationFailure
from app.knowledge import structure as st2
from app.persistence.knowledge_models import KnActor, KnEvidence, KnProcedure, KnProcess
from app.persistence.lotd_models import IcAuthDelegation, IcAuthRule
from app.persistence.models import AuditEngagement
from app.planning import common as cm

MODES = {
    "simple": "Validation simple (une seule autorité)",
    "alternative": "Validation alternative (l'une des autorités)",
    "joint": "Validation conjointe (toutes les autorités, sans ordre imposé)",
    "successive": "Validation successive (ordre déterminé)",
}
COND_OPS = {"eq", "ne", "in", "gte", "lte", "gt", "lt"}
STATES = {
    "resolved": "Autorité résolue", "multiple_possible": "Plusieurs autorités possibles", "multi_required": "Autorisation multiple requise", "rule_ambiguous": "Règle ambiguë",
    "delegation_ambiguous": "Délégation ambiguë", "insufficient_data": "Données insuffisantes", "no_rule": "Aucune règle documentée", "not_applicable": "Non applicable (décision motivée de l'auditeur)",
}  # fmt: skip
RULE_EDITABLE = [
    "title", "operation", "process_id", "cycle_keys", "org_scope", "authorities", "validation_mode", "prior_required", "min_amount", "max_amount", "min_inclusive", "max_inclusive", "currency",
    "valid_from", "valid_to", "conditions", "unresolved_conditions", "exceptions", "expected_documents", "validation_means", "basis", "evidence_ids",
]  # fmt: skip
DEL_EDITABLE = [
    "from_actor_id", "to_actor_id", "power", "nature", "scope", "operations", "process_ids", "max_amount", "currency", "valid_from", "valid_to", "conditions", "restrictions", "subdelegation",
    "replaces_holder", "source", "evidence_ids", "basis",
]  # fmt: skip
RELEVANT_KINDS = {"ceiling", "validation", "delegation"}
NOTE = (
    "Les règles structurées reprennent des règles RÉELLES de l'entité (aucun seuil générique n'est proposé). Un texte ambigu n'est jamais converti "
    "automatiquement ; une lacune de couverture entre deux seuils n'implique pas qu'aucune autorisation ne soit nécessaire ; une contradiction "
    "reste non résolue jusqu'à décision motivée."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if d else None


def _h(obj: Any) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()[:40]  # noqa: S324


def _hist(row: Any, author: str, action: str, **extra: Any) -> None:
    row.history = [*(row.history or []), {"at": cm.now().isoformat(), "by": author, "action": action, **extra}]


def _dec(v: Any, what: str) -> Decimal | None:
    if v in (None, ""):
        return None
    if isinstance(v, bool):
        raise ValidationFailure(f"{what} : montant invalide.")
    if isinstance(v, float):
        raise ValidationFailure(f"{what} : un montant ne se saisit jamais en nombre flottant (utiliser un texte décimal).")
    d = v if isinstance(v, Decimal) else pp.parse_amount(v)
    if d is None or not d.is_finite():
        raise ValidationFailure(f"{what} : montant invalide.")
    return d


def _date(v: Any, what: str) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError as exc:
        raise ValidationFailure(f"{what} : date invalide (AAAA-MM-JJ).") from exc


def _cur(v: Any) -> str | None:
    s = str(v or "").strip().upper()
    if not s:
        return None
    if len(s) != 3 or not s.isalpha():
        raise ValidationFailure("Devise : code à trois lettres (ex. XOF).")
    return s


# ------------------------------------------------------------------ sources de l'etape II
def source_rules(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Regles de l'etape II avec leur etat de structuration (aucune duplication : lien par procedure et indice)."""
    structured: dict[tuple[str, int], list[IcAuthRule]] = {}
    for r in rules_of(session, e):
        if r.procedure_id is not None and r.rule_index is not None:
            structured.setdefault((r.procedure_id, r.rule_index), []).append(r)
    out = []
    for x in st2.authorisation_rules(session, e):
        lk = structured.get((x["procedure_id"], x["rule_index"]), [])
        out.append({**x, "relevant": x.get("kind") in RELEVANT_KINDS, "fingerprint": _src_fp(x), "structured": [{"id": r.id, "key": r.key, "state": r.state, "status": rule_status(session, e, r)["status"]} for r in lk],
                    "to_structure": not lk and x.get("kind") in RELEVANT_KINDS})  # fmt: skip
    return out


def _src_fp(x: dict[str, Any]) -> str:
    return _h([x.get(k) for k in ("text", "value", "currency", "authority_id", "operation", "scope", "valid_from", "valid_to", "procedure_version", "basis", "kind")])


def source_delegations(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    linked = {(d.source_actor_id, d.source_index): d for d in delegations_of(session, e) if d.source_actor_id is not None}
    out = []
    for x in st2.delegations(session, e):
        lk = linked.get((x["actor_id"], x["index"]))
        out.append({**x, "fingerprint": _src_h_del(x), "structured": {"id": lk.id, "state": lk.state} if lk else None, "to_structure": lk is None})
    return out


def _src_h_del(x: dict[str, Any]) -> str:
    return _h([x.get(k) for k in ("holder", "to", "to_id", "scope", "authority", "valid_from", "valid_to", "basis", "source")])


# ------------------------------------------------------------------ regles d'autorisation
def rules_of(session: Session, e: AuditEngagement) -> list[IcAuthRule]:
    return list(session.scalars(select(IcAuthRule).where(IcAuthRule.engagement_id == e.id, IcAuthRule.removed_at.is_(None)).order_by(IcAuthRule.created_at)))


def _rule(session: Session, e: AuditEngagement, rid: str) -> IcAuthRule:
    r: IcAuthRule = cm.get_row(session, IcAuthRule, rid, e, "Règle d'autorisation")
    if r.removed_at is not None:
        raise ValidationFailure("Règle retirée.")
    return r


def _check_authorities(session: Session, e: AuditEngagement, auth: Any) -> list[dict[str, Any]]:
    if auth in (None, ""):
        return []
    if not isinstance(auth, list):
        raise ValidationFailure("Autorités : liste attendue.")
    out = []
    for i, a in enumerate(auth):
        aid = a.get("actor_id") if isinstance(a, dict) else a
        cm.get_row(session, KnActor, str(aid), e, "Autorité")
        out.append({"actor_id": str(aid), "order": int(a.get("order", i + 1)) if isinstance(a, dict) else i + 1})
    return out


def _check_conditions(raw: Any) -> list[dict[str, Any]]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise ValidationFailure("Conditions : liste attendue.")
    out = []
    for c in raw:
        if not isinstance(c, dict) or not c.get("field") or c.get("op") not in COND_OPS or c.get("value") in (None, ""):
            raise ValidationFailure("Condition exécutable : champ, opérateur (" + ", ".join(sorted(COND_OPS)) + ") et valeur explicites obligatoires.")
        out.append({"field": str(c["field"]), "op": c["op"], "value": c["value"]})
    return out


def _norm_fields(session: Session, e: AuditEngagement, f: dict[str, Any], editable: list[str], kind: str) -> dict[str, Any]:
    out = {k: v for k, v in f.items() if k in editable}
    for k in ("min_amount", "max_amount"):
        if k in out:
            out[k] = _dec(out[k], k)
    for k in ("valid_from", "valid_to"):
        if k in out:
            out[k] = _date(out[k], k)
    if "currency" in out:
        out["currency"] = _cur(out["currency"])
    if "authorities" in out:
        out["authorities"] = _check_authorities(session, e, out["authorities"])
    if "conditions" in out and kind == "rule":
        out["conditions"] = _check_conditions(out["conditions"])
    if "validation_mode" in out and out["validation_mode"] not in MODES:
        raise ValidationFailure("Mode de validation inconnu (" + ", ".join(MODES) + ").")
    if "basis" in out and out["basis"] not in {"formal", "declared", "observed"}:
        raise ValidationFailure("Base inconnue (formalisée, déclarée, observée).")
    if "process_id" in out and out["process_id"]:
        cm.get_row(session, KnProcess, out["process_id"], e, "Processus")
    if "evidence_ids" in out:
        cm.ids_in_mission(session, KnEvidence, list(out["evidence_ids"] or []), e, "Preuve")
    for k in ("from_actor_id", "to_actor_id"):
        if out.get(k):
            cm.get_row(session, KnActor, out[k], e, "Acteur")
    if "process_ids" in out:
        cm.ids_in_mission(session, KnProcess, list(out["process_ids"] or []), e, "Processus")
    if out.get("nature") and out["nature"] not in org.NATURES:
        raise ValidationFailure("Nature de responsabilité inconnue.")
    return out


def structure_rule(session: Session, e: AuditEngagement, author: str, procedure_id: str | None = None, rule_index: int | None = None, **f: Any) -> IcAuthRule:
    """Cree une regle STRUCTUREE (brouillon) : a partir d'une regle textuelle de l'etape II (texte, source, version conserves) ou directe.
    Rien n'est rempli automatiquement : montant, devise, bornes, autorite et conditions sont saisis par l'auditeur."""
    svc.ensure_open(e)
    c = _norm_fields(session, e, f, RULE_EDITABLE, "rule")
    src: dict[str, Any] = {}
    if procedure_id is not None:
        p: KnProcedure = cm.get_row(session, KnProcedure, procedure_id, e, "Procédure")
        if rule_index is None or not 0 <= rule_index < len(p.rules or []):
            raise ValidationFailure("Indice de règle de procédure invalide.")
        raw = p.rules[rule_index]
        flat = next((x for x in st2.authorisation_rules(session, e) if x["procedure_id"] == p.id and x["rule_index"] == rule_index), {})
        src = {"procedure_id": p.id, "rule_index": rule_index, "source_text": raw.get("text"), "source_snapshot": {k: raw.get(k) for k in st2.RULE_KEYS}, "source_fingerprint": _src_fp(flat) if flat else None, "procedure_version": p.version}
        c.setdefault("title", (raw.get("text") or "")[:120])
        c.setdefault("basis", raw.get("basis") or "formal")
    if not str(c.get("title") or "").strip():
        raise ValidationFailure("Intitulé obligatoire.")
    n = len(rules_of(session, e)) + 1
    r = IcAuthRule(engagement_id=e.id, key=f"AUT-{n:02d}", state="draft", created_by=author, history=[], conflicts=[], **src, **c)
    session.add(r)
    session.flush()
    _hist(r, author, "create", source=bool(src))
    cm.record(session, e, "ic_auth_rule", r.id, "create", None, {"key": r.key, "from_source": bool(src)}, author)
    session.commit()
    return r


def update_rule(session: Session, e: AuditEngagement, rid: str, author: str, reason: str | None = None, **f: Any) -> IcAuthRule:
    svc.ensure_open(e)
    r = _rule(session, e, rid)
    c = _norm_fields(session, e, f, RULE_EDITABLE, "rule")
    ch = {k: v for k, v in c.items() if getattr(r, k) != v}
    if not ch:
        return r
    why = cm.clean(reason, "Justification de la modification", 10)
    prev = {k: getattr(r, k) for k in RULE_EDITABLE}
    for k, v in ch.items():
        setattr(r, k, v)
    _hist(r, author, "update", version=r.version, reason=why, previous={k: (str(v) if isinstance(v, Decimal | date) else v) for k, v in prev.items()})
    r.version += 1
    if r.state == "structured":
        r.state, r.review_state = "draft", "draft"  # toute modification de fond exige une nouvelle decision de structuration
    cm.record(session, e, "ic_auth_rule", r.id, "update", {k: str(prev[k])[:80] for k in ch}, {"version": r.version}, author, justification=why)
    session.commit()
    return r


def set_rule_state(session: Session, e: AuditEngagement, rid: str, author: str, state: str, note: str | None) -> IcAuthRule:
    svc.ensure_open(e)
    r = _rule(session, e, rid)
    if state not in {"draft", "structured", "retired"}:
        raise ValidationFailure("État inconnu (draft, structured, retired).")
    why = cm.clean(note, "Décision de structuration (conserve la décision de l'auditeur)", 15)
    if state == "structured":
        chk = check_rule(session, e, r)
        if chk["errors"]:
            raise ConflictError("Structuration refusée : " + " ; ".join(chk["errors"]))
    old = r.state
    r.state, r.structured_by, r.structured_note = state, author, why
    _hist(r, author, "state", **{"from": old, "to": state, "note": why})
    cm.record(session, e, "ic_auth_rule", r.id, "state", {"state": old}, {"state": state}, author, justification=why)
    session.commit()
    return r


def _intervals_overlap(a: IcAuthRule, b: IcAuthRule) -> bool:
    return _amount_overlap(a.min_amount, a.min_inclusive, a.max_amount, a.max_inclusive, b.min_amount, b.min_inclusive, b.max_amount, b.max_inclusive)


def _amount_overlap(amin: Decimal | None, ain: bool, amax: Decimal | None, aax: bool, bmin: Decimal | None, bin_: bool, bmax: Decimal | None, bax: bool) -> bool:
    # borne basse commune = la plus haute ; borne haute commune = la plus basse ; l'egalite exige deux bornes inclusives
    lo, lo_in = _max_low(amin, ain, bmin, bin_)
    hi, hi_in = _min_high(amax, aax, bmax, bax)
    if lo is None or hi is None:
        return True
    return lo < hi or (lo == hi and lo_in and hi_in)


def _max_low(a: Decimal | None, ai: bool, b: Decimal | None, bi: bool) -> tuple[Decimal | None, bool]:
    if a is None:
        return b, bi
    if b is None:
        return a, ai
    if a == b:
        return a, ai and bi
    return (a, ai) if a > b else (b, bi)


def _min_high(a: Decimal | None, ai: bool, b: Decimal | None, bi: bool) -> tuple[Decimal | None, bool]:
    if a is None:
        return b, bi
    if b is None:
        return a, ai
    if a == b:
        return a, ai and bi
    return (a, ai) if a < b else (b, bi)


def check_rule(session: Session, e: AuditEngagement, r: IcAuthRule) -> dict[str, Any]:
    """Controles de coherence STRUCTURELS d'une regle : erreurs (non executable), ambiguites, obsolescence. Aucune valeur n'est corrigee."""
    err: list[str] = []
    amb: list[str] = []
    stale: list[str] = []
    if not (r.operation or "").strip():
        err.append("Nature d'opération manquante")
    auths = r.authorities or []
    if not auths:
        err.append("Autorité manquante")
    else:
        for a in auths:
            ac = session.get(KnActor, a["actor_id"])
            if ac is None or ac.removed_at is not None or ac.engagement_id != e.id:
                err.append("Autorité supprimée ou introuvable")
        mode_n = {"simple": (1, 1), "alternative": (2, 99), "joint": (2, 99), "successive": (2, 99)}[r.validation_mode]
        if not mode_n[0] <= len(auths) <= mode_n[1]:
            err.append(f"Mode « {MODES[r.validation_mode]} » : {mode_n[0]} autorité(s) au moins attendue(s)" if mode_n[1] == 99 else "Validation simple : une seule autorité")
        if r.validation_mode == "successive" and len({a["order"] for a in auths}) != len(auths):
            err.append("Validation successive : ordre des autorités à préciser (valeurs distinctes)")
    has_bounds = r.min_amount is not None or r.max_amount is not None
    if has_bounds and not r.currency:
        err.append("Devise manquante alors qu'un seuil est renseigné (aucune devise n'est supposée)")
    if r.min_amount is not None and r.max_amount is not None:
        if r.min_amount > r.max_amount:
            err.append("Seuil invalide : borne basse supérieure à la borne haute")
        elif r.min_amount == r.max_amount and not (r.min_inclusive and r.max_inclusive):
            err.append("Bornes incohérentes : intervalle vide (égalité avec une borne exclue)")
    if any(v is not None and v < 0 for v in (r.min_amount, r.max_amount)):
        err.append("Seuil invalide : montant négatif")
    if r.valid_from and r.valid_to and r.valid_to < r.valid_from:
        err.append("Dates incohérentes : fin de validité antérieure au début")
    if (r.unresolved_conditions or "").strip():
        amb.append("Conditions non résolues (texte non exécutable) : la règle est ambiguë tant qu'elles ne sont pas structurées ou levées par l'auditeur")
    if r.procedure_id:
        p = session.get(KnProcedure, r.procedure_id)
        if p is None or p.removed_at is not None or r.rule_index is None or r.rule_index >= len(p.rules or []):
            stale.append("Règle ou procédure source supprimée")
        else:
            flat = next((x for x in st2.authorisation_rules(session, e) if x["procedure_id"] == p.id and x["rule_index"] == r.rule_index), None)
            if flat and r.source_fingerprint and _src_fp(flat) != r.source_fingerprint:
                stale.append("Règle ou procédure source modifiée depuis la structuration")
            elif p.version and r.procedure_version and p.version != r.procedure_version:
                stale.append("Version de la procédure source modifiée")
    return {"errors": err, "ambiguities": amb, "stale": stale}


def rule_status(session: Session, e: AuditEngagement, r: IcAuthRule) -> dict[str, Any]:
    chk = check_rule(session, e, r)
    if r.state == "retired":
        status = "retired"
    elif r.state == "draft":
        status = "draft"
    elif chk["stale"]:
        status = "obsolete"
    elif chk["errors"]:
        status = "invalid"
    elif chk["ambiguities"]:
        status = "ambiguous"
    else:
        status = "ready"
    return {"status": status, **chk}


STATUS_LABELS = {"draft": "À structurer (brouillon)", "ready": "Structurée", "ambiguous": "Ambiguë", "obsolete": "Obsolète (source modifiée)", "invalid": "Incohérente", "retired": "Retirée"}


def reconfirm_rule(session: Session, e: AuditEngagement, rid: str, author: str, note: str | None) -> IcAuthRule:
    """Reconfirmation motivee apres modification de la source : contenu maintenu, references actualisees, ancien etat conserve."""
    svc.ensure_open(e)
    r = _rule(session, e, rid)
    chk = check_rule(session, e, r)
    if not chk["stale"]:
        raise ConflictError("Aucun changement de source à prendre en compte.")
    if any("supprimée" in s for s in chk["stale"]):
        raise ConflictError("La source est supprimée : modifiez ou retirez la règle au lieu de la reconfirmer.")
    why = cm.clean(note, "Justification de la reconfirmation", 15)
    p = session.get(KnProcedure, r.procedure_id) if r.procedure_id else None
    flat = next((x for x in st2.authorisation_rules(session, e) if p and x["procedure_id"] == p.id and x["rule_index"] == r.rule_index), None)
    _hist(r, author, "reconfirm", note=why, previous={"source_fingerprint": r.source_fingerprint, "procedure_version": r.procedure_version, "version": r.version})
    if flat and p:
        r.source_fingerprint, r.procedure_version, r.source_text, r.source_snapshot = _src_fp(flat), p.version, p.rules[r.rule_index or 0].get("text"), {k: p.rules[r.rule_index or 0].get(k) for k in st2.RULE_KEYS}
    r.version += 1
    cm.record(session, e, "ic_auth_rule", r.id, "reconfirm", None, {"version": r.version}, author, justification=why)
    evid.acknowledge_reconfirmation(session, e, "auth_rule", r.id, author, why)
    session.commit()
    return r


def decide_conflict(session: Session, e: AuditEngagement, rid: str, author: str, other_id: str, decision: str, note: str | None) -> IcAuthRule:
    """Decision MOTIVEE de l'auditeur sur deux regles contradictoires : « prevaut » ou « cede » ; sans decision le moteur reste non resolu."""
    svc.ensure_open(e)
    r = _rule(session, e, rid)
    o = _rule(session, e, other_id)
    if decision not in {"prevails", "yields"}:
        raise ValidationFailure("Décision inconnue (prevails, yields).")
    why = cm.clean(note, "Motivation de la décision sur la contradiction", 20)
    r.conflicts = [x for x in r.conflicts or [] if x["other_rule_id"] != o.id] + [{"other_rule_id": o.id, "other_version": o.version, "own_version": r.version, "decision": decision, "note": why, "by": author, "at": cm.now().isoformat()}]
    _hist(r, author, "conflict", other=o.key, decision=decision, note=why)
    cm.record(session, e, "ic_auth_rule", r.id, "conflict", None, {"other": o.key, "decision": decision}, author, justification=why)
    session.commit()
    return r


def rule_out(session: Session, e: AuditEngagement, r: IcAuthRule) -> dict[str, Any]:
    stt = rule_status(session, e, r)
    actors = {a.id: a.name for a in session.scalars(select(KnActor).where(KnActor.engagement_id == e.id))}
    proc = session.get(KnProcedure, r.procedure_id) if r.procedure_id else None
    return {
        "id": r.id, "key": r.key, "title": r.title, "operation": r.operation, "process_id": r.process_id, "cycle_keys": r.cycle_keys, "org_scope": r.org_scope,
        "authorities": [{**a, "name": actors.get(a["actor_id"], "(supprimée)")} for a in r.authorities or []], "validation_mode": r.validation_mode, "mode_label": MODES.get(r.validation_mode),
        "prior_required": r.prior_required, "min_amount": str(r.min_amount) if r.min_amount is not None else None, "max_amount": str(r.max_amount) if r.max_amount is not None else None, "min_inclusive": r.min_inclusive, "max_inclusive": r.max_inclusive,
        "currency": r.currency, "valid_from": _iso(r.valid_from), "valid_to": _iso(r.valid_to), "conditions": r.conditions, "unresolved_conditions": r.unresolved_conditions, "exceptions": r.exceptions, "expected_documents": r.expected_documents,
        "validation_means": r.validation_means, "basis": r.basis, "evidence_ids": r.evidence_ids, "procedure_id": r.procedure_id, "procedure_title": proc.title if proc else None, "rule_index": r.rule_index, "source_text": r.source_text,
        "source_snapshot": r.source_snapshot, "procedure_version": r.procedure_version, "state": r.state, "status": stt["status"], "status_label": STATUS_LABELS[stt["status"]], "errors": stt["errors"], "ambiguities": stt["ambiguities"], "stale": stt["stale"],
        "conflicts": r.conflicts, "structured_by": r.structured_by, "structured_note": r.structured_note, "version": r.version, "history": r.history, "interval": interval_label(r),
    }  # fmt: skip


def interval_label(r: IcAuthRule) -> str:
    lo = "sans limite inférieure" if r.min_amount is None else (f"à partir de {r.min_amount.normalize():f} (inclus)" if r.min_inclusive else f"strictement supérieur à {r.min_amount.normalize():f}")
    hi = "sans limite supérieure" if r.max_amount is None else (f"jusqu'à {r.max_amount.normalize():f} (inclus)" if r.max_inclusive else f"strictement inférieur à {r.max_amount.normalize():f}")
    cur = f" {r.currency}" if r.currency else ""
    return f"{lo} ; {hi}{cur}"


def listing(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [rule_out(session, e, r) for r in rules_of(session, e)]


def rule_set_checks(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Coherence de l'ENSEMBLE des regles structurees : chevauchements d'intervalles, lacunes de couverture, contradictions. Une lacune
    n'implique jamais qu'aucune autorisation n'est necessaire ; une contradiction reste non resolue."""
    rs = [r for r in rules_of(session, e) if r.state == "structured" and not check_rule(session, e, r)["errors"]]
    groups: dict[tuple[str, str, str], list[IcAuthRule]] = {}
    for r in rs:
        groups.setdefault((cm.fold(r.operation), r.process_id or "", r.currency or ""), []).append(r)
    overlaps: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    contradictions: list[dict[str, Any]] = []
    for (_op, _proc, cur), g in groups.items():
        for i, a in enumerate(g):
            for b in g[i + 1 :]:
                if _periods_overlap(a, b) and _intervals_overlap(a, b):
                    sig_a, sig_b = _sig(a), _sig(b)
                    entry = {"operation": a.operation, "rules": [a.key, b.key], "rule_ids": [a.id, b.id], "same_outcome": sig_a == sig_b}
                    overlaps.append(entry)
                    if sig_a != sig_b and not _decided(a, b):
                        contradictions.append({**entry, "state": "non résolue : décision motivée de l'auditeur requise (aucune règle n'est choisie par le moteur)"})
        bounded = sorted([r for r in g if not (r.conditions)], key=lambda r: (r.min_amount is not None, r.min_amount or Decimal(0)))
        cover_hi: Decimal | None = None
        cover_in = False
        started = False
        for r in bounded:
            if not started:
                if r.min_amount is not None:
                    gaps.append({"operation": r.operation, "currency": cur, "before": r.key, "note": f"Aucune règle structurée en dessous de {r.min_amount.normalize():f} : n'implique pas qu'aucune autorisation ne soit requise"})
                started = True
            elif cover_hi is not None and r.min_amount is not None and (r.min_amount > cover_hi or (r.min_amount == cover_hi and not cover_in and not r.min_inclusive)):
                gaps.append({"operation": r.operation, "currency": cur, "between": [cover_hi.normalize().__format__("f"), r.min_amount.normalize().__format__("f")], "before": r.key, "note": "Intervalle non couvert entre deux seuils : n'implique pas qu'aucune autorisation ne soit requise"})
            if r.max_amount is None:
                cover_hi, cover_in = None, True
                break
            if cover_hi is None or r.max_amount > cover_hi or (r.max_amount == cover_hi and r.max_inclusive):
                cover_hi, cover_in = r.max_amount, r.max_inclusive
    return {"overlaps": overlaps, "gaps": gaps, "contradictions": contradictions, "note": NOTE}


def _periods_overlap(a: IcAuthRule, b: IcAuthRule) -> bool:
    if a.valid_to and b.valid_from and a.valid_to < b.valid_from:
        return False
    return not (b.valid_to and a.valid_from and b.valid_to < a.valid_from)


def _sig(r: IcAuthRule) -> Any:
    return (r.validation_mode, sorted((a["actor_id"], a["order"]) for a in r.authorities or []), r.prior_required)


def _decided(a: IcAuthRule, b: IcAuthRule) -> bool:
    for x, y in ((a, b), (b, a)):
        for c in x.conflicts or []:
            if c["other_rule_id"] == y.id and c.get("decision") in {"prevails", "yields"} and c.get("other_version") == y.version and c.get("own_version") == x.version:
                return True
    return False


# ------------------------------------------------------------------ delegations
def delegations_of(session: Session, e: AuditEngagement) -> list[IcAuthDelegation]:
    return list(session.scalars(select(IcAuthDelegation).where(IcAuthDelegation.engagement_id == e.id, IcAuthDelegation.removed_at.is_(None)).order_by(IcAuthDelegation.created_at)))


def _del(session: Session, e: AuditEngagement, did: str) -> IcAuthDelegation:
    d: IcAuthDelegation = cm.get_row(session, IcAuthDelegation, did, e, "Délégation")
    if d.removed_at is not None:
        raise ValidationFailure("Délégation retirée.")
    return d


def structure_delegation(session: Session, e: AuditEngagement, author: str, source_actor_id: str | None = None, source_index: int | None = None, **f: Any) -> IcAuthDelegation:
    """Complete une delegation declaree (etape II) ou en cree une directement, SANS inventer de donnees : les champs absents restent vides."""
    svc.ensure_open(e)
    c = _norm_fields(session, e, f, DEL_EDITABLE, "delegation")
    for k in ("subdelegation", "replaces_holder"):
        if c.get(k) and c[k] not in ({"allowed", "forbidden", "unknown"} if k == "subdelegation" else {"yes", "no", "unknown"}):
            raise ValidationFailure(f"Valeur inconnue pour {k}.")
    src: dict[str, Any] = {}
    if source_actor_id is not None:
        a: KnActor = cm.get_row(session, KnActor, source_actor_id, e, "Titulaire")
        if source_index is None or not 0 <= source_index < len(a.delegations or []):
            raise ValidationFailure("Indice de délégation invalide.")
        raw = a.delegations[source_index]
        flat = next((x for x in st2.delegations(session, e) if x["actor_id"] == a.id and x["index"] == source_index), {})
        src = {"source_actor_id": a.id, "source_index": source_index, "source_fingerprint": _src_h_del(flat) if flat else None}
        c.setdefault("from_actor_id", raw.get("from_id") or a.id)
        if raw.get("to_id"):
            c.setdefault("to_actor_id", raw["to_id"])
        c.setdefault("scope", raw.get("scope"))
        c.setdefault("source", raw.get("source"))
        c.setdefault("basis", raw.get("basis", "declared"))
        c.setdefault("valid_from", _date(raw.get("valid_from"), "valid_from"))
        c.setdefault("valid_to", _date(raw.get("valid_to"), "valid_to"))
    d = IcAuthDelegation(engagement_id=e.id, created_by=author, history=[], state="draft", **src, **c)
    session.add(d)
    session.flush()
    _hist(d, author, "create", source=bool(src))
    cm.record(session, e, "ic_auth_delegation", d.id, "create", None, {"from_source": bool(src)}, author)
    session.commit()
    return d


def update_delegation(session: Session, e: AuditEngagement, did: str, author: str, reason: str | None = None, **f: Any) -> IcAuthDelegation:
    svc.ensure_open(e)
    d = _del(session, e, did)
    c = _norm_fields(session, e, f, DEL_EDITABLE, "delegation")
    ch = {k: v for k, v in c.items() if getattr(d, k) != v}
    if not ch:
        return d
    why = cm.clean(reason, "Justification de la modification", 10)
    prev = {k: (str(getattr(d, k)) if isinstance(getattr(d, k), Decimal | date) else getattr(d, k)) for k in DEL_EDITABLE}
    for k, v in ch.items():
        setattr(d, k, v)
    _hist(d, author, "update", version=d.version, reason=why, previous=prev)
    d.version += 1
    if d.state == "structured":
        d.state = "draft"
    cm.record(session, e, "ic_auth_delegation", d.id, "update", None, {"version": d.version}, author, justification=why)
    session.commit()
    return d


def set_delegation_state(session: Session, e: AuditEngagement, did: str, author: str, state: str, note: str | None) -> IcAuthDelegation:
    svc.ensure_open(e)
    d = _del(session, e, did)
    if state not in {"draft", "structured", "retired"}:
        raise ValidationFailure("État inconnu.")
    why = cm.clean(note, "Décision de structuration", 10)
    if state == "structured":
        chk = check_delegation(session, e, d)
        if chk["errors"]:
            raise ConflictError("Structuration refusée : " + " ; ".join(chk["errors"]))
    old = d.state
    d.state = state
    _hist(d, author, "state", **{"from": old, "to": state, "note": why})
    cm.record(session, e, "ic_auth_delegation", d.id, "state", {"state": old}, {"state": state}, author, justification=why)
    session.commit()
    return d


def check_delegation(session: Session, e: AuditEngagement, d: IcAuthDelegation) -> dict[str, Any]:
    """Coherence d'UNE delegation : erreurs bloquantes, alertes d'insuffisance documentaire (une delegation sans preuve n'est pas
    invalide), obsolescence. Aucune hypothese sur la sous-delegation ni sur la suppression des pouvoirs du titulaire."""
    err: list[str] = []
    warn: list[str] = []
    stale: list[str] = []
    for k, label in (("from_actor_id", "Délégant"), ("to_actor_id", "Délégataire")):
        v = getattr(d, k)
        if not v:
            err.append(f"{label} inconnu")
        else:
            a = session.get(KnActor, v)
            if a is None or a.removed_at is not None or a.engagement_id != e.id:
                err.append(f"{label} supprimé ou introuvable")
    if d.from_actor_id and d.from_actor_id == d.to_actor_id:
        err.append("Délégant et délégataire identiques")
    if d.valid_from and d.valid_to and d.valid_to < d.valid_from:
        err.append("Dates invalides : fin antérieure au début")
    if not (d.operations or d.process_ids or (d.scope or "").strip()):
        err.append("Périmètre manquant")
    elif not d.operations:
        warn.append("Périmètre non structuré (opérations non listées) : la délégation sera traitée comme ambiguë par le moteur de résolution")
    if d.max_amount is not None and not d.currency:
        err.append("Devise manquante alors qu'un montant est renseigné")
    if not (d.source or "").strip() and not d.evidence_ids:
        warn.append("Délégation insuffisamment documentée (aucune source ni preuve) : elle n'est pas pour autant invalide")
    if not d.valid_from and not d.valid_to:
        warn.append("Période de validité inconnue")
    if d.subdelegation == "unknown":
        warn.append("Sous-délégation : autorisation non établie (aucune hypothèse)")
    if d.replaces_holder == "unknown":
        warn.append("Effet sur les pouvoirs du titulaire non établi (aucune hypothèse)")
    if d.source_actor_id is not None:
        a2 = session.get(KnActor, d.source_actor_id)
        if a2 is None or a2.removed_at is not None or d.source_index is None or d.source_index >= len(a2.delegations or []):
            stale.append("Délégation source supprimée")
        else:
            flat = next((x for x in st2.delegations(session, e) if x["actor_id"] == a2.id and x["index"] == d.source_index), None)
            if flat and d.source_fingerprint and _src_h_del(flat) != d.source_fingerprint:
                stale.append("Délégation source modifiée depuis la structuration")
    return {"errors": err, "warnings": warn, "stale": stale}


def delegation_set_checks(session: Session, e: AuditEngagement) -> dict[str, Any]:
    ds = [d for d in delegations_of(session, e) if d.state != "retired"]
    conc: list[dict[str, Any]] = []
    circ: list[dict[str, Any]] = []
    higher: list[dict[str, Any]] = []
    subdel: list[dict[str, Any]] = []
    for i, a in enumerate(ds):
        for b in ds[i + 1 :]:
            if a.from_actor_id == b.from_actor_id and a.to_actor_id != b.to_actor_id and _del_periods_overlap(a, b) and (not a.operations or not b.operations or set(map(cm.fold, a.operations)) & set(map(cm.fold, b.operations))):
                conc.append({"from": a.from_actor_id, "delegations": [a.id, b.id], "note": "Délégations concurrentes du même délégant : aucune ne supprime nécessairement les pouvoirs du titulaire"})
    graph: dict[str, set[str]] = {}
    for d in ds:
        if d.from_actor_id and d.to_actor_id:
            graph.setdefault(d.from_actor_id, set()).add(d.to_actor_id)
    seen_cycles: set[frozenset[str]] = set()
    for start in graph:
        stack = [(start, [start])]
        while stack:
            node, path = stack.pop()
            for nxt in graph.get(node, ()):
                if nxt == start:
                    key = frozenset(path)
                    if key not in seen_cycles:
                        seen_cycles.add(key)
                        circ.append({"actors": path, "note": "Chaîne de délégations circulaire"})
                elif nxt not in path:
                    stack.append((nxt, [*path, nxt]))
    rules = [r for r in rules_of(session, e) if r.state == "structured"]
    for d in ds:
        if d.max_amount is None:
            continue
        for r in rules:
            if any(x["actor_id"] == d.from_actor_id for x in r.authorities or []) and r.currency and r.currency == d.currency and r.max_amount is not None and d.max_amount > r.max_amount and (not d.operations or cm.fold(r.operation) in set(map(cm.fold, d.operations))):
                higher.append({"delegation": d.id, "rule": r.key, "delegated_max": str(d.max_amount), "delegator_max": str(r.max_amount), "note": "Pouvoir délégué potentiellement supérieur au pouvoir du délégant selon la règle structurée"})
    by_to = {d.to_actor_id: d for d in ds if d.to_actor_id}
    for d in ds:
        parent = by_to.get(d.from_actor_id or "")
        if parent is not None and parent.subdelegation != "allowed":
            subdel.append({"delegation": d.id, "parent": parent.id, "note": "Sous-délégation : l'autorisation de sous-déléguer n'est pas établie"})
    return {"concurrent": conc, "circular": circ, "higher_than_delegator": higher, "subdelegation_unverified": subdel}


def delegation_out(session: Session, e: AuditEngagement, d: IcAuthDelegation) -> dict[str, Any]:
    chk = check_delegation(session, e, d)
    names = {a.id: a.name for a in session.scalars(select(KnActor).where(KnActor.engagement_id == e.id))}
    return {
        "id": d.id, "from_actor_id": d.from_actor_id, "from": names.get(d.from_actor_id or ""), "to_actor_id": d.to_actor_id, "to": names.get(d.to_actor_id or ""), "power": d.power, "nature": d.nature, "scope": d.scope, "operations": d.operations,
        "process_ids": d.process_ids, "max_amount": str(d.max_amount) if d.max_amount is not None else None, "currency": d.currency, "valid_from": _iso(d.valid_from), "valid_to": _iso(d.valid_to), "conditions": d.conditions, "restrictions": d.restrictions,
        "subdelegation": d.subdelegation, "replaces_holder": d.replaces_holder, "source": d.source, "evidence_ids": d.evidence_ids, "basis": d.basis, "source_actor_id": d.source_actor_id, "source_index": d.source_index, "state": d.state,
        "errors": chk["errors"], "warnings": chk["warnings"], "stale": chk["stale"], "documented": bool((d.source or "").strip() or d.evidence_ids), "version": d.version, "history": d.history,
    }  # fmt: skip


def _del_periods_overlap(a: IcAuthDelegation, b: IcAuthDelegation) -> bool:
    if a.valid_to and b.valid_from and a.valid_to < b.valid_from:
        return False
    return not (b.valid_to and a.valid_from and b.valid_to < a.valid_from)


# ------------------------------------------------------------------ resolution des autorites
def _cond_ok(c: dict[str, Any], ctx: dict[str, Any]) -> bool | None:
    if c["field"] not in ctx or ctx[c["field"]] in (None, ""):
        return None
    v, ref = ctx[c["field"]], c["value"]
    op = c["op"]
    if op in {"eq", "ne"}:
        eq = cm.fold(str(v)) == cm.fold(str(ref))
        return eq if op == "eq" else not eq
    if op == "in":
        vals = ref if isinstance(ref, list) else [x.strip() for x in str(ref).split(",")]
        return cm.fold(str(v)) in {cm.fold(str(x)) for x in vals}
    x, y = pp.parse_amount(v), pp.parse_amount(ref)
    if x is None or y is None:
        return None
    return {"gte": x >= y, "lte": x <= y, "gt": x > y, "lt": x < y}[op]


def _in_band(r: IcAuthRule, amount: Decimal) -> bool:
    if r.min_amount is not None and (amount < r.min_amount or (amount == r.min_amount and not r.min_inclusive)):
        return False
    return not (r.max_amount is not None and (amount > r.max_amount or (amount == r.max_amount and not r.max_inclusive)))


def rule_fingerprint(r: IcAuthRule) -> str:
    return _h([r.version, r.state, r.operation, r.process_id, r.validation_mode, r.authorities, str(r.min_amount), str(r.max_amount), r.min_inclusive, r.max_inclusive, r.currency, _iso(r.valid_from), _iso(r.valid_to), r.conditions, r.prior_required])


def resolve(
    session: Session, e: AuditEngagement, *, operation: str | None, amount: Any = None, currency: str | None = None, on_date: Any = None, process_id: str | None = None, cycle_key: str | None = None, org_scope: str | None = None,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """« Pour cette operation, a cette date, pour ce montant et dans ce perimetre, quelle autorite devait ou pouvait intervenir selon les
    regles documentees ? » Calcul DETERMINISTE, explique pas a pas ; aucune conclusion professionnelle."""
    steps: list[str] = []
    missing: list[str] = []
    ambig: list[str] = []
    flags: list[str] = []
    ctx = dict(context or {})
    op_n = cm.fold(operation)
    amt = _dec(amount, "Montant") if amount not in (None, "") else None
    cur = _cur(currency)
    d_on = on_date if isinstance(on_date, date) else (pp.parse_date(on_date) if on_date not in (None, "") else None)
    if on_date not in (None, "") and d_on is None:
        d_on = None
        missing.append("Date de l'opération non interprétable")
    inputs = {"operation": operation, "amount": str(amt) if amt is not None else None, "currency": cur, "date": _iso(d_on), "process_id": process_id, "cycle_key": cycle_key, "org_scope": org_scope, "context": ctx}

    def result(state: str, **extra: Any) -> dict[str, Any]:
        return {"state": state, "state_label": STATES[state], "inputs": inputs, "missing": missing, "ambiguities": ambig, "flags": flags, "steps": steps, "mode": None, "rule": None, "expected": [], "delegations": {"applicable": [], "ambiguous": [], "excluded": []},
                "period": None, "conditions": [], "expected_documents": [], "prior_required": False, "basis": None, "sources": [], "note": NOTE, **extra}  # fmt: skip

    if not op_n:
        missing.append("Nature de l'opération")
        steps.append("Aucune nature d'opération fournie : aucune règle ne peut être sélectionnée.")
        return result("insufficient_data")
    allr = [r for r in rules_of(session, e) if r.state != "retired" and cm.fold(r.operation) == op_n]
    steps.append(f"{len(allr)} règle(s) d'autorisation retenue(s) pour l'opération « {operation} ».")
    ready: list[IcAuthRule] = []
    skipped: list[dict[str, Any]] = []
    for r in allr:
        stt = rule_status(session, e, r)
        if stt["status"] == "ready":
            ready.append(r)
        else:
            skipped.append({"rule": r.key, "id": r.id, "status": stt["status"], "reasons": stt["errors"] + stt["ambiguities"] + stt["stale"] or [STATUS_LABELS[stt["status"]]]})
    if skipped:
        steps.append("Règles non exécutables écartées du calcul : " + ", ".join(f"{s['rule']} ({STATUS_LABELS[s['status']]})" for s in skipped) + ".")
    if not ready:
        if skipped:
            ambig += [f"{s['rule']} : " + "; ".join(s["reasons"]) for s in skipped]
            return result("rule_ambiguous", skipped_rules=skipped)
        steps.append("Aucune règle documentée pour cette opération : cela ne signifie PAS qu'aucune autorisation n'est requise.")
        return result("no_rule")
    # perimetre (processus, cycle, organisation)
    scoped: list[IcAuthRule] = []
    for r in ready:
        if r.process_id:
            if not process_id:
                missing.append(f"Processus requis par la règle {r.key}")
                continue
            if r.process_id != process_id:
                continue
        if r.cycle_keys:
            if not cycle_key and not process_id:
                missing.append(f"Cycle requis par la règle {r.key}")
                continue
            if cycle_key and cycle_key not in r.cycle_keys:
                continue
        if r.org_scope:
            if not org_scope:
                missing.append(f"Périmètre organisationnel requis par la règle {r.key}")
                continue
            if cm.fold(r.org_scope) != cm.fold(org_scope):
                continue
        scoped.append(r)
    if not scoped:
        if missing:
            steps.append("Le périmètre fourni ne permet pas de sélectionner une règle.")
            return result("insufficient_data")
        steps.append("Aucune règle structurée ne couvre ce périmètre : cela ne signifie PAS qu'aucune autorisation n'est requise.")
        return result("no_rule", skipped_rules=skipped)
    # date
    if any(r.valid_from or r.valid_to for r in scoped) and d_on is None:
        missing.append("Date de l'opération (les règles ont une période de validité)")
        steps.append("Date manquante : la validité des règles ne peut pas être évaluée.")
        return result("insufficient_data")
    dated = [r for r in scoped if d_on is None or ((not r.valid_from or r.valid_from <= d_on) and (not r.valid_to or d_on <= r.valid_to))]
    if len(dated) != len(scoped):
        steps.append(f"{len(scoped) - len(dated)} règle(s) hors période de validité à la date {_iso(d_on)}.")
    # montant et devise
    bounded = [r for r in dated if r.min_amount is not None or r.max_amount is not None]
    if bounded and amt is None:
        missing.append("Montant de l'opération (les règles comportent des seuils)")
        steps.append("Montant manquant : aucun seuil ne peut être évalué.")
        return result("insufficient_data")
    same_cur = [r for r in dated if r not in bounded or r.currency == cur]
    other_cur = [r for r in bounded if r.currency != cur]
    if bounded and cur is None:
        missing.append("Devise de l'opération")
        steps.append("Devise manquante : aucune devise n'est supposée.")
        return result("insufficient_data")
    if other_cur and not [r for r in bounded if r.currency == cur]:
        missing.append(f"Conversion de devise : l'opération est en {cur}, les seuils sont en {', '.join(sorted({r.currency or '?' for r in other_cur}))}")
        steps.append("Devises différentes : aucune conversion applicable, sourcée et validée n'est disponible ; l'état reste non résolu.")
        return result("insufficient_data")
    if other_cur:
        flags.append("Des règles en devise différente ont été ignorées (aucune conversion)")
    # conditions
    applicable: list[IcAuthRule] = []
    undetermined: list[str] = []
    for r in same_cur:
        if r in bounded and amt is not None and not _in_band(r, amt):
            continue
        res = [_cond_ok(c, ctx) for c in r.conditions or []]
        if any(x is None for x in res):
            undetermined += [f"{r.key} : {c['field']}" for c, x in zip(r.conditions, res, strict=True) if x is None]
            continue
        if all(res):
            applicable.append(r)
    if undetermined:
        missing += [f"Condition non évaluable : {u}" for u in undetermined]
        steps.append("Des conditions de règle ne peuvent pas être évaluées avec les données fournies.")
        return result("insufficient_data")
    steps.append(f"{len(applicable)} règle(s) applicable(s) (montant, période et conditions).")
    if not applicable:
        steps.append("Aucune règle structurée ne couvre ce cas (lacune de couverture ou condition non remplie) : cela ne signifie PAS qu'aucune autorisation n'est requise.")
        if skipped:
            ambig += [f"{x['rule']} : " + "; ".join(x["reasons"]) for x in skipped]
            return result("rule_ambiguous", skipped_rules=skipped)
        return result("no_rule", skipped_rules=skipped)
    chosen = applicable[0]
    if len(applicable) > 1:
        sigs = {json.dumps(_sig(r), default=str) for r in applicable}
        if len(sigs) == 1:
            flags.append("Règles redondantes de même effet : " + ", ".join(r.key for r in applicable))
            steps.append("Règles redondantes de même effet (aucune contradiction).")
        else:
            win = [r for r in applicable if all(_prevails(r, o) for o in applicable if o is not r)]
            if len(win) == 1:
                chosen = win[0]
                flags.append(f"Contradiction tranchée par décision motivée de l'auditeur en faveur de {chosen.key}")
                steps.append(f"Règles contradictoires ({', '.join(r.key for r in applicable)}) : la décision motivée de l'auditeur désigne {chosen.key}.")
            else:
                ambig.append("Règles contradictoires non tranchées : " + ", ".join(f"{r.key} ({MODES[r.validation_mode]})" for r in applicable) + " — le moteur ne choisit ni la plus restrictive ni la plus permissive")
                steps.append("Contradiction non résolue : décision motivée de l'auditeur requise.")
                return result("rule_ambiguous", conflicting=[r.key for r in applicable])
    return _expand(session, e, chosen, inputs, steps, missing, ambig, flags, d_on, amt, cur, op_n, process_id, skipped)


def _prevails(r: IcAuthRule, o: IcAuthRule) -> bool:
    for c in r.conflicts or []:
        if c["other_rule_id"] == o.id and c.get("decision") == "prevails" and c.get("other_version") == o.version and c.get("own_version") == r.version:
            return True
    for c in o.conflicts or []:
        if c["other_rule_id"] == r.id and c.get("decision") == "yields" and c.get("other_version") == r.version and c.get("own_version") == o.version:
            return True
    return False


def _expand(
    session: Session, e: AuditEngagement, rule: IcAuthRule, inputs: dict[str, Any], steps: list[str], missing: list[str], ambig: list[str], flags: list[str], d_on: date | None, amt: Decimal | None, cur: str | None,
    op_n: str, process_id: str | None, skipped: list[dict[str, Any]],
) -> dict[str, Any]:
    actors = {a.id: a for a in session.scalars(select(KnActor).where(KnActor.engagement_id == e.id, KnActor.removed_at.is_(None)))}
    dels = [d for d in delegations_of(session, e) if d.state == "structured" and not check_delegation(session, e, d)["errors"] and not check_delegation(session, e, d)["stale"]]
    app_d: list[dict[str, Any]] = []
    amb_d: list[dict[str, Any]] = []
    exc_d: list[dict[str, Any]] = []
    slots: list[dict[str, Any]] = []
    for a in sorted(rule.authorities or [], key=lambda x: x["order"]):
        ac = actors[a["actor_id"]]
        holders = org.holders_of(ac, actors) if ac.kind != "person" else [ac.id]
        persons = [{"actor_id": h, "name": actors[h].name, "via": "titulaire" if ac.kind == "person" else f"fonction « {ac.name} »"} for h in holders]
        allowed_functions = [ac.id] if ac.kind != "person" else []
        slot = {"order": a["order"], "authority_id": ac.id, "authority": ac.name, "authority_kind": ac.kind, "persons": persons, "functions": allowed_functions, "delegates": [], "holder_replaced": False}
        sources = {ac.id, *holders}
        for d in dels:
            if d.from_actor_id not in sources:
                continue
            ev = _eval_delegation(d, d_on, op_n, process_id, amt, cur)
            entry = {"id": d.id, "from": actors[d.from_actor_id].name if d.from_actor_id in actors else None, "to_actor_id": d.to_actor_id, "to": actors[d.to_actor_id].name if d.to_actor_id in actors else None, "version": d.version, "reason": ev["reason"], "slot": a["order"],
                     "replaces_holder": d.replaces_holder, "subdelegation": d.subdelegation, "source": d.source}  # fmt: skip
            (app_d if ev["state"] == "applicable" else amb_d if ev["state"] == "ambiguous" else exc_d).append(entry)
            if ev["state"] == "applicable":
                slot["delegates"].append({"actor_id": d.to_actor_id, "name": entry["to"], "via": "délégation", "delegation_id": d.id})
                if d.replaces_holder == "yes":
                    slot["holder_replaced"] = True
                elif d.replaces_holder == "unknown":
                    flags.append(f"Délégation {d.id[:6]} : effet sur les pouvoirs du titulaire non établi (le titulaire reste possible)")
        slots.append(slot)
    mode = rule.validation_mode
    steps.append(f"Règle retenue : {rule.key} v{rule.version} — {MODES[mode]} ; intervalle {interval_label(rule)}.")
    if app_d:
        steps.append(f"{len(app_d)} délégation(s) applicable(s) à la date de l'opération.")
    if exc_d:
        steps.append("Délégation(s) non applicable(s) : " + "; ".join(x["reason"] for x in exc_d))
    if amb_d:
        ambig += [f"Délégation ambiguë : {x['reason']}" for x in amb_d]
    per_slot_delegs = Counter(x["slot"] for x in app_d)
    if any(n > 1 for n in per_slot_delegs.values()) or len({x["to_actor_id"] for x in app_d}) > 1:
        flags.append("Délégations concurrentes applicables à la même autorité")
    if mode in {"joint", "successive"}:
        state = "multi_required"
    elif mode == "alternative":
        state = "multiple_possible"
    else:
        state = "resolved"
    if amb_d:
        state = "delegation_ambiguous"
    if d_on is None and dels and any(d.from_actor_id in {s["authority_id"] for s in slots} | {p["actor_id"] for s in slots for p in s["persons"]} for d in dels):
        missing.append("Date de l'opération (des délégations existent pour cette autorité)")
        ambig.append("Date inconnue : l'applicabilité des délégations ne peut pas être établie")
        state = "delegation_ambiguous"
    steps.append(f"Autorités attendues : {', '.join(s['authority'] for s in slots)} (état : {STATES[state]}).")
    src = [{"kind": "procedure", "id": rule.procedure_id, "ref": str(rule.rule_index)}] if rule.procedure_id else []
    return {
        "state": state, "state_label": STATES[state], "inputs": inputs, "mode": mode, "mode_label": MODES[mode], "rule": {"id": rule.id, "key": rule.key, "version": rule.version, "title": rule.title, "procedure_id": rule.procedure_id, "procedure_version": rule.procedure_version,
        "source_text": rule.source_text, "fingerprint": rule_fingerprint(rule)}, "expected": slots, "delegations": {"applicable": app_d, "ambiguous": amb_d, "excluded": exc_d}, "period": {"from": _iso(rule.valid_from), "to": _iso(rule.valid_to)},
        "conditions": rule.conditions, "expected_documents": rule.expected_documents, "prior_required": rule.prior_required, "basis": rule.basis, "sources": src, "evidence_ids": rule.evidence_ids, "missing": missing, "ambiguities": ambig, "flags": list(dict.fromkeys(flags)), "steps": steps,
        "skipped_rules": skipped, "note": NOTE,
    }  # fmt: skip


def _eval_delegation(d: IcAuthDelegation, d_on: date | None, op_n: str, process_id: str | None, amt: Decimal | None, cur: str | None) -> dict[str, str]:
    if d.operations and op_n not in {cm.fold(x) for x in d.operations}:
        return {"state": "excluded", "reason": "opération hors du périmètre de la délégation"}
    if d.process_ids and process_id and process_id not in d.process_ids:
        return {"state": "excluded", "reason": "processus hors du périmètre de la délégation"}
    if not d.operations and not d.process_ids:
        return {"state": "ambiguous", "reason": "périmètre de la délégation non structuré (opérations non listées)"}
    if d.max_amount is not None:
        if amt is None or not cur:
            return {"state": "ambiguous", "reason": "montant ou devise de l'opération manquant pour vérifier le plafond délégué"}
        if d.currency != cur:
            return {"state": "ambiguous", "reason": f"plafond délégué en {d.currency}, opération en {cur} : aucune conversion"}
        if amt > d.max_amount:
            return {"state": "excluded", "reason": f"montant supérieur au plafond délégué ({d.max_amount.normalize():f} {d.currency})"}
    if d_on is None:
        return {"state": "ambiguous", "reason": "date de l'opération inconnue"}
    if d.valid_from and d_on < d.valid_from:
        return {"state": "excluded", "reason": f"délégation non encore applicable (début {d.valid_from.isoformat()})"}
    if d.valid_to and d_on > d.valid_to:
        return {"state": "excluded", "reason": f"délégation expirée (fin {d.valid_to.isoformat()})"}
    if not d.valid_from or not d.valid_to:
        return {"state": "ambiguous", "reason": "période de validité de la délégation incomplète (borne inconnue)"}
    if (d.conditions or "").strip():
        return {"state": "ambiguous", "reason": "conditions de la délégation non structurées"}
    return {"state": "applicable", "reason": "délégation valide à la date, dans le périmètre et sous le plafond"}


# ------------------------------------------------------------------ tableau de bord
def dashboard(session: Session, e: AuditEngagement) -> dict[str, Any]:
    rs = rules_of(session, e)
    sts = Counter(rule_status(session, e, r)["status"] for r in rs)
    src = source_rules(session, e)
    ds = delegations_of(session, e)
    dck = [check_delegation(session, e, d) for d in ds]
    sets = rule_set_checks(session, e)
    dset = delegation_set_checks(session, e)
    from app.control import ctest

    tests = [t for t in ctest.listing(session, e) if any(a.rule.get("type", "").startswith("auth_") for a in ctest.attributes_of(session, e, t["id"]) if a.rule)]
    return {
        "rules": {"structured": sts.get("ready", 0), "to_structure": sum(1 for x in src if x["to_structure"]), "draft": sts.get("draft", 0), "ambiguous": sts.get("ambiguous", 0), "obsolete": sts.get("obsolete", 0), "invalid": sts.get("invalid", 0),
                  "retired": sts.get("retired", 0), "source_total": len(src), "source_relevant": sum(1 for x in src if x["relevant"]), "contradictions": len(sets["contradictions"]), "gaps": len(sets["gaps"]), "overlaps": len(sets["overlaps"])},
        "delegations": {"total": len(ds), "documented": sum(1 for d in ds if d.source or d.evidence_ids), "insufficiently_documented": sum(1 for d in ds if not (d.source or d.evidence_ids)), "structured": sum(1 for d in ds if d.state == "structured"),
                        "to_structure": sum(1 for x in source_delegations(session, e) if x["to_structure"]), "with_errors": sum(1 for c in dck if c["errors"]), "stale": sum(1 for c in dck if c["stale"]), "concurrent": len(dset["concurrent"]), "circular": len(dset["circular"])},
        "tests": {"count": len(tests), "to_review": sum(1 for t in tests if t["work_state"] == "submitted"), "with_exceptions": sum(1 for t in tests if (t["stats"]["exception_results"] or 0) > 0), "stale": sum(1 for t in tests if t["stale"]["stale"])},
        "reading_note": "Ces compteurs décrivent l'avancement documentaire ; aucun score d'efficacité du contrôle interne n'est calculé.",
    }  # fmt: skip

