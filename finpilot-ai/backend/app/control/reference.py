"""Referentiels PROPOSES du LOT A (D17 : a valider par un professionnel avant usage reel ; aucune conformite normative affirmee).
Aucune valeur n'est un seuil, une table normative ni un jugement : ce sont des libelles de travail, modifiables par l'auditeur."""

from typing import Any

REFERENTIAL_VERSION = "lot-a-0.1"
REFERENTIAL_STATUS = (
    "Référentiel PROPOSÉ par FinPilot (libellés de travail) : non validé par un professionnel ; chaque élément retenu "
    "reste une décision de l'auditeur."
)

CONTROL_TYPES = {"preventive": "Préventif", "detective": "Détectif", "unknown": "Non déterminé"}
EXECUTION_MODES = {
    "manual": "Manuel",
    "automatic": "Automatique",
    "system_dependent": "Manuel dépendant d'un système",
    "unknown": "Non déterminé",
}
FREQUENCY_BASES = {"declared": "Déclarée", "planned": "Prévue", "observed": "Observée", "unknown": "Inconnue"}
CANDIDATE_STATES = {"candidate": "À traiter", "linked": "Rattaché à un contrôle", "rejected": "Écarté"}
OBJECTIVE_STATUSES = {"candidate": "Proposé", "retained": "Retenu", "rejected": "Écarté"}
SOURCE_STATES = {
    "up_to_date": "À jour",
    "modified": "Source modifiée",
    "deleted": "Source supprimée",
    "inaccessible": "Source inaccessible",
    "replaced": "Source remplacée",
}
REVIEW_STATES = {"draft": "Brouillon", "in_review": "En revue", "validated": "Validé", "reopened": "Rouvert"}
BASES = {
    "planned": "Prévu (procédure, cartographie)",
    "declared": "Déclaré (entretien)",
    "observed": "Observé",
    "documented": "Documenté",
    "historical": "Historique (ancienne saisie)",
}
KINDS = {
    "process_node": "Cartographie",
    "procedure_step": "Procédure",
    "observation": "Observation",
    "interview": "Entretien",
    "system": "Système d'information",
    "legacy_control": "Ancienne évaluation du contrôle interne",
}
# Champs dont la modification crée une NOUVELLE VERSION du contrôle (le reste est annotation).
VERSIONED_FIELDS = [
    "title", "description", "objective_ids", "risk_ids", "cycle_keys", "process_ids", "activity_refs", "actor_ids",
    "system_ids", "control_type", "execution_mode", "frequency", "frequency_basis", "trigger", "execution_description",
    "expected_documents", "planned_exceptions", "limits", "unknown_fields",
]  # fmt: skip
CONTROL_FIELDS = VERSIONED_FIELDS + ["evidence_ids"]
OBJECTIVE_FIELDS = [
    "title", "description", "risk_ids", "assertions", "cycle_keys", "plan_objective_ids", "process_ids", "rationale",
    "evidence_ids",
]  # fmt: skip
UNKNOWN_FIELD_KEYS = [
    "frequency",
    "control_type",
    "execution_mode",
    "actor_ids",
    "trigger",
    "expected_documents",
]

# Bibliotheque PROPOSEE d'objectifs de controle par assertion (selection deterministe ; a retenir/adapter par l'auditeur).
OBJECTIVE_LIBRARY: dict[str, dict[str, str]] = {
    "existence": {"title": "Les éléments enregistrés existent réellement à la date de clôture"},
    "occurrence": {
        "title": "Les opérations enregistrées correspondent à des opérations réelles et autorisées"
    },
    "completeness": {"title": "Toutes les opérations qui doivent être enregistrées le sont"},
    "accuracy": {
        "title": "Les opérations sont enregistrées pour leur montant exact et dans les bons comptes"
    },
    "valuation": {
        "title": "Les éléments sont évalués selon les règles applicables et dépréciés si nécessaire"
    },
    "rights_obligations": {
        "title": "L'entité détient les droits et supporte les obligations qu'elle enregistre"
    },
    "cutoff": {"title": "Les opérations sont rattachées à la bonne période"},
    "classification": {"title": "Les opérations sont classées dans les comptes appropriés"},
    "presentation": {"title": "Les informations sont présentées de manière complète et compréhensible"},
}

CAVEATS = [
    "Un contrôle identifié n'est ni conçu, ni mis en œuvre, ni efficace : ces statuts sont indépendants et restent « non évalué » en LOT A.",
    "L'absence de preuve ne permet jamais une conclusion positive ; une information inconnue n'est pas une réponse négative.",
    "Une lacune documentaire de la matrice n'est pas une faiblesse du contrôle interne.",
    "Aucune efficacité n'est calculée ; aucun niveau de risque n'est modifié automatiquement.",
]


def label(table: dict[str, str], key: str | None) -> str | None:
    return table.get(key, key) if key else None


def meta() -> dict[str, Any]:
    return {
        "referential_version": REFERENTIAL_VERSION,
        "referential_status": REFERENTIAL_STATUS,
        "control_types": CONTROL_TYPES,
        "execution_modes": EXECUTION_MODES,
        "source_states": SOURCE_STATES,
        "candidate_states": CANDIDATE_STATES,
        "objective_statuses": OBJECTIVE_STATUSES,
        "bases": BASES,
        "kinds": KINDS,
        "caveats": CAVEATS,
    }
