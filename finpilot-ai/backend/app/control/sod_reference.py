"""Bibliotheque INITIALE et MINIMALE de regles d'incompatibilite PROPOSEES par FinPilot (LOT D).

Ce sont des propositions a examiner, pas des incompatibilites universelles : un cumul peut etre justifie par la taille de l'entite, la
nature du processus ou des controles compensatoires. Aucune regle n'est appliquee a une mission sans decision de l'auditeur
(adoption puis activation motivee). Les identifiants sont stables ; toute evolution de la bibliotheque change `LIBRARY_VERSION`."""

from typing import Any

LIBRARY_VERSION = "sod-0.1"
LIBRARY_NOTE = (
    "Règles PROPOSÉES par FinPilot AI, non normatives et non validées professionnellement : elles ne s'appliquent qu'après décision "
    "motivée de l'auditeur (adoption, activation). Un cumul n'est pas nécessairement une faiblesse : il peut être justifié par la taille "
    "de l'entité, la nature du processus ou l'existence de contrôles compensatoires."
)

SCOPE_MODES = {
    "process": "Au sein d'un même processus",
    "cycle": "Au sein d'un même cycle",
    "cross_process": "Transversal (tous processus d'une même personne)",
}

LIBRARY: list[dict[str, Any]] = [
    {
        "key": "SOD-01", "title": "Initiation et autorisation d'une même opération", "nature_a": "initiation", "nature_b": "authorisation", "domain": "Opérations",
        "description": "Une même personne initie une opération puis l'autorise : la demande n'est pas soumise à un regard indépendant.",
        "scope_mode": "process", "compensating_hints": ["Revue indépendante a posteriori de la direction", "Plafond d'autorisation hiérarchique"],
    },
    {
        "key": "SOD-02", "title": "Exécution et autorisation", "nature_a": "execution", "nature_b": "authorisation", "domain": "Opérations",
        "description": "Une même personne exécute l'opération et l'autorise.", "scope_mode": "process",
        "compensating_hints": ["Revue indépendante a posteriori", "Double validation"],
    },
    {
        "key": "SOD-03", "title": "Exécution et revue de son propre travail", "nature_a": "execution", "nature_b": "review", "domain": "Revue",
        "description": "Une même personne exécute une opération et en revoit le résultat.", "scope_mode": "process",
        "compensating_hints": ["Revue par un supérieur hiérarchique", "Contrôle de cohérence automatisé"],
    },
    {
        "key": "SOD-04", "title": "Conservation d'un actif et enregistrement comptable", "nature_a": "custody", "nature_b": "recording", "domain": "Actifs",
        "description": "Une même personne détient l'actif (stocks, caisse, immobilisation) et en tient l'enregistrement.", "scope_mode": "process",
        "compensating_hints": ["Inventaire physique indépendant", "Rapprochement par une tierce personne"],
    },
    {
        "key": "SOD-05", "title": "Enregistrement et rapprochement", "nature_a": "recording", "nature_b": "reconciliation", "domain": "Comptabilité",
        "description": "Une même personne enregistre les opérations puis réalise le rapprochement correspondant.", "scope_mode": "process",
        "compensating_hints": ["Revue du rapprochement par un tiers"],
    },
    {
        "key": "SOD-06", "title": "Conservation et contrôle d'inventaire", "nature_a": "custody", "nature_b": "control", "domain": "Actifs",
        "description": "Une même personne garde l'actif et contrôle son inventaire.", "scope_mode": "process",
        "compensating_hints": ["Comptage contradictoire", "Inventaire tournant par un tiers"],
    },
    {
        "key": "SOD-07", "title": "Validation et enregistrement", "nature_a": "validation", "nature_b": "recording", "domain": "Données sensibles",
        "description": "Une même personne valide une donnée sensible (ex. fiche fournisseur, paramètre) et l'enregistre.", "scope_mode": "process",
        "compensating_hints": ["Revue périodique des modifications"],
    },
    {
        "key": "SOD-08", "title": "Autorisation et conservation (transversal)", "nature_a": "authorisation", "nature_b": "custody", "domain": "Actifs",
        "description": "Une même personne autorise des sorties d'actifs et les détient, quel que soit le processus (analyse transversale à examiner).",
        "scope_mode": "cross_process", "compensating_hints": ["Revue des mouvements par la direction"],
    },
]


def by_key(key: str) -> dict[str, Any] | None:
    return next((r for r in LIBRARY if r["key"] == key), None)


def library() -> dict[str, Any]:
    return {"version": LIBRARY_VERSION, "note": LIBRARY_NOTE, "rules": LIBRARY, "scope_modes": SCOPE_MODES}
