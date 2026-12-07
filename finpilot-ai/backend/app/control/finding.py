"""Constats structures de controle interne (LOT F) : registre `ic_finding`, associations de consolidation, qualification, severite,
recommandations, reponses de la direction, revue, communication explicite avec instantane fige et lien `AuditFinding` (D11).

Garde-fous : aucun constat cree automatiquement ; une exception, une information manquante, un controle non teste ou une limitation ne
deviennent JAMAIS automatiquement une faiblesse ; « confirme » exige critere, condition, preuves, perimetre, periode, justification et
limites (la cause peut rester inconnue, l'effet financier non quantifie) ; aucune severite ni significativite calculee ; aucun impact
somme ; aucune cause supposee presentee comme etablie ; la reponse de la direction ne modifie jamais l'appreciation ; aucune
communication automatique ; un instantane communique n'est jamais reecrit ; aucune modification de plan_risk."""

import hashlib
import json
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.control import evid
from app.core.errors import ConflictError, ValidationFailure
from app.persistence.control_models import IcControl, IcObjective
from app.persistence.knowledge_models import KnEvidence, KnProcess, KnSystem
from app.persistence.lotc_models import IcAssessment, IcException, IcResult, IcTest
from app.persistence.lotd_models import IcAuthRule, IcSodCandidate
from app.persistence.lote_models import IcItDependency, IcItRecon, IcItRecord
from app.persistence.lotf_models import IcCommunication, IcFinding, IcFindingLink, IcRecommendation
from app.persistence.models import AuditEngagement, AuditFinding
from app.persistence.planning_models import PlanRisk
from app.planning import common as cm

CATEGORIES = {
    "design": "Faiblesse de conception", "implementation": "Insuffisance de mise en œuvre", "functioning": "Faiblesse de fonctionnement", "sod": "Séparation des tâches", "authorization": "Autorisation et validation",
    "itgc": "Contrôles généraux informatiques", "application": "Contrôles applicatifs", "information": "Fiabilité des informations", "interface": "Interface et échange de données", "documentation": "Documentation et traçabilité", "other": "Autre catégorie motivée",
}  # fmt: skip
QUALIFICATIONS = {"potential": "Faiblesse potentielle", "confirmed": "Faiblesse confirmée", "dismissed": "Écarté", "limitation": "Requalifié en limitation des travaux", "gap": "Requalifié en lacune documentaire"}
REVIEW_STATES = {"draft": "Brouillon", "in_review": "En revue", "to_fix": "À corriger", "reviewed": "Revu", "to_review": "À revoir après modification"}
COMM_STATES = {"none": "Non communiqué", "prepared": "Préparé pour communication", "communicated": "Communiqué", "response": "Réponse reçue"}
CAUSE_STATES = {"confirmed": "Cause confirmée", "declared": "Cause déclarée", "supposed": "Cause supposée (hypothèse)", "to_deepen": "Cause à approfondir", "unknown": "Cause inconnue"}
EFFECT_KINDS = {"observed": "Effet constaté", "financial": "Effet financier quantifié", "operational": "Effet opérationnel constaté", "potential": "Conséquence potentielle", "not_quantifiable": "Impact non quantifiable", "unknown": "Impact inconnu"}
SEVERITY = {"low": "Faible", "moderate": "Modérée", "high": "Élevée"}  # convention interne configurable, non normative
RESPONSE_STATES = {"none": "Réponse non reçue", "agree": "Accord", "partial": "Accord partiel", "disagree": "Désaccord", "clarification": "Demande de clarification"}
SOURCE_KINDS = {
    "assessment": "Appréciation", "test": "Test", "exception": "Exception", "sod_candidate": "Candidat de séparation des tâches", "auth_rule": "Règle d'autorisation", "qci_answer": "Réponse au QCI", "it_record": "Enregistrement informatique",
    "recon": "Rapprochement entre systèmes", "dependency": "Dépendance informatique", "control": "Contrôle", "risk": "Risque", "evidence": "Preuve",
}  # fmt: skip
EDITABLE = [
    "title", "description", "categories", "origin", "cycle_keys", "process_ids", "system_ids", "risk_ids", "objective_ids", "control_ids", "evidence_ids", "criterion", "condition", "cause", "effect", "contradictions", "compensating", "scope_text",
    "period_from", "period_to", "limits", "issue_key",
]  # fmt: skip
NOTE = (
    "Un constat structuré est la source de vérité de sa formulation ; l'objet `AuditFinding` ne porte que la communication (champs dérivés à la communication, "
    "instantané figé). Les catégories ne sont pas interchangeables : une exception ne devient pas une faiblesse, une information manquante ne démontre pas l'absence d'un contrôle, "
    "un contrôle non testé n'est pas inefficace, une limitation reste une limitation. Aucune sévérité n'est calculée ; la qualification « significative » est une décision professionnelle motivée."
)


def _iso(d: Any) -> str | None:
    return d.isoformat() if isinstance(d, date | datetime) else d


