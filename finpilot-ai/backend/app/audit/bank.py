"""Rapprochement bancaire : relevé importé (CSV/XLSX) croisé avec le compte de banque du journal.

Déterministe, sans LLM. Règles de prudence :
- un appariement automatique n'est qu'une PROPOSITION ; seule la décision d'une personne nommée compte ;
- un élément non pointé et non expliqué reste un écart non expliqué (jamais ramené à zéro) ;
- les soldes du relevé sont saisis d'après le relevé, la complétude de l'import est contrôlée, pas supposée.
"""

import hashlib
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import bank_groups
from app.audit import service as svc
from app.core.errors import ConflictError, NotFoundError, ValidationFailure
from app.core.money import to_money
from app.imports.parsing import parse_amount, parse_date
from app.imports.reader import read_table
from app.persistence.models import (
    AuditBankGroupItem,
    AuditBankLine,
    AuditBankMatch,
    AuditBankStatement,
    AuditEngagement,
    DataVersion,
)

MAX_LINES = 5000
DEFAULT_TOLERANCE_DAYS = 5

# Catégories d'explication : (côté, libellé). « book » = écriture du journal sans ligne de relevé ;
# « bank » = ligne de relevé sans écriture.
CATEGORIES: dict[str, tuple[str, str]] = {
    "outstanding_payment": (
        "book",
        "Paiement comptabilisé non encore débité par la banque (chèque en circulation)",
    ),
    "deposit_in_transit": (
        "book",
        "Encaissement comptabilisé non encore crédité par la banque (remise en transit)",
    ),
    "book_error": ("book", "Erreur de comptabilisation à corriger"),
    "other_book": ("book", "Autre (commentaire obligatoire)"),
    "bank_fees": ("bank", "Frais ou commissions bancaires non comptabilisés"),
    "unrecorded_receipt": ("bank", "Encaissement non comptabilisé"),
    "unrecorded_payment": ("bank", "Paiement non comptabilisé"),
    "prior_period": ("bank", "Lié à une écriture hors de la période de la mission"),
    "bank_error": ("bank", "Erreur de la banque à signaler"),
    "other_bank": ("bank", "Autre (commentaire obligatoire)"),
}
NOTE_REQUIRED = {
    "book_error",
    "other_book",
    "unrecorded_receipt",
    "unrecorded_payment",
    "bank_error",
    "other_bank",
}
FEES_HINT = re.compile(r"\b(frais|commission|agios?|tenue de compte|cotisation|timbre)\b", re.IGNORECASE)

LIMITS = (
    "Rapprochement des mouvements du relevé avec les écritures du compte dans la période du relevé. "
    "Les opérations ouvertes à l'ouverture (chèques émis avant la période, etc.) apparaissent comme lignes à "
    "expliquer. Le pointage proposé repose sur le montant exact et la proximité des dates ; "
    "il ne prouve rien "
    "tant qu'une personne ne l'a pas confirmé. Les lots (une ligne du relevé pour plusieurs écritures, ou "
    "l'inverse) sont proposés par une recherche bornée (±7 jours, même premier mot de libellé, 20 candidats "
    "et 8 éléments au plus) : l'absence de proposition ne prouve pas qu'il n'existe pas de lot. "
    "Ceci n'est pas une confirmation bancaire."
)
MAX_MANUAL_GROUP = 200


def _norm(h: str) -> str:
    s = unicodedata.normalize("NFKD", h).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


_DATE_KEYS = ("date operation", "date", "date comptable", "date op")
_LABEL_KEYS = ("libelle", "description", "designation", "operation", "details", "intitule", "label", "motif")
_DEBIT_KEYS = ("debit", "retrait", "sortie", "debits")
_CREDIT_KEYS = ("credit", "versement", "entree", "credits")
_AMOUNT_KEYS = ("montant", "amount", "montant net")


