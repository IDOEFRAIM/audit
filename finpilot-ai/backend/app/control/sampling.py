"""Methodes de selection des tests de conformite (LOT C) : exhaustive, aleatoire reproductible, systematique, ciblee, manuelle.

Principes :
- l'ORDRE de la population est deterministe (rang d'import `seq`) ;
- l'aleatoire est REPRODUCTIBLE et independant de la version de Python : chaque element recoit la cle SHA-256(graine | reference | rang)
  et les `n` plus petites cles sont retenues (tirage sans remise) ; la graine est conservee ;
- la taille est CHOISIE par l'auditeur : aucune table normative n'est codee, aucun parametre n'est invente ;
- une selection ciblee, manuelle ou exhaustive n'est jamais presentee comme representative : `kind` distingue probabiliste /
  discretionnaire / exhaustif (une selection systematique est probabiliste sous reserve d'un point de depart documente)."""

import hashlib
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.errors import ValidationFailure

METHODS = {
    "exhaustive": "Sélection exhaustive",
    "random": "Sélection aléatoire reproductible",
    "systematic": "Sélection systématique",
    "targeted": "Sélection ciblée (critères explicites)",
    "manual": "Sélection manuelle motivée",
}
KINDS = {
    "exhaustive": "Exhaustive",
    "probabilistic": "Probabiliste",
    "judgmental": "Discrétionnaire (ciblée ou manuelle)",
}
KIND_OF = {
    "exhaustive": "exhaustive",
    "random": "probabilistic",
    "systematic": "probabilistic",
    "targeted": "judgmental",
    "manual": "judgmental",
}
LIMITS = {
    "exhaustive": "Tous les éléments de la population sont sélectionnés ; la complétude de la population reste à vérifier.",
    "random": "Tirage sans remise reproductible (graine conservée). Représentatif seulement si la population est complète et adéquate ; "
    "aucune extrapolation statistique n'est faite sans méthode adaptée, explicitement choisie et documentée.",
    "systematic": "Intervalle et point de départ documentés. Risque de biais si la population présente une périodicité alignée sur l'intervalle ; "
    "aucune extrapolation statistique sans méthode adaptée.",
    "targeted": "Sélection discrétionnaire fondée sur des critères explicites : NON représentative de la population ; ses résultats ne s'extrapolent pas.",
    "manual": "Sélection manuelle motivée : NON représentative de la population ; ses résultats ne s'extrapolent pas.",
}
OPS = {"eq", "ne", "gte", "lte", "gt", "lt", "contains", "between"}


def sort_key(ref: str, seq: int, seed: str) -> str:
    return hashlib.sha256(f"{seed}|{ref}|{seq}".encode()).hexdigest()


def _dec(v: Any) -> Decimal | None:
    try:
        return Decimal(str(v).replace(" ", "").replace(",", ".")) if v not in (None, "") else None
    except InvalidOperation:
        return None


def _value(item: dict[str, Any], field: str) -> Any:
    if field in {"amount", "date", "ref"}:
        return item.get(field)
    return (item.get("data") or {}).get(field)


def _match(item: dict[str, Any], c: dict[str, Any]) -> bool:  # noqa: PLR0911
    field, op, want = str(c.get("field")), str(c.get("op")), c.get("value")
    have = _value(item, field)
    pair: list[Any] = want if isinstance(want, list) else [want, want]
    if have in (None, ""):
        return False  # une donnee absente ne satisfait jamais un critere
    if op == "contains":
        return str(want).casefold() in str(have).casefold()
    if field == "date":
        dd = date.fromisoformat(str(have))
        if op == "between":
            d_lo, d_hi = date.fromisoformat(str(pair[0])), date.fromisoformat(str(pair[1]))
            return d_lo <= dd <= d_hi
        dw = date.fromisoformat(str(want))
        return {
            "eq": dd == dw,
            "ne": dd != dw,
            "gte": dd >= dw,
            "lte": dd <= dw,
            "gt": dd > dw,
            "lt": dd < dw,
        }[op]
    na, nb = _dec(have), _dec(pair[0])
    if na is not None and nb is not None:
        if op == "between":
            nhi = _dec(pair[1])
            return nhi is not None and nb <= na <= nhi
        return {
            "eq": na == nb,
            "ne": na != nb,
            "gte": na >= nb,
            "lte": na <= nb,
            "gt": na > nb,
            "lt": na < nb,
        }[op]
    if op in {"eq", "ne"}:
        return (str(have) == str(want)) == (op == "eq")
    return False


