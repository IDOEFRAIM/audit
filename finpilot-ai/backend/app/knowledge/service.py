"""Services de l'etape II (socle) : fiche, acteurs, preuves, suivi, entretiens, observations, procedures.

Principes : aucun LLM ; l'auditeur saisit et valide ; l'absence d'information n'est jamais une reponse negative ;
une information declaree n'est jamais un controle efficace. Toute modification est journalisee (plan_event, entite kn_*).
La cartographie, le contrat QCI, les propositions de risque et le dossier sont dans `graph.py`.
"""

from datetime import UTC, date, datetime
from typing import Any, cast

from sqlalchemy import Date, DateTime, select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.core.errors import NotFoundError, ValidationFailure
from app.knowledge import reference as ref
from app.persistence.knowledge_models import (
    KnActor,
    KnEvidence,
    KnInterview,
    KnItem,
    KnObservation,
    KnProcedure,
    KnProcess,
    KnSheet,
)
from app.persistence.models import AuditEngagement, Document, Organization
from app.persistence.planning_models import PlanAuditor, PlanCycle
from app.planning import common as cm
from app.planning import library as lib

UNKNOWN_NOTE = (
    "Information absente = « non renseignée », jamais une réponse négative. Une information déclarée n'établit pas "
    "l'efficacité d'un contrôle : l'évaluation relève de l'étape III."
)
SHEET_FIELDS: dict[str, str] = {
    "main_activities": "Activités principales",
    "products_services": "Produits et services",
    "markets_clients": "Marchés et clients",
    "key_suppliers": "Fournisseurs importants",
    "economic_environment": "Environnement économique",
    "regulatory_environment": "Environnement réglementaire",
    "legal_structure": "Structure juridique",
    "organisation": "Organisation",
    "governance": "Gouvernance",
    "sites": "Sites et établissements",
    "financing": "Principales sources de financement",
    "information_systems": "Systèmes d'information",
    "accounting_framework": "Référentiel comptable",
    "significant_changes": "Changements importants pendant l'exercice",
}
# Champs repris du profil de planification (aucune ressaisie).
PLAN_FIELD_MAP = {
    "main_activities": "activity",
    "organisation": "organisation",
    "legal_structure": "legal_form",
    "sites": "establishments",
    "regulatory_environment": "regulatory",
    "information_systems": "accounting_system",
}
SHEET_STATUSES = {"filled", "unknown", "not_applicable"}
ACTOR_KINDS = {"direction", "department", "service", "function", "person"}
ROLES = {"manager", "executor", "both", "unknown"}
PROC_STATUSES = {
    "written": "Écrite",
    "unwritten": "Non écrite",
    "partial": "Partiellement formalisée",
    "unknown": "Inconnue",
    "obsolete": "Obsolète",
    "na": "Non applicable",
}
RULE_KINDS = {
    "delegation", "ceiling", "numbering", "retention", "control", "frequency",
    "reconciliation", "validation", "responsibility", "exception",
}  # fmt: skip
RULE_KINDS_FR = {
    "delegation": "Délégation",
    "ceiling": "Plafond d'autorisation",
    "numbering": "Numérotation",
    "retention": "Conservation",
    "control": "Contrôle prévu",
    "frequency": "Fréquence des contrôles",
    "reconciliation": "Rapprochement",
    "validation": "Validation",
    "responsibility": "Responsabilité",
    "exception": "Gestion des exceptions",
}
COMPARISONS = {
    "match": "Concordance",
    "partial": "Concordance partielle",
    "divergence": "Divergence",
    "insufficient": "Information insuffisante",
    "na": "Non applicable",
}
ITEM_KINDS = {
    "to_deepen": "Point à approfondir",
    "doc_request": "Demande documentaire",
    "contradiction": "Contradiction",
    "observation_todo": "Observation à réaliser",
    "procedure_todo": "Procédure à documenter",
    "risk_proposal": "Proposition de risque",
    "risk_signal": "Signal de risque",
    "plan_revision": "Proposition de révision de la planification",
    "update_request": "Besoin d'actualisation (étape III)",
}
ITEM_STATUSES = {"open", "in_progress", "resolved", "dropped"}
OBS_TEMPLATES: dict[str, str] = {
    "purchase_request": "Demande d'achat",
    "supplier_selection": "Sélection des fournisseurs",
    "goods_receipt": "Réception de marchandises",
    "invoice_processing": "Traitement des factures",
    "payment_authorisation": "Autorisation des paiements",
    "service_delivery": "Réalisation des prestations",
    "invoicing": "Facturation",
    "collection": "Encaissement",
    "cash_management": "Gestion de caisse",
    "bank_reconciliation": "Rapprochement bancaire",
    "payroll_preparation": "Préparation de la paie",
    "tax_processing": "Traitement fiscal",
    "stock_count": "Inventaire des stocks",
    "asset_movement": "Acquisition ou cession d'immobilisations",
    "booking": "Comptabilisation",
    "closing": "Clôture comptable",
}


