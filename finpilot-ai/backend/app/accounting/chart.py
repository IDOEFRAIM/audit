"""Mapping comptable configurable. Premiere prise en charge, PRUDENTE, de SYSCOHADA.

Les prefixes ci-dessous sont des hypotheses de travail explicites, pas une assertion de
conformite : l'utilisateur peut les surcharger. Le referentiel n'est jamais deduit du pays ;
il doit etre choisi sur l'organisation (Organization.chart_of_accounts).
"""

from pydantic import BaseModel, Field

MAPPING_DISCLAIMER = (
    "Mapping simplifié par préfixes de comptes (hypothèses de travail) : il ne constitue ni un plan "
    "SYSCOHADA exhaustif ni un référentiel validé ; à faire valider par un professionnel."
)


class AccountMapping(BaseModel):
    name: str = "SYSCOHADA"
    disclaimer: str = MAPPING_DISCLAIMER
    # Compte de resultat : activites ordinaires uniquement (classes 6 et 7).
    # La classe 8 (HAO, impots sur le resultat) est volontairement exclue.
    revenue_prefixes: list[str] = Field(default_factory=lambda: ["7"])
    expense_prefixes: list[str] = Field(default_factory=lambda: ["6"])
    commercial_sales_prefixes: list[str] = Field(default_factory=lambda: ["701"])
    commercial_purchases_prefixes: list[str] = Field(default_factory=lambda: ["601"])
    stock_variation_prefixes: list[str] = Field(default_factory=lambda: ["6031"])
    # Bilan / tresorerie
    customers_prefixes: list[str] = Field(default_factory=lambda: ["411"])
    suppliers_prefixes: list[str] = Field(default_factory=lambda: ["401"])
    stock_prefixes: list[str] = Field(default_factory=lambda: ["3"])
    treasury_prefixes: list[str] = Field(default_factory=lambda: ["52", "53", "57"])
    stable_resources_prefixes: list[str] = Field(default_factory=lambda: ["1"])
    fixed_assets_prefixes: list[str] = Field(default_factory=lambda: ["2"])
    # Vide par defaut : les dettes a court terme ne sont pas identifiables sans choix explicite.
    current_liabilities_prefixes: list[str] = Field(default_factory=list)
    # Libelles indicatifs des categories de charges (2 premiers chiffres).
    expense_categories: dict[str, str] = Field(default_factory=lambda: {
        "60": "Achats et variations de stocks", "61": "Transports",
        "62": "Services extérieurs A", "63": "Services extérieurs B",
        "64": "Impôts et taxes", "65": "Autres charges", "66": "Charges de personnel",
        "67": "Frais financiers", "68": "Dotations aux amortissements",
        "69": "Dotations aux provisions",
    })


MAPPINGS: dict[str, AccountMapping] = {"SYSCOHADA": AccountMapping()}


def matches(code: str, prefixes: list[str]) -> bool:
    return any(code.startswith(p) for p in prefixes)


def get_mapping(chart_of_accounts: str | None) -> AccountMapping | None:
    if not chart_of_accounts:
        return None
    return MAPPINGS.get(chart_of_accounts.strip().upper())