def _d(v: Any, what: str) -> date | None:
    if v in (None, ""):
        return None
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError as exc:
        raise ValidationFailure(f"{what} : date invalide (AAAA-MM-JJ).") from exc


def _h(obj: Any) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()[:40]  # noqa: S324


def _hist(row: Any, author: str, action: str, **extra: Any) -> None:
    row.history = [*(row.history or []), {"at": cm.now().isoformat(), "by": author, "action": action, **extra}]


def _f(session: Session, e: AuditEngagement, fid: str) -> IcFinding:
    f: IcFinding = cm.get_row(session, IcFinding, fid, e, "Constat")
    if f.removed_at is not None:
        raise ValidationFailure("Constat retiré.")
    return f


# ------------------------------------------------------------------ sources
def resolve_source(session: Session, e: AuditEngagement, kind: str, sid: str) -> dict[str, Any]:
    """Resolution d'un objet source (identifiant, libelle, version, empreinte). Aucun objet n'est modifie."""
    if kind not in SOURCE_KINDS:
        raise ValidationFailure("Type de source inconnu (" + ", ".join(SOURCE_KINDS) + ").")
    model: Any = {"assessment": IcAssessment, "test": IcTest, "exception": IcException, "sod_candidate": IcSodCandidate, "auth_rule": IcAuthRule, "it_record": IcItRecord, "recon": IcItRecon, "dependency": IcItDependency,
                  "control": IcControl, "risk": PlanRisk, "evidence": KnEvidence}.get(kind)  # fmt: skip
    if kind == "qci_answer":
        from app.persistence.control_models import IcQciAnswer

        model = IcQciAnswer
    row = session.get(model, sid)
    if row is None or getattr(row, "engagement_id", e.id) != e.id or getattr(row, "removed_at", None) is not None:
        raise ValidationFailure("Source introuvable dans cette mission.")
    ver = str(getattr(row, "version", "") or "")
    label = getattr(row, "title", None) or getattr(row, "text", None) or getattr(row, "rule_key", None) or getattr(row, "item_ref", None) or getattr(row, "domain", None) or kind
    key = [getattr(row, k, None) for k in ("version", "result", "conclusion", "value", "decision", "state", "status", "updated_at", "run_hash", "input_hash", "rule_version")]
    return {"id": row.id, "kind": kind, "label": str(label)[:300], "version": ver, "fingerprint": _h(key), "ref": getattr(row, "ref", None) or getattr(row, "item_ref", None)}


def link_out(session: Session, e: AuditEngagement, link: IcFindingLink) -> dict[str, Any]:
    state = "ok"
    reason = None
    try:
        cur = resolve_source(session, e, link.source_kind, link.source_id)
        if link.fingerprint and cur["fingerprint"] != link.fingerprint:
            state, reason = "modified", "Source modifiée depuis l'association (consultée le " + (link.consulted_at.date().isoformat() if link.consulted_at else "?") + ")."
    except ValidationFailure:
        state, reason = "deleted", "Source supprimée : l'association est conservée, le résultat source n'est jamais supprimé par la consolidation."
    return {"id": link.id, "finding_id": link.finding_id, "source_kind": link.source_kind, "source_kind_label": SOURCE_KINDS.get(link.source_kind), "source_id": link.source_id, "label": link.label, "source_version": link.source_version,
            "fingerprint": link.fingerprint, "consulted_at": _iso(link.consulted_at), "reason": link.reason, "evidence_ids": link.evidence_ids, "limits": link.limits, "state": link.state, "freshness": state, "freshness_note": reason, "created_by": link.created_by, "history": link.history}  # fmt: skip


def links_of(session: Session, e: AuditEngagement, fid: str, active_only: bool = True) -> list[IcFindingLink]:
    return [x for x in session.scalars(select(IcFindingLink).where(IcFindingLink.engagement_id == e.id, IcFindingLink.finding_id == fid, IcFindingLink.removed_at.is_(None)).order_by(IcFindingLink.created_at)) if not active_only or x.state == "active"]


def add_link(session: Session, e: AuditEngagement, author: str, fid: str, kind: str, source_id: str, reason: str | None, evidence_ids: list[str] | None = None, limits: str | None = None) -> IcFindingLink:
    """Associe un resultat source a un constat (un resultat peut contribuer a plusieurs constats ; aucune fusion)."""
    svc.ensure_open(e)
    f = _f(session, e, fid)
    src = resolve_source(session, e, kind, source_id)
    why = cm.clean(reason, "Motif de l'association", 10)
    if any(x.source_kind == kind and x.source_id == source_id for x in links_of(session, e, fid)):
        raise ConflictError("Ce résultat est déjà associé à ce constat.")
    ev = cm.ids_in_mission(session, KnEvidence, list(evidence_ids or []), e, "Preuve")
    link = IcFindingLink(engagement_id=e.id, finding_id=f.id, source_kind=kind, source_id=source_id, source_ref=src["ref"], source_version=src["version"], fingerprint=src["fingerprint"], label=src["label"], consulted_at=cm.now(),
                         reason=why, evidence_ids=ev, limits=limits, created_by=author, history=[])  # fmt: skip
    session.add(link)
    _hist(f, author, "link", source=f"{kind}:{src['label'][:60]}")
    f.version += 1
    if f.review_state in {"reviewed", "in_review"}:
        f.review_state = "to_review"
    session.flush()
    cm.record(session, e, "ic_finding_link", link.id, "link", None, {"finding": f.ref, "kind": kind}, author, justification=why)
    session.commit()
    return link


