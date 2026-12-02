"""Demandes de pièces au client (PBC) et circularisation (confirmations directes de tiers).

Déterministe, sans LLM. Prudence :
- le solde comptable d'une confirmation est SAISI (aucune balance auxiliaire n'est importée) ;
- l'écart déclaré − comptable est un calcul Decimal ; un écart reste « à expliquer » tant qu'une personne
  nommée ne l'a pas expliqué avec un commentaire ;
- le taux de couverture est calculé sur les soldes de la balance retenue, ou déclaré non calculable.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import service as svc
from app.audit import work
from app.core.errors import ConflictError, NotFoundError
from app.persistence.models import AuditEngagement, AuditRequest, AuditRequestEvent

STATUSES = {
    "requested": "Demandée",
    "sent": "Envoyée",
    "reminded": "Relancée",
    "received": "Réponse reçue",
    "explained": "Écart expliqué",
    "no_reply": "Sans réponse (procédures alternatives)",
    "not_applicable": "Sans objet",
}
NOTE_REQUIRED = {"explained", "no_reply", "not_applicable"}
KINDS = {"pbc": "Pièce demandée au client", "confirmation": "Confirmation directe d'un tiers"}
# Groupes de comptes pour le taux de couverture (préfixes de travail, à adapter par l'auditeur).
GROUPS = {"41": "Clients", "40": "Fournisseurs", "52": "Banques"}
REPLIED = {"received", "explained"}

# Modèle générique de liste PBC (à adapter par l'auditeur ; pas un référentiel normatif).
PBC_TEMPLATE: list[tuple[str | None, str]] = [
    (None, "Balance générale et journal de l'exercice, au format exporté du logiciel comptable"),
    (None, "Organigramme, liste des signataires et délégations de pouvoir"),
    (None, "Procès-verbaux des organes de gouvernance et comptes rendus de l'exercice"),
    ("treasury", "Relevés bancaires de tous les comptes aux dates d'ouverture et de clôture"),
    ("treasury", "États de rapprochement bancaire de clôture, signés"),
    ("treasury", "Liste des comptes bancaires, caisses et pouvoirs de signature"),
    ("purchases", "Liste des fournisseurs avec soldes (balance auxiliaire) à la clôture"),
    ("purchases", "Contrats, bons de commande et factures des principaux achats de l'exercice"),
    ("sales", "Liste des clients avec soldes (balance auxiliaire âgée) à la clôture"),
    ("sales", "Contrats, factures et justificatifs d'encaissement des principales ventes"),
    ("fixed_assets", "Registre des immobilisations et tableau d'amortissement"),
    ("fixed_assets", "Factures d'acquisition et de cession de l'exercice"),
    ("inventory", "États d'inventaire physique à la clôture et valorisation des stocks"),
    ("payroll", "Livre de paie, bulletins et déclarations sociales de l'exercice"),
    ("taxes", "Déclarations fiscales de l'exercice et justificatifs de paiement"),
    ("debt", "Tableaux d'amortissement des emprunts et contrats de financement"),
    ("equity", "Statuts à jour et justificatifs des mouvements de capital"),
    (None, "Justificatifs des écritures manuelles de fin d'exercice"),
    (None, "Liste des litiges, engagements hors bilan et parties liées"),
]


def get_request(session: Session, e: AuditEngagement, rid: str) -> AuditRequest:
    r = session.get(AuditRequest, rid)
    if r is None or r.engagement_id != e.id:
        raise NotFoundError("Demande introuvable.")
    return r


def _events(session: Session, rid: str) -> list[AuditRequestEvent]:
    return list(
        session.scalars(
            select(AuditRequestEvent)
            .where(AuditRequestEvent.request_id == rid)
            .order_by(AuditRequestEvent.created_at, AuditRequestEvent.id)
        )
    )


def create_request(
    session: Session,
    e: AuditEngagement,
    *,
    kind: str,
    title: str,
    cycle: str | None,
    counterparty: str | None,
    account: str | None,
    book_balance: Decimal | None,
    due_date: date | None,
    note: str | None,
    author: str,
) -> AuditRequest:
    svc.ensure_open(e)
    if kind not in KINDS:
        raise ConflictError("Type de demande inconnu.")
    if not author.strip() or not title.strip():
        raise ConflictError("L'auteur et l'intitulé sont obligatoires.")
    if kind == "confirmation" and not (counterparty or "").strip():
        raise ConflictError("Une confirmation nomme le tiers à circulariser.")
    r = AuditRequest(
        engagement_id=e.id,
        kind=kind,
        cycle=cycle or None,
        title=title.strip(),
        counterparty=(counterparty or "").strip() or None,
        account=(account or "").strip() or None,
        book_balance=book_balance if kind == "confirmation" else None,
        due_date=due_date,
        note=(note or "").strip() or None,
        created_by=author.strip(),
    )
    session.add(r)
    session.flush()
    session.add(AuditRequestEvent(request_id=r.id, status="requested", created_by=author.strip()))
    session.commit()
    return r


def seed_pbc(session: Session, e: AuditEngagement, author: str) -> int:
    """Crée les lignes du modèle générique absentes (même cycle et intitulé) ; ne modifie ni n'efface rien."""
    svc.ensure_open(e)
    if not author.strip():
        raise ConflictError("L'auteur est obligatoire.")
    have = {
        (r.cycle, r.title)
        for r in session.scalars(
            select(AuditRequest).where(AuditRequest.engagement_id == e.id, AuditRequest.kind == "pbc")
        )
    }
    added = 0
    for cycle, title in PBC_TEMPLATE:
        if (cycle, title) in have:
            continue
        r = AuditRequest(engagement_id=e.id, kind="pbc", cycle=cycle, title=title, created_by=author.strip())
        session.add(r)
        session.flush()
        session.add(AuditRequestEvent(request_id=r.id, status="requested", created_by=author.strip()))
        added += 1
    session.commit()
    return added