def check_criteria(criteria: Any) -> list[dict[str, Any]]:
    if not isinstance(criteria, list) or not criteria:
        raise ValidationFailure("Sélection ciblée : au moins un critère explicite est obligatoire.")
    out = []
    for c in criteria:
        if (
            not isinstance(c, dict)
            or not c.get("field")
            or c.get("op") not in OPS
            or c.get("value") in (None, "")
        ):
            raise ValidationFailure(
                "Critère de sélection invalide (champ, opérateur et valeur obligatoires)."
            )
        if c["op"] == "between" and not (isinstance(c["value"], list) and len(c["value"]) == 2):
            raise ValidationFailure("Critère « entre » : deux bornes attendues.")
        out.append({"field": str(c["field"]), "op": c["op"], "value": c["value"], "basis": c.get("basis")})
    return out


def select(
    method: str, items: list[dict[str, Any]], params: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Retourne (elements retenus dans l'ordre de selection, parametres normalises). `items` : [{ref, seq, date, amount, data}] trie par seq."""
    if method not in METHODS:
        raise ValidationFailure("Méthode de sélection inconnue.")
    pop = sorted(items, key=lambda i: i["seq"])
    n_pop = len(pop)
    if n_pop == 0:
        raise ValidationFailure("Population vide : aucune sélection possible.")
    if method == "exhaustive":
        return pop, {}
    if method == "random":
        size = params.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or size < 1:
            raise ValidationFailure(
                "Taille d'échantillon obligatoire (entier ≥ 1) : elle est choisie et justifiée par l'auditeur."
            )
        if size > n_pop:
            raise ValidationFailure(
                f"Taille d'échantillon ({size}) supérieure à la population ({n_pop}) : sélection sans remise impossible."
            )
        seed = str(params.get("seed") or "").strip()
        if not seed:
            raise ValidationFailure("Graine obligatoire : elle est conservée pour reproduire le tirage.")
        ranked = sorted(pop, key=lambda i: sort_key(i["ref"], i["seq"], seed))
        return ranked[:size], {"size": size, "seed": seed}
    if method == "systematic":
        k, start = params.get("interval"), params.get("start", 1)
        if not isinstance(k, int) or isinstance(k, bool) or k < 1:
            raise ValidationFailure("Intervalle obligatoire (entier ≥ 1) : il est documenté par l'auditeur.")
        if not isinstance(start, int) or isinstance(start, bool) or not 1 <= start <= k:
            raise ValidationFailure(
                "Point de départ invalide : entier compris entre 1 et l'intervalle (inclus)."
            )
        chosen = pop[start - 1 :: k]
        if not chosen:
            raise ValidationFailure("Intervalle supérieur à la population : aucun élément sélectionné.")
        size = params.get("size")
        if size is not None and size != len(chosen):
            raise ValidationFailure(
                f"Taille incohérente avec l'intervalle : {len(chosen)} élément(s) résultent de l'intervalle {k} et du départ {start}."
            )
        return chosen, {"interval": k, "start": start, "size": len(chosen)}
    if method == "targeted":
        crit = check_criteria(params.get("criteria"))
        chosen = [i for i in pop if all(_match(i, c) for c in crit)]
        if not chosen:
            raise ValidationFailure("Aucun élément ne satisfait les critères : la sélection ciblée est vide.")
        return chosen, {"criteria": crit}
    refs = params.get("refs")  # manuelle
    if not isinstance(refs, list) or not refs or not str(params.get("reason") or "").strip():
        raise ValidationFailure("Sélection manuelle : éléments et motivation de la démarche obligatoires.")
    by_ref: dict[str, dict[str, Any]] = {}
    for i in pop:
        by_ref.setdefault(i["ref"], i)
    missing = [r for r in refs if r not in by_ref]
    if missing:
        raise ValidationFailure(
            "Éléments absents de la population : " + ", ".join(map(str, missing[:5])) + "."
        )
    if len(set(refs)) != len(refs):
        raise ValidationFailure("Éléments sélectionnés en double.")
    return [by_ref[r] for r in refs], {"refs": list(refs), "reason": str(params["reason"]).strip()}
