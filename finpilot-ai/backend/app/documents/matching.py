"""Rapprochement pièces ↔ écritures et taux de justification. Fonctions pures, Decimal.

Le moteur PROPOSE des pièces comptables candidates pour un document (montant exact, date proche, référence
retrouvée) ; il ne crée jamais de lien lui-même : c'est l'utilisateur qui rattache.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

ZERO = Decimal(0)


@dataclass
class Piece:
    entry_id: str
    first_date: date
    total_debit: Decimal = ZERO
    total_credit: Decimal = ZERO
    amounts: set[Decimal] = field(default_factory=set)  # montants de ligne (débit ou crédit)
    descriptions: set[str] = field(default_factory=set)
    accounts: set[str] = field(default_factory=set)
    journal_code: str | None = None
    lines: int = 0

    @property
    def amount(self) -> Decimal:
        """Montant de la pièce = max(Σ débit, Σ crédit) (robuste aux pièces déséquilibrées)."""
        return max(self.total_debit, self.total_credit)


def build_pieces(
    rows: list[tuple[str, date, str, Decimal, Decimal, str | None, str | None]],
) -> dict[str, Piece]:
    """rows : (pièce, date, compte, débit, crédit, libellé, journal)."""
    out: dict[str, Piece] = {}
    for eid, d, acc, deb, cre, desc, jc in rows:
        p = out.get(eid)
        if p is None:
            p = out[eid] = Piece(eid, d, journal_code=jc)
        p.first_date = min(p.first_date, d)
        p.total_debit += deb
        p.total_credit += cre
        for v in (deb, cre):
            if v > 0:
                p.amounts.add(v)
        if desc:
            p.descriptions.add(desc)
        p.accounts.add(acc)
        p.lines += 1
    return out


def suggest(
    pieces: dict[str, Piece],
    amount: Decimal | None,
    doc_date: date | None,
    references: list[str],
    window_days: int,
    linked: set[str],
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Pièces candidates, classées : montant exact > référence retrouvée > proximité de date."""
    refs = [r.lower() for r in references if len(r) >= 3]
    out: list[tuple[tuple[int, int, int], dict[str, Any]]] = []
    for p in pieces.values():
        reasons: list[str] = []
        amount_hit = amount is not None and (amount in p.amounts or amount == p.amount)
        if amount_hit and amount is not None:
            reasons.append(f"montant exact {format(amount.normalize(), 'f')}")
        hay = " ".join([p.entry_id, *p.descriptions]).lower()
        ref_hit = any(r in hay for r in refs)
        if ref_hit:
            reasons.append("référence de la pièce retrouvée dans l'écriture")
        gap: int | None = None
        if doc_date is not None:
            gap = abs((p.first_date - doc_date).days)
            if gap > window_days and not ref_hit:
                continue
            reasons.append(f"écart de date {gap} j")
        if not amount_hit and not ref_hit:
            continue
        score = (0 if amount_hit else 1, 0 if ref_hit else 1, gap if gap is not None else 9999)
        out.append(
            (
                score,
                {
                    "entry_id": p.entry_id,
                    "date": p.first_date.isoformat(),
                    "amount": str(p.amount),
                    "accounts": sorted(p.accounts),
                    "description": sorted(p.descriptions)[0] if p.descriptions else "",
                    "reasons": reasons,
                    "already_linked": p.entry_id in linked,
                },
            )
        )
    out.sort(key=lambda t: (t[0], t[1]["entry_id"]))
    return [x for _, x in out[:limit]]


def coverage(
    pieces: dict[str, Piece], linked: set[str], threshold: Decimal, max_list: int = 200
) -> dict[str, Any]:
    """Taux de justification des pièces (en nombre et en montant) ; pièces non justifiées ≥ seuil."""
    total_n = len(pieces)
    total_amt = sum((p.amount for p in pieces.values()), ZERO)
    with_doc = [p for p in pieces.values() if p.entry_id in linked]
    amt_doc = sum((p.amount for p in with_doc), ZERO)
    missing = sorted(
        (p for p in pieces.values() if p.entry_id not in linked and p.amount >= threshold),
        key=lambda p: (-p.amount, p.entry_id),
    )
    by_journal: dict[str, dict[str, Any]] = {}
    for p in pieces.values():
        j = by_journal.setdefault(p.journal_code or "—", {"pieces": 0, "justified": 0})
        j["pieces"] += 1
        j["justified"] += 1 if p.entry_id in linked else 0
    return {
        "pieces": total_n,
        "justified_pieces": len(with_doc),
        "pieces_pct": None
        if total_n == 0
        else str((Decimal(len(with_doc)) / total_n * 100).quantize(Decimal("0.01"))),
        "amount": str(total_amt),
        "justified_amount": str(amt_doc),
        "amount_pct": None if total_amt == 0 else str((amt_doc / total_amt * 100).quantize(Decimal("0.01"))),
        "threshold": str(threshold),
        "missing_count": len(missing),
        "missing": [
            {
                "entry_id": p.entry_id,
                "date": p.first_date.isoformat(),
                "amount": str(p.amount),
                "accounts": sorted(p.accounts),
                "description": sorted(p.descriptions)[0] if p.descriptions else "",
            }
            for p in missing[:max_list]
        ],
        "by_journal": by_journal,
        "note": "Une pièce est « justifiée » si au moins un document lui est rattaché par l'utilisateur. "
        "Le rattachement ne prouve pas que le document est probant : c'est l'examen de l'auditeur.",
    }
