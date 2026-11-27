"""Gestion documentaire : dépôt, extraction, métadonnées confirmées, rattachements, justification."""

import hashlib
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError, PayloadTooLarge, ValidationFailure
from app.documents import extract as ex
from app.documents import matching as mt
from app.imports.service import get_org
from app.persistence.models import (
    AccountingEntry,
    AuditEngagement,
    AuditFinding,
    AuditMisstatement,
    AuditProcedure,
    AuditWorkpaper,
    Document,
    DocumentLink,
)
from app.versioning import service as versions

DOC_TYPES = {
    "purchase_invoice": "Facture d'achat",
    "sales_invoice": "Facture de vente",
    "credit_note": "Avoir",
    "bank_statement": "Relevé bancaire",
    "receipt": "Reçu / ticket",
    "contract": "Contrat",
    "payslip": "Bulletin de paie",
    "tax": "Déclaration fiscale ou sociale",
    "minutes": "Procès-verbal / décision",
    "confirmation": "Confirmation de tiers",
    "other": "Autre",
}
TARGETS = {
    "journal_entry": "Pièce comptable (écriture)",
    "audit_workpaper": "Feuille de travail",
    "audit_procedure": "Procédure d'audit",
    "audit_misstatement": "Anomalie relevée",
    "audit_finding": "Point d'audit",
}
AUDIT_MODELS: dict[str, Any] = {
    "audit_workpaper": AuditWorkpaper,
    "audit_procedure": AuditProcedure,
    "audit_misstatement": AuditMisstatement,
    "audit_finding": AuditFinding,
}


def _now() -> datetime:
    return datetime.now(UTC)


def _path(settings: Settings, rel: str) -> Path:
    base = settings.upload_dir.resolve()
    p = (settings.data_dir / rel).resolve()
    if not p.is_relative_to(base):  # anti path traversal
        raise ValidationFailure("Chemin de fichier invalide.")
    return p


def get_doc(session: Session, org_id: str, did: str) -> Document:
    get_org(session, org_id)
    d = session.get(Document, did)
    if d is None or d.organization_id != org_id:
        raise NotFoundError("Document introuvable.")
    return d


def run_extraction(settings: Settings, d: Document) -> None:
    content = _path(settings, d.stored_path).read_bytes()
    res = ex.extract_text(content, d.mime)
    text = res.pop("text")
    res["candidates"] = ex.candidates(text) if text else None
    res["text_chars"] = len(text)
    res["extracted_at"] = _now().isoformat()
    d.extraction = res
    d.text = text or None


def upload(
    session: Session,
    settings: Settings,
    org_id: str,
    filename: str,
    content: bytes,
    doc_type: str,
    uploaded_by: str,
) -> tuple[Document, bool]:
    """(document, doublon). Un fichier déjà déposé (même SHA-256) n'est pas stocké deux fois."""
    org = get_org(session, org_id)
    if org.status == "archived":
        raise ConflictError("Dossier archivé : dépôt refusé.")
    if not content:
        raise ValidationFailure("Fichier vide.")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise PayloadTooLarge(f"Fichier trop volumineux (maximum {settings.max_upload_mb} Mo).")
    kind = ex.sniff(content)
    if kind is None:
        raise ValidationFailure("Format non accepté : PDF, PNG, JPEG ou TIFF (contrôle du contenu réel).")
    if doc_type not in DOC_TYPES:
        raise ValidationFailure("Type de pièce inconnu.")
    if not uploaded_by.strip():
        raise ValidationFailure("Nom de la personne qui dépose obligatoire.")
    sha = hashlib.sha256(content).hexdigest()
    dup = session.scalar(select(Document).where(Document.organization_id == org_id, Document.sha256 == sha))
    if dup is not None:
        return dup, True
    mime, ext = kind
    rel = f"uploads/{org_id}/documents/{uuid.uuid4().hex}{ext}"  # nom généré, jamais celui fourni
    path = _path(settings, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    d = Document(
        organization_id=org_id,
        original_name=Path(filename).name[:255] or f"document{ext}",
        stored_path=rel,
        sha256=sha,
        size_bytes=len(content),
        mime=mime,
        doc_type=doc_type,
        uploaded_by=uploaded_by.strip(),
    )
    run_extraction(settings, d)
    session.add(d)
    session.commit()
    return d, False


def file_path(settings: Settings, d: Document) -> Path:
    p = _path(settings, d.stored_path)
    if not p.exists():
        raise NotFoundError("Fichier du document absent du stockage.")
    return p


def list_docs(
    session: Session,
    org_id: str,
    q: str | None,
    doc_type: str | None,
    linked: bool | None,
    include_archived: bool,
) -> list[Document]:
    get_org(session, org_id)
    stmt = select(Document).where(Document.organization_id == org_id)
    if not include_archived:
        stmt = stmt.where(Document.status == "active")
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Document.original_name.ilike(like),
                Document.third_party.ilike(like),
                Document.reference.ilike(like),
                Document.text.ilike(like),
                Document.notes.ilike(like),
            )
        )
    docs = list(session.scalars(stmt.order_by(Document.uploaded_at.desc())))
    if linked is not None:
        with_links = set(
            session.scalars(
                select(DocumentLink.document_id).where(
                    DocumentLink.organization_id == org_id, DocumentLink.removed_at.is_(None)
                )
            )
        )
        docs = [d for d in docs if (d.id in with_links) == linked]
    return docs


