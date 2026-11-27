"""Tests d'écritures avancés (journal entry testing). Fonctions pures, Decimal.

Chaque test renvoie des exceptions à examiner ; aucun ne qualifie une écriture d'irrégulière. Les paramètres
(mots sensibles, fenêtres, seuils) sont des réglages de travail choisis par l'auditeur.
"""

import unicodedata
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.audit.engine_types import AuditLine, line_dict

DEFAULT_KEYWORDS = [
    "annul",
    "correct",
    "regul",
    "erreur",
    "ajust",
    "extourne",
    "divers",
    "provision",
    "avoir",
    "regularisation",
    "a reclasser",
    "attente",
    "transfert",
    "ecart",
]


def _norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _pieces(lines: list[AuditLine]) -> dict[str, list[AuditLine]]:
    by: dict[str, list[AuditLine]] = defaultdict(list)
    for ln in lines:
        by[ln.entry_id].append(ln)
    return by


def rare_account_pairs(
    lines: list[AuditLine], prefix_len: int, max_share: Decimal
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Paires (racine débitée → racine créditée) rares dans les pièces du périmètre.

    Fréquence = nombre de pièces contenant la paire / nombre de pièces. Une paire rare n'est pas anormale en
    soi : elle sort de l'ordinaire du dossier."""
    pieces = _pieces(lines)
    n = len(pieces)
    pair_pieces: dict[tuple[str, str], list[str]] = defaultdict(list)
    for eid, grp in pieces.items():
        debits = {g.account_code[:prefix_len] for g in grp if g.debit > 0}
        credits = {g.account_code[:prefix_len] for g in grp if g.credit > 0}
        for d in sorted(debits):
            for c in sorted(credits):
                if d != c:
                    pair_pieces[(d, c)].append(eid)
    out: list[dict[str, Any]] = []
    table = []
    for (d, c), eids in sorted(pair_pieces.items(), key=lambda kv: (len(kv[1]), kv[0])):
        share = Decimal(len(eids)) / Decimal(n) * 100 if n else Decimal(0)
        table.append(
            {"debit": d, "credit": c, "pieces": len(eids), "share_pct": str(share.quantize(Decimal("0.01")))}
        )
        if share <= max_share:
            for eid in eids:
                grp = pieces[eid]
                first = max(grp, key=lambda g: (g.amount, -g.source_row))
                out.append(
                    line_dict(
                        first,
                        f"Paire rare {d} → {c} : {len(eids)} pièce(s) sur {n} "
                        f"({share.quantize(Decimal('0.01'))} %)",
                    )
                )
    return out, {"pieces": n, "pairs": table[:200], "pair_count": len(table)}


def sensitive_keywords(
    lines: list[AuditLine], keywords: list[str], threshold: Decimal
) -> list[dict[str, Any]]:
    kws = [_norm(k) for k in keywords if k.strip()]
    out = []
    for ln in sorted(lines, key=lambda x: (-x.amount, x.source_row)):
        if ln.amount < threshold:
            continue
        txt = _norm(ln.description)
        hit = [k for k in kws if k and k in txt]
        if hit:
            out.append(line_dict(ln, "Mot(s) sensible(s) dans le libellé : " + ", ".join(hit)))
    return out


def near_threshold(lines: list[AuditLine], threshold: Decimal, band_pct: Decimal) -> list[dict[str, Any]]:
    """Montants juste sous un seuil (fractionnement possible pour rester sous un seuil d'autorisation)."""
    low = threshold * (Decimal(100) - band_pct) / Decimal(100)
    sel = [ln for ln in lines if low <= ln.amount < threshold]
    return [
        line_dict(ln, f"Montant dans la bande [{low.quantize(Decimal('0.01'))} ; {threshold}[")
        for ln in sorted(sel, key=lambda x: (-x.amount, x.source_row))
    ]


def weekend_entries(lines: list[AuditLine], threshold: Decimal) -> list[dict[str, Any]]:
    sel = [ln for ln in lines if ln.entry_date.weekday() >= 5 and ln.amount >= threshold]
    days = {5: "samedi", 6: "dimanche"}
    return [
        line_dict(ln, f"Écriture datée un {days[ln.entry_date.weekday()]}")
        for ln in sorted(sel, key=lambda x: (-x.amount, x.source_row))
    ]


def post_closing_reversals(
    lines: list[AuditLine], closing: date, days: int, threshold: Decimal
) -> list[dict[str, Any]]:
    """Pièces des N jours avant la clôture contre-passées (mêmes comptes, sens inversé, mêmes montants) dans
    les N jours après. Signal classique de séparation des exercices à examiner."""
    pieces = _pieces(lines)

    def sig(grp: list[AuditLine], invert: bool) -> tuple[tuple[str, Decimal, Decimal], ...]:
        return tuple(
            sorted(
                (g.account_code, g.credit, g.debit) if invert else (g.account_code, g.debit, g.credit)
                for g in grp
            )
        )

    before: dict[tuple[tuple[str, Decimal, Decimal], ...], list[str]] = defaultdict(list)
    after: dict[tuple[tuple[str, Decimal, Decimal], ...], list[str]] = defaultdict(list)
    for eid, grp in pieces.items():
        d = min(g.entry_date for g in grp)
        total = sum((g.debit for g in grp), Decimal(0))
        if total < threshold:
            continue
        if closing - timedelta(days=days) < d <= closing:
            before[sig(grp, False)].append(eid)
        elif closing < d <= closing + timedelta(days=days):
            after[sig(grp, True)].append(eid)
    out = []
    for s, eids in sorted(before.items(), key=lambda kv: kv[1]):
        if s in after:
            for eid in eids:
                grp = pieces[eid]
                first = max(grp, key=lambda g: (g.amount, -g.source_row))
                out.append(
                    line_dict(first, f"Pièce {eid} contre-passée après la clôture par {', '.join(after[s])}")
                )
    return out


def duplicates(lines: list[AuditLine]) -> list[dict[str, Any]]:
    """Lignes identiques (compte, date, débit, crédit, libellé) : dans des pièces distinctes, ou répétées dans
    la même pièce."""
    by: dict[tuple[str, date, Decimal, Decimal], list[AuditLine]] = defaultdict(list)
    for ln in lines:
        if ln.amount != 0:
            by[(ln.account_code, ln.entry_date, ln.debit, ln.credit)].append(ln)
    out = []
    for grp in by.values():
        if len(grp) < 2:
            continue
        ids = sorted({g.entry_id for g in grp})
        per_piece = Counter((g.entry_id, _norm(g.description)) for g in grp)
        for g in grp:
            if len(ids) >= 2:
                out.append(line_dict(g, f"Identique dans les pièces {', '.join(ids)}"))
            elif per_piece[(g.entry_id, _norm(g.description))] >= 2:
                out.append(line_dict(g, f"Ligne répétée dans la pièce {g.entry_id}"))
    out.sort(key=lambda d: (d["entry_date"], d["account_code"], d["source_row"]))
    return out


def unsupported(lines: list[AuditLine], supported: set[str], threshold: Decimal) -> list[dict[str, Any]]:
    """Pièces ≥ seuil (max Σ débit, Σ crédit) sans document justificatif rattaché."""
    out = []
    for eid, grp in sorted(_pieces(lines).items()):
        if eid in supported:
            continue
        amount = max(sum((g.debit for g in grp), Decimal(0)), sum((g.credit for g in grp), Decimal(0)))
        if amount >= threshold:
            first = max(grp, key=lambda g: (g.amount, -g.source_row))
            out.append(line_dict(first, f"Pièce {eid} ({amount}) sans document justificatif rattaché"))
    out.sort(key=lambda x: (-Decimal(x["amount"]), x["entry_id"]))
    return out