def set_status(
    session: Session,
    e: AuditEngagement,
    r: AuditRequest,
    *,
    status: str,
    note: str | None,
    declared_balance: Decimal | None,
    author: str,
) -> AuditRequestEvent:
    svc.ensure_open(e)
    if status not in STATUSES:
        raise ConflictError("Statut inconnu.")
    if not author.strip():
        raise ConflictError("Le nom de la personne qui enregistre est obligatoire.")
    if status in NOTE_REQUIRED and not (note or "").strip():
        raise ConflictError("Un commentaire est obligatoire pour ce statut.")
    evs = _events(session, r.id)
    state = _state(r, evs)
    if status == "explained" and (state["diff"] is None or state["diff"] == "0.0000"):
        raise ConflictError("Il n'y a pas d'écart à expliquer pour cette demande.")
    if declared_balance is not None and r.kind != "confirmation":
        raise ConflictError("Un solde confirmé ne concerne que les confirmations de tiers.")
    if status == "received" and r.kind == "confirmation" and declared_balance is None:
        raise ConflictError("Saisissez le solde indiqué par le tiers dans sa réponse.")
    ev = AuditRequestEvent(
        request_id=r.id,
        status=status,
        declared_balance=declared_balance,
        note=(note or "").strip() or None,
        created_by=author.strip(),
    )
    session.add(ev)
    session.commit()
    return ev


def _state(r: AuditRequest, evs: list[AuditRequestEvent]) -> dict[str, Any]:
    last = evs[-1] if evs else None
    declared = next((x.declared_balance for x in reversed(evs) if x.declared_balance is not None), None)
    diff = None
    if r.kind == "confirmation" and declared is not None and r.book_balance is not None:
        diff = declared - r.book_balance
    return {
        "status": last.status if last else "requested",
        "declared_balance": None if declared is None else str(declared),
        "diff": None if diff is None else str(diff),
    }


