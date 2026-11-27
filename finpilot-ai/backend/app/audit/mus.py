"""Échantillonnage en unités monétaires (MUS) : taille d'échantillon et évaluation des résultats.

Méthode classique (facteurs de fiabilité de la loi de Poisson, « cell » / Stringer) :
- facteur UL(k, c) = λ tel que P(X ≤ k ; λ) = 1 − c (calculé par dichotomie, pas tiré d'une table) ;
- taille n = ⌈ valeur comptable × UL(0, c) / erreur tolérable ⌉, intervalle J = erreur tolérable / UL(0, c)
  (aucune erreur attendue ; l'erreur attendue n'est pas prise en charge dans cette version) ;
- éléments ≥ J (éléments clés) : anomalie retenue pour son montant réel, non extrapolée ;
- autres : taux d'anomalie t = (comptable − audité) / comptable, anomalie extrapolée = t × J ;
- précision de base = UL(0, c) × J ; limite supérieure (UML) = précision de base
  + Σ anomalie extrapolée_k × (UL(k, c) − UL(k − 1, c)) (rangées par ordre décroissant) + éléments clés.
Les surévaluations et sous-évaluations sont évaluées séparément. Le résultat est un calcul statistique ; la
conclusion appartient à l'auditeur.
"""

import math
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Any

Q = Decimal("0.01")
F = Decimal("0.0001")


def _poisson_cdf(k: int, lam: float) -> float:
    term = math.exp(-lam)
    total = term
    for i in range(1, k + 1):
        term *= lam / i
        total += term
    return total


def upper_limit_factor(k: int, confidence: Decimal) -> Decimal:
    """λ tel que P(X ≤ k) = 1 − confiance (borne supérieure de Poisson)."""
    target = 1 - float(confidence) / 100
    lo, hi = 0.0, 100.0 + 10 * k
    for _ in range(200):
        mid = (lo + hi) / 2
        if _poisson_cdf(k, mid) > target:
            lo = mid
        else:
            hi = mid
    return Decimal(str(round((lo + hi) / 2, 6))).quantize(F, ROUND_HALF_UP)


def sample_size(book_value: Decimal, tolerable: Decimal, confidence: Decimal) -> dict[str, Any]:
    if book_value <= 0 or tolerable <= 0:
        raise ValueError("Valeur comptable et erreur tolérable doivent être strictement positives.")
    rf = upper_limit_factor(0, confidence)
    n = int((book_value * rf / tolerable).to_integral_value(ROUND_CEILING))
    interval = (tolerable / rf).quantize(Q, ROUND_HALF_UP)
    return {
        "book_value": str(book_value),
        "tolerable": str(tolerable),
        "confidence": str(confidence),
        "reliability_factor": str(rf),
        "size": max(n, 1),
        "interval": str(interval),
        "formula": "n = ⌈ valeur comptable × UL(0, confiance) / erreur tolérable ⌉ ; "
        "intervalle = erreur tolérable / UL(0, confiance)",
        "limits": "Aucune erreur attendue prise en compte. Si des anomalies sont attendues, l'échantillon "
        "calculé est trop petit : à majorer selon le jugement de l'auditeur.",
    }


def _uml(
    projected: list[Decimal], key_total: Decimal, interval: Decimal, confidence: Decimal
) -> tuple[Decimal, Decimal, list[dict[str, str]]]:
    ranked = sorted((p for p in projected if p > 0), reverse=True)
    bp = (upper_limit_factor(0, confidence) * interval).quantize(Q, ROUND_HALF_UP)
    total = bp
    steps = []
    prev = upper_limit_factor(0, confidence)
    for k, pm in enumerate(ranked, start=1):
        cur = upper_limit_factor(k, confidence)
        add = (pm * (cur - prev)).quantize(Q, ROUND_HALF_UP)
        steps.append(
            {
                "rank": str(k),
                "projected": str(pm.quantize(Q)),
                "factor_increment": str(cur - prev),
                "allowance": str(add),
            }
        )
        total += add
        prev = cur
    return bp, (total + key_total).quantize(Q, ROUND_HALF_UP), steps


def evaluate(
    items: list[dict[str, Any]], interval: Decimal, confidence: Decimal, tolerable: Decimal
) -> dict[str, Any]:
    """items : {ref, book (Decimal > 0), audited (Decimal | None)}.

    Un élément non audité bloque l'évaluation."""
    pending = [i["ref"] for i in items if i.get("audited") is None]
    if pending:
        return {
            "status": "incomplete",
            "pending": pending,
            "reason": f"{len(pending)} élément(s) sans valeur auditée : évaluation impossible.",
        }
    over_proj: list[Decimal] = []
    under_proj: list[Decimal] = []
    key_over = key_under = Decimal(0)
    rows = []
    for i in items:
        book, aud = Decimal(i["book"]), Decimal(i["audited"])
        mis = book - aud
        key = book >= interval
        if key:
            proj = mis
            if mis > 0:
                key_over += mis
            elif mis < 0:
                key_under += -mis
            t = None
        else:
            t = (mis / book) if book != 0 else Decimal(0)
            t = max(min(t, Decimal(1)), Decimal(-1))
            proj = (t * interval).quantize(Q, ROUND_HALF_UP)
            if proj > 0:
                over_proj.append(proj)
            elif proj < 0:
                under_proj.append(-proj)
        rows.append(
            {
                "ref": i["ref"],
                "book": str(book),
                "audited": str(aud),
                "misstatement": str(mis),
                "key_item": key,
                "tainting": None if t is None else str(t.quantize(F)),
                "projected": str(proj),
            }
        )
    bp, uml_over, steps_over = _uml(over_proj, key_over, interval, confidence)
    _, uml_under, steps_under = _uml(under_proj, key_under, interval, confidence)
    exceeded = uml_over > tolerable or uml_under > tolerable
    return {
        "status": "evaluated",
        "interval": str(interval),
        "confidence": str(confidence),
        "tolerable": str(tolerable),
        "basic_precision": str(bp),
        "projected_over": str(sum(over_proj, Decimal(0)) + key_over),
        "projected_under": str(sum(under_proj, Decimal(0)) + key_under),
        "uml_over": str(uml_over),
        "uml_under": str(uml_under),
        "steps_over": steps_over,
        "steps_under": steps_under,
        "items": rows,
        "tolerable_exceeded": exceeded,
        "reading": (
            "La limite supérieure d'anomalies dépasse l'erreur "
            "tolérable : selon cette méthode, l'échantillon ne "
            "permet pas de conclure que la population est exempte d'anomalies significatives. Décision de "
            "l'auditeur (procédures complémentaires, ajustement, extension)."
            if exceeded
            else "La limite supérieure d'anomalies reste sous "
            "l'erreur tolérable au niveau de confiance retenu. "
            "Calcul statistique : la conclusion appartient à l'auditeur."
        ),
    }
