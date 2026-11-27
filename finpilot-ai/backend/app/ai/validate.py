"""Validation stricte de la sortie du modele : structure, faits cites, chiffres, references.

Un chiffre qui n'est pas justifie par un fait calcule => reponse REJETEE (repli deterministe).
Les nombres ecrits en toutes lettres ("trois", "cent") et les montants abreges ("millions", "mille")
sont rejetes. Limite connue : le LLM peut encore formuler une affirmation implicite non chiffree ;
l'etape suivante prevue est une reponse a gabarits dont les valeurs sont injectees par le moteur.
"""

import contextlib
import json
import re
from decimal import Decimal, InvalidOperation

from pydantic import ValidationError

from app.ai.facts import Fact
from app.ai.schemas import LLMAnswer


class RejectedAnswer(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_DATE = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b")
_TOKEN = re.compile(r"\d[\d   .,]*\d|\d")
_ABBREV = re.compile(r"\b(millions?|milliards?|mille|milliers?)\b", re.IGNORECASE)
# Nombres en toutes lettres : non verifiables contre les faits => refuses (le modele doit ecrire en chiffres).
_WORD_NUM = re.compile(
    r"\b(deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingts?|"
    r"trente|quarante|cinquante|soixante|quatre-vingts?|cents?|zéro|zero)\b", re.IGNORECASE)
_REGULATORY = re.compile(
    r"\b(article|art\.|acte\s+uniforme|d[ée]cret|loi\s+n|code\s+g[ée]n[ée]ral|cgi|ifrs|ias\s*\d|ohada|dgi"
    r"|conform[ée]ment)\b", re.IGNORECASE)
_SPACES = re.compile(r"[   ]")


def extract_json(raw: str) -> dict[str, object]:
    text = _THINK.sub("", raw).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise RejectedAnswer("invalid_structure", "Aucun objet JSON dans la réponse.")
    try:
        obj = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise RejectedAnswer("invalid_structure", f"JSON invalide : {exc.msg}") from exc
    if not isinstance(obj, dict):
        raise RejectedAnswer("invalid_structure", "La réponse n'est pas un objet JSON.")
    return obj


def parse_answer(raw: str) -> LLMAnswer:
    try:
        return LLMAnswer.model_validate(extract_json(raw))
    except ValidationError as exc:
        raise RejectedAnswer("invalid_structure", "Structure de réponse non conforme.") from exc


def _interpretations(token: str) -> list[tuple[Decimal, int]]:
    """Lectures possibles d'un nombre ecrit (separateurs francais ou anglais) : (valeur, decimales)."""
    s = _SPACES.sub("", token)
    out: list[tuple[Decimal, int]] = []
    for cand in {s.replace(".", "").replace(",", "."), s.replace(",", "")}:
        try:
            d = Decimal(cand)
        except InvalidOperation:
            continue
        exp = d.as_tuple().exponent
        out.append((abs(d), max(0, -exp) if isinstance(exp, int) else 0))
    return out


def numbers_in(text: str) -> list[str]:
    return _TOKEN.findall(_DATE.sub(" ", text))


def allowed_numbers(facts: list[Fact]) -> list[Decimal]:
    """Nombres justifies : valeurs calculees + codes de compte + chiffres des champs generes par le
    serveur (periode, note). JAMAIS les libelles issus des fichiers importes (non fiables)."""
    allowed: list[Decimal] = []
    for f in facts:
        if f.value is not None:
            with contextlib.suppress(InvalidOperation):
                allowed.append(abs(Decimal(f.value)))
        for s in (f.period, f.note, f.account_code, f.label):
            if s:
                for tok in numbers_in(s):
                    allowed.extend(v for v, _ in _interpretations(tok))
        if f.period:
            for tok in _TOKEN.findall(f.period):
                allowed.extend(v for v, _ in _interpretations(tok))
    return allowed


def unjustified_numbers(text: str, allowed: list[Decimal]) -> list[str]:
    bad: list[str] = []
    for tok in numbers_in(text):
        ok = False
        for val, decimals in _interpretations(tok):
            tol = Decimal("0.5") if decimals == 0 else Decimal(1) / (Decimal(10) ** decimals) / 2
            if any(abs(val - a) <= tol for a in allowed):
                ok = True
                break
        if not ok:
            bad.append(tok)
    return bad


def answer_texts(a: LLMAnswer) -> list[str]:
    return [c.text for c in a.observations] + a.interpretations + a.hypotheses + a.checks


def validate_answer(a: LLMAnswer, facts: list[Fact]) -> None:
    by_id = {f.id for f in facts}
    if not a.observations and not a.interpretations:
        raise RejectedAnswer("invalid_structure", "Réponse vide.")
    for c in a.observations:
        unknown = [i for i in c.fact_ids if i not in by_id]
        if unknown:
            raise RejectedAnswer("unknown_fact", f"Faits cités inexistants : {unknown}")
    allowed = allowed_numbers(facts)
    for text in answer_texts(a):
        if _ABBREV.search(text):
            raise RejectedAnswer("numeric_validation_failed", "Montant abrégé en lettres interdit.")
        if _WORD_NUM.search(text):
            raise RejectedAnswer("numeric_validation_failed",
                                 "Nombre écrit en toutes lettres : non vérifiable, interdit.")
        if _REGULATORY.search(text):
            raise RejectedAnswer("unsupported_reference",
                                 "Référence réglementaire non fournie par les données.")
        bad = unjustified_numbers(text, allowed)
        if bad:
            raise RejectedAnswer("numeric_validation_failed", f"Chiffres non justifiés : {bad}")