def confirm(session: Session, d: Document, fields: dict[str, Any], by: str) -> Document:
    if d.status != "active":
        raise ConflictError("Document archivé : métadonnées non modifiables.")
    if not by.strip():
        raise ValidationFailure("Nom de la personne qui confirme obligatoire.")
    if "doc_type" in fields and fields["doc_type"] not in DOC_TYPES:
        raise ValidationFailure("Type de pièce inconnu.")
    ht, vat, ttc = (fields.get(k, getattr(d, k)) for k in ("amount_ht", "amount_vat", "amount_ttc"))
    if ht is not None and vat is not None and ttc is not None and Decimal(ht) + Decimal(vat) != Decimal(ttc):
        raise ConflictError(f"HT {ht} + TVA {vat} ≠ TTC {ttc} : montants incohérents, à corriger.")
    for k, v in fields.items():
        setattr(d, k, v)
    d.confirmed_by, d.confirmed_at = by.strip(), _now()
    session.commit()
    return d


def archive(session: Session, d: Document, by: str) -> Document:
    if not by.strip():
        raise ValidationFailure("Nom obligatoire.")
    if active_links(session, d):
        raise ConflictError(
            "Document rattaché : détachez-le avant de l'archiver (aucune suppression physique)."
        )
    d.status, d.archived_by, d.archived_at = "archived", by.strip(), _now()
    session.commit()
    return d


# ---------- rattachements ----------


def active_links(session: Session, d: Document) -> list[DocumentLink]:
    return list(
        session.scalars(
            select(DocumentLink)
            .where(DocumentLink.document_id == d.id, DocumentLink.removed_at.is_(None))
            .order_by(DocumentLink.created_at)
        )
    )


def all_links(session: Session, d: Document) -> list[DocumentLink]:
    return list(
        session.scalars(
            select(DocumentLink).where(DocumentLink.document_id == d.id).order_by(DocumentLink.created_at)
        )
    )


def _engagement_open(session: Session, org_id: str, engagement_id: str) -> None:
    e = session.get(AuditEngagement, engagement_id)
    if e is None or e.organization_id != org_id:
        raise NotFoundError("Mission introuvable.")
    if e.status != "open":
        raise ConflictError("Mission clôturée : rattachement non modifiable.")


def check_target(session: Session, org_id: str, kind: str, target_id: str) -> str:
    """Vérifie que la cible existe dans CE dossier ; renvoie un libellé lisible."""
    if kind == "journal_entry":
        ids = versions.active_batch_ids(session, org_id)
        hit = session.scalar(
            select(AccountingEntry.id)
            .where(
                AccountingEntry.organization_id == org_id,
                AccountingEntry.entry_id == target_id,
                AccountingEntry.batch_id.in_(ids),
            )
            .limit(1)
        )
        if hit is None:
            raise NotFoundError(f"Pièce comptable {target_id} introuvable dans les données actives.")
        return f"Pièce {target_id}"
    model = AUDIT_MODELS.get(kind)
    if model is None:
        raise ValidationFailure("Type de cible inconnu.")
    obj = session.get(model, target_id)
    if obj is None:
        raise NotFoundError("Objet d'audit introuvable.")
    _engagement_open(session, org_id, obj.engagement_id)
    return str(getattr(obj, "title", None) or getattr(obj, "description", target_id))[:120]