def _out(r: AuditRequest, evs: list[AuditRequestEvent], today: date) -> dict[str, Any]:
    st = _state(r, evs)
    needs = st["diff"] is not None and Decimal(st["diff"]) != 0 and st["status"] != "explained"
    return {
        "id": r.id,
        "kind": r.kind,
        "cycle": r.cycle,
        "title": r.title,
        "counterparty": r.counterparty,
        "account": r.account,
        "book_balance": None if r.book_balance is None else str(r.book_balance),
        "due_date": r.due_date.isoformat() if r.due_date else None,
        "overdue": bool(
            r.due_date and r.due_date < today and st["status"] not in REPLIED | {"not_applicable", "no_reply"}
        ),
        "note": r.note,
        "created_by": r.created_by,
        "status": st["status"],
        "declared_balance": st["declared_balance"],
        "difference": st["diff"],
        "needs_explanation": needs,
        "history": [
            {
                "status": x.status,
                "note": x.note,
                "declared_balance": None if x.declared_balance is None else str(x.declared_balance),
                "by": x.created_by,
                "at": x.created_at.isoformat(),
            }
            for x in evs
        ],
    }


def listing(session: Session, org_id: str, e: AuditEngagement, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    reqs = list(
        session.scalars(
            select(AuditRequest)
            .where(AuditRequest.engagement_id == e.id)
            .order_by(AuditRequest.created_at, AuditRequest.id)
        )
    )
    items = [_out(r, _events(session, r.id), today) for r in reqs]
    pbc = [i for i in items if i["kind"] == "pbc"]
    conf = [i for i in items if i["kind"] == "confirmation"]
    done = {"received", "explained", "not_applicable"}
    return {
        "items": items,
        "statuses": STATUSES,
        "pbc_summary": {
            "total": len(pbc),
            "received": sum(1 for i in pbc if i["status"] in done),
            "overdue": sum(1 for i in pbc if i["overdue"]),
        },
        "confirmation_summary": {
            "total": len(conf),
            "replied": sum(1 for i in conf if i["status"] in REPLIED),
            "no_reply": sum(1 for i in conf if i["status"] == "no_reply"),
            "to_explain": sum(1 for i in conf if i["needs_explanation"]),
        },
        "coverage": coverage(session, org_id, e, conf),
        "limits": (
            "Le solde comptable de chaque tiers est saisi d'après la balance auxiliaire : l'outil "
            "n'importe pas "
            "les comptes de tiers détaillés. Le taux de couverture compare ces soldes saisis au total des "
            "soldes absolus des comptes de la balance retenue (même préfixe) ; il n'est pas une assurance. "
            "Les lettres sont des modèles à relire et à adapter ; l'envoi et la réception se font "
            "hors de l'outil."
        ),
    }


def coverage(
    session: Session, org_id: str, e: AuditEngagement, conf: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    n, _ = work.chosen_periods(session, org_id, e)
    bal, why = (
        work._balance(session, org_id, e, n) if n else (None, "Aucune balance N retenue (planification).")
    )
    out = []
    for prefix, label in GROUPS.items():
        mine = [c for c in conf if (c["account"] or "").startswith(prefix) and c["book_balance"] is not None]
        selected = sum((abs(Decimal(c["book_balance"])) for c in mine), Decimal(0))
        replied = sum((abs(Decimal(c["book_balance"])) for c in mine if c["status"] in REPLIED), Decimal(0))
        pop: Decimal | None = None
        if bal is not None:
            pop = sum((abs(b.closing) for a, b in bal.items() if a.startswith(prefix)), Decimal(0))
        row: dict[str, Any] = {
            "prefix": prefix,
            "label": label,
            "requests": len(mine),
            "selected": str(selected),
            "replied": str(replied),
            "population": None if pop is None else str(pop),
            "selected_pct": None,
            "replied_pct": None,
            "reason": None,
        }
        if pop is None:
            row["reason"] = why
        elif pop == 0:
            row["reason"] = "Aucun solde sur ces comptes dans la balance retenue."
        else:
            row["selected_pct"] = str((selected / pop * 100).quantize(Decimal("0.1")))
            row["replied_pct"] = str((replied / pop * 100).quantize(Decimal("0.1")))
        out.append(row)
    return out
