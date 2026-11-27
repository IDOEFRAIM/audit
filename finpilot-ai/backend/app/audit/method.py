"""Démarche d'audit en 7 étapes : planification, prise de connaissance, évaluation du contrôle interne,
tests d'audit, analyse des constats, rapport, suivi des recommandations.

Les trois étapes ajoutées ici (connaissance, contrôle interne, suivi) sont SAISIES par l'auditeur : l'outil
n'en tire aucune conclusion et n'invente aucun contenu. Il ne compte que ce qui est renseigné.
"""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.audit import work
from app.core.errors import ConflictError, NotFoundError
from app.persistence.models import AuditControl, AuditEngagement, AuditFollowup

PHASES = [
    (1, "Planification", "Seuils, cycles, périodes."),
    (2, "Prise de connaissance", "Activité, organisation, environnement, systèmes."),
    (3, "Évaluation du contrôle interne", "Risques, contrôles, conception et fonctionnement."),
    (4, "Tests d'audit", "Feuilles maîtresses, programme, tests, échantillons."),
    (5, "Analyse des constats", "Anomalies relevées et points d'audit."),
    (6, "Rapport d'audit", "Synthèse, conclusion et dossier PDF."),
    (7, "Suivi des recommandations", "Mise en œuvre des points d'audit après le rapport."),
]
KNOWLEDGE_SECTIONS = [
    ("activity", "Activité de l'entité", "Opérations, produits ou services, clients, fournisseurs."),
    ("organisation", "Organisation et gouvernance", "Structure, dirigeants, responsabilités comptables."),
    ("environment", "Environnement et secteur", "Cadre réglementaire, secteur, conjoncture, financement."),
    ("systems", "Systèmes et processus comptables", "Logiciels, flux d'information, clôtures."),
    ("related_parties", "Parties liées", "Relations et opérations avec des parties liées connues."),
    ("prior_audit", "Travaux antérieurs", "Conclusions et recommandations des exercices précédents."),
    ("risks", "Risques identifiés à ce stade", "Risques relevés ici, à traiter dans le programme."),
]
SECTION_KEYS = {k for k, _, _ in KNOWLEDGE_SECTIONS}
RISK_LEVELS = {"high": "Élevé", "medium": "Moyen", "low": "Faible", "not_assessed": "Non évalué"}
DESIGN = {"effective": "Bien conçu", "deficient": "Défaillant", "not_assessed": "Non évalué"}
OPERATING = {"effective": "Fonctionne", "deficient": "Ne fonctionne pas", "not_tested": "Non testé"}
FOLLOWUP_STATUS = {
    "planned": "Action planifiée",
    "in_progress": "En cours",
    "implemented": "Mise en œuvre",
    "partly": "Partiellement mise en œuvre",
    "not_implemented": "Non mise en œuvre",
    "abandoned": "Abandonnée",
}
FINAL_STATUS = {"implemented", "abandoned"}
NOTE = (
    "Ces sections sont rédigées et appréciées par l'auditeur. L'outil les conserve et les compte ; il ne les "
    "interprète pas et n'en déduit aucune assurance sur le contrôle interne."
)


# ---------- prise de connaissance ----------


def knowledge(e: AuditEngagement) -> list[dict[str, Any]]:
    data = e.knowledge or {}
    out = []
    for key, label, hint in KNOWLEDGE_SECTIONS:
        v = data.get(key) or {}
        out.append({"key": key, "label": label, "hint": hint, "text": v.get("text", ""),
                    "by": v.get("by"), "at": v.get("at")})
    return out


def set_knowledge(e: AuditEngagement, key: str, text: str, by: str) -> None:
    svc.ensure_open(e)
    if key not in SECTION_KEYS:
        raise NotFoundError("Section inconnue.")
    data = dict(e.knowledge or {})
    if text.strip():
        data[key] = {"text": text.strip(), "by": by.strip(), "at": datetime.now(UTC).isoformat()}
    else:
        data.pop(key, None)
    e.knowledge = data  # réaffectation : le JSON ne détecte pas la mutation en place


# ---------- contrôle interne ----------


def controls(session: Session, e: AuditEngagement) -> list[AuditControl]:
    return list(
        session.scalars(
            select(AuditControl).where(AuditControl.engagement_id == e.id).order_by(AuditControl.created_at)
        )
    )


def get_control(session: Session, e: AuditEngagement, cid: str) -> AuditControl:
    c = session.get(AuditControl, cid)
    if c is None or c.engagement_id != e.id:
        raise NotFoundError("Contrôle introuvable.")
    return c


