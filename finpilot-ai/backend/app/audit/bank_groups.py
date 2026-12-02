"""Recherche BORNÉE de lots pour le pointage bancaire 1↔n : une ligne de relevé face à n écritures
(ou n lignes face à une écriture) de somme exactement égale.

Le résultat n'est qu'une proposition ; seule la confirmation d'une personne nommée compte. La recherche
est un « subset sum » volontairement limité pour ne jamais bloquer l'interface sur un gros journal :
- fenêtre de ±7 jours autour de la date de l'élément cherché ;
- éléments de même sens (même signe) et partageant le même premier mot de libellé (préfixe commun) ;
- au plus MAX_POOL candidats (les plus proches en date) et MAX_SIZE éléments par lot ;
- budget de nœuds par cible (déterministe) et budget de temps global (garde-fou) ;
- une recherche interrompue est signalée : l'absence de proposition ne prouve pas qu'il n'y a pas de lot.
"""

import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

GROUP_WINDOW_DAYS = 7
MAX_SIZE = 8
MAX_POOL = 20
MAX_NODES = 50_000
TIME_BUDGET = 1.5  # secondes, pour l'ensemble des cibles d'un rapprochement


class _Budget(Exception):
    pass


@dataclass
class SearchStats:
    targets: int = 0
    pool_truncated: int = 0
    budget_exhausted: int = 0
    timed_out: bool = False


@dataclass
class GroupProposal:
    banks: list[Any]
    entries: list[Any]
    prefix: str
    ambiguous: bool

    @property
    def shape(self) -> str:
        return "1-n" if len(self.banks) == 1 else "n-1"


def label_prefix(label: str | None) -> str | None:
    """Premier mot du libellé (sans accents ni casse) s'il a au moins 3 caractères et n'est pas un nombre."""
    if not label:
        return None
    s = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().lower()
    for tok in re.split(r"[^a-z0-9]+", s):
        if tok:
            return tok if len(tok) >= 3 and not tok.isdigit() else None
    return None


def _solutions(
    target: Decimal, vals: list[Decimal], max_nodes: int, deadline: float
) -> tuple[list[list[int]], bool]:
    """Sous-ensembles de 2..MAX_SIZE valeurs (triées par ordre décroissant) de somme exactement `target`.
    S'arrête à la plus petite taille qui donne un résultat, avec au plus deux solutions (pour signaler
    l'ambiguïté). Retourne (solutions, recherche_interrompue)."""
    nodes = [max_nodes]
    found: list[list[int]] = []

    def dfs(start: int, remaining: Decimal, chosen: list[int], k: int) -> None:
        if nodes[0] <= 0 or time.monotonic() > deadline:
            raise _Budget
        nodes[0] -= 1
        if len(chosen) == k:
            if remaining == 0:
                found.append(chosen.copy())
            return
        need = k - len(chosen)
        for i in range(start, len(vals) - need + 1):
            if vals[i] > remaining:
                continue
            if remaining > vals[i] * need:  # trié décroissant : plus rien d'atteignable ensuite
                break
            chosen.append(i)
            dfs(i + 1, remaining - vals[i], chosen, k)
            chosen.pop()
            if len(found) >= 2:
                return

    try:
        for k in range(2, min(MAX_SIZE, len(vals)) + 1):
            dfs(0, target, [], k)
            if found:
                break
    except _Budget:
        return found, True
    return found, False


def _find_lot(
    amount: Decimal,
    when: date,
    candidates: list[Any],
    *,
    amount_of: Any,
    date_of: Any,
    label_of: Any,
    key_of: Any,
    deadline: float,
    max_nodes: int,
    stats: SearchStats,
) -> tuple[list[Any], str, bool] | None:
    if amount == 0:
        return None
    if time.monotonic() > deadline:
        stats.timed_out = True
        return None
    stats.targets += 1
    target = abs(amount)
    by_prefix: dict[str, list[Any]] = {}
    for c in candidates:
        a = amount_of(c)
        p = label_prefix(label_of(c))
        if (
            p
            and a != 0
            and (a > 0) == (amount > 0)
            and abs(a) <= target
            and abs((date_of(c) - when).days) <= GROUP_WINDOW_DAYS
        ):
            by_prefix.setdefault(p, []).append(c)
    for prefix in sorted(by_prefix):
        grp = sorted(by_prefix[prefix], key=lambda c: (abs((date_of(c) - when).days), key_of(c)))
        if len(grp) > MAX_POOL:
            stats.pool_truncated += 1
            grp = grp[:MAX_POOL]
        if len(grp) < 2 or sum((abs(amount_of(c)) for c in grp), Decimal(0)) < target:
            continue
        grp.sort(key=lambda c: (-abs(amount_of(c)), key_of(c)))
        sols, interrupted = _solutions(target, [abs(amount_of(c)) for c in grp], max_nodes, deadline)
        if interrupted:
            stats.budget_exhausted += 1
            if time.monotonic() > deadline:
                stats.timed_out = True
        if sols:
            lot = [grp[i] for i in sols[0]]
            return sorted(lot, key=key_of), prefix, len(sols) > 1 or interrupted
    return None


def propose_groups(
    free_bank: list[Any],
    free_book: list[Any],
    *,
    max_nodes: int = MAX_NODES,
    time_budget: float = TIME_BUDGET,
) -> tuple[list[GroupProposal], SearchStats]:
    """Propose des lots pour les lignes de relevé puis pour les écritures encore libres. Chaque élément
    n'est utilisé que dans un seul lot ; l'ordre est déterministe (ligne de relevé, puis écriture)."""
    deadline = time.monotonic() + time_budget
    stats = SearchStats()
    used_b: set[str] = set()
    used_k: set[int] = set()
    out: list[GroupProposal] = []
    for b in sorted(free_bank, key=lambda x: x.line_no):
        r = _find_lot(
            b.amount,
            b.op_date,
            [k for k in free_book if k.source_row not in used_k],
            amount_of=lambda k: k.debit - k.credit,
            date_of=lambda k: k.entry_date,
            label_of=lambda k: k.description,
            key_of=lambda k: k.source_row,
            deadline=deadline,
            max_nodes=max_nodes,
            stats=stats,
        )
        if r:
            lot, prefix, amb = r
            out.append(GroupProposal([b], lot, prefix, amb))
            used_b.add(b.id)
            used_k.update(k.source_row for k in lot)
    for k in sorted(free_book, key=lambda x: x.source_row):
        if k.source_row in used_k:
            continue
        r = _find_lot(
            k.debit - k.credit,
            k.entry_date,
            [b for b in free_bank if b.id not in used_b],
            amount_of=lambda b: b.amount,
            date_of=lambda b: b.op_date,
            label_of=lambda b: b.label,
            key_of=lambda b: b.line_no,
            deadline=deadline,
            max_nodes=max_nodes,
            stats=stats,
        )
        if r:
            lot, prefix, amb = r
            out.append(GroupProposal(lot, [k], prefix, amb))
            used_k.add(k.source_row)
            used_b.update(b.id for b in lot)
    return out, stats
