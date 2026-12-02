"""Moteur d'audit : tests déterministes sur le journal et échantillonnage reproductible. Fonctions pures.

Un test d'audit produit des EXCEPTIONS À EXAMINER, jamais une conclusion : seule la revue de l'auditeur
(saisie humaine, nominative) conclut. Aucune qualification d'irrégularité ou de fraude. Les seuils sont de
travail et non normatifs. Les montants restent des Decimal.
"""

import math
import random
import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.audit import jet
from app.audit.engine_types import AuditLine, line_dict

ZERO = Decimal(0)
MAX_EXCEPTIONS = 100
BENFORD_MIN = 300
LIMITS = "Test de dépistage : une exception est un point à examiner, pas une irrégularité."

__all__ = ["AuditLine", "META", "SampleSpec", "TestParams", "TestResult", "draw_sample", "run_test"]


class TestParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    round_base: int = Field(default=1000, ge=10, le=10_000_000)
    period_end_days: int = Field(default=5, ge=1, le=31)
    period_end: date | None = None  # défaut : fin de la mission
    pair_prefix_len: int = Field(default=2, ge=1, le=6)
    rare_pair_max_pct: Decimal = Field(default=Decimal(2), gt=0, le=50)
    keywords: list[str] = Field(default_factory=lambda: list(jet.DEFAULT_KEYWORDS), max_length=100)
    near_band_pct: Decimal = Field(default=Decimal(10), gt=0, le=50)
    near_threshold: Decimal | None = Field(default=None, gt=0)  # défaut : seuil de travail
    reversal_days: int = Field(default=10, ge=1, le=60)


class TestResult(BaseModel):
    code: str
    label: str
    objective: str
    formula: str
    status: Literal["completed", "not_applicable", "insufficient"]
    reason: str | None = None
    population: int = 0
    population_amount: str = "0"
    exceptions_count: int = 0
    truncated: bool = False
    exceptions: list[dict[str, Any]] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)
    limits: str = LIMITS


META: dict[str, tuple[str, str, str]] = {
    "unbalanced_entries": (
        "Écritures déséquilibrées",
        "Vérifier que chaque pièce est équilibrée (Σ débit = Σ crédit).",
        "Par pièce : |Σ débit − Σ crédit| > 0",
    ),
    "duplicate_lines": (
        "Lignes en double",
        "Repérer des lignes identiques dans des pièces différentes ou répétées dans une même pièce.",
        "Même (compte, date, débit, crédit) dans ≥ 2 pièces, ou ≥ 2 fois avec le même libellé dans une pièce",
    ),
    "sequence_gaps": (
        "Trous dans la numérotation",
        "Repérer des numéros de pièce manquants dans une séquence continue.",
        "Numéros attendus entre min et max d'un même préfixe, absents du journal",
    ),
    "round_amounts": (
        "Montants ronds",
        "Repérer des montants multiples d'une base ronde au-dessus du seuil de signification.",
        "montant mod base = 0 et montant ≥ seuil de signification",
    ),
    "period_end": (
        "Écritures de fin de période",
        "Repérer les écritures significatives des derniers jours (séparation des exercices).",
        "date > fin de période − N jours et montant ≥ seuil de signification",
    ),
    "above_materiality": (
        "Éléments clés au-dessus du seuil",
        "Lister les lignes dont le montant atteint le seuil de signification (revue exhaustive).",
        "débit + crédit ≥ seuil de signification",
    ),
    "missing_description": (
        "Libellé absent",
        "Repérer les lignes significatives sans libellé exploitable.",
        "libellé vide et montant ≥ seuil de signification",
    ),
    "benford": (
        "Loi de Benford (premier chiffre)",
        "Comparer la distribution des premiers chiffres des montants à la loi de Benford.",
        "MAD = moyenne des |fréquence observée − log10(1 + 1/d)|, d = 1..9",
    ),
    "rare_account_pairs": (
        "Paires de comptes rares",
        "Repérer les associations débit → crédit (racines de comptes) inhabituelles dans le dossier.",
        "part des pièces contenant la paire ≤ seuil (%) ; racine = N premiers chiffres",
    ),
    "sensitive_keywords": (
        "Libellés sensibles",
        "Repérer les écritures significatives dont le libellé "
        "évoque une correction, une annulation, un divers.",
        "libellé contenant un mot de la liste (sans accents ni casse) et montant ≥ seuil de travail",
    ),
    "near_threshold": (
        "Montants juste sous un seuil",
        "Repérer des montants situés juste sous un seuil (fractionnement possible).",
        "seuil × (1 − bande %) ≤ montant < seuil",
    ),
    "weekend_entries": (
        "Écritures du week-end",
        "Repérer les écritures significatives datées un samedi ou un dimanche.",
        "jour = samedi ou dimanche et montant ≥ seuil de travail",
    ),
    "post_closing_reversals": (
        "Contre-passations après clôture",
        "Repérer les pièces de fin d'exercice contre-passées "
        "juste après la clôture (séparation des exercices).",
        "pièce dans ]clôture − N j ; clôture] dont l'inverse exact est passé dans ]clôture ; clôture + N j]",
    ),
}
META["unsupported_entries"] = (
    "Écritures sans pièce justificative",
    "Lister les pièces comptables significatives auxquelles aucun document justificatif n'est rattaché.",
    "pièce sans document rattaché (gestion documentaire) et montant de la pièce ≥ seuil de travail",
)
EXTENDED_WINDOW = {"post_closing_reversals"}  # tests qui lisent aussi les jours suivant la clôture