def now() -> datetime:
    return datetime.now(UTC)


def open_(e: AuditEngagement) -> None:
    svc.ensure_open(e)


def clist(v: Any) -> list[Any]:
    return list(v) if isinstance(v, list | tuple) else []


def themes(keys: Any) -> list[str]:
    ks = clist(keys)
    bad = [k for k in ks if k not in ref.THEME_KEYS]
    if bad:
        raise ValidationFailure("Thème inconnu : " + ", ".join(map(str, bad)) + ".")
    return sorted(set(ks), key=ks.index)


def cycle(key: str | None) -> str | None:
    if key and key not in {c["key"] for c in lib.CYCLES} | {"accounting"}:
        raise ValidationFailure("Cycle inconnu.")
    return key or None


def get(session: Session, model: Any, rid: str, e: AuditEngagement, what: str) -> Any:
    r = session.get(model, rid)
    if r is None or r.engagement_id != e.id or getattr(r, "removed_at", None) is not None:
        raise NotFoundError(f"{what} introuvable dans cette mission.")
    return r


def live(session: Session, model: Any, e: AuditEngagement) -> list[Any]:
    return list(
        session.scalars(
            select(model)
            .where(model.engagement_id == e.id, model.removed_at.is_(None))
            .order_by(model.created_at)
        )
    )


def ids_ok(session: Session, model: Any, ids: list[str], e: AuditEngagement, what: str) -> list[str]:
    for i in ids:
        get(session, model, i, e, what)
    return ids


def snap(r: Any, fields: list[str]) -> dict[str, Any]:
    return cm.jsonable(r, fields)


def log(
    session: Session,
    e: AuditEngagement,
    kind: str,
    rid: str | None,
    action: str,
    old: Any,
    new: Any,
    author: str,
    why: str | None = None,
) -> None:
    cm.record(session, e, f"kn_{kind}", rid, action, old, new, author, justification=why)


def coerce(model: Any, key: str, value: Any) -> Any:
    """Les dates arrivent de l'API en texte ISO : conversion explicite (sinon erreur 500 à l'écriture)."""
    col = model.__table__.columns.get(key) if hasattr(model, "__table__") else None
    if col is None or not isinstance(value, str | type(None)):
        return value
    if isinstance(col.type, DateTime | Date):
        if value is None or not value.strip():
            return None
        try:
            return (
                datetime.fromisoformat(value)
                if isinstance(col.type, DateTime)
                else date.fromisoformat(value[:10])
            )
        except ValueError:
            raise ValidationFailure(f"Date invalide pour « {key} » (format AAAA-MM-JJ attendu).") from None
    return value


def _new[T](
    session: Session,
    e: AuditEngagement,
    model: type[T],
    kind: str,
    author: str,
    f: dict[str, Any],
    summary: dict[str, Any] | None = None,
) -> T:
    ctor: Any = model
    r: Any = ctor(
        engagement_id=e.id,
        created_by=cm.clean(author, "Auteur"),
        **{k: coerce(model, k, v) for k, v in f.items() if v is not None},
    )
    session.add(r)
    session.flush()
    log(session, e, kind, r.id, "create", None, summary or {"title": getattr(r, "title", None)}, author)
    session.commit()
    return cast(T, r)


def _remove(
    session: Session, e: AuditEngagement, model: Any, kind: str, rid: str, author: str, what: str
) -> None:
    open_(e)
    r = get(session, model, rid, e, what)
    r.removed_at = now()
    log(
        session,
        e,
        kind,
        rid,
        "remove",
        {"name": getattr(r, "name", None) or getattr(r, "title", None)},
        None,
        author,
    )
    session.commit()


# ---------------- fiche de connaissance ----------------


def sheet_row(session: Session, e: AuditEngagement) -> KnSheet:
    s = session.get(KnSheet, e.id)
    if s is None:
        s = KnSheet(engagement_id=e.id, fields={}, theme_marks={})
        session.add(s)
        session.flush()
    return s