def _find(cols: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for k in keys:
        if k in cols:
            return cols[k]
    return None


@dataclass
class ParsedLine:
    line_no: int
    op_date: date
    label: str | None
    amount: Decimal  # + = encaissement (débit du compte de banque)


def parse_statement(
    content: bytes, filename: str, period_from: date, period_to: date, credit_is_inflow: bool
) -> list[ParsedLine]:
    ext = Path(filename).suffix.lower()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / f"releve{ext}"
        p.write_bytes(content)
        table = read_table(p, ext, MAX_LINES)
    cols = {_norm(c): c for c in table.columns}
    c_date, c_label = _find(cols, _DATE_KEYS), _find(cols, _LABEL_KEYS)
    c_deb, c_cre, c_amt = _find(cols, _DEBIT_KEYS), _find(cols, _CREDIT_KEYS), _find(cols, _AMOUNT_KEYS)
    if c_date is None or not ((c_deb and c_cre) or c_amt):
        raise ValidationFailure(
            "Colonnes du relevé non reconnues : il faut une colonne Date et soit Débit et Crédit, "
            "soit Montant "
            f"(colonnes trouvées : {table.columns})."
        )
    out: list[ParsedLine] = []
    errors: list[str] = []
    for n, row in table.rows:
        try:
            dt = parse_date(row.get(c_date, ""))
            if c_deb and c_cre:
                deb, cre = parse_amount(row.get(c_deb, "")), parse_amount(row.get(c_cre, ""))
                if deb is None and cre is None:
                    raise ValueError("ni débit ni crédit")
                if deb is not None and cre is not None and deb != 0 and cre != 0:
                    raise ValueError("débit et crédit renseignés ensemble")
                amt = (cre or Decimal(0)) - (deb or Decimal(0))
            else:
                a = parse_amount(row.get(c_amt or "", ""))
                if a is None:
                    raise ValueError("montant vide")
                amt = a
            if not credit_is_inflow:
                amt = -amt
            if not (period_from <= dt <= period_to):
                raise ValueError(f"date {dt.isoformat()} hors de la période du relevé")
            out.append(
                ParsedLine(n, dt, (row.get(c_label, "").strip() or None) if c_label else None, to_money(amt))
            )
        except ValueError as exc:
            errors.append(f"ligne {n} : {exc}")
    errors += [f"ligne {n} : {why}" for n, why in table.malformed.items()]
    if errors:
        raise ValidationFailure(
            f"Relevé refusé : {len(errors)} ligne(s) invalide(s). Premières erreurs : "
            + " ; ".join(errors[:5]),
            details=errors[:50],
        )
    if not out:
        raise ValidationFailure("Le relevé ne contient aucune ligne.")
    return out


def get_statement(session: Session, e: AuditEngagement, sid: str) -> AuditBankStatement:
    st = session.get(AuditBankStatement, sid)
    if st is None or st.engagement_id != e.id:
        raise NotFoundError("Relevé bancaire introuvable.")
    return st


def import_statement(
    session: Session,
    e: AuditEngagement,
    *,
    content: bytes,
    filename: str,
    account: str,
    bank_label: str | None,
    period_from: date,
    period_to: date,
    opening_balance: Decimal,
    closing_balance: Decimal,
    credit_is_inflow: bool,
    author: str,
) -> AuditBankStatement:
    svc.ensure_open(e)
    if not author.strip():
        raise ConflictError("L'auteur de l'import est obligatoire.")
    if not account.strip():
        raise ConflictError("Le compte de banque du journal est obligatoire (ex. 521000).")
    svc.parse_period(period_from, period_to)
    parsed = parse_statement(content, filename, period_from, period_to, credit_is_inflow)
    st = AuditBankStatement(
        engagement_id=e.id,
        account=account.strip(),
        bank_label=(bank_label or "").strip() or None,
        period_from=period_from,
        period_to=period_to,
        opening_balance=opening_balance,
        closing_balance=closing_balance,
        source_name=Path(filename).name[:300],
        source_sha256=hashlib.sha256(content).hexdigest(),
        created_by=author.strip(),
    )
    session.add(st)
    session.flush()
    session.add_all(
        AuditBankLine(
            statement_id=st.id, line_no=p.line_no, op_date=p.op_date, label=p.label, amount=p.amount
        )
        for p in parsed
    )
    session.commit()
    return st


def list_statements(session: Session, e: AuditEngagement) -> list[dict[str, Any]]:
    sts = session.scalars(
        select(AuditBankStatement)
        .where(AuditBankStatement.engagement_id == e.id)
        .order_by(AuditBankStatement.created_at)
    )
    return [_statement_out(session, s) for s in sts]


def _lines_of(session: Session, st: AuditBankStatement) -> list[AuditBankLine]:
    return list(
        session.scalars(
            select(AuditBankLine).where(AuditBankLine.statement_id == st.id).order_by(AuditBankLine.line_no)
        )
    )


def _statement_out(session: Session, st: AuditBankStatement) -> dict[str, Any]:
    lines = _lines_of(session, st)
    total = sum((x.amount for x in lines), Decimal(0))
    computed = st.opening_balance + total
    return {
        "id": st.id,
        "account": st.account,
        "bank_label": st.bank_label,
        "period_from": st.period_from.isoformat(),
        "period_to": st.period_to.isoformat(),
        "opening_balance": str(st.opening_balance),
        "closing_balance": str(st.closing_balance),
        "source_name": st.source_name,
        "created_by": st.created_by,
        "created_at": st.created_at.isoformat(),
        "line_count": len(lines),
        "movement": str(total),
        "integrity": {
            "ok": computed == st.closing_balance,
            "computed_closing": str(computed),
            "declared_closing": str(st.closing_balance),
            "difference": str(st.closing_balance - computed),
            "note": (
                "Ouverture + mouvements = clôture déclarée : l'import est complet."
                if computed == st.closing_balance
                else "Ouverture + mouvements ≠ clôture déclarée : lignes manquantes, soldes mal saisis "
                "ou sens débit/crédit inversé. Ne pas conclure avant de lever l'écart."
            ),
        },
    }


def _line_out(x: AuditBankLine) -> dict[str, Any]:
    return {
        "id": x.id,
        "line_no": x.line_no,
        "date": x.op_date.isoformat(),
        "label": x.label,
        "amount": str(x.amount),
    }


def _entry_out(x: Any) -> dict[str, Any]:
    return {
        "source_row": x.source_row,
        "entry_id": x.entry_id,
        "date": x.entry_date.isoformat(),
        "journal_code": x.journal_code,
        "description": x.description,
        "amount": str(x.debit - x.credit),
    }


def _active(session: Session, st: AuditBankStatement) -> list[AuditBankMatch]:
    return list(
        session.scalars(
            select(AuditBankMatch)
            .where(AuditBankMatch.statement_id == st.id, AuditBankMatch.revoked_at.is_(None))
            .order_by(AuditBankMatch.created_at)
        )
    )


def _book_entries(
    session: Session, org_id: str, e: AuditEngagement, st: AuditBankStatement
) -> tuple[list[Any], DataVersion]:
    lines, ver = svc.load_lines(session, org_id, e)
    mine = [
        x for x in lines if x.account_code == st.account and st.period_from <= x.entry_date <= st.period_to
    ]
    return sorted(mine, key=lambda x: (x.entry_date, x.source_row)), ver


def propose(bank: list[AuditBankLine], book: list[Any], tolerance_days: int) -> list[dict[str, Any]]:
    """Appariement 1-pour-1 sur montant EXACT et écart de dates ≤ tolérance ; départage par l'écart puis
    l'ordre du relevé. Une ligne qui avait plusieurs candidats est marquée ambiguë."""
    pairs: list[tuple[int, int, int, AuditBankLine, Any]] = []
    cand_count: dict[str, int] = {}
    for b in bank:
        n = 0
        for k in book:
            if k.debit - k.credit == b.amount and abs((k.entry_date - b.op_date).days) <= tolerance_days:
                pairs.append((abs((k.entry_date - b.op_date).days), b.line_no, k.source_row, b, k))
                n += 1
        cand_count[b.id] = n
    pairs.sort(key=lambda t: t[:3])
    used_b: set[str] = set()
    used_k: set[int] = set()
    out: list[dict[str, Any]] = []
    for gap, _, _, b, k in pairs:
        if b.id in used_b or k.source_row in used_k:
            continue
        used_b.add(b.id)
        used_k.add(k.source_row)
        out.append(
            {
                "bank_line": _line_out(b),
                "entry": _entry_out(k),
                "gap_days": gap,
                "ambiguous": cand_count[b.id] > 1,
            }
        )
    return sorted(out, key=lambda p: p["bank_line"]["line_no"])


def _stale(session: Session, m: AuditBankMatch, current: DataVersion) -> bool:
    if m.data_version_id is None or m.data_version_id == current.id:
        return False
    old = session.get(DataVersion, m.data_version_id)
    return bool(old and old.fingerprint != current.fingerprint)


def reconciliation(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    st: AuditBankStatement,
    tolerance_days: int = DEFAULT_TOLERANCE_DAYS,
) -> dict[str, Any]:
    head = {"statement": _statement_out(session, st), "categories": _categories(), "limits": LIMITS}
    try:
        book, ver = _book_entries(session, org_id, e, st)
    except ConflictError as exc:
        return {"status": "unavailable", "reason": exc.message, **head}
    bank = _lines_of(session, st)
    bank_by_id = {x.id: x for x in bank}
    book_by_row = {k.source_row: k for k in book}
    decisions = _active(session, st)
    items_by_match = _group_items(session, [m.id for m in decisions if m.kind == "group"])

    matched, ex_bank, ex_book, groups = [], [], [], []
    used_b: set[str] = set()
    used_k: set[int] = set()
    for m in decisions:
        d = {
            "id": m.id,
            "category": m.category,
            "note": m.note,
            "by": m.created_by,
            "at": m.created_at.isoformat(),
            "stale": _stale(session, m, ver),
        }
        if m.kind == "group":
            its = items_by_match.get(m.id, [])
            gb = [bank_by_id[i.bank_line_id] for i in its if i.bank_line_id in bank_by_id]
            gk = [book_by_row[i.entry_source_row] for i in its if i.entry_source_row in book_by_row]
            # lot dont un élément a disparu (données réimportées) : ignoré, ses éléments redeviennent libres
            if gb and gk and len(gb) + len(gk) == len(its):
                groups.append({**d, **_group_out(gb, gk)})
                used_b.update(x.id for x in gb)
                used_k.update(x.source_row for x in gk)
            continue
        b = bank_by_id.get(m.bank_line_id or "")
        k = book_by_row.get(m.entry_source_row) if m.entry_source_row is not None else None
        if m.kind == "match" and b is not None and k is not None:
            matched.append({**d, "bank_line": _line_out(b), "entry": _entry_out(k)})
            used_b.add(b.id)
            used_k.add(k.source_row)
        elif m.kind == "explain" and b is not None:
            ex_bank.append({**d, "bank_line": _line_out(b)})
            used_b.add(b.id)
        elif m.kind == "explain" and k is not None:
            ex_book.append({**d, "entry": _entry_out(k)})
            used_k.add(k.source_row)
        # décision orpheline (données réimportées) : ignorée ici, l'élément redevient non expliqué
    free_bank = [x for x in bank if x.id not in used_b]
    free_book = [k for k in book if k.source_row not in used_k]
    proposals = propose(free_bank, free_book, tolerance_days)
    prop_b = {p["bank_line"]["id"] for p in proposals}
    prop_k = {p["entry"]["source_row"] for p in proposals}
    rest_bank = [x for x in free_bank if x.id not in prop_b]
    rest_book = [k for k in free_book if k.source_row not in prop_k]
    gprops, gstats = bank_groups.propose_groups(rest_bank, rest_book)
    in_lot_b = {x.id for g in gprops for x in g.banks}
    in_lot_k = {x.source_row for g in gprops for x in g.entries}
    group_proposals = [
        {**_group_out(g.banks, g.entries), "label_prefix": g.prefix, "ambiguous": g.ambiguous}
        for g in gprops
    ]
    un_bank = [
        {
            **_line_out(x),
            "hint": "bank_fees" if x.label and FEES_HINT.search(x.label) and x.amount < 0 else None,
        }
        for x in rest_bank
        if x.id not in in_lot_b
    ]
    un_book = [_entry_out(k) for k in rest_book if k.source_row not in in_lot_k]

    def total(items: list[dict[str, Any]], key: str) -> Decimal:
        return sum((Decimal(i[key]["amount"]) for i in items), Decimal(0))

    unexplained_n = (
        len(un_bank) + len(un_book) + len(proposals) + len(gprops)
    )  # une proposition non confirmée n'explique rien
    stale_n = sum(1 for m in [*matched, *groups] if m["stale"])
    integrity_ok = bool(head["statement"]["integrity"]["ok"])  # type: ignore[index]
    if unexplained_n:
        verdict = "unexplained"
    elif stale_n or not integrity_ok:
        verdict = "to_verify"
    else:
        verdict = "complete"
    return {
        "status": "completed",
        **head,
        "data_version_id": ver.id,
        "tolerance_days": tolerance_days,
        "matched": matched,
        "explained_bank": ex_bank,
        "explained_book": ex_book,
        "proposals": proposals,
        "matched_groups": groups,
        "group_proposals": group_proposals,
        "group_search": {
            "window_days": bank_groups.GROUP_WINDOW_DAYS,
            "max_size": bank_groups.MAX_SIZE,
            "max_pool": bank_groups.MAX_POOL,
            "targets_searched": gstats.targets,
            "pool_truncated": gstats.pool_truncated,
            "budget_exhausted": gstats.budget_exhausted,
            "timed_out": gstats.timed_out,
            "complete": not (gstats.pool_truncated or gstats.budget_exhausted or gstats.timed_out),
        },
        "unexplained_bank": un_bank,
        "unexplained_book": un_book,
        "summary": {
            "bank_lines": len(bank),
            "book_entries": len(book),
            "matched": len(matched),
            "grouped": len(groups),
            "to_confirm_groups": len(gprops),
            "explained": len(ex_bank) + len(ex_book),
            "to_confirm": len(proposals),
            "unexplained": len(un_bank) + len(un_book),
            "unexplained_bank_net": str(sum((Decimal(i["amount"]) for i in un_bank), Decimal(0))),
            "unexplained_book_net": str(sum((Decimal(i["amount"]) for i in un_book), Decimal(0))),
            "explained_bank_net": str(total(ex_bank, "bank_line")),
            "explained_book_net": str(total(ex_book, "entry")),
            "stale_matches": stale_n,
            "verdict": verdict,
            "verdict_label": {
                "unexplained": "Des éléments restent à confirmer ou à expliquer",
                "to_verify": (
                    "Tout est pointé ou expliqué, mais des points restent à vérifier "
                    "(soldes du relevé, nouvel import)"
                ),
                "complete": "Tous les éléments sont pointés ou expliqués (sous réserve de la revue)",
            }[verdict],
        },
    }


def _group_items(session: Session, match_ids: list[str]) -> dict[str, list[AuditBankGroupItem]]:
    out: dict[str, list[AuditBankGroupItem]] = {}
    if match_ids:
        q = select(AuditBankGroupItem).where(AuditBankGroupItem.match_id.in_(match_ids))
        for i in session.scalars(q):
            out.setdefault(i.match_id, []).append(i)
    return out


def _group_out(banks: list[Any], entries: list[Any]) -> dict[str, Any]:
    bt = sum((b.amount for b in banks), Decimal(0))
    kt = sum((k.debit - k.credit for k in entries), Decimal(0))
    return {
        "shape": "1-n" if len(banks) == 1 else "n-1",
        "bank_lines": [_line_out(b) for b in banks],
        "entries": [_entry_out(k) for k in entries],
        "bank_total": str(bt),
        "book_total": str(kt),
    }


def _categories() -> list[dict[str, Any]]:
    return [
        {"key": k, "side": s, "label": lab, "note_required": k in NOTE_REQUIRED}
        for k, (s, lab) in CATEGORIES.items()
    ]


def _taken(session: Session, st: AuditBankStatement) -> tuple[set[str], set[int]]:
    b: set[str] = set()
    k: set[int] = set()
    active = _active(session, st)
    for m in active:
        if m.bank_line_id:
            b.add(m.bank_line_id)
        if m.entry_source_row is not None:
            k.add(m.entry_source_row)
    for its in _group_items(session, [m.id for m in active if m.kind == "group"]).values():
        for i in its:
            if i.bank_line_id:
                b.add(i.bank_line_id)
            if i.entry_source_row is not None:
                k.add(i.entry_source_row)
    return b, k


def add_group(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    st: AuditBankStatement,
    bank_line_ids: list[str],
    source_rows: list[int],
    author: str,
) -> AuditBankMatch:
    """Pointage en lot : 1 ligne ↔ n écritures, ou n lignes ↔ 1 écriture, de sommes EXACTEMENT égales."""
    svc.ensure_open(e)
    if not author.strip():
        raise ConflictError("Le nom de la personne qui confirme est obligatoire.")
    if len(set(bank_line_ids)) != len(bank_line_ids) or len(set(source_rows)) != len(source_rows):
        raise ConflictError("Un même élément ne peut figurer qu'une fois dans le lot.")
    nb, nk = len(bank_line_ids), len(source_rows)
    if nb == 0 or nk == 0:
        raise ConflictError("Un lot relie au moins une ligne du relevé et au moins une écriture du journal.")
    if nb + nk > MAX_MANUAL_GROUP:
        raise ConflictError(f"Lot trop grand (maximum {MAX_MANUAL_GROUP} éléments).")
    if nb == 1 and nk == 1:
        raise ConflictError("Un seul élément de chaque côté : utilisez le pointage simple.")
    if nb > 1 and nk > 1:
        raise ConflictError(
            "Un lot est 1 ligne ↔ n écritures ou n lignes ↔ 1 écriture : plusieurs éléments des deux côtés "
            "ne sont pas acceptés. Pointez ou expliquez-les séparément."
        )
    book, ver = _book_entries(session, org_id, e, st)
    by_row = {k.source_row: k for k in book}
    lines = [session.get(AuditBankLine, i) for i in bank_line_ids]
    if any(x is None or x.statement_id != st.id for x in lines) or any(r not in by_row for r in source_rows):
        raise NotFoundError("Ligne de relevé ou écriture introuvable pour ce rapprochement.")
    bank_total = sum((x.amount for x in lines if x is not None), Decimal(0))
    book_total = sum((by_row[r].debit - by_row[r].credit for r in source_rows), Decimal(0))
    if bank_total != book_total:
        raise ConflictError(
            f"Les sommes diffèrent : relevé {bank_total}, journal {book_total} (écart "
            f"{bank_total - book_total}). Un lot exige l'égalité exacte."
        )
    taken_b, taken_k = _taken(session, st)
    if taken_b & set(bank_line_ids) or taken_k & set(source_rows):
        raise ConflictError("Un élément du lot est déjà pointé ou expliqué.")
    m = AuditBankMatch(statement_id=st.id, kind="group", data_version_id=ver.id, created_by=author.strip())
    session.add(m)
    session.flush()
    session.add_all(AuditBankGroupItem(match_id=m.id, bank_line_id=i) for i in bank_line_ids)
    session.add_all(AuditBankGroupItem(match_id=m.id, entry_source_row=r) for r in source_rows)
    session.commit()
    return m


def add_match(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    st: AuditBankStatement,
    bank_line_id: str,
    source_row: int,
    author: str,
) -> AuditBankMatch:
    svc.ensure_open(e)
    if not author.strip():
        raise ConflictError("Le nom de la personne qui confirme est obligatoire.")
    book, ver = _book_entries(session, org_id, e, st)
    line = session.get(AuditBankLine, bank_line_id)
    entry = next((k for k in book if k.source_row == source_row), None)
    if line is None or line.statement_id != st.id or entry is None:
        raise NotFoundError("Ligne de relevé ou écriture introuvable pour ce rapprochement.")
    if entry.debit - entry.credit != line.amount:
        raise ConflictError(
            "Montants différents : un pointage exige le même montant. Expliquez chaque élément séparément."
        )
    taken_b, taken_k = _taken(session, st)
    if line.id in taken_b or source_row in taken_k:
        raise ConflictError("Cette ligne ou cette écriture est déjà pointée ou expliquée.")
    m = AuditBankMatch(
        statement_id=st.id,
        kind="match",
        bank_line_id=line.id,
        entry_source_row=source_row,
        data_version_id=ver.id,
        created_by=author.strip(),
    )
    session.add(m)
    session.commit()
    return m


def add_explanation(
    session: Session,
    org_id: str,
    e: AuditEngagement,
    st: AuditBankStatement,
    *,
    bank_line_id: str | None,
    source_row: int | None,
    category: str,
    note: str | None,
    author: str,
) -> AuditBankMatch:
    svc.ensure_open(e)
    if not author.strip():
        raise ConflictError("Le nom de la personne qui explique est obligatoire.")
    if (bank_line_id is None) == (source_row is None):
        raise ConflictError("Indiquez soit une ligne de relevé, soit une écriture du journal.")
    cat = CATEGORIES.get(category)
    if cat is None:
        raise ConflictError("Catégorie d'explication inconnue.")
    side = "bank" if bank_line_id else "book"
    if cat[0] != side:
        raise ConflictError("Cette catégorie ne s'applique pas à ce côté du rapprochement.")
    if category in NOTE_REQUIRED and not (note or "").strip():
        raise ConflictError("Un commentaire est obligatoire pour cette catégorie.")
    book, ver = _book_entries(session, org_id, e, st)
    if bank_line_id:
        line = session.get(AuditBankLine, bank_line_id)
        if line is None or line.statement_id != st.id:
            raise NotFoundError("Ligne de relevé introuvable.")
    elif not any(k.source_row == source_row for k in book):
        raise NotFoundError("Écriture introuvable dans le compte et la période du relevé.")
    taken_b, taken_k = _taken(session, st)
    if (bank_line_id and bank_line_id in taken_b) or (source_row is not None and source_row in taken_k):
        raise ConflictError("Cet élément est déjà pointé ou expliqué.")
    m = AuditBankMatch(
        statement_id=st.id,
        kind="explain",
        bank_line_id=bank_line_id,
        entry_source_row=source_row,
        category=category,
        note=(note or "").strip() or None,
        data_version_id=ver.id,
        created_by=author.strip(),
    )
    session.add(m)
    session.commit()
    return m


def revoke(
    session: Session, e: AuditEngagement, st: AuditBankStatement, mid: str, author: str
) -> AuditBankMatch:
    svc.ensure_open(e)
    if not author.strip():
        raise ConflictError("Le nom de la personne qui révoque est obligatoire.")
    m = session.get(AuditBankMatch, mid)
    if m is None or m.statement_id != st.id:
        raise NotFoundError("Décision introuvable.")
    if m.revoked_at is not None:
        raise ConflictError("Décision déjà révoquée.")
    m.revoked_by = author.strip()
    m.revoked_at = datetime.now(UTC)
    session.commit()
    return m