_line_dict = line_dict


def _result(
    code: str,
    lines: list[AuditLine],
    excs: list[dict[str, Any]],
    params: dict[str, Any],
    summary: dict[str, Any] | None = None,
) -> TestResult:
    label, objective, formula = META[code]
    return TestResult(
        code=code,
        label=label,
        objective=objective,
        formula=formula,
        status="completed",
        population=len(lines),
        population_amount=str(sum((ln.amount for ln in lines), ZERO)),
        exceptions_count=len(excs),
        truncated=len(excs) > MAX_EXCEPTIONS,
        exceptions=excs[:MAX_EXCEPTIONS],
        summary=summary or {},
        params=params,
    )


def _refused(
    code: str,
    status: Literal["not_applicable", "insufficient"],
    reason: str,
    lines: list[AuditLine],
    params: dict[str, Any],
) -> TestResult:
    label, objective, formula = META[code]
    return TestResult(
        code=code,
        label=label,
        objective=objective,
        formula=formula,
        status=status,
        reason=reason,
        population=len(lines),
        params=params,
    )


def _unbalanced(lines: list[AuditLine]) -> list[dict[str, Any]]:
    by: dict[str, list[AuditLine]] = defaultdict(list)
    for ln in lines:
        by[ln.entry_id].append(ln)
    out = []
    for eid, grp in sorted(by.items()):
        gap = sum((g.debit - g.credit for g in grp), ZERO)
        if gap != 0:
            out.append(_line_dict(grp[0], f"Pièce {eid} : écart débit − crédit = {gap}"))
    return out


_SEQ = re.compile(r"^(.*?)(\d+)$")  # préfixe quelconque (ex. « VT-2024-0050 ») puis numéro de fin


def _gaps(lines: list[AuditLine]) -> tuple[list[dict[str, Any]], str | None, dict[str, Any]]:
    ids = sorted({ln.entry_id for ln in lines})
    parsed: dict[tuple[str, int], list[int]] = defaultdict(list)
    ok = 0
    for i in ids:
        m = _SEQ.match(i)
        if m:
            ok += 1
            parsed[(m.group(1), len(m.group(2)))].append(int(m.group(2)))
    if not ids or ok < 0.8 * len(ids):
        return [], "Numéros de pièce non séquentiels (préfixe + nombre) : test non applicable.", {}
    out: list[dict[str, Any]] = []
    for (prefix, width), nums in sorted(parsed.items()):
        have = set(nums)
        missing = [n for n in range(min(nums), max(nums) + 1) if n not in have]
        for n in missing:
            out.append(
                {
                    "source_row": None,
                    "entry_id": f"{prefix}{n:0{width}d}",
                    "entry_date": None,
                    "account_code": None,
                    "debit": None,
                    "credit": None,
                    "detail": f"Numéro manquant entre {prefix}{min(nums):0{width}d} et "
                    f"{prefix}{max(nums):0{width}d} (peut relever d'une autre période)",
                }
            )
    return out, None, {"sequences": len(parsed)}