def dissociate(session: Session, e: AuditEngagement, author: str, link_id: str, note: str | None) -> IcFindingLink:
    svc.ensure_open(e)
    link: IcFindingLink = cm.get_row(session, IcFindingLink, link_id, e, "Association")
    why = cm.clean(note, "Motif de la dissociation", 10)
    link.state = "dissociated"
    _hist(link, author, "dissociate", note=why)
    f = session.get(IcFinding, link.finding_id)
    if f is not None:
        _hist(f, author, "dissociate", source=link.label)
        f.version += 1
        if f.review_state in {"reviewed", "in_review"}:
            f.review_state = "to_review"
    cm.record(session, e, "ic_finding_link", link.id, "dissociate", None, None, author, justification=why)
    session.commit()  # la source n'est jamais supprimee
    return link


# ------------------------------------------------------------------ constats
def _check_amounts(effect: Any) -> dict[str, Any]:
    eff = dict(effect or {})
    kinds = eff.get("kinds") or []
    bad = [k for k in kinds if k not in EFFECT_KINDS]
    if bad:
        raise ValidationFailure("Nature d'effet inconnue : " + ", ".join(bad) + ".")
    out = []
    for a in eff.get("amounts") or []:
        raw = a.get("amount")
        if isinstance(raw, float | bool):
            raise ValidationFailure("Un montant ne se saisit jamais en nombre flottant (utiliser un texte décimal).")
        try:
            amt = Decimal(str(raw).replace(" ", "").replace(",", "."))
        except InvalidOperation as exc:
            raise ValidationFailure("Montant invalide.") from exc
        if not amt.is_finite() or amt < 0:
            raise ValidationFailure("Montant invalide (positif ou nul, fini).")
        cur = str(a.get("currency") or "").strip().upper()
        if len(cur) != 3 or not cur.isalpha():
            raise ValidationFailure("Devise obligatoire (3 lettres) : aucun montant sans devise.")
        if a.get("nature") not in {"observed", "estimate"}:
            raise ValidationFailure("Nature du montant : observed (montant observé) ou estimate (estimation) ; un montant exposé au risque n'est pas une perte constatée.")
        if not str(a.get("source") or "").strip():
            raise ValidationFailure("Source du montant obligatoire.")
        if a["nature"] == "estimate" and len(str(a.get("method") or "").strip()) < 10:
            raise ValidationFailure("Une estimation exige sa méthode de calcul (aucune estimation sans données ni méthode explicites).")
        out.append({"amount": str(amt), "currency": cur, "nature": a["nature"], "source": a["source"], "method": a.get("method"), "limits": a.get("limits")})
    eff["amounts"] = out
    return eff


