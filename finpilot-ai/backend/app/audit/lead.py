"""Feuilles maîtresses (lead schedules) et revue analytique par cycle. Fonctions pures, Decimal.

Pour chaque compte : solde de clôture N-1 et N (débit − crédit), variation, part de la variation dans le seuil
de travail, et deux contrôles de cohérence :
- continuité : solde d'ouverture N = solde de clôture N-1 (si la balance N fournit l'ouverture) ;
- balance / journal : mouvement de la balance N (ou variation des soldes pour les comptes de bilan, solde N
  pour les comptes de gestion) = mouvement net du journal sur la période de la mission.
Un contrôle impossible (donnée absente) est « non vérifiable », jamais « OK » ni zéro.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.audit.planning import Cycle, cycle_of

ZERO = Decimal(0)
Q = Decimal("0.01")
UNASSIGNED = ("unassigned", "Non affecté")


@dataclass
class BalLine:
    closing: Decimal
    opening: Decimal | None
    movement: Decimal | None
    label: str | None


def _pct(a: Decimal, b: Decimal) -> str | None:
    return None if b == 0 else str((a / abs(b) * 100).quantize(Q, ROUND_HALF_UP))


def build(
    n: dict[str, BalLine],
    n1: dict[str, BalLine] | None,
    journal: dict[str, Decimal] | None,
    cycles: list[Cycle],
    threshold: Decimal,
    pl_prefixes: tuple[str, ...] = ("6", "7"),
) -> dict[str, Any]:
    accounts = sorted(set(n) | set(n1 or {}))
    by_cycle: dict[str, list[dict[str, Any]]] = {}
    recon_gaps = opening_gaps = significant = 0
    # Colonnes d'ouverture entièrement à zéro alors que N-1 a des soldes : ouverture non renseignée dans
    # l'export (et non pas « ouverture à zéro ») → continuité non vérifiable plutôt qu'une alerte par compte.
    openings = [b.opening for b in n.values() if b.opening is not None]
    opening_blank = bool(
        n1 is not None
        and openings
        and all(o == 0 for o in openings)
        and any(b.closing != 0 for b in n1.values())
    )
    if opening_blank:
        n = {a: BalLine(b.closing, None, b.movement, b.label) for a, b in n.items()}
    for acc in accounts:
        cur = n.get(acc)
        prev = (n1 or {}).get(acc)
        c_n = cur.closing if cur else ZERO
        c_n1 = prev.closing if prev else (ZERO if n1 is not None else None)
        delta = c_n - c_n1 if c_n1 is not None else None
        flags: list[str] = []
        if cur is None:
            flags.append("Compte absent de la balance N (solde N pris à 0 : à confirmer)")
        if n1 is not None and prev is None:
            flags.append("Compte nouveau en N (absent de N-1)")
        sig = delta is not None and abs(delta) >= threshold
        if sig:
            significant += 1
            flags.append("Variation ≥ seuil de travail")
        # continuité des soldes
        opening_gap: Decimal | None = None
        if (
            cur is not None
            and cur.opening is not None
            and c_n1 is not None
            and not acc.startswith(pl_prefixes)
        ):
            opening_gap = cur.opening - c_n1
            if opening_gap != 0:
                opening_gaps += 1
                flags.append(f"Ouverture N ≠ clôture N-1 (écart {opening_gap})")
        # balance / journal
        recon_gap: Decimal | None = None
        expected: Decimal | None = None
        if journal is not None:
            if cur is not None and cur.movement is not None:
                expected = cur.movement
            elif acc.startswith(pl_prefixes):
                expected = c_n
            elif c_n1 is not None:
                expected = delta
            if expected is not None:
                recon_gap = expected - journal.get(acc, ZERO)
                if recon_gap != 0:
                    recon_gaps += 1
                    flags.append(f"Balance ≠ journal (écart {recon_gap})")
        key = cycle_of(acc, cycles)
        by_cycle.setdefault(key or UNASSIGNED[0], []).append(
            {
                "account": acc,
                "label": (cur.label if cur else None) or (prev.label if prev else None),
                "n1": None if c_n1 is None else str(c_n1),
                "n": str(c_n),
                "delta": None if delta is None else str(delta),
                "delta_pct": None if delta is None or c_n1 is None else _pct(delta, c_n1),
                "of_threshold_pct": None if delta is None else _pct(abs(delta), threshold),
                "journal_movement": None if journal is None else str(journal.get(acc, ZERO)),
                "recon_gap": None if recon_gap is None else str(recon_gap),
                "opening_gap": None if opening_gap is None else str(opening_gap),
                "significant": sig,
                "flags": flags,
            }
        )
    labels = {c.key: c.label for c in cycles} | {UNASSIGNED[0]: UNASSIGNED[1]}
    order = [c.key for c in cycles] + [UNASSIGNED[0]]
    out_cycles = []
    for key in order:
        rows = by_cycle.get(key)
        if not rows:
            continue
        tot_n = sum((Decimal(r["n"]) for r in rows), ZERO)
        tot_n1 = None if n1 is None else sum((Decimal(r["n1"] or 0) for r in rows), ZERO)
        out_cycles.append(
            {
                "key": key,
                "label": labels[key],
                "accounts": rows,
                "total_n": str(tot_n),
                "total_n1": None if tot_n1 is None else str(tot_n1),
                "total_delta": None if tot_n1 is None else str(tot_n - tot_n1),
                "significant_accounts": sum(1 for r in rows if r["significant"]),
            }
        )
    sum_n = sum((b.closing for b in n.values()), ZERO)
    sum_n1 = None if n1 is None else sum((b.closing for b in n1.values()), ZERO)
    return {
        "threshold": str(threshold),
        "cycles": out_cycles,
        "checks": {
            "balance_n_sum": str(sum_n),
            "balance_n_balanced": sum_n == 0,
            "balance_n1_sum": None if sum_n1 is None else str(sum_n1),
            "balance_n1_balanced": None if sum_n1 is None else sum_n1 == 0,
            "journal_available": journal is not None,
            "recon_gaps": recon_gaps if journal is not None else None,
            "opening_gaps": None if opening_blank else opening_gaps,
            "opening_blank": opening_blank,
            "significant_variations": significant,
            "unassigned_accounts": len(by_cycle.get(UNASSIGNED[0], [])),
        },
        "limits": (
            "Revue analytique : une variation ≥ seuil de travail "
            "est un point d'attention à expliquer, pas une "
            "anomalie. Les contrôles « non vérifiables » le "
            "restent faute de données (jamais présumés exacts)."
        ),
    }
