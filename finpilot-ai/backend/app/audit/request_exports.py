"""Exports éditables des demandes : lettres de circularisation (.docx), liste PBC (.docx, .xlsx)."""

import io
from decimal import Decimal
from typing import Any

import openpyxl
from sqlalchemy.orm import Session

from app.audit import requests as rq
from app.audit.docx_min import P, PageBreak, Table, build_docx
from app.audit.planning import DEFAULT_CYCLES
from app.core.errors import ConflictError
from app.imports.service import get_org
from app.persistence.models import AuditEngagement


def cycle_label(key: str | None) -> str:
    if not key:
        return "Général"
    return next((c["label"] for c in DEFAULT_CYCLES if c["key"] == key), key)


def fmt(v: str) -> str:
    return f"{abs(Decimal(v)):,.2f}".replace(",", " ").replace(".", ",")


def letters_docx(
    session: Session, org_id: str, e: AuditEngagement, ids: list[str] | None
) -> tuple[bytes, int]:
    org = get_org(session, org_id)
    entity = org.company_name or org.name
    items = [
        i
        for i in rq.listing(session, org_id, e)["items"]
        if i["kind"] == "confirmation" and (ids is None or i["id"] in ids)
    ]
    if not items:
        raise ConflictError("Aucune confirmation à imprimer.")
    end = e.date_to.strftime("%d/%m/%Y")
    blocks: list[P | PageBreak | Table] = []
    for n, i in enumerate(items):
        if n:
            blocks.append(PageBreak())
        blocks += [
            P("[En-tête de l'auditeur ou du cabinet]", size=20),
            P("[Lieu], le [date d'envoi]", align="right"),
            P(f"À l'attention de : {i['counterparty']}", bold=True),
            P(f"Objet : confirmation de solde au {end}", bold=True, space_after=240),
            P(
                f"Dans le cadre de l'audit des comptes de {entity} pour la période du "
                f"{e.date_from.strftime('%d/%m/%Y')} au {end}, nous vous prions de bien vouloir confirmer "
                "directement à notre attention le solde de votre compte tel qu'il figure dans vos livres à "
                "cette date."
            ),
        ]
        if i["book_balance"] is not None:
            sens = "débiteur" if Decimal(i["book_balance"]) >= 0 else "créditeur"
            ref = f" (compte {i['account']})" if i["account"] else ""
            blocks.append(
                P(
                    f"D'après les livres de {entity}{ref}, ce solde s'élève à {fmt(i['book_balance'])} "
                    f"{e.currency}, solde {sens} chez {entity}."
                )
            )
        blocks += [
            P(
                "Cette demande n'est pas une demande de paiement. Merci de répondre directement à "
                "l'adresse de l'auditeur ci-dessous, sans passer par la direction de l'entité.",
                space_after=240,
            ),
            P("RÉPONSE DU TIERS", bold=True),
            P("☐ Ce solde est exact."),
            P(f"☐ Ce solde est inexact : notre solde au {end} est de ________________ {e.currency}."),
            P("Détail des différences : ______________________________________________"),
            P("Nom, fonction, date, signature et cachet : ______________________________", space_after=240),
            P("[Adresse de réponse de l'auditeur]", size=20),
            P("Modèle généré par FinPilot AI : à relire et adapter avant envoi.", size=16),
        ]
    return build_docx(blocks), len(items)


def _pbc_items(session: Session, org_id: str, e: AuditEngagement) -> list[dict[str, Any]]:
    items = [i for i in rq.listing(session, org_id, e)["items"] if i["kind"] == "pbc"]
    if not items:
        raise ConflictError("Aucune demande de pièces à exporter.")
    return items


def pbc_docx(session: Session, org_id: str, e: AuditEngagement) -> bytes:
    rows = [
        [cycle_label(i["cycle"]), i["title"], rq.STATUSES[i["status"]], i["due_date"] or "", i["note"] or ""]
        for i in _pbc_items(session, org_id, e)
    ]
    period = f"{e.date_from.strftime('%d/%m/%Y')} au {e.date_to.strftime('%d/%m/%Y')}"
    return build_docx(
        [
            P("Liste des documents à préparer (PBC)", bold=True, size=30),
            P(f"{e.title} — période du {period}"),
            Table(
                ["Cycle", "Pièce demandée", "Statut", "Échéance", "Commentaire"],
                rows,
                [1500, 4200, 1300, 1100, 1900],
            ),
            P("Modèle généré par FinPilot AI : à adapter avant envoi au client.", size=16),
        ]
    )


def pbc_xlsx(session: Session, org_id: str, e: AuditEngagement) -> bytes:
    items = _pbc_items(session, org_id, e)
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "PBC"
    ws.append(["Cycle", "Pièce demandée", "Statut", "Échéance", "Commentaire", "Reçue le (à saisir)"])
    for i in items:
        ws.append(
            [
                cycle_label(i["cycle"]),
                i["title"],
                rq.STATUSES[i["status"]],
                i["due_date"] or "",
                i["note"] or "",
                "",
            ]
        )
    for col, w in zip("ABCDEF", (24, 70, 22, 12, 40, 18), strict=True):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