def link(session: Session, d: Document, kind: str, target_id: str, by: str, note: str | None) -> DocumentLink:
    if d.status != "active":
        raise ConflictError("Document archivé : rattachement refusé.")
    if not by.strip():
        raise ValidationFailure("Nom obligatoire.")
    check_target(session, d.organization_id, kind, target_id)
    if any(lk.target_kind == kind and lk.target_id == target_id for lk in active_links(session, d)):
        raise ConflictError("Déjà rattaché à cette cible.")
    lk = DocumentLink(
        organization_id=d.organization_id,
        document_id=d.id,
        target_kind=kind,
        target_id=target_id,
        note=(note or "").strip() or None,
        created_by=by.strip(),
    )
    session.add(lk)
    session.commit()
    return lk


def unlink(session: Session, d: Document, lid: str, by: str) -> DocumentLink:
    lk = session.get(DocumentLink, lid)
    if lk is None or lk.document_id != d.id or lk.removed_at is not None:
        raise NotFoundError("Rattachement introuvable.")
    if not by.strip():
        raise ValidationFailure("Nom obligatoire.")
    model = AUDIT_MODELS.get(lk.target_kind)
    if model is not None:
        obj = session.get(model, lk.target_id)
        if obj is not None:
            _engagement_open(session, d.organization_id, obj.engagement_id)
    lk.removed_by, lk.removed_at = by.strip(), _now()
    session.commit()
    return lk


def docs_for(session: Session, org_id: str, kind: str, target_id: str) -> list[tuple[DocumentLink, Document]]:
    rows = session.execute(
        select(DocumentLink, Document)
        .join(Document, Document.id == DocumentLink.document_id)
        .where(
            DocumentLink.organization_id == org_id,
            DocumentLink.target_kind == kind,
            DocumentLink.target_id == target_id,
            DocumentLink.removed_at.is_(None),
        )
        .order_by(DocumentLink.created_at)
    )
    return [(lk, d) for lk, d in rows]


def linked_entry_ids(session: Session, org_id: str) -> set[str]:
    return set(
        session.scalars(
            select(DocumentLink.target_id)
            .join(Document, Document.id == DocumentLink.document_id)
            .where(
                DocumentLink.organization_id == org_id,
                DocumentLink.target_kind == "journal_entry",
                DocumentLink.removed_at.is_(None),
                Document.status == "active",
            )
        )
    )


# ---------- pièces, rapprochement, justification ----------


def pieces(
    session: Session,
    org_id: str,
    date_from: date | None = None,
    date_to: date | None = None,
    currency: str | None = None,
) -> dict[str, mt.Piece]:
    ids = versions.active_batch_ids(session, org_id)
    stmt = select(
        AccountingEntry.entry_id,
        AccountingEntry.entry_date,
        AccountingEntry.account_code,
        AccountingEntry.debit,
        AccountingEntry.credit,
        AccountingEntry.description,
        AccountingEntry.journal_code,
    ).where(AccountingEntry.organization_id == org_id, AccountingEntry.batch_id.in_(ids))
    if date_from:
        stmt = stmt.where(AccountingEntry.entry_date >= date_from)
    if date_to:
        stmt = stmt.where(AccountingEntry.entry_date <= date_to)
    if currency:
        stmt = stmt.where(AccountingEntry.currency == currency)
    return mt.build_pieces([(r[0], r[1], r[2], r[3], r[4], r[5], r[6]) for r in session.execute(stmt)])


def suggestions(session: Session, d: Document, window_days: int) -> dict[str, Any]:
    cand = (d.extraction or {}).get("candidates") or {}
    amount = d.amount_ttc
    basis = "métadonnées confirmées" if d.confirmed_by else "propositions d'extraction (non confirmées)"
    if amount is None and (cand.get("totals") or {}).get("ttc"):
        amount = Decimal(cand["totals"]["ttc"]["value"])
    doc_date = d.doc_date
    if doc_date is None and cand.get("dates"):
        doc_date = date.fromisoformat(cand["dates"][0]["value"])
    refs = [d.reference] if d.reference else list(cand.get("references") or [])
    linked = {lk.target_id for lk in active_links(session, d) if lk.target_kind == "journal_entry"}
    items = mt.suggest(pieces(session, d.organization_id), amount, doc_date, refs, window_days, linked)
    return {
        "amount": None if amount is None else str(amount),
        "date": None if doc_date is None else doc_date.isoformat(),
        "references": refs,
        "basis": basis,
        "window_days": window_days,
        "items": items,
        "note": "Propositions de rapprochement : aucun rattachement n'est fait sans votre validation.",
    }


def justification(
    session: Session,
    org_id: str,
    threshold: Decimal,
    date_from: date | None,
    date_to: date | None,
    currency: str | None,
) -> dict[str, Any]:
    p = pieces(session, org_id, date_from, date_to, currency)
    return mt.coverage(p, linked_entry_ids(session, org_id), threshold)