def sheet(session: Session, e: AuditEngagement) -> dict[str, Any]:
    """Fiche fusionnée : profil de planification (repris sans ressaisie) + compléments de l'étape II."""
    ent = cm.header(session, e).entity or {}
    own = sheet_row(session, e).fields or {}
    org = session.get(Organization, e.organization_id)
    framework = (org.chart_of_accounts if org else None) or None
    rows = []
    for k, label in SHEET_FIELDS.items():
        mine = own.get(k) or {}
        pk = PLAN_FIELD_MAP.get(k)
        plan_val = ent.get(pk) if pk else None
        if k == "accounting_framework" and framework and not mine.get("value") and not plan_val:
            plan_val = framework
        value = mine.get("value") or plan_val
        status = mine.get("status") if mine else ("filled" if plan_val else "unknown")
        if not value and status == "filled":
            status = "unknown"
        rows.append(
            {
                "key": k, "label": label, "value": value, "status": status or "unknown",
                "origin": "step2" if mine.get("value") else ("planning" if plan_val else None),
                "source": mine.get("source"), "evidence_ids": mine.get("evidence_ids", []),
            }
        )  # fmt: skip
    return {
        "company": ent.get("company_name") or (org.name if org else None),
        "fields": rows,
        "missing": [r["label"] for r in rows if r["status"] == "unknown"],
        "note": "Une information manquante reste « inconnue » : aucune valeur n'est inventée. "
        + UNKNOWN_NOTE,
    }


def set_sheet_field(
    session: Session,
    e: AuditEngagement,
    key: str,
    value: str | None,
    status: str | None,
    source: str | None,
    evidence_ids: list[str] | None,
    author: str,
) -> dict[str, Any]:
    open_(e)
    if key not in SHEET_FIELDS:
        raise ValidationFailure("Champ de fiche inconnu.")
    txt = (value or "").strip() or None
    st = status or ("filled" if txt else "unknown")
    if st not in SHEET_STATUSES:
        raise ValidationFailure("Statut de champ inconnu.")
    if st == "filled" and not txt:
        raise ValidationFailure("Une valeur est obligatoire pour un champ renseigné (sinon : « inconnu »).")
    if st != "filled" and txt:
        raise ValidationFailure("Une valeur n'est admise que pour un champ renseigné.")
    s = sheet_row(session, e)
    old = dict(s.fields or {})
    new = dict(old)
    new[key] = {
        "value": txt,
        "status": st,
        "source": (source or "").strip() or None,
        "evidence_ids": ids_ok(session, KnEvidence, clist(evidence_ids), e, "Preuve"),
    }
    s.fields = new
    log(session, e, "sheet", key, "update", old.get(key), new[key], author)
    session.commit()
    return sheet(session, e)


# ---------------- référentiel organisationnel ----------------

ACTOR_F = [
    "kind",
    "name",
    "parent_id",
    "holder_ids",
    "function_ids",
    "role",
    "responsibilities",
    "delegations",
    "cycle_keys",
    "provenance",
    "comment",
]


def _actor_check(
    session: Session, e: AuditEngagement, f: dict[str, Any], me: str | None = None
) -> dict[str, Any]:
    out = dict(f)
    if "kind" in out and out["kind"] not in ACTOR_KINDS:
        raise ValidationFailure("Type d'acteur inconnu.")
    if "role" in out and out["role"] not in ROLES:
        raise ValidationFailure("Rôle inconnu.")
    if out.get("parent_id"):
        if out["parent_id"] == me:
            raise ValidationFailure("Un acteur ne peut pas être son propre supérieur.")
        get(session, KnActor, out["parent_id"], e, "Supérieur hiérarchique")
        p: str | None = out["parent_id"]
        seen = {me}
        while p:  # pas de cycle hiérarchique
            if p in seen:
                raise ValidationFailure("Lien hiérarchique circulaire.")
            seen.add(p)
            a = session.get(KnActor, p)
            p = a.parent_id if a else None
    for k in ("holder_ids", "function_ids"):
        if k in out:
            out[k] = ids_ok(session, KnActor, clist(out[k]), e, "Acteur lié")
    if "cycle_keys" in out:
        out["cycle_keys"] = [cycle(c) for c in clist(out["cycle_keys"])]
    if "delegations" in out:
        from app.knowledge import structure as st  # import local : structure dépend de ce module

        out["delegations"] = [st.check_delegation(session, e, d) for d in clist(out.get("delegations"))]
    return out


def actors(session: Session, e: AuditEngagement) -> dict[str, Any]:
    auditors = [
        {"id": a.id, "name": a.name, "function": a.function, "side": "auditor"}
        for a in session.scalars(select(PlanAuditor).where(PlanAuditor.active.is_(True)))
    ]
    return {
        "actors": [{"id": a.id, **snap(a, ACTOR_F), "side": "entity"} for a in live(session, KnActor, e)],
        "auditors": auditors,
        "note": "Acteurs de l'entité auditée et auditeurs de la mission sont deux référentiels distincts.",
    }


def create_actor(session: Session, e: AuditEngagement, author: str, **f: Any) -> KnActor:
    open_(e)
    f = _actor_check(session, e, f)
    f["name"] = cm.clean(f.get("name"), "Nom")
    f.setdefault("kind", "person")
    return _new(session, e, KnActor, "actor", author, f, {"name": f["name"], "kind": f["kind"]})