def _benford(lines: list[AuditLine]) -> tuple[dict[str, Any], str | None]:
    digits = []
    for ln in lines:
        s = str(ln.amount.copy_abs()).lstrip("0.").replace(".", "")
        if s and s[0].isdigit() and ln.amount != 0:
            digits.append(int(s[0]))
    n = len(digits)
    if n < BENFORD_MIN:
        return {"n": n}, f"{n} montants : minimum {BENFORD_MIN} requis pour lire une distribution."
    rows = []
    mad = 0.0
    for d in range(1, 10):
        obs = digits.count(d) / n
        exp = math.log10(1 + 1 / d)
        mad += abs(obs - exp)
        rows.append(
            {"digit": d, "observed": round(obs, 4), "expected": round(exp, 4), "count": digits.count(d)}
        )
    mad /= 9
    if mad < 0.006:
        band = "conformité proche"
    elif mad < 0.012:
        band = "conformité acceptable"
    elif mad < 0.015:
        band = "conformité marginale"
    else:
        band = "non-conformité apparente"
    return {
        "n": n,
        "mad": round(mad, 5),
        "band": band,
        "digits": rows,
        "reading": "Seuils indicatifs de lecture (Nigrini), non normatifs. Un écart n'indique pas une "
        "irrégularité : il peut venir de la nature des montants (barèmes, prix fixes).",
    }, None


def run_test(
    code: str,
    lines: list[AuditLine],
    materiality: Decimal,
    params: TestParams,
    supported: set[str] | None = None,
) -> TestResult:
    if code not in META:
        raise ValueError(f"Test inconnu : {code}")
    p: dict[str, Any] = {"threshold": str(materiality)}
    if not lines:
        return _refused(code, "insufficient", "Aucune écriture dans le périmètre de la mission.", lines, p)
    if code == "unbalanced_entries":
        return _result(code, lines, _unbalanced(lines), p)
    if code == "duplicate_lines":
        return _result(code, lines, jet.duplicates(lines), p)
    if code == "unsupported_entries":
        return _result(
            code,
            lines,
            jet.unsupported(lines, supported or set(), materiality),
            p,
            {"pieces_with_document": len({ln.entry_id for ln in lines} & (supported or set()))},
        )
    if code == "rare_account_pairs":
        p.update(pair_prefix_len=params.pair_prefix_len, rare_pair_max_pct=str(params.rare_pair_max_pct))
        excs, summ = jet.rare_account_pairs(lines, params.pair_prefix_len, params.rare_pair_max_pct)
        return _result(code, lines, excs, p, summ)
    if code == "sensitive_keywords":
        p["keywords"] = params.keywords
        return _result(code, lines, jet.sensitive_keywords(lines, params.keywords, materiality), p)
    if code == "near_threshold":
        thr = params.near_threshold or materiality
        p.update(near_threshold=str(thr), near_band_pct=str(params.near_band_pct))
        return _result(code, lines, jet.near_threshold(lines, thr, params.near_band_pct), p)
    if code == "weekend_entries":
        return _result(code, lines, jet.weekend_entries(lines, materiality), p)
    if code == "post_closing_reversals":
        end = params.period_end or max(ln.entry_date for ln in lines)
        p.update(period_end=end.isoformat(), reversal_days=params.reversal_days)
        inside = [ln for ln in lines if ln.entry_date <= end]
        r = _result(
            code, inside, jet.post_closing_reversals(lines, end, params.reversal_days, materiality), p
        )
        r.summary = {"lines_after_closing_read": len(lines) - len(inside)}
        return r
    if code == "sequence_gaps":
        excs, why, summ = _gaps(lines)
        if why:
            return _refused(code, "not_applicable", why, lines, p)
        return _result(code, lines, excs, p, summ)
    if code == "benford":
        summ, why = _benford(lines)
        if why:
            r = _refused(code, "insufficient", why, lines, p)
            r.summary = summ
            return r
        return _result(code, lines, [], p, summ)
    if code == "round_amounts":
        p["round_base"] = params.round_base
        base = Decimal(params.round_base)
        rounds = [ln for ln in lines if ln.amount >= base and ln.amount % base == 0]
        excs = [
            _line_dict(ln, f"Montant rond (multiple de {params.round_base})")
            for ln in sorted(rounds, key=lambda x: -x.amount)
            if ln.amount >= materiality
        ]
        share = round(len(rounds) / len(lines), 4)
        return _result(code, lines, excs, p, {"round_lines": len(rounds), "share": share})
    if code == "period_end":
        end = params.period_end or max(ln.entry_date for ln in lines)
        start = end - timedelta(days=params.period_end_days)
        p.update(period_end=end.isoformat(), period_end_days=params.period_end_days)
        sel = [ln for ln in lines if start < ln.entry_date <= end and ln.amount >= materiality]
        return _result(
            code,
            lines,
            [
                _line_dict(
                    ln,
                    f"Écriture significative à moins de "
                    f"{params.period_end_days} jour(s) de la fin de période ({end})",
                )
                for ln in sorted(sel, key=lambda x: (-x.amount, x.source_row))
            ],
            p,
        )
    if code == "above_materiality":
        sel = sorted(
            (ln for ln in lines if ln.amount >= materiality), key=lambda x: (-x.amount, x.source_row)
        )
        return _result(code, lines, [_line_dict(ln, "Montant ≥ seuil de signification") for ln in sel], p)
    sel2 = [ln for ln in lines if not (ln.description or "").strip() and ln.amount >= materiality]
    return _result(
        code,
        lines,
        [_line_dict(ln, "Libellé absent") for ln in sorted(sel2, key=lambda x: (-x.amount, x.source_row))],
        p,
    )