def _normalise(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    c = {k: v for k, v in f.items() if k in EDITABLE}
    if "categories" in c:
        bad = [x for x in c["categories"] or [] if x not in CATEGORIES]
        if bad:
            raise ValidationFailure("Catégorie inconnue : " + ", ".join(bad) + ".")
    for k, model, what in (("process_ids", KnProcess, "Processus"), ("system_ids", KnSystem, "Système"), ("risk_ids", PlanRisk, "Risque"), ("objective_ids", IcObjective, "Objectif"), ("control_ids", IcControl, "Contrôle"), ("evidence_ids", KnEvidence, "Preuve")):
        if k in c:
            c[k] = cm.ids_in_mission(session, model, list(c[k] or []), e, what)
    for k in ("period_from", "period_to"):
        if k in c:
            c[k] = _d(c[k], k)
    if c.get("period_from") and c.get("period_to") and c["period_to"] < c["period_from"]:
        raise ValidationFailure("Période incohérente.")
    if "cause" in c:
        st = (c["cause"] or {}).get("state", "unknown")
        if st not in CAUSE_STATES:
            raise ValidationFailure("État de la cause inconnu (" + ", ".join(CAUSE_STATES) + ").")
        c["cause"] = {"state": st, "text": (c["cause"] or {}).get("text")}
    if "effect" in c:
        c["effect"] = _check_amounts(c["effect"])
    if "compensating" in c:
        c["compensating"] = [{"control_id": x["control_id"], "note": x.get("note")} for x in c["compensating"] or []]
        cm.ids_in_mission(session, IcControl, [x["control_id"] for x in c["compensating"]], e, "Contrôle compensatoire")
    return c


def create(session: Session, e: AuditEngagement, author: str, **f: Any) -> IcFinding:
    """Cree un constat POTENTIEL : jamais une faiblesse confirmee. Aucune information inconnue n'est exigee."""
    svc.ensure_open(e)
    c = _normalise(session, e, f)
    c["title"] = cm.clean(c.get("title"), "Intitulé", 5)
    n = len(session.scalars(select(IcFinding).where(IcFinding.engagement_id == e.id)).all()) + 1
    c.setdefault("cause", {"state": "unknown", "text": None})
    x = IcFinding(engagement_id=e.id, ref=f"F-{n:03d}", created_by=author, history=[], severity={}, **c)
    session.add(x)
    session.flush()
    _hist(x, author, "create")
    cm.record(session, e, "ic_finding", x.id, "create", None, {"ref": x.ref, "title": x.title}, author)
    session.commit()
    return x


def update(session: Session, e: AuditEngagement, fid: str, author: str, reason: str | None = None, **f: Any) -> IcFinding:
    """Modification versionnee (etat precedent conserve). Un constat revu repasse « a revoir » ; un constat communique n'altere jamais
    l'instantane communique."""
    svc.ensure_open(e)
    x = _f(session, e, fid)
    c = _normalise(session, e, f)
    ch = {k: v for k, v in c.items() if getattr(x, k) != v}
    if not ch:
        return x
    why = cm.clean(reason, "Justification de la modification", 10)
    _hist(x, author, "update", version=x.version, reason=why, previous={k: (_iso(getattr(x, k)) if isinstance(getattr(x, k), date) else getattr(x, k)) for k in ch})
    for k, v in ch.items():
        setattr(x, k, v)
    x.version += 1
    if x.review_state in {"reviewed", "in_review"}:
        x.review_state = "to_review"
    cm.record(session, e, "ic_finding", x.id, "update", None, {"version": x.version}, author, justification=why)
    session.commit()
    return x


def qualify(session: Session, e: AuditEngagement, fid: str, author: str, qualification: str, note: str | None) -> IcFinding:
    """Qualification (independante de la revue et de la communication). `confirmed` exige critere, condition, preuves, perimetre, periode,
    justification professionnelle et limites ; la cause peut rester inconnue et l'effet non quantifie."""
    svc.ensure_open(e)
    x = _f(session, e, fid)
    if qualification not in QUALIFICATIONS:
        raise ValidationFailure("Qualification inconnue (" + ", ".join(QUALIFICATIONS) + ").")
    why = cm.clean(note, "Justification professionnelle", 30 if qualification == "confirmed" else 15)
    if qualification == "confirmed":
        miss = []
        if not str((x.criterion or {}).get("text") or "").strip():
            miss.append("critère (texte)")
        elif not str((x.criterion or {}).get("source") or "").strip():
            miss.append("source du critère")
        if not str((x.condition or {}).get("text") or "").strip():
            miss.append("condition constatée")
        ev = set(x.evidence_ids or []) | {i for lk in links_of(session, e, x.id) for i in lk.evidence_ids or []}
        if not ev:
            miss.append("éléments probants référencés")
        if not str(x.scope_text or "").strip():
            miss.append("périmètre")
        if not (x.period_from and x.period_to):
            miss.append("période")
        if len(str(x.limits or "").strip()) < 15:
            miss.append("appréciation des limites (15 caractères)")
        if not links_of(session, e, x.id):
            miss.append("au moins un résultat source associé")
        if miss:
            raise ConflictError("Confirmation refusée : " + ", ".join(miss) + " (une justification administrative ne remplace pas une preuve ; maintenez le constat à l'état potentiel ou documentez une limitation).")
        if x.severity.get("level") is None:
            raise ConflictError("Confirmation refusée : la sévérité doit être appréciée et motivée par l'auditeur (aucune sévérité n'est calculée).")
        stale = freshness(session, e, x)
        if stale["state"] != "ok":
            raise ConflictError("Confirmation refusée : " + "; ".join(stale["reasons"]) + " — reconfirmez les sources avant de confirmer.")
    old = x.qualification
    x.qualification, x.qualification_note = qualification, why
    _hist(x, author, "qualify", **{"from": old, "to": qualification, "note": why})
    x.version += 1
    if x.review_state in {"reviewed", "in_review"}:
        x.review_state = "to_review"
    cm.record(session, e, "ic_finding", x.id, "qualify", {"qualification": old}, {"qualification": qualification}, author, justification=why)
    session.commit()
    return x


def set_severity(session: Session, e: AuditEngagement, fid: str, author: str, level: str, justification: str | None, significant: bool | None = None, significant_note: str | None = None) -> IcFinding:
    """Severite APPRECIEE par l'auditeur (echelle interne configurable, distincte du niveau de risque, de la conception, du fonctionnement,
    du taux d'exception et du statut de revue). Jamais calculee ; « significative » = decision motivee."""
    svc.ensure_open(e)
    x = _f(session, e, fid)
    if level not in SEVERITY:
        raise ValidationFailure("Sévérité inconnue (low, moderate, high : convention interne, non normative).")
    why = cm.clean(justification, "Justification de la sévérité", 20)
    sig: dict[str, Any] = {"significant": significant, "significant_note": None}
    if significant:
        sig["significant_note"] = cm.clean(significant_note, "Motivation de la qualification « significative »", 30)
    x.severity = {"level": level, "justification": why, **sig}
    _hist(x, author, "severity", level=level, justification=why, significant=significant)
    x.version += 1
    if x.review_state in {"reviewed", "in_review"}:
        x.review_state = "to_review"
    cm.record(session, e, "ic_finding", x.id, "severity", None, {"level": level}, author, justification=why)
    session.commit()
    return x


def group(session: Session, e: AuditEngagement, author: str, finding_ids: list[str], issue_key: str, note: str | None) -> list[IcFinding]:
    """Regroupement MANUEL par `issue_key` (aucune fusion : chaque constat reste distinct)."""
    svc.ensure_open(e)
    why = cm.clean(note, "Motif du regroupement", 10)
    key = cm.clean(issue_key, "Clé de problématique", 3)
    out = []
    for fid in finding_ids:
        x = _f(session, e, fid)
        _hist(x, author, "group", **{"from": x.issue_key, "to": key, "note": why})
        x.issue_key = key
        x.version += 1
        out.append(x)
    cm.record(session, e, "ic_finding", None, "group", None, {"issue_key": key, "count": len(out)}, author, justification=why)
    session.commit()
    return out


def ungroup(session: Session, e: AuditEngagement, author: str, finding_id: str, note: str | None) -> IcFinding:
    svc.ensure_open(e)
    x = _f(session, e, finding_id)
    why = cm.clean(note, "Motif de la dissociation du regroupement", 10)
    _hist(x, author, "ungroup", **{"from": x.issue_key, "note": why})
    x.issue_key = None
    x.version += 1
    cm.record(session, e, "ic_finding", x.id, "ungroup", None, None, author, justification=why)
    session.commit()
    return x


# ------------------------------------------------------------------ actualite
def freshness(session: Session, e: AuditEngagement, x: IcFinding) -> dict[str, Any]:
    reasons: list[str] = []
    for lk in links_of(session, e, x.id):
        o = link_out(session, e, lk)
        if o["freshness"] == "deleted":
            reasons.append(f"Source supprimée : {lk.label}")
        elif o["freshness"] == "modified":
            reasons.append(f"Source modifiée : {lk.label}")
    probs = {p["evidence_id"]: p for p in evid.evidence_problems(session, e)}
    all_ev = set(x.evidence_ids or []) | {i for lk in links_of(session, e, x.id) for i in lk.evidence_ids or []}
    evs = {k.id: k for k in session.scalars(select(KnEvidence).where(KnEvidence.engagement_id == e.id))}
    for eid in sorted(all_ev):
        st = evid.evidence_state(session, evs.get(eid))
        if st != "ok":
            reasons.append(f"{evid.STATE_LABELS[st]} : « {evs[eid].title if eid in evs else eid} »")
        elif eid in probs and probs[eid]["state"] == "modified":
            reasons.append(f"Preuve modifiée : « {probs[eid]['evidence']} »")
    state = "ok"
    if any(r.startswith("Source supprimée") for r in reasons):
        state = "source_deleted"
    elif any("supprimée" in r or "inaccessible" in r for r in reasons):
        state = "evidence_lost"
    elif reasons:
        state = "source_modified"
    return {"state": state, "reasons": reasons, "label": {"ok": "À jour", "source_deleted": "Source supprimée", "evidence_lost": "Preuve supprimée ou devenue inaccessible", "source_modified": "Source ou preuve modifiée"}[state]}


# ------------------------------------------------------------------ sortie
def finding_out(session: Session, e: AuditEngagement, x: IcFinding, detail: bool = True) -> dict[str, Any]:
    fr = freshness(session, e, x)
    review = x.review_state
    if fr["state"] != "ok" and review in {"reviewed", "in_review"}:
        review = "to_review"
    comms = list(session.scalars(select(IcCommunication).where(IcCommunication.finding_id == x.id, IcCommunication.removed_at.is_(None)).order_by(IcCommunication.created_at)))
    last = comms[-1] if comms else None
    d: dict[str, Any] = {
        "id": x.id, "ref": x.ref, "title": x.title, "description": x.description, "categories": x.categories, "category_labels": [CATEGORIES[c] for c in x.categories or []], "qualification": x.qualification, "qualification_label": QUALIFICATIONS[x.qualification],
        "qualification_note": x.qualification_note, "origin": x.origin, "cycle_keys": x.cycle_keys, "process_ids": x.process_ids, "system_ids": x.system_ids, "risk_ids": x.risk_ids, "objective_ids": x.objective_ids, "control_ids": x.control_ids,
        "evidence_ids": x.evidence_ids, "criterion": x.criterion, "condition": x.condition, "cause": x.cause, "cause_label": CAUSE_STATES.get((x.cause or {}).get("state", "unknown")), "effect": x.effect, "contradictions": x.contradictions,
        "compensating": x.compensating, "scope_text": x.scope_text, "period_from": _iso(x.period_from), "period_to": _iso(x.period_to), "limits": x.limits, "severity": x.severity, "severity_label": SEVERITY.get((x.severity or {}).get("level") or "", "Non appréciée"),
        "review_state": x.review_state, "effective_review_state": review, "review_label": REVIEW_STATES.get(review), "review_by": x.review_by, "review_note": x.review_note, "communication_state": x.communication_state, "communication_label": COMM_STATES[x.communication_state],
        "issue_key": x.issue_key, "audit_finding_id": x.audit_finding_id, "version": x.version, "freshness": fr, "communicated_version": last.finding_version if last and last.state == "communicated" else None,
        "modified_after_communication": bool(last and last.state == "communicated" and x.version > last.finding_version), "created_by": x.created_by, "note": NOTE,
    }  # fmt: skip
    if detail:
        d["links"] = [link_out(session, e, lk) for lk in links_of(session, e, x.id)]
        d["recommendations"] = [rec_out(r) for r in recs_of(session, e, x.id)]
        d["communications"] = [comm_out(c) for c in comms]
        d["history"] = x.history
    return d


def listing(session: Session, e: AuditEngagement, qualification: str | None = None, cycle_key: str | None = None) -> list[dict[str, Any]]:
    q = select(IcFinding).where(IcFinding.engagement_id == e.id, IcFinding.removed_at.is_(None)).order_by(IcFinding.created_at)
    return [finding_out(session, e, x, False) for x in session.scalars(q) if (not qualification or x.qualification == qualification) and (not cycle_key or cycle_key in (x.cycle_keys or []))]


# ------------------------------------------------------------------ recommandations et reponses
def recs_of(session: Session, e: AuditEngagement, fid: str) -> list[IcRecommendation]:
    return list(session.scalars(select(IcRecommendation).where(IcRecommendation.engagement_id == e.id, IcRecommendation.finding_id == fid, IcRecommendation.removed_at.is_(None)).order_by(IcRecommendation.created_at)))


def rec_out(r: IcRecommendation) -> dict[str, Any]:
    resp = r.response or {}
    st = resp.get("state", "none")
    return {"id": r.id, "finding_id": r.finding_id, "ref": r.ref, "text": r.text, "objective": r.objective, "concerns": r.concerns, "action": r.action, "service": r.service, "priority": r.priority, "owner_proposed": r.owner_proposed,
            "due_proposed": _iso(r.due_proposed), "indicator": r.indicator, "limits": r.limits, "response": {**resp, "state": st, "state_label": RESPONSE_STATES.get(st)}, "accepted_by_management": st in {"agree", "partial"} and bool(resp.get("date")),
            "provenance": "Proposée par l'auditeur ; acceptée par la direction seulement si une réponse « accord » est documentée", "followup_id": r.followup_id, "version": r.version, "history": r.history}  # fmt: skip


def add_recommendation(session: Session, e: AuditEngagement, author: str, fid: str, **f: Any) -> IcRecommendation:
    """Recommandation PROPOSEE par l'auditeur (jamais creee automatiquement a partir d'un risque)."""
    svc.ensure_open(e)
    x = _f(session, e, fid)
    text = cm.clean(f.get("text"), "Recommandation", 10)
    if f.get("priority") not in (None, "", "low", "moderate", "high"):
        raise ValidationFailure("Priorité inconnue (low, moderate, high : convention interne).")
    n = len(recs_of(session, e, fid)) + 1
    r = IcRecommendation(engagement_id=e.id, finding_id=fid, ref=f"{x.ref}-R{n}", text=text, objective=f.get("objective"), concerns=f.get("concerns"), action=f.get("action"), service=f.get("service"), priority=f.get("priority") or None,
                         owner_proposed=f.get("owner_proposed"), due_proposed=_d(f.get("due_proposed"), "Échéance"), indicator=f.get("indicator"), limits=f.get("limits"), response={"state": "none"}, created_by=author, history=[])  # fmt: skip
    session.add(r)
    session.flush()
    _hist(r, author, "create")
    cm.record(session, e, "ic_recommendation", r.id, "create", None, {"ref": r.ref}, author)
    session.commit()
    return r


def update_recommendation(session: Session, e: AuditEngagement, rid: str, author: str, reason: str | None = None, **f: Any) -> IcRecommendation:
    svc.ensure_open(e)
    r: IcRecommendation = cm.get_row(session, IcRecommendation, rid, e, "Recommandation")
    keys = ["text", "objective", "concerns", "action", "service", "priority", "owner_proposed", "due_proposed", "indicator", "limits"]
    ch = {k: (_d(f[k], k) if k == "due_proposed" else f[k]) for k in keys if k in f and getattr(r, k) != (_d(f[k], k) if k == "due_proposed" else f[k])}
    if not ch:
        return r
    why = cm.clean(reason, "Justification de la modification", 10)
    _hist(r, author, "update", version=r.version, reason=why, previous={k: _iso(getattr(r, k)) for k in ch})
    for k, v in ch.items():
        setattr(r, k, v)
    r.version += 1
    session.commit()
    return r


def set_response(session: Session, e: AuditEngagement, rid: str, author: str, state: str, **f: Any) -> IcRecommendation:
    """Reponse de la direction : enregistree sans jamais modifier l'appreciation de l'auditeur ; l'absence de reponse n'est pas un accord ;
    une action annoncee n'est pas une action verifiee (la cloture n'est jamais deduite)."""
    svc.ensure_open(e)
    r: IcRecommendation = cm.get_row(session, IcRecommendation, rid, e, "Recommandation")
    if state not in RESPONSE_STATES:
        raise ValidationFailure("Réponse inconnue (" + ", ".join(RESPONSE_STATES) + ").")
    if state != "none" and not str(f.get("by") or "").strip():
        raise ValidationFailure("Interlocuteur (auteur de la réponse) obligatoire : l'identité reste déclarative.")
    resp = {"state": state, "action_proposed": f.get("action_proposed"), "already_engaged": bool(f.get("already_engaged")), "owner": f.get("owner"), "due": _iso(_d(f.get("due"), "Échéance convenue")), "comments": f.get("comments"),
            "document_id": f.get("document_id"), "date": _iso(_d(f.get("date"), "Date de la réponse")) or (cm.now().date().isoformat() if state != "none" else None), "by": f.get("by"), "action_verified": False}  # fmt: skip
    _hist(r, author, "response", previous=r.response, new=resp)
    r.response = resp
    r.version += 1
    x = session.get(IcFinding, r.finding_id)
    if x is not None and x.communication_state == "communicated" and state != "none":
        x.communication_state = "response"
        _hist(x, author, "response_received", recommendation=r.ref)
    cm.record(session, e, "ic_recommendation", r.id, "response", None, {"state": state}, author)
    session.commit()
    return r


# ------------------------------------------------------------------ revue
def review(session: Session, e: AuditEngagement, fid: str, author: str, action: str, note: str | None) -> IcFinding:
    """Soumission, commentaire, demande de correction, approbation par une AUTRE personne (declaratif), reouverture motivee."""
    svc.ensure_open(e)
    x = _f(session, e, fid)
    if action not in {"submit", "comment", "to_fix", "approve", "reopen"}:
        raise ValidationFailure("Action de revue inconnue (submit, comment, to_fix, approve, reopen).")
    old = x.review_state
    if action == "submit":
        if x.review_state not in {"draft", "to_fix", "to_review"}:
            raise ConflictError("Soumission impossible depuis cet état.")
        x.review_state = "in_review"
    elif action == "comment":
        cm.clean(note, "Commentaire", 5)
    elif action == "to_fix":
        cm.clean(note, "Demande de correction motivée", 10)
        if x.review_state != "in_review":
            raise ConflictError("Seul un constat en revue peut être renvoyé à corriger.")
        x.review_state = "to_fix"
    elif action == "approve":
        if x.review_state != "in_review":
            raise ConflictError("Seul un constat en revue peut être approuvé.")
        if freshness(session, e, x)["state"] != "ok":
            raise ConflictError("Approbation refusée : une source ou une preuve a changé ; reconfirmez d'abord.")
        editors = {x.created_by, *(h["by"] for h in x.history or [] if h.get("action") in {"update", "qualify", "severity", "submit"})}
        if author.strip().casefold() in {y.strip().casefold() for y in editors if y}:
            raise ConflictError("Le réviseur doit être une autre personne que les rédacteurs du constat (l'identité reste déclarative).")
        x.review_state = "reviewed"
    else:
        cm.clean(note, "Motif de la réouverture", 15)
        if x.review_state != "reviewed":
            raise ConflictError("Seul un constat revu peut être rouvert.")
        x.review_state = "to_review"
    x.review_by, x.review_note = author, note
    _hist(x, author, action if action != "approve" else "approve", **{"from": old, "to": x.review_state, "note": note, "version_reviewed": x.version})
    cm.record(session, e, "ic_finding", x.id, f"review_{action}", {"review_state": old}, {"review_state": x.review_state}, author, justification=note)
    session.commit()
    return x


# ------------------------------------------------------------------ communication (explicite) et AuditFinding (D11)
def comm_out(c: IcCommunication) -> dict[str, Any]:
    return {"id": c.id, "finding_id": c.finding_id, "finding_version": c.finding_version, "state": c.state, "snapshot": c.snapshot, "audit_finding_id": c.audit_finding_id, "prepared_by": c.prepared_by, "communicated_by": c.communicated_by,
            "communicated_at": _iso(c.communicated_at), "channel_note": c.channel_note, "history": c.history}  # fmt: skip


def _snapshot(session: Session, e: AuditEngagement, x: IcFinding) -> dict[str, Any]:
    d = finding_out(session, e, x, True)
    keep = ["ref", "title", "description", "category_labels", "qualification_label", "criterion", "condition", "cause", "cause_label", "effect", "severity", "severity_label", "scope_text", "period_from", "period_to", "limits", "compensating", "version"]
    snap: dict[str, Any] = {k: d[k] for k in keep}
    if (snap["cause"] or {}).get("state") in {"supposed", "to_deepen", "unknown"}:
        snap["cause"] = {"state": snap["cause"].get("state"), "text": None}  # une hypothèse n'apparaît jamais comme cause établie
    snap["recommendations"] = [{"ref": r["ref"], "text": r["text"], "action": r["action"], "service": r["service"], "priority": r["priority"], "owner_proposed": r["owner_proposed"], "due_proposed": r["due_proposed"], "response": {k: r["response"].get(k) for k in ("state", "state_label", "comments", "owner", "due", "date")}} for r in d["recommendations"]]
    snap["evidence_refs"] = evid.refs_of(session, e, d["evidence_ids"])  # version de chaque preuve au moment de la communication (le contenu d'un ancien document n'est pas conserve)
    snap["snapshot_at"] = cm.now().isoformat()
    return snap


def prepare_communication(session: Session, e: AuditEngagement, fid: str, author: str) -> IcCommunication:
    """Prepare la communication : exige un constat CONFIRME et REVU. Ne communique rien."""
    svc.ensure_open(e)
    x = _f(session, e, fid)
    if x.qualification != "confirmed":
        raise ConflictError("Seule une faiblesse confirmée peut être préparée pour communication.")
    if finding_out(session, e, x, False)["effective_review_state"] != "reviewed":
        raise ConflictError("Un constat non revu (ou à revoir après modification) ne peut pas être préparé pour communication.")
    c = IcCommunication(engagement_id=e.id, finding_id=x.id, finding_version=x.version, snapshot=_snapshot(session, e, x), state="prepared", prepared_by=author, created_by=author, history=[])
    session.add(c)
    if x.communication_state == "none":
        x.communication_state = "prepared"
    _hist(x, author, "prepare_communication", version=x.version)
    session.flush()
    _hist(c, author, "prepare")
    cm.record(session, e, "ic_communication", c.id, "prepare", None, {"finding": x.ref, "version": x.version}, author)
    session.commit()
    return c


def communicate(session: Session, e: AuditEngagement, cid: str, author: str, channel_note: str | None) -> IcCommunication:
    """Operation EXPLICITE de communication : cree ou met a jour l'`AuditFinding` (champs derives de l'instantane fige) ; un document genere
    n'est jamais presume transmis."""
    svc.ensure_open(e)
    c: IcCommunication = cm.get_row(session, IcCommunication, cid, e, "Communication")
    if c.state == "communicated":
        raise ConflictError("Cette version est déjà communiquée (instantané figé) : préparez une nouvelle communication pour une version révisée.")
    x = _f(session, e, c.finding_id)
    if x.version != c.finding_version:
        raise ConflictError("Le constat a été modifié depuis la préparation : préparez une nouvelle communication (l'instantané préparé n'est pas réécrit).")
    why = cm.clean(channel_note, "Modalité de communication effective (qui, quand, comment)", 10)
    snap = c.snapshot
    lvl = (snap.get("severity") or {}).get("level")
    if lvl is None:
        raise ConflictError("Sévérité non appréciée : elle est requise pour porter le point à la communication.")
    risk = {"low": "low", "moderate": "medium", "high": "high"}[lvl]
    rec_text = "\n".join(f"- {r['ref']} : {r['text']}" for r in snap["recommendations"]) or "(aucune recommandation formulée)"
    resp_text = "\n".join(f"- {r['ref']} : {r['response']['state_label']}" + (f" — {r['response']['comments']}" if r["response"].get("comments") else "") for r in snap["recommendations"] if r["response"].get("state") not in (None, "none")) or None
    obs = f"Critère : {(snap['criterion'] or {}).get('text')}\nCondition constatée : {(snap['condition'] or {}).get('text')}\nCause : {snap['cause_label']}" + (f" — {snap['cause']['text']}" if (snap["cause"] or {}).get("text") else "")
    af: AuditFinding | None = session.get(AuditFinding, x.audit_finding_id) if x.audit_finding_id else None
    if af is None:
        af = AuditFinding(engagement_id=e.id, title=snap["title"][:300], observation=obs, risk=risk, recommendation=rec_text, management_response=resp_text, status="communicated", created_by=author)
        session.add(af)
        session.flush()
        x.audit_finding_id = af.id
    else:
        af.title, af.observation, af.risk, af.recommendation, af.management_response, af.status = snap["title"][:300], obs, risk, rec_text, resp_text, "communicated"
    c.state, c.communicated_by, c.communicated_at, c.channel_note, c.audit_finding_id = "communicated", author, cm.now(), why, af.id
    x.communication_state = "communicated"
    _hist(c, author, "communicate", note=why)
    _hist(x, author, "communicate", version=c.finding_version, audit_finding=af.id)
    cm.record(session, e, "ic_communication", c.id, "communicate", None, {"finding": x.ref, "audit_finding": af.id}, author, justification=why)
    session.commit()
    return c


_ = (UTC, IcResult)