def update_actor(session: Session, e: AuditEngagement, aid: str, author: str, **f: Any) -> KnActor:
    open_(e)
    a = get(session, KnActor, aid, e, "Acteur")
    f = _actor_check(session, e, f, me=aid)
    old = snap(a, ACTOR_F)
    for k, v in f.items():
        setattr(a, k, coerce(KnActor, k, v))
    log(session, e, "actor", aid, "update", old, snap(a, ACTOR_F), author)
    session.commit()
    return a  # type: ignore[no-any-return]


def remove_actor(session: Session, e: AuditEngagement, aid: str, author: str) -> None:
    _remove(session, e, KnActor, "actor", aid, author, "Acteur")


# ---------------- preuves ----------------

EV_F = [
    "source_type",
    "title",
    "description",
    "evidence_date",
    "source_person",
    "collector",
    "document_id",
    "document_version",
    "page_ref",
    "limits",
    "status",
    "links",
    "theme_keys",
]
LINK_KINDS = {
    "interview",
    "observation",
    "procedure",
    "process_node",
    "process",
    "actor",
    "sheet_field",
    "item",
    "risk",
    "theme",
}


def _ev_check(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    out = dict(f)
    if "source_type" in out and out["source_type"] not in ref.SOURCE_TYPES:
        raise ValidationFailure("Type de source inconnu.")
    if "status" in out and out["status"] not in ref.EVIDENCE_STATUSES:
        raise ValidationFailure("Statut de preuve inconnu.")
    if out.get("document_id"):
        d = session.get(Document, out["document_id"])
        if d is None or d.organization_id != e.organization_id:
            raise ValidationFailure("Document introuvable dans ce dossier client.")
    if "theme_keys" in out:
        out["theme_keys"] = themes(out["theme_keys"])
    for lk in clist(out.get("links")):
        if not isinstance(lk, dict) or lk.get("kind") not in LINK_KINDS or not lk.get("id"):
            raise ValidationFailure("Lien de preuve invalide.")
    return out


def evidences(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    out = []
    for r in live(session, KnEvidence, e):
        d = session.get(Document, r.document_id) if r.document_id else None
        out.append({"id": r.id, **snap(r, EV_F), "document_name": d.original_name if d else None})
    return out


def create_evidence(session: Session, e: AuditEngagement, author: str, **f: Any) -> KnEvidence:
    open_(e)
    f = _ev_check(session, e, f)
    if "source_type" not in f:
        raise ValidationFailure("Type de source obligatoire.")
    f["title"] = cm.clean(f.get("title"), "Intitulé")
    f.setdefault("collector", author)
    return _new(
        session,
        e,
        KnEvidence,
        "evidence",
        author,
        f,
        {"title": f["title"], "status": f.get("status", "unverified")},
    )


def update_evidence(session: Session, e: AuditEngagement, rid: str, author: str, **f: Any) -> KnEvidence:
    open_(e)
    r = get(session, KnEvidence, rid, e, "Preuve")
    f = _ev_check(session, e, f)
    old = snap(r, EV_F)
    for k, v in f.items():
        setattr(r, k, coerce(KnEvidence, k, v))
    log(session, e, "evidence", rid, "update", old, snap(r, EV_F), author)
    session.commit()
    return r  # type: ignore[no-any-return]


def link_evidence(
    session: Session, e: AuditEngagement, rid: str, kind: str, target_id: str, author: str
) -> KnEvidence:
    """Une preuve, plusieurs éléments : le lien s'ajoute, la preuve n'est jamais dupliquée."""
    open_(e)
    r = get(session, KnEvidence, rid, e, "Preuve")
    f = _ev_check(session, e, {"links": [{"kind": kind, "id": target_id}]})
    if not any(x["kind"] == kind and x["id"] == target_id for x in r.links or []):
        r.links = [*(r.links or []), f["links"][0]]
        log(session, e, "evidence", rid, "link", None, {"kind": kind, "id": target_id}, author)
    session.commit()
    return r  # type: ignore[no-any-return]


def remove_evidence(session: Session, e: AuditEngagement, rid: str, author: str) -> None:
    _remove(session, e, KnEvidence, "evidence", rid, author, "Preuve")


# ---------------- suivi : points, demandes, contradictions ----------------

ITEM_F = [
    "kind",
    "title",
    "detail",
    "status",
    "cycle_key",
    "theme_keys",
    "sources",
    "resolution",
    "for_step3",
    "risk_id",
]


def items(session: Session, e: AuditEngagement, kind: str | None = None) -> list[dict[str, Any]]:
    return [
        {"id": r.id, **snap(r, ITEM_F)} for r in live(session, KnItem, e) if kind is None or r.kind == kind
    ]


def create_item(session: Session, e: AuditEngagement, author: str, **f: Any) -> KnItem:
    open_(e)
    if f.get("kind") not in ITEM_KINDS:
        raise ValidationFailure("Type d'élément de suivi inconnu.")
    if f["kind"] == "contradiction" and len(clist(f.get("sources"))) < 2:
        raise ValidationFailure(
            "Une contradiction rapproche au moins deux sources (les deux déclarations sont conservées)."
        )
    data = {
        "kind": f["kind"], "title": cm.clean(f.get("title"), "Intitulé"), "detail": f.get("detail"),
        "cycle_key": cycle(f.get("cycle_key")), "theme_keys": themes(f.get("theme_keys")),
        "sources": clist(f.get("sources")), "for_step3": bool(f.get("for_step3", False)),
    }  # fmt: skip
    return _new(session, e, KnItem, "item", author, data, {"kind": data["kind"], "title": data["title"]})


def update_item(session: Session, e: AuditEngagement, rid: str, author: str, **f: Any) -> KnItem:
    open_(e)
    r = get(session, KnItem, rid, e, "Élément")
    old = snap(r, ITEM_F)
    if "status" in f:
        if f["status"] not in ITEM_STATUSES:
            raise ValidationFailure("Statut inconnu.")
        if (
            f["status"] in {"resolved", "dropped"}
            and len((f.get("resolution") or r.resolution or "").strip()) < 10
        ):
            raise ValidationFailure(
                "Une résolution motivée (10 caractères au moins) est obligatoire : le logiciel ne tranche pas."
            )
        r.status = f["status"]
    for k in ("resolution", "detail", "for_step3"):
        if k in f and f[k] is not None:
            setattr(r, k, f[k])
    log(session, e, "item", rid, "update", old, snap(r, ITEM_F), author)
    session.commit()
    return r  # type: ignore[no-any-return]


# ---------------- entretiens ----------------

IV_F = [
    "title",
    "objective",
    "guide_key",
    "interviewee_id",
    "function",
    "service",
    "participants",
    "lead_auditor_id",
    "planned_date",
    "actual_date",
    "duration_min",
    "cycle_keys",
    "process_ids",
    "documents_requested",
    "status",
    "questions",
    "notes",
]
IV_STATUSES = {"planned", "held", "reviewed", "cancelled"}


def cycle_statuses(session: Session, e: AuditEngagement) -> dict[str, str]:
    return {
        c.key: c.status for c in session.scalars(select(PlanCycle).where(PlanCycle.engagement_id == e.id))
    }


def guides(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Guides par fonction ; questions des cycles EXCLUS de la planification signalées (le guide reste personnalisable)."""
    cyc = cycle_statuses(session, e)
    org = session.get(Organization, e.organization_id)
    out = []
    for key, g in ref.GUIDES.items():
        qs: list[dict[str, Any]] = []
        for t in ref.THEMES:
            if t["group"] not in g["groups"]:
                continue
            ck = t["cycle_key"]
            excluded = bool(ck and cyc.get(ck) in {"excluded", "not_applicable"})
            text = (
                ref.accounting_framework_question(org.chart_of_accounts if org else None)["question"]
                if t["key"] == "G6"
                else t["open_question"]
            )
            qs.append({"text": text, "theme_keys": [t["key"]], "cycle_key": ck, "excluded_by_plan": excluded})
        for x in g["extra"]:
            qs.append(
                {
                    "text": x,
                    "theme_keys": [],
                    "cycle_key": None,
                    "excluded_by_plan": False,
                    "outside_qci": True,
                }
            )
        out.append(
            {
                "key": key,
                "label": g["label"],
                "relevant": (any(not q["excluded_by_plan"] for q in qs) if qs else True),
                "questions": qs,
            }
        )
    return out


def _question(q: dict[str, Any], i: int) -> dict[str, Any]:
    if not str(q.get("text", "")).strip():
        raise ValidationFailure("Question préparée vide.")
    return {
        "id": q.get("id") or f"q{i + 1}", "text": q["text"].strip(), "theme_keys": themes(q.get("theme_keys")),
        "answer": q.get("answer"), "answered_by": q.get("answered_by"), "structured": q.get("structured") or {},
        "evidence_ids": clist(q.get("evidence_ids")), "comment": q.get("comment"),
        "status": "declared" if (q.get("answer") or "").strip() else "unanswered",
    }  # fmt: skip


def _iv_check(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    out = dict(f)
    if "status" in out and out["status"] not in IV_STATUSES:
        raise ValidationFailure("Statut d'entretien inconnu.")
    if out.get("guide_key") and out["guide_key"] not in ref.GUIDES:
        raise ValidationFailure("Guide inconnu.")
    if out.get("interviewee_id"):
        get(session, KnActor, out["interviewee_id"], e, "Interlocuteur")
    if out.get("lead_auditor_id") and session.get(PlanAuditor, out["lead_auditor_id"]) is None:
        raise ValidationFailure("Auditeur inconnu.")
    if "cycle_keys" in out:
        out["cycle_keys"] = [cycle(c) for c in clist(out["cycle_keys"])]
    if "questions" in out:
        out["questions"] = [_question(q, i) for i, q in enumerate(clist(out["questions"]))]
        for q in out["questions"]:
            ids_ok(session, KnEvidence, q["evidence_ids"], e, "Preuve")
    return out


def interviews(
    session: Session, e: AuditEngagement, status: str | None = None, cycle_key: str | None = None
) -> list[dict[str, Any]]:
    rows = [
        r
        for r in live(session, KnInterview, e)
        if (not status or r.status == status) and (not cycle_key or cycle_key in (r.cycle_keys or []))
    ]
    return [{"id": r.id, **snap(r, IV_F)} for r in rows]


def get_interview(session: Session, e: AuditEngagement, rid: str) -> dict[str, Any]:
    r = get(session, KnInterview, rid, e, "Entretien")
    return {"id": r.id, **snap(r, IV_F)}


def create_interview(session: Session, e: AuditEngagement, author: str, **f: Any) -> KnInterview:
    open_(e)
    f = _iv_check(session, e, f)
    if f.get("guide_key") and not f.get("questions"):
        g = next(x for x in guides(session, e) if x["key"] == f["guide_key"])
        f["questions"] = [
            _question({"text": q["text"], "theme_keys": q["theme_keys"]}, i)
            for i, q in enumerate(g["questions"])
            if not q["excluded_by_plan"]
        ]
    f["title"] = cm.clean(f.get("title"), "Intitulé")
    return _new(session, e, KnInterview, "interview", author, f)


def update_interview(session: Session, e: AuditEngagement, rid: str, author: str, **f: Any) -> KnInterview:
    open_(e)
    r = get(session, KnInterview, rid, e, "Entretien")
    f = _iv_check(session, e, f)
    old = {"status": r.status, "questions": len(r.questions or [])}
    for k, v in f.items():
        setattr(r, k, coerce(KnInterview, k, v))
    log(
        session,
        e,
        "interview",
        rid,
        "update",
        old,
        {"status": r.status, "questions": len(r.questions or [])},
        author,
    )
    session.commit()
    return r  # type: ignore[no-any-return]


def answer_question(
    session: Session, e: AuditEngagement, rid: str, qid: str, author: str, **f: Any
) -> dict[str, Any]:
    """Réponse structurée (texte libre + informations structurées + preuves). Statut « déclaré » : jamais un contrôle efficace."""
    open_(e)
    r = get(session, KnInterview, rid, e, "Entretien")
    qs = [dict(q) for q in r.questions or []]
    q = next((x for x in qs if x["id"] == qid), None)
    if q is None:
        raise NotFoundError("Question introuvable.")
    for k in ("answer", "answered_by", "structured", "comment", "evidence_ids"):
        if k in f and f[k] is not None:
            q[k] = f[k]
    ids_ok(session, KnEvidence, clist(q.get("evidence_ids")), e, "Preuve")
    q["status"] = "declared" if (q.get("answer") or "").strip() else "unanswered"
    r.questions = qs
    log(session, e, "interview", rid, "answer", None, {"question": qid}, author)
    session.commit()
    return q


def interview_conflicts(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Rapprochements DÉTERMINISTES sur les champs structurés (même thème, valeurs différentes). Les textes libres ne
    sont jamais comparés : un rapprochement manuel s'enregistre comme contradiction (create_item)."""
    seen: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for iv in live(session, KnInterview, e):
        for q in iv.questions or []:
            for tk in q.get("theme_keys", []):
                for field in ("authorisations", "systems", "controls_declared"):
                    v = (q.get("structured") or {}).get(field)
                    if v:
                        seen.setdefault((tk, field), []).append(
                            {
                                "interview_id": iv.id,
                                "question_id": q["id"],
                                "by": q.get("answered_by"),
                                "value": v,
                            }
                        )
    out = []
    for (tk, field), rows in seen.items():
        vals = {
            str(sorted(map(str, r["value"])))
            if isinstance(r["value"], list)
            else str(r["value"]).strip().casefold()
            for r in rows
        }
        if len(vals) > 1:
            out.append(
                {
                    "theme_key": tk,
                    "field": field,
                    "statements": rows,
                    "note": "Déclarations structurées divergentes : à rapprocher manuellement ; le logiciel ne désigne pas la source exacte.",
                }
            )
    return out


# ---------------- observations ----------------

OB_F = [
    "title",
    "objective",
    "template_key",
    "observed_at",
    "place",
    "service",
    "observed_actor_ids",
    "auditor_id",
    "cycle_key",
    "process_id",
    "activity",
    "expected_practice",
    "declared_practice",
    "observed_practice",
    "documents_seen",
    "system_used",
    "controls_observed",
    "exceptions",
    "limits",
    "structured",
    "comparison",
    "comparison_note",
    "interview_question_ref",
    "theme_keys",
    "evidence_ids",
    "status",
]
STRUCT_KEYS = [
    "trigger",
    "inputs",
    "actor",
    "action",
    "document_produced",
    "recipient",
    "system",
    "validation",
    "control",
    "exception",
    "output",
]
OB_NOTE = "Une observation ponctuelle ne se généralise pas à l'ensemble des transactions."


def _ob_check(session: Session, e: AuditEngagement, f: dict[str, Any]) -> dict[str, Any]:
    out = dict(f)
    if "comparison" in out and out["comparison"] not in COMPARISONS:
        raise ValidationFailure("Résultat de comparaison inconnu.")
    if out.get("template_key") and out["template_key"] not in OBS_TEMPLATES:
        raise ValidationFailure("Modèle d'observation inconnu.")
    if "cycle_key" in out:
        out["cycle_key"] = cycle(out["cycle_key"])
    if "theme_keys" in out:
        out["theme_keys"] = themes(out["theme_keys"])
    bad = set(out.get("structured") or {}) - set(STRUCT_KEYS)
    if bad:
        raise ValidationFailure("Champ de description structurée inconnu : " + ", ".join(sorted(bad)) + ".")
    if "observed_actor_ids" in out:
        ids_ok(session, KnActor, clist(out["observed_actor_ids"]), e, "Acteur observé")
    if "evidence_ids" in out:
        ids_ok(session, KnEvidence, clist(out["evidence_ids"]), e, "Preuve")
    if out.get("process_id"):
        get(session, KnProcess, out["process_id"], e, "Processus")
    if out.get("auditor_id") and session.get(PlanAuditor, out["auditor_id"]) is None:
        raise ValidationFailure("Auditeur inconnu.")
    return out


def observation_templates() -> dict[str, Any]:
    return {
        "templates": OBS_TEMPLATES,
        "structured_fields": STRUCT_KEYS,
        "comparisons": COMPARISONS,
        "note": OB_NOTE,
    }


def observations(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [{"id": r.id, **snap(r, OB_F)} for r in live(session, KnObservation, e)]


def _check_divergence(f: dict[str, Any], r: KnObservation | None = None) -> None:
    comp = f.get("comparison", r.comparison if r else None)
    note = f.get("comparison_note", r.comparison_note if r else None)
    if comp == "divergence" and not (note or "").strip():
        raise ValidationFailure("Une divergence se documente (déclaration initiale, constat, explication).")


def create_observation(session: Session, e: AuditEngagement, author: str, **f: Any) -> KnObservation:
    open_(e)
    f = _ob_check(session, e, f)
    _check_divergence(f)
    f["title"] = cm.clean(f.get("title"), "Intitulé")
    if "status" not in f and str(f.get("observed_practice") or "").strip():
        f["status"] = "done"  # une pratique observée renseignée = observation réalisée (jamais « prévue »)
    return _new(session, e, KnObservation, "observation", author, f)


def update_observation(
    session: Session, e: AuditEngagement, rid: str, author: str, **f: Any
) -> KnObservation:
    open_(e)
    r = get(session, KnObservation, rid, e, "Observation")
    f = _ob_check(session, e, f)
    _check_divergence(f, r)
    old = {"comparison": r.comparison, "status": r.status}
    for k, v in f.items():
        setattr(r, k, coerce(KnObservation, k, v))
    log(
        session,
        e,
        "observation",
        rid,
        "update",
        old,
        {"comparison": r.comparison, "status": r.status},
        author,
    )
    session.commit()
    return r  # type: ignore[no-any-return]


def divergence_register(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    """Divergences conservées côte à côte : déclaration initiale, observation, documents, processus, point pour l'étape III."""
    return [
        {
            "observation_id": r.id,
            "title": r.title,
            "comparison": r.comparison,
            "declared": r.declared_practice,
            "observed": r.observed_practice,
            "documents_seen": r.documents_seen,
            "process_id": r.process_id,
            "note": r.comparison_note,
            "for_step3": "À examiner à l'étape III (non généralisable en l'état).",
            "scope_note": OB_NOTE,
        }
        for r in live(session, KnObservation, e)
        if r.comparison in {"divergence", "partial"}
    ]


# ---------------- procédures ----------------

PR_F = [
    "title",
    "code",
    "cycle_key",
    "process_id",
    "service",
    "owner_id",
    "objective",
    "version",
    "established_on",
    "updated_on",
    "effective_on",
    "manual_ref",
    "actor_ids",
    "status",
    "steps",
    "rules",
    "matrix",
    "history",
    "evidence_ids",
    "theme_keys",
]
STEP_KEYS = [
    "order",
    "activity",
    "actor_id",
    "action",
    "input_doc",
    "output_doc",
    "system",
    "approver",
    "control",
    "allowed_exception",
    "manual_ref",
]
PR_NOTE = "L'absence de manuel n'implique pas l'absence de contrôle. Les règles sont celles de l'entité auditée : aucun seuil ni fréquence n'est inventé ; la conformité des opérations aux délégations relève de l'étape III."


def _pr_check(
    session: Session, e: AuditEngagement, f: dict[str, Any], current_version: str | None = None
) -> dict[str, Any]:
    out = dict(f)
    if "status" in out and out["status"] not in PROC_STATUSES:
        raise ValidationFailure("Statut de procédure inconnu.")
    if "cycle_key" in out:
        out["cycle_key"] = cycle(out["cycle_key"])
    if "theme_keys" in out:
        out["theme_keys"] = themes(out["theme_keys"])
    if out.get("owner_id"):
        get(session, KnActor, out["owner_id"], e, "Responsable")
    if "actor_ids" in out:
        ids_ok(session, KnActor, clist(out["actor_ids"]), e, "Acteur")
    if "evidence_ids" in out:
        ids_ok(session, KnEvidence, clist(out["evidence_ids"]), e, "Preuve")
    if "steps" in out:
        steps = []
        for i, s in enumerate(clist(out["steps"]), start=1):
            if not str(s.get("activity", "")).strip():
                raise ValidationFailure("Chaque étape décrit une activité.")
            if s.get("actor_id"):
                get(session, KnActor, s["actor_id"], e, "Acteur d'étape")
            steps.append(
                {
                    **{k: s.get(k) for k in STEP_KEYS},
                    "order": s.get("order") or i,
                    "theme_keys": themes(s.get("theme_keys")),
                }
            )
        orders = [s["order"] for s in steps]
        if len(set(orders)) != len(orders):
            raise ValidationFailure("Ordres d'étapes en double.")
        out["steps"] = sorted(steps, key=lambda s: s["order"])
    if "rules" in out:
        from app.knowledge import structure as st

        out["rules"] = [
            st.normalise_rule(session, e, r, out.get("version") or current_version)
            for r in clist(out["rules"])
        ]
    for m in clist(out.get("matrix")):
        if m.get("outcome") not in {"match", "gap", "unknown"}:
            raise ValidationFailure("Ligne de matrice : issue « match », « gap » ou « unknown ».")
    return out


def procedures(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [
        {"id": r.id, **snap(r, PR_F), "status_label": PROC_STATUSES.get(r.status, r.status)}
        for r in live(session, KnProcedure, e)
    ]


def create_procedure(session: Session, e: AuditEngagement, author: str, **f: Any) -> KnProcedure:
    open_(e)
    f = _pr_check(session, e, f)
    f["title"] = cm.clean(f.get("title"), "Intitulé")
    return _new(
        session,
        e,
        KnProcedure,
        "procedure",
        author,
        f,
        {"title": f["title"], "status": f.get("status", "unknown")},
    )


def update_procedure(session: Session, e: AuditEngagement, rid: str, author: str, **f: Any) -> KnProcedure:
    """Un changement de version archive l'état précédent (gestion des versions de procédure)."""
    open_(e)
    r = get(session, KnProcedure, rid, e, "Procédure")
    f = _pr_check(session, e, f, r.version)
    if "version" in f and f["version"] != r.version:
        r.history = [
            *(r.history or []),
            {
                "version": r.version,
                "updated_on": str(r.updated_on) if r.updated_on else None,
                "steps": r.steps,
                "rules": r.rules,
                "archived_at": now().isoformat(),
                "by": author,
            },
        ]
    old = {"status": r.status, "version": r.version}
    for k, v in f.items():
        setattr(r, k, coerce(KnProcedure, k, v))
    log(session, e, "procedure", rid, "update", old, {"status": r.status, "version": r.version}, author)
    session.commit()
    return r  # type: ignore[no-any-return]


def matrix_gaps(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    return [
        {"procedure_id": p.id, "procedure": p.title, **m}
        for p in live(session, KnProcedure, e)
        for m in (p.matrix or [])
        if m.get("outcome") != "match"
    ]