# ---------- échantillonnage ----------


class SampleSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["random", "mus"]
    size: int | None = Field(default=None, ge=1, le=1000)  # aléatoire : taille ; MUS : ignoré
    interval: Decimal | None = Field(default=None, gt=0)  # MUS : intervalle d'échantillonnage
    seed: int | None = Field(default=None, ge=0, le=2**31)
    min_amount: Decimal = Field(default=ZERO, ge=0)


def draw_sample(lines: list[AuditLine], spec: SampleSpec, seed: int) -> dict[str, Any]:
    """Échantillon reproductible : même population + mêmes paramètres + même graine = même sélection."""
    pop = sorted(
        (ln for ln in lines if ln.amount > 0 and ln.amount >= spec.min_amount), key=lambda x: x.source_row
    )
    total = sum((ln.amount for ln in pop), ZERO)
    chosen: list[tuple[AuditLine, str]] = []
    if spec.method == "random":
        if spec.size is None:
            raise ValueError("Taille d'échantillon requise.")
        k = min(spec.size, len(pop))
        rng = random.Random(seed)  # noqa: S311 - tirage reproductible, pas cryptographique
        picked = rng.sample(range(len(pop)), k) if k else []
        chosen = [(pop[i], "tirage aléatoire") for i in sorted(picked)]
    else:
        if spec.interval is None:
            raise ValueError("Intervalle requis pour la sélection par unité monétaire.")
        itv = spec.interval
        rnd = random.Random(seed)  # noqa: S311 - reproductible, pas cryptographique
        start = Decimal(str(rnd.random())) * itv  # départ aléatoire dans le 1er intervalle
        cum = ZERO
        nxt = start
        for ln in pop:
            hi = cum + ln.amount
            cum = hi
            if ln.amount >= itv:
                chosen.append((ln, "élément clé (≥ intervalle)"))
                while nxt < hi:
                    nxt += itv
                continue
            if nxt < hi:
                chosen.append((ln, "unité monétaire tirée"))
                while nxt < hi:
                    nxt += itv
    items = [_line_dict(ln, why) for ln, why in chosen]
    return {
        "method": spec.method,
        "seed": seed,
        "population": len(pop),
        "population_amount": str(total),
        "selected": len(items),
        "selected_amount": str(sum((ln.amount for ln, _ in chosen), ZERO)),
        "items": items,
        "params": spec.model_dump(mode="json") | {"seed": seed},
        "limits": "Sélection reproductible (graine enregistrée). Elle n'extrapole aucun résultat à la "
        "population : l'évaluation statistique est de la responsabilité de l'auditeur.",
    }
