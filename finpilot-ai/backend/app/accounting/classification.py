"""Classification EXPLICITE du bilan, déclarée par l'utilisateur pour un dossier.

Le moteur n'infère jamais la classification d'un compte : une catégorie non renseignée (`None`) est
« non renseignée », une catégorie vide (`[]`) est « aucun compte » (déclaré). Sans classification
suffisante, les dimensions de bilan (liquidité, structure, BFR, trésorerie) restent « Non évalué ».
La classification est déclarative : le moteur la contrôle (chevauchements, soldes, rapprochement
FRNG − BFR = trésorerie) mais ne la valide pas ; elle fait partie des règles de la version des données.
"""

import hashlib
import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

_PREFIX = re.compile(r"^\d{1,8}$")

# catégorie -> (libellé, côté du bilan, aide)
CATEGORIES: dict[str, tuple[str, str, str]] = {
    "equity": (
        "Capitaux propres",
        "liability",
        "Capital, réserves, report à nouveau… (le résultat de la période "
        "est ajouté si la balance contient des comptes 6/7)",
    ),
    "long_term_financial_debt": (
        "Dettes financières à long terme",
        "liability",
        "Emprunts et dettes financières hors concours bancaires courants",
    ),
    "fixed_assets_net": (
        "Actif immobilisé net",
        "asset",
        "Immobilisations ET leurs amortissements / "
        "dépréciations (soldes créditeurs) pour obtenir la valeur nette",
    ),
    "stocks": ("Stocks", "asset", "Stocks nets de dépréciations"),
    "operating_receivables": ("Créances d'exploitation", "asset", "Clients et comptes rattachés"),
    "other_current_assets": (
        "Autres actifs circulants",
        "asset",
        "Créances hors exploitation, charges constatées d'avance…",
    ),
    "treasury_assets": ("Trésorerie-actif", "asset", "Banques, caisses, valeurs à encaisser"),
    "operating_payables": (
        "Dettes d'exploitation",
        "liability",
        "Fournisseurs, dettes fiscales et sociales liées à l'exploitation",
    ),
    "other_current_liabilities": (
        "Autres dettes circulantes",
        "liability",
        "Dettes hors exploitation et hors financières à court terme",
    ),
    "short_term_financial_debt": (
        "Dettes financières à court terme",
        "liability",
        "Concours bancaires, échéances à moins d'un an",
    ),
}
CATEGORY_KEYS = list(CATEGORIES)


class BalanceClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Un préfixe de compte appartient à UNE catégorie. None = non renseignée ; [] = aucun compte.
    equity: list[str] | None = None
    long_term_financial_debt: list[str] | None = None
    fixed_assets_net: list[str] | None = None
    stocks: list[str] | None = None
    operating_receivables: list[str] | None = None
    other_current_assets: list[str] | None = None
    treasury_assets: list[str] | None = None
    operating_payables: list[str] | None = None
    other_current_liabilities: list[str] | None = None
    short_term_financial_debt: list[str] | None = None
    confirmed_by: str = Field(default="", max_length=120)  # personne qui déclare cette classification

    @field_validator(*CATEGORY_KEYS)
    @classmethod
    def _prefixes(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        clean = sorted({p.strip() for p in v if p.strip()})
        bad = [p for p in clean if not _PREFIX.match(p)]
        if bad:
            raise ValueError(f"Préfixe(s) de compte invalide(s) (chiffres uniquement) : {', '.join(bad)}")
        return clean

    def declared(self) -> dict[str, list[str]]:
        return {k: v for k in CATEGORY_KEYS if (v := getattr(self, k)) is not None}

    def missing(self) -> list[str]:
        return [k for k in CATEGORY_KEYS if getattr(self, k) is None]

    def overlaps(self) -> list[str]:
        """Préfixes qui se recouvrent entre deux catégories différentes (compte classé deux fois)."""
        items = [(k, p) for k, ps in self.declared().items() for p in ps]
        out: list[str] = []
        for i, (ka, pa) in enumerate(items):
            for kb, pb in items[i + 1 :]:
                if ka != kb and (pa.startswith(pb) or pb.startswith(pa)):
                    out.append(f"{pa} ({CATEGORIES[ka][0]}) / {pb} ({CATEGORIES[kb][0]})")
        return out

    def category_of(self, account: str) -> str | None:
        best: tuple[int, str] | None = None
        for k, ps in self.declared().items():
            for p in ps:
                if account.startswith(p) and (best is None or len(p) > best[0]):
                    best = (len(p), k)
        return best[1] if best else None

    def fingerprint(self) -> str:
        blob = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]


def suggestion() -> dict[str, Any]:
    """Point de départ NON VALIDÉ : seulement les préfixes déjà présents dans le mapping de travail.
    Rien n'est appliqué tant que l'utilisateur ne l'a pas enregistré lui-même."""
    from app.accounting.chart import AccountMapping

    m = AccountMapping()
    return {
        "note": "Proposition de travail issue du mapping simplifié ; à relire, corriger et compléter par un "
        "professionnel. Les autres catégories restent à renseigner. Rien n'est appliqué automatiquement.",
        "categories": {
            "fixed_assets_net": m.fixed_assets_prefixes,
            "stocks": m.stock_prefixes,
            "operating_receivables": m.customers_prefixes,
            "operating_payables": m.suppliers_prefixes,
            "treasury_assets": m.treasury_prefixes,
        },
    }