def controls_summary(rows: list[AuditControl]) -> dict[str, Any]:
    return {
        "total": len(rows),
        "design_assessed": sum(1 for c in rows if c.design != "not_assessed"),
        "design_deficient": sum(1 for c in rows if c.design == "deficient"),
        "operating_tested": sum(1 for c in rows if c.operating != "not_tested"),
        "operating_deficient": sum(1 for c in rows if c.operating == "deficient"),
        "high_risk": sum(1 for c in rows if c.risk_level == "high"),
        "without_procedure": sum(1 for c in rows if c.procedure_id is None),
    }


# ---------- suivi des recommandations ----------


def followups(session: Session, e: AuditEngagement) -> list[AuditFollowup]:
    return list(
        session.scalars(
            select(AuditFollowup)
            .where(AuditFollowup.engagement_id == e.id)
            .order_by(AuditFollowup.created_at, AuditFollowup.id)
        )
    )


def add_followup(
    session: Session, e: AuditEngagement, fid: str, status: str, owner: str | None, due: date | None,
    note: str | None, by: str,
) -> AuditFollowup:
    """Ajout au journal de suivi. Autorisé après la clôture : le suivi a lieu après le rapport."""
    if status not in FOLLOWUP_STATUS:
        raise ConflictError("Statut de suivi inconnu.")
    f = work.get_finding(session, e, fid)
    if f.status == "open":
        raise ConflictError("Le point d'audit n'a pas encore été communiqué : il ne peut pas être suivi.")
    row = AuditFollowup(engagement_id=e.id, finding_id=f.id, status=status, owner=owner or None,
                        due_date=due, note=note or None, created_by=by.strip())
    session.add(row)
    return row


def tracking(session: Session, e: AuditEngagement, today: date | None = None) -> list[dict[str, Any]]:
    """Une ligne par point d'audit communiqué ou clos, avec son suivi courant (dernière entrée du journal)."""
    today = today or datetime.now(UTC).date()
    log: dict[str, list[AuditFollowup]] = {}
    for fu in followups(session, e):
        log.setdefault(fu.finding_id, []).append(fu)
    out = []
    for f in work.findings(session, e):
        if f.status == "open":
            continue
        entries = log.get(f.id, [])
        last = entries[-1] if entries else None
        due = next((x.due_date for x in reversed(entries) if x.due_date), None)
        overdue = bool(due and due < today and (last is None or last.status not in FINAL_STATUS))
        out.append({
            "finding_id": f.id, "title": f.title, "risk": f.risk, "recommendation": f.recommendation,
            "management_response": f.management_response,
            "status": last.status if last else None,
            "owner": next((x.owner for x in reversed(entries) if x.owner), None),
            "due_date": due.isoformat() if due else None,
            "overdue": overdue,
            "history": [{"id": x.id, "status": x.status, "owner": x.owner, "note": x.note,
                         "due_date": x.due_date.isoformat() if x.due_date else None,
                         "by": x.created_by, "at": x.created_at.isoformat()} for x in entries],
        })
    return out


# ---------- vue d'ensemble des 7 étapes ----------


def _state(done: int, total: int) -> str:
    if total == 0 or done == 0:
        return "not_started"
    return "done" if done >= total else "in_progress"


def phases(session: Session, e: AuditEngagement, today: date | None = None) -> list[dict[str, Any]]:
    """Avancement factuel de chaque étape (comptages de ce qui est saisi, sans jugement sur la qualité)."""
    procs = work.procedures(session, e)
    proc_done = sum(1 for p in procs if p.status in {"done", "not_applicable"})
    kn = [s for s in knowledge(e) if s["text"]]
    cs = controls_summary(controls(session, e))
    fnds = work.findings(session, e)
    msts = work.misstatements(session, e)
    track = tracking(session, e, today)
    followed = sum(1 for t in track if t["status"] is not None)
    n_sec = len(KNOWLEDGE_SECTIONS)
    closed = e.status == "closed"
    planned = bool(e.planning and e.planning.get("materiality"))
    detail: dict[int, tuple[str, str]] = {
        1: ("done" if planned else "not_started", "Seuils planifiés" if planned else "Seuils non planifiés"),
        2: (_state(len(kn), n_sec), f"{len(kn)}/{n_sec} sections rédigées"),
        3: (
            _state(cs["design_assessed"], cs["total"]),
            f"{cs['total']} contrôle(s), {cs['design_assessed']} apprécié(s) en conception",
        ),
        4: (_state(proc_done, len(procs)), f"{proc_done}/{len(procs)} procédures terminées"),
        5: (
            "in_progress" if (fnds or msts) else "not_started",
            f"{len(msts)} anomalie(s), {len(fnds)} point(s) d'audit",
        ),
        6: ("done" if closed else "not_started", "Mission clôturée" if closed else "Mission ouverte"),
        7: (_state(followed, len(track)), f"{followed}/{len(track)} point(s) suivi(s)"),
    }
    return [
        {"number": n, "label": label, "hint": hint, "state": detail[n][0], "detail": detail[n][1]}
        for n, label, hint in PHASES
    ]
