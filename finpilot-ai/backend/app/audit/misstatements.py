"""Anomalies relevées (summary of audit differences) : écriture de correction proposée, effets, cumul.

L'effet d'une correction proposée est calculé à partir de ses lignes (jamais saisi à la main) :
- effet sur le résultat = Σ (crédit − débit) des lignes sur les comptes de gestion
  (préfixes produits / charges) ;
- effet sur les capitaux propres = effet sur le résultat + Σ (crédit − débit) des lignes sur les comptes de
  capitaux propres (préfixes du cycle « capitaux propres »).
Le cumul des anomalies non corrigées est comparé au seuil de signification ; l'appréciation reste à
l'auditeur.
"""

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.accounting.chart import matches

ZERO = Decimal(0)
Kind = Literal["factual", "judgmental", "projected"]
Status = Literal["proposed", "corrected", "uncorrected"]
KIND_LABEL = {"factual": "Factuelle", "judgmental": "De jugement", "projected": "Extrapolée"}
STATUS_LABEL = {"proposed": "Proposée", "corrected": "Corrigée par l'entité", "uncorrected": "Non corrigée"}


class AdjLine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account: str = Field(min_length=1, max_length=20, pattern=r"^[0-9A-Za-z]+$")
    debit: Decimal = Field(default=ZERO, ge=0)
    credit: Decimal = Field(default=ZERO, ge=0)

    @model_validator(mode="after")
    def _one_side(self) -> "AdjLine":
        if (self.debit == 0) == (self.credit == 0):
            raise ValueError("Chaque ligne a un montant au débit OU au crédit.")
        return self


class MisstatementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=3, max_length=4000)
    kind: Kind
    cycle: str | None = Field(default=None, max_length=40)
    lines: list[AdjLine] = Field(min_length=2, max_length=50)
    workpaper_id: str | None = Field(default=None, max_length=32)
    created_by: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _balanced(self) -> "MisstatementIn":
        d = sum((x.debit for x in self.lines), ZERO)
        c = sum((x.credit for x in self.lines), ZERO)
        if d != c:
            raise ValueError(f"Écriture de correction déséquilibrée (débit {d}, crédit {c}).")
        return self


def effects(
    lines: list[dict[str, Any]], pl_prefixes: list[str], equity_prefixes: list[str]
) -> dict[str, Decimal]:
    res = eq = ZERO
    amount = ZERO
    for ln in lines:
        d, c = Decimal(str(ln["debit"])), Decimal(str(ln["credit"]))
        amount += d
        if matches(ln["account"], pl_prefixes):
            res += c - d
        elif matches(ln["account"], equity_prefixes):
            eq += c - d
    return {"amount": amount, "effect_result": res, "effect_equity": res + eq}


def summary(rows: list[dict[str, Any]], overall: Decimal | None, trivial: Decimal | None) -> dict[str, Any]:
    """rows : {status, effect_result, effect_equity}. Cumul des non corrigées (et proposées non tranchées)."""
    open_rows = [r for r in rows if r["status"] in ("uncorrected", "proposed")]
    below = [r for r in open_rows if trivial is not None and abs(r["effect_result"]) < trivial]
    counted = [r for r in open_rows if r not in below]
    res = sum((r["effect_result"] for r in counted), ZERO)
    eq = sum((r["effect_equity"] for r in counted), ZERO)
    gross = sum((abs(r["effect_result"]) for r in counted), ZERO)
    out: dict[str, Any] = {
        "count": len(rows),
        "open": len(open_rows),
        "undecided": sum(1 for r in rows if r["status"] == "proposed"),
        "corrected": sum(1 for r in rows if r["status"] == "corrected"),
        "below_trivial": len(below),
        "net_effect_result": str(res),
        "net_effect_equity": str(eq),
        "gross_effect_result": str(gross),
        "overall_materiality": None if overall is None else str(overall),
    }
    if overall is not None:
        out["exceeds_materiality"] = abs(res) >= overall or gross >= overall
        out["reading"] = (
            "Le cumul des anomalies non corrigées atteint ou dépasse le seuil de signification (en net ou en "
            "brut) : incidence possible sur l'opinion, à apprécier par l'auditeur."
            if out["exceeds_materiality"]
            else "Le cumul des anomalies non corrigées reste sous le seuil de signification (net et brut). "
            "Appréciation qualitative à faire par l'auditeur."
        )
    else:
        out["exceeds_materiality"] = None
        out["reading"] = "Seuil de signification non défini : comparaison impossible."
    return out
