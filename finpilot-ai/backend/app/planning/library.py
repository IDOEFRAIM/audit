"""Bibliotheques de la planification : cycles, assertions, objectifs, travaux types, roles, niveaux.

IMPORTANT (honnetete methodologique) : ces bibliotheques sont des CHOIX DE CONCEPTION de FinPilot, inspires de la
pratique courante et des notions de la norme ISA 300 (planification), ISA 315 (risques), ISA 320 (seuil de
signification) et ISA 330 (reponses aux risques). Elles ne reproduisent aucune exigence normative, ne constituent
pas un programme conforme a une norme et n'ont PAS ete validees par un professionnel. L'auditeur les adapte.
"""

from typing import Any

LIBRARY_NOTE = (
    "Bibliothèque de travail proposée par FinPilot (choix de conception, inspirée de la pratique courante et "
    "des notions des normes ISA 300, 315, 320 et 330). Elle ne constitue pas une exigence normative, n'affirme "
    "aucune conformité et n'a pas été validée par un professionnel : l'auditeur l'adapte et la valide."
)

# ---------- statuts et niveaux ----------
MISSION_STATUSES = {
    "draft": "Brouillon",
    "in_preparation": "En préparation",
    "to_complete": "À compléter",
    "in_review": "En revue",
    "to_correct": "À corriger",
    "validated": "Validée",
    "to_revise": "À réviser",
}
ENGAGEMENT_TYPES = {
    "financial_audit": ("Audit financier (externe)", True),
    "statutory": ("Audit légal", False),
    "contractual": ("Audit contractuel", False),
    "internal": ("Audit interne", False),
    "specific": ("Audit spécifique", False),
    "other": ("Autre", False),
}  # le booleen indique si la methodologie de FinPilot est adaptee a ce type
CYCLE_STATUSES = {
    "included": "Inclus",
    "excluded": "Exclu",
    "to_review": "À examiner",
    "not_applicable": "Non applicable",
}
LEVELS = {"not_assessed": "Non évalué", "low": "Faible", "moderate": "Modéré", "high": "Élevé"}
PRIORITIES = {"low": "Faible", "medium": "Moyenne", "high": "Haute"}
OBJ_STATUS = {"proposed": "Proposé", "validated": "Validé", "rejected": "Rejeté"}
RISK_CATEGORIES = {
    "complexity": "Complexité des opérations",
    "materiality": "Importance financière",
    "estimate": "Estimation ou subjectivité",
    "unusual_change": "Changement inhabituel",
    "fraud_susceptibility": "Susceptibilité à la fraude (facteur, pas une conclusion)",
    "volume": "Volume de transactions",
    "sector": "Particularité sectorielle",
    "other": "Autre",
}
DOC_KINDS = {
    "engagement_letter": "Lettre de mission",
    "trial_balance": "Balance générale",
    "ledger": "Journal comptable",
    "financial_statements": "États financiers",
    "prior_report": "Rapport d'audit précédent",
    "org_chart": "Organigramme",
    "other": "Autre document",
}
ENTITY_FIELDS: dict[str, tuple[str, str]] = {
    # clef: (libelle, niveau) ; niveau = required | recommended | optional
    "company_name": ("Raison sociale", "required"),
    "sector": ("Secteur d'activité", "required"),
    "legal_form": ("Forme juridique", "recommended"),
    "activity": ("Activités principales", "required"),
    "size": ("Taille de l'entreprise", "recommended"),
    "organisation": ("Organisation générale", "recommended"),
    "subsidiaries": ("Filiales", "optional"),
    "establishments": ("Établissements et agences", "optional"),
    "regions": ("Zones géographiques", "optional"),
    "regulatory": ("Environnement réglementaire", "optional"),
    "accounting_system": ("Système comptable utilisé", "optional"),
}

# ---------- assertions ----------
ASSERTIONS: dict[str, str] = {
    "existence": "Existence",
    "occurrence": "Réalité ou survenance",
    "completeness": "Exhaustivité",
    "accuracy": "Exactitude",
    "valuation": "Évaluation",
    "rights_obligations": "Droits et obligations",
    "cutoff": "Séparation des exercices",
    "classification": "Classification",
    "presentation": "Présentation",
}

# ---------- cycles ----------
# (cle, libelle, prefixes de travail, description, assertions habituellement pertinentes)
CYCLES: list[dict[str, Any]] = [
    {
        "key": "purchases",
        "label": "Achats et fournisseurs",
        "prefixes": ["40", "60", "61", "62", "63"],
        "assertions": ["occurrence", "completeness", "accuracy", "cutoff", "classification"],
    },
    {
        "key": "sales",
        "label": "Ventes et clients",
        "prefixes": ["41", "70", "71", "72", "73"],
        "assertions": ["occurrence", "completeness", "accuracy", "cutoff", "existence", "valuation"],
    },
    {
        "key": "treasury",
        "label": "Trésorerie",
        "prefixes": ["5"],
        "assertions": ["existence", "completeness", "accuracy", "rights_obligations", "classification"],
    },
    {
        "key": "inventory",
        "label": "Stocks",
        "prefixes": ["3", "603"],
        "assertions": ["existence", "completeness", "valuation", "rights_obligations"],
    },
    {
        "key": "fixed_assets",
        "label": "Immobilisations corporelles et incorporelles",
        "prefixes": ["2", "68", "78"],
        "assertions": ["existence", "rights_obligations", "accuracy", "valuation", "completeness"],
    },
    {
        "key": "payroll",
        "label": "Personnel et paie",
        "prefixes": ["42", "43", "66"],
        "assertions": ["occurrence", "accuracy", "completeness", "cutoff"],
    },
    {
        "key": "taxes",
        "label": "Fiscalité",
        "prefixes": ["44", "64", "89"],
        "assertions": ["completeness", "accuracy", "cutoff", "classification"],
    },
    {
        "key": "equity",
        "label": "Capitaux propres",
        "prefixes": ["10", "11", "12", "13", "14", "15"],
        "assertions": ["existence", "completeness", "rights_obligations", "presentation"],
    },
    {
        "key": "debt",
        "label": "Emprunts et financement",
        "prefixes": ["16", "17", "18"],
        "assertions": ["existence", "completeness", "accuracy", "classification", "presentation"],
    },
    {
        "key": "provisions",
        "label": "Provisions et passifs",
        "prefixes": ["19"],
        "assertions": ["completeness", "valuation", "presentation"],
    },
    {
        "key": "other_third",
        "label": "Autres créances et dettes",
        "prefixes": ["45", "46", "47", "48", "49"],
        "assertions": ["existence", "completeness", "valuation", "classification"],
    },
    {
        "key": "financial",
        "label": "Charges et produits financiers",
        "prefixes": ["67", "77"],
        "assertions": ["occurrence", "accuracy", "completeness", "cutoff"],
    },
    {
        "key": "other_pl",
        "label": "Autres charges et produits",
        "prefixes": ["65", "69", "75", "79", "8"],
        "assertions": ["occurrence", "completeness", "classification", "presentation"],
    },
    {
        "key": "closing",
        "label": "Clôture et présentation des états financiers",
        "prefixes": [],
        "assertions": ["presentation", "classification", "completeness", "cutoff"],
    },
]
CYCLE_BY_KEY = {c["key"]: c for c in CYCLES}

# ---------- objectifs (cycle -> liste de modeles) ----------
# (cle, intitule, assertions, priorite, raison de la pertinence)
OBJECTIVE_TEMPLATES: dict[str, list[tuple[str, str, list[str], str, str]]] = {
    "purchases": [
        (
            "pur_occurrence",
            "Vérifier la réalité des achats comptabilisés",
            ["occurrence"],
            "high",
            "Des achats fictifs ou non liés à l'activité surévaluent les charges et les dettes.",
        ),
        (
            "pur_completeness",
            "Vérifier l'exhaustivité des dettes fournisseurs",
            ["completeness"],
            "high",
            "Les dettes non enregistrées sont l'angle classique de sous-évaluation du passif.",
        ),
        (
            "pur_accuracy",
            "Vérifier l'exactitude des montants enregistrés",
            ["accuracy"],
            "medium",
            "Les montants saisis doivent correspondre aux pièces.",
        ),
        (
            "pur_cutoff",
            "Vérifier le rattachement des charges au bon exercice",
            ["cutoff"],
            "medium",
            "Les achats de fin d'exercice peuvent être rattachés à la mauvaise période.",
        ),
        (
            "pur_classification",
            "Vérifier la classification des opérations",
            ["classification"],
            "low",
            "Une charge peut être classée en immobilisation (ou l'inverse).",
        ),
    ],
    "sales": [
        (
            "sal_occurrence",
            "Vérifier la réalité du chiffre d'affaires",
            ["occurrence"],
            "high",
            "Le chiffre d'affaires est un poste sensible : une surévaluation est le risque usuel.",
        ),
        (
            "sal_completeness",
            "Vérifier l'exhaustivité des ventes",
            ["completeness"],
            "medium",
            "Des ventes réalisées peuvent ne pas être enregistrées.",
        ),
        (
            "sal_cutoff",
            "Vérifier la séparation des exercices",
            ["cutoff"],
            "high",
            "Les ventes proches de la clôture peuvent être rattachées à la mauvaise période.",
        ),
        (
            "sal_existence",
            "Vérifier l'existence des créances clients",
            ["existence"],
            "high",
            "Une créance doit correspondre à une vente réelle et à un tiers identifié.",
        ),
        (
            "sal_valuation",
            "Vérifier la pertinence de l'évaluation des créances (dépréciations)",
            ["valuation"],
            "medium",
            "Les créances anciennes ou litigieuses peuvent exiger une dépréciation.",
        ),
    ],
    "treasury": [
        (
            "tre_existence",
            "Vérifier l'existence des disponibilités",
            ["existence"],
            "high",
            "Les soldes bancaires et de caisse se confirment auprès de sources externes.",
        ),
        (
            "tre_completeness",
            "Vérifier l'exhaustivité des comptes bancaires",
            ["completeness"],
            "medium",
            "Un compte bancaire omis fausse la trésorerie et l'endettement.",
        ),
        (
            "tre_accuracy",
            "Vérifier l'exactitude des soldes",
            ["accuracy"],
            "high",
            "Le rapprochement bancaire permet de justifier les écarts.",
        ),
        (
            "tre_rights",
            "Vérifier les droits de l'entreprise sur ses disponibilités",
            ["rights_obligations"],
            "low",
            "Des fonds peuvent être bloqués, nantis ou appartenir à un tiers.",
        ),
    ],
    "inventory": [
        (
            "inv_existence",
            "Vérifier l'existence physique des stocks",
            ["existence"],
            "high",
            "Le stock se constate physiquement ; l'écart avec la comptabilité est un point d'attention.",
        ),
        (
            "inv_completeness",
            "Vérifier l'exhaustivité des stocks",
            ["completeness"],
            "medium",
            "Des stocks en dépôt ou en transit peuvent être omis.",
        ),
        (
            "inv_valuation",
            "Vérifier la valorisation des stocks",
            ["valuation"],
            "high",
            "Coût, méthode de valorisation et valeur nette de réalisation.",
        ),
        (
            "inv_rights",
            "Vérifier l'appartenance des stocks à l'entité",
            ["rights_obligations"],
            "low",
            "Stocks détenus pour compte de tiers ou sous réserve de propriété.",
        ),
        (
            "inv_impairment",
            "Vérifier la prise en compte des dépréciations éventuelles",
            ["valuation"],
            "medium",
            "Obsolescence, rotation lente, détérioration.",
        ),
    ],
    "fixed_assets": [
        (
            "fa_existence",
            "Vérifier l'existence des immobilisations",
            ["existence"],
            "medium",
            "Une immobilisation comptabilisée doit exister et être utilisée.",
        ),
        (
            "fa_rights",
            "Vérifier les droits de propriété",
            ["rights_obligations"],
            "medium",
            "Titres de propriété, contrats de crédit-bail, sûretés.",
        ),
        (
            "fa_movements",
            "Vérifier la correcte comptabilisation des acquisitions et cessions",
            ["accuracy", "completeness"],
            "high",
            "Les mouvements de l'exercice se justifient par des pièces.",
        ),
        (
            "fa_depreciation",
            "Vérifier les amortissements et dépréciations",
            ["valuation", "accuracy"],
            "medium",
            "Durées, méthodes et indices de perte de valeur.",
        ),
    ],
    "payroll": [
        (
            "pay_occurrence",
            "Vérifier la réalité des charges salariales",
            ["occurrence"],
            "medium",
            "Les salaires comptabilisés doivent correspondre à des salariés réels.",
        ),
        (
            "pay_accuracy",
            "Vérifier l'exactitude des rémunérations",
            ["accuracy"],
            "medium",
            "Rapprochement des états de paie et de la comptabilité.",
        ),
        (
            "pay_completeness",
            "Vérifier l'exhaustivité des obligations sociales",
            ["completeness"],
            "medium",
            "Charges sociales, congés payés et autres dettes envers le personnel.",
        ),
        (
            "pay_cutoff",
            "Vérifier le rattachement des charges de personnel au bon exercice",
            ["cutoff"],
            "low",
            "Les charges de fin d'exercice (primes, congés) se rattachent à la bonne période.",
        ),
    ],
    "taxes": [
        (
            "tax_completeness",
            "Vérifier l'exhaustivité des dettes fiscales",
            ["completeness"],
            "medium",
            "Impôts, taxes et TVA à payer à la clôture.",
        ),
        (
            "tax_accuracy",
            "Vérifier l'exactitude des soldes fiscaux",
            ["accuracy"],
            "medium",
            "Rapprochement avec les déclarations déposées.",
        ),
        (
            "tax_cutoff",
            "Vérifier le rattachement des charges fiscales à l'exercice",
            ["cutoff"],
            "low",
            "Période de rattachement des impôts et taxes.",
        ),
    ],
    "equity": [
        (
            "eq_existence",
            "Vérifier l'existence et l'exactitude des capitaux propres",
            ["existence", "accuracy"],
            "medium",
            "Capital, réserves et report à nouveau se justifient par les statuts et décisions.",
        ),
        (
            "eq_presentation",
            "Vérifier l'affectation du résultat et la présentation",
            ["presentation"],
            "low",
            "Cohérence avec les décisions d'affectation de l'exercice précédent.",
        ),
    ],
    "debt": [
        (
            "debt_existence",
            "Vérifier l'existence des emprunts",
            ["existence"],
            "medium",
            "Confirmation auprès des prêteurs.",
        ),
        (
            "debt_completeness",
            "Vérifier l'exhaustivité des emprunts et des intérêts courus",
            ["completeness"],
            "medium",
            "Emprunts et engagements non enregistrés.",
        ),
        (
            "debt_classification",
            "Vérifier le classement court / long terme",
            ["classification", "presentation"],
            "low",
            "Échéances de moins d'un an à reclasser.",
        ),
    ],
    "provisions": [
        (
            "prov_completeness",
            "Vérifier l'exhaustivité des provisions et passifs",
            ["completeness"],
            "high",
            "Litiges, garanties, engagements : omission fréquente.",
        ),
        (
            "prov_valuation",
            "Vérifier l'évaluation des provisions",
            ["valuation"],
            "medium",
            "Estimations soumises à jugement : hypothèses et sources.",
        ),
    ],
    "other_third": [
        (
            "oth_existence",
            "Vérifier l'existence des autres créances et dettes",
            ["existence"],
            "medium",
            "Comptes d'attente et de régularisation à justifier.",
        ),
        (
            "oth_valuation",
            "Vérifier l'évaluation et la classification des autres tiers",
            ["valuation", "classification"],
            "low",
            "Recouvrabilité des créances diverses.",
        ),
    ],
    "financial": [
        (
            "fin_accuracy",
            "Vérifier l'exactitude des charges et produits financiers",
            ["accuracy", "occurrence"],
            "low",
            "Cohérence avec les emprunts et placements.",
        ),
    ],
    "other_pl": [
        (
            "opl_classification",
            "Examiner les charges et produits exceptionnels ou hors activité ordinaire",
            ["occurrence", "classification"],
            "medium",
            "Nature et justification des éléments non courants.",
        ),
    ],
    "closing": [
        (
            "clo_presentation",
            "Vérifier la présentation et les informations des états financiers",
            ["presentation", "classification"],
            "medium",
            "Conformité de forme au référentiel retenu (à valider).",
        ),
        (
            "clo_cutoff",
            "Vérifier les opérations de clôture et les événements postérieurs",
            ["cutoff", "completeness"],
            "medium",
            "Écritures d'inventaire et événements après la clôture.",
        ),
    ],
}

# ---------- facteurs de risque ----------
RISK_FACTORS = [
    "Complexité des transactions",
    "Importance financière",
    "Incertitude des estimations",
    "Changement inhabituel",
    "Susceptibilité à la fraude",
    "Subjectivité des évaluations",
    "Volume important",
    "Particularité sectorielle",
]

# ---------- roles ----------
ROLES: dict[str, str] = {
    "partner": "Associé ou responsable de mission",
    "manager": "Chef de mission",
    "senior": "Auditeur senior",
    "junior": "Auditeur junior",
    "specialist": "Expert spécialisé",
}
ROLE_RANK = {"junior": 1, "specialist": 2, "senior": 3, "manager": 4, "partner": 5}
EXPERIENCE_RANK = {"unknown": 0, "junior": 1, "confirmed": 2, "senior": 3, "expert": 4}
SUPERVISORY_ROLES = {"partner", "manager", "senior"}

# ---------- travaux ----------
WORK_TYPES = {
    "documents": "Collecte documentaire",
    "knowledge": "Prise de connaissance",
    "interviews": "Entretiens",
    "internal_control": "Analyse du contrôle interne",
    "preliminary": "Travaux préliminaires",
    "tests_purchases": "Tests sur les achats",
    "tests_sales": "Tests sur les ventes",
    "tests_treasury": "Contrôles de trésorerie",
    "tests_inventory": "Contrôles de stocks",
    "tests_fixed_assets": "Contrôles des immobilisations",
    "specific": "Analyses spécifiques",
    "supervision": "Supervision",
    "file_review": "Revue des dossiers",
    "synthesis": "Synthèse",
    "report_prep": "Préparation du rapport",
    "final_validation": "Validation finale",
    "other": "Autre",
}
STEPS = {
    "planning": "Planification",
    "knowledge": "Prise de connaissance",
    "internal_control": "Contrôle interne",
    "tests": "Tests d'audit",
    "findings": "Analyse des constats",
    "report": "Rapport d'audit",
    "followup": "Suivi des recommandations",
}
# Travaux transversaux : (cle, intitule, type, etape, heures d'hypothese, revue requise, competences)
TRANSVERSAL_TASKS: list[tuple[str, str, str, str, str, bool, list[str]]] = [
    ("x_documents", "Collecte documentaire initiale", "documents", "planning", "8", False, []),
    (
        "x_knowledge",
        "Prise de connaissance de l'entité et de son environnement",
        "knowledge",
        "knowledge",
        "16",
        True,
        [],
    ),
    (
        "x_ic",
        "Analyse du contrôle interne (documentation et compréhension)",
        "internal_control",
        "internal_control",
        "16",
        True,
        [],
    ),
    ("x_supervision", "Supervision continue de la mission", "supervision", "tests", "12", False, []),
    ("x_file_review", "Revue des dossiers de travail", "file_review", "findings", "16", False, []),
    ("x_synthesis", "Synthèse des travaux et des constats", "synthesis", "findings", "8", True, []),
    ("x_report", "Préparation du rapport", "report_prep", "report", "8", True, []),
    ("x_final", "Validation finale du dossier", "final_validation", "report", "4", False, []),
]
# Travaux par cycle : (cle, intitule, type, etape, heures d'hypothese, competences, assertions couvertes)
# Une tache n'est proposee que si le cycle est inclus ET qu'un objectif ou un risque non rejete porte
# l'une des assertions couvertes : pas de tache generique sans raison.
CYCLE_TASKS: dict[str, list[tuple[str, str, str, str, str, list[str], list[str]]]] = {
    # Un travail couvre PLUSIEURS assertions (dernier élément) et donc plusieurs objectifs : pas une tâche par
    # objectif. Chaque assertion d'un objectif de la bibliothèque est couverte par au moins un travail du cycle.
    "sales": [
        (
            "sal_occ",
            "Revue des ventes significatives (réalité) et recherche de ventes non enregistrées",
            "tests_sales",
            "tests",
            "24",
            ["ventes"],
            ["occurrence", "completeness"],
        ),
        (
            "sal_cut",
            "Contrôle de la séparation des exercices sur les ventes",
            "tests_sales",
            "tests",
            "12",
            ["ventes"],
            ["cutoff"],
        ),
        (
            "sal_exist",
            "Circularisation ou rapprochement des principaux soldes clients",
            "tests_sales",
            "tests",
            "16",
            ["ventes"],
            ["existence", "rights_obligations"],
        ),
        (
            "sal_val",
            "Revue des créances anciennes et des dépréciations",
            "tests_sales",
            "tests",
            "8",
            ["ventes"],
            ["valuation", "accuracy"],
        ),
    ],
    "purchases": [
        (
            "pur_occ",
            "Examen de la réalité et de l'exactitude des achats significatifs",
            "tests_purchases",
            "tests",
            "20",
            ["achats"],
            ["occurrence", "accuracy"],
        ),
        (
            "pur_cutoff_liab",
            "Recherche de dettes fournisseurs non enregistrées (factures après clôture)",
            "tests_purchases",
            "tests",
            "16",
            ["achats"],
            ["completeness"],
        ),
        (
            "pur_cut",
            "Contrôle du rattachement des charges à l'exercice et de leur classification",
            "tests_purchases",
            "tests",
            "10",
            ["achats"],
            ["cutoff", "classification"],
        ),
    ],
    "treasury": [
        (
            "tre_recon",
            "Rapprochements bancaires et confirmations de soldes (existence, exhaustivité, exactitude)",
            "tests_treasury",
            "tests",
            "14",
            ["trésorerie"],
            ["existence", "completeness", "accuracy"],
        ),
        (
            "tre_rights",
            "Confirmations bancaires : sûretés, comptes bloqués et droits sur les disponibilités",
            "tests_treasury",
            "tests",
            "4",
            ["trésorerie"],
            ["rights_obligations", "classification"],
        ),
    ],
    "inventory": [
        (
            "inv_count",
            "Assistance à l'inventaire physique ou exploitation de ses résultats",
            "tests_inventory",
            "tests",
            "24",
            ["stocks"],
            ["existence", "completeness", "rights_obligations"],
        ),
        (
            "inv_val",
            "Contrôle de la valorisation et des dépréciations des stocks",
            "tests_inventory",
            "tests",
            "16",
            ["stocks"],
            ["valuation"],
        ),
    ],
    "fixed_assets": [
        (
            "fa_mov",
            "Examen des acquisitions et cessions : existence, titres de propriété, exhaustivité",
            "tests_fixed_assets",
            "tests",
            "14",
            ["immobilisations"],
            ["existence", "rights_obligations", "completeness", "accuracy"],
        ),
        (
            "fa_dep",
            "Recalcul des amortissements et revue des dépréciations",
            "tests_fixed_assets",
            "tests",
            "8",
            ["immobilisations"],
            ["valuation", "accuracy"],
        ),
    ],
    "payroll": [
        (
            "pay_recon",
            "Rapprochement de la masse salariale avec les états de paie, charges sociales et cut-off",
            "specific",
            "tests",
            "12",
            ["paie"],
            ["accuracy", "occurrence", "completeness", "cutoff"],
        ),
    ],
    "taxes": [
        (
            "tax_recon",
            "Rapprochement des soldes fiscaux avec les déclarations et rattachement à l'exercice",
            "specific",
            "tests",
            "8",
            ["fiscalité"],
            ["completeness", "accuracy", "cutoff"],
        ),
    ],
    "equity": [
        (
            "eq_review",
            "Rapprochement des capitaux propres avec statuts, décisions et affectation du résultat",
            "specific",
            "tests",
            "6",
            [],
            ["existence", "accuracy", "presentation", "completeness", "rights_obligations"],
        ),
    ],
    "debt": [
        (
            "debt_conf",
            "Confirmation des emprunts, recalcul des intérêts et classement court / long terme",
            "specific",
            "tests",
            "8",
            [],
            ["existence", "completeness", "accuracy", "classification", "presentation"],
        ),
    ],
    "provisions": [
        (
            "prov_review",
            "Revue des provisions et des passifs éventuels",
            "specific",
            "tests",
            "10",
            [],
            ["completeness", "valuation", "presentation"],
        ),
    ],
    "other_third": [
        (
            "oth_review",
            "Analyse et justification des comptes d'attente, de régularisation et des autres tiers",
            "specific",
            "tests",
            "8",
            [],
            ["existence", "valuation", "classification"],
        ),
    ],
    "financial": [
        (
            "fin_review",
            "Rapprochement des charges et produits financiers avec les emprunts et placements",
            "specific",
            "tests",
            "4",
            [],
            ["occurrence", "accuracy", "completeness", "cutoff"],
        ),
    ],
    "other_pl": [
        (
            "opl_review",
            "Examen de la nature et des justificatifs des charges et produits non courants",
            "specific",
            "tests",
            "6",
            [],
            ["occurrence", "classification", "completeness", "presentation"],
        ),
    ],
    "closing": [
        (
            "clo_review",
            "Revue des opérations de clôture, des événements postérieurs et de la présentation",
            "specific",
            "tests",
            "10",
            [],
            ["presentation", "classification", "completeness", "cutoff"],
        ),
    ],
}

# Travaux de réponse aux risques (modèles). Chaque modèle décrit : conditions d'applicabilité (déclencheurs),
# assertions visées, documents nécessaires, nature du travail, livrable, compétences et supervision. Un travail
# peut répondre à PLUSIEURS risques (même déclencheur) ; il n'est créé que s'il existe un risque non rejeté qui le
# déclenche. Déclencheurs : « journal:<test> », « variation:<cycle> », « unusual_balance », « opening_gap »,
# « open_anomalies ». Heures = hypothèses à confirmer. Travaux PRÉVISIONNELS : aucun test n'est réalisé ici.
RISK_TASKS: list[dict[str, Any]] = [
    {
        "key": "closing_entries",
        "title": "Examen des écritures inhabituelles de clôture et des contre-passations",
        "triggers": ["journal:period_end", "journal:post_closing_reversals"],
        "assertions": ["cutoff", "occurrence"],
        "work_type": "specific",
        "hours": "12",
        "documents": [
            "Journal des écritures de fin d'exercice",
            "Pièces justificatives des écritures significatives",
            "Avoirs et notes de crédit postérieurs à la clôture",
        ],
        "deliverable": "Feuille d'examen des écritures de clôture avec conclusion provisoire",
        "skills": ["écritures comptables"],
        "supervision": True,
        "applies": "un test de fin de période ou de contre-passations retient des écritures",
    },
    {
        "key": "duplicates",
        "title": "Examen des doublons potentiels d'écritures et de règlements",
        "triggers": ["journal:duplicate_lines"],
        "assertions": ["occurrence", "accuracy"],
        "work_type": "specific",
        "hours": "8",
        "documents": ["Relevés bancaires", "Factures et ordres de paiement"],
        "deliverable": "Liste des doublons examinés avec explication ou proposition de correction",
        "skills": ["écritures comptables"],
        "supervision": True,
        "applies": "le test des lignes en double retient des écritures",
    },
    {
        "key": "sequence_gaps",
        "title": "Analyse des ruptures de numérotation des pièces",
        "triggers": ["journal:sequence_gaps"],
        "assertions": ["completeness"],
        "work_type": "specific",
        "hours": "6",
        "documents": ["Registre ou séquence des pièces comptables"],
        "deliverable": "Justification de chaque rupture de séquence",
        "skills": [],
        "supervision": False,
        "applies": "le test de continuité de la numérotation retient des trous",
    },
    {
        "key": "atypical_entries",
        "title": "Examen des écritures atypiques (montants ronds, juste sous un seuil, week-end)",
        "triggers": ["journal:round_amounts", "journal:near_threshold", "journal:weekend_entries"],
        "assertions": ["occurrence", "accuracy"],
        "work_type": "specific",
        "hours": "10",
        "documents": ["Pièces justificatives des écritures retenues", "Autorisations internes éventuelles"],
        "deliverable": "Feuille d'examen des écritures atypiques",
        "skills": ["écritures comptables"],
        "supervision": True,
        "applies": "un test d'atypie (montants ronds, sous seuil, week-end) retient des écritures",
    },
    {
        "key": "unusual_balances",
        "title": "Examen des soldes de sens inhabituel (découvert, avances, erreurs de classement)",
        "triggers": ["unusual_balance"],
        "assertions": ["classification", "presentation", "existence"],
        "work_type": "specific",
        "hours": "8",
        "documents": ["Relevés bancaires ou détail du compte", "Balance auxiliaire"],
        "deliverable": "Analyse de chaque solde de sens inhabituel",
        "skills": [],
        "supervision": True,
        "applies": "un compte présente un solde de sens inhabituel au-dessus du seuil de travail",
    },
    {
        "key": "ledger_integrity",
        "title": "Rapprochement balance / journal et examen des écritures déséquilibrées",
        "triggers": ["balance_journal_gap", "balance_unbalanced", "journal:unbalanced_entries"],
        "assertions": ["completeness", "accuracy"],
        "work_type": "specific",
        "hours": "8",
        "documents": ["Balance générale", "Journal (extraction complète)", "Pièces des écritures concernées"],
        "deliverable": "Rapprochement balance/journal avec explication de chaque écart",
        "skills": [],
        "supervision": True,
        "applies": "la balance ne se rapproche pas du journal ou des écritures sont déséquilibrées",
    },
    {
        "key": "opening_gaps",
        "title": "Analyse des écarts entre soldes d'ouverture N et clôture N-1",
        "triggers": ["opening_gap"],
        "assertions": ["accuracy", "presentation"],
        "work_type": "specific",
        "hours": "6",
        "documents": ["Balance N-1 définitive", "Décision d'affectation du résultat"],
        "deliverable": "Rapprochement ouverture N / clôture N-1 expliqué",
        "skills": [],
        "supervision": True,
        "applies": "des comptes de bilan ont une ouverture N différente de la clôture N-1",
    },
    {
        "key": "revenue_recognition",
        "title": "Contrôle de la reconnaissance des produits et de la séparation des exercices",
        "triggers": ["variation:sales"],
        "assertions": ["occurrence", "cutoff"],
        "work_type": "tests_sales",
        "hours": "16",
        "documents": [
            "Contrats et conditions de vente",
            "Bons de livraison de fin d'exercice",
            "Avoirs postérieurs",
        ],
        "deliverable": "Feuille de contrôle de la reconnaissance des produits",
        "skills": ["ventes"],
        "supervision": True,
        "applies": "les produits varient au-delà du seuil retenu",
    },
    {
        "key": "liabilities_completeness",
        "title": "Revue de l'exhaustivité des dettes et charges à payer",
        "triggers": ["variation:purchases"],
        "assertions": ["completeness", "cutoff"],
        "work_type": "tests_purchases",
        "hours": "14",
        "documents": ["Factures reçues après la clôture", "Relevés fournisseurs"],
        "deliverable": "Feuille de recherche des dettes non enregistrées",
        "skills": ["achats"],
        "supervision": True,
        "applies": "les achats ou les dettes fournisseurs varient au-delà du seuil retenu",
    },
    {
        "key": "waiting_accounts",
        "title": "Analyse et justification des comptes d'attente",
        "triggers": ["variation:other_third", "unusual_balance:other_third"],
        "assertions": ["existence", "valuation", "classification"],
        "work_type": "specific",
        "hours": "6",
        "documents": ["Détail et antériorité des comptes d'attente", "Justificatifs des imputations"],
        "deliverable": "Justification de chaque solde de compte d'attente",
        "skills": [],
        "supervision": True,
        "applies": "un compte d'attente ou de régularisation présente un solde significatif",
    },
    {
        "key": "unexplained_variations",
        "title": "Obtention et revue des explications de la direction sur les variations significatives",
        "triggers": ["variation:*"],
        "assertions": ["accuracy", "presentation"],
        "work_type": "specific",
        "hours": "8",
        "documents": ["Explications écrites de la direction", "Documents sources des variations"],
        "deliverable": "Synthèse des explications obtenues et de leur cohérence avec les données",
        "skills": [],
        "supervision": True,
        "applies": "des comptes varient au-delà du seuil retenu (analyse à documenter)",
    },
    {
        "key": "data_anomalies",
        "title": "Traitement des anomalies de données avant exploitation des analyses",
        "triggers": ["open_anomalies"],
        "assertions": ["accuracy"],
        "work_type": "preliminary",
        "hours": "4",
        "documents": ["Rapport de validation des imports"],
        "deliverable": "Anomalies de données traitées ou justifiées",
        "skills": [],
        "supervision": False,
        "applies": "des anomalies de données de gravité élevée restent ouvertes",
    },
]

# Reponse d'audit envisagee, par cycle et assertion (texte de travail, a adapter)
RESPONSES: dict[tuple[str, str], str] = {
    ("sales", "occurrence"): "Revue des opérations de vente significatives et rapprochement avec les pièces.",
    ("sales", "cutoff"): "Contrôles de séparation des exercices sur les ventes proches de la clôture.",
    ("purchases", "completeness"): "Recherche de dettes non enregistrées (factures reçues après la clôture).",
    ("purchases", "occurrence"): "Examen des achats significatifs et de leurs justificatifs.",
    ("treasury", "existence"): "Rapprochements bancaires et confirmations des soldes.",
    ("inventory", "existence"): "Assistance à l'inventaire physique.",
    ("inventory", "valuation"): "Contrôle de la valorisation et des dépréciations.",
    ("fixed_assets", "accuracy"): "Examen des acquisitions et cessions de l'exercice.",
}
DEFAULT_RESPONSE = "Procédures à définir par l'auditeur en réponse à ce risque."


# ---------- checklist documentaire (déterministe, modifiable ; aucun contenu extrait par LLM) ----------

CHECKLIST_STATUSES = {
    "expected": "Attendu",
    "requested": "Demandé",
    "received": "Reçu",
    "incomplete": "Incomplet",
    "validated": "Validé",
    "not_applicable": "Non applicable",
}
# Documents encore à obtenir (vue « documents manquants »)
CHECKLIST_MISSING = {"expected", "requested", "incomplete"}
# (clé, intitulé, cycle (None = général), motif de la demande). Liste de travail à adapter par le professionnel :
# choix de conception du logiciel, pas une liste exigée par une norme.
DOC_CHECKLIST: list[tuple[str, str, str | None, str]] = [
    ("gen_tb_n", "Balance générale de l'exercice audité", None, "Base de l'analyse préliminaire et du rattachement des comptes"),
    ("gen_tb_n1", "Balance générale de l'exercice précédent", None, "Comparaison N / N-1 et soldes d'ouverture"),
    ("gen_ledger", "Journal comptable (extraction complète)", None, "Tests sur les écritures et analyse des flux"),
    ("gen_prior", "Rapport et dossier de l'audit précédent", None, "Prise en compte des points ouverts et des ajustements antérieurs"),
    ("gen_statutes", "Statuts et derniers procès-verbaux d'assemblée", None, "Connaissance de l'entité et des décisions de gouvernance"),
    ("gen_org", "Organigramme et description du contrôle interne", None, "Compréhension de l'organisation et affectation des interlocuteurs"),
    ("sales_contracts", "Contrats et conditions des principaux clients", "sales", "Reconnaissance des produits et séparation des exercices"),
    ("sales_aging", "Balance âgée des clients", "sales", "Existence et évaluation des créances"),
    ("sales_credit", "Avoirs et retours postérieurs à la clôture", "sales", "Séparation des exercices sur les produits"),
    ("purch_aging", "Balance âgée des fournisseurs", "purchases", "Exhaustivité des dettes"),
    ("purch_post", "Factures et règlements postérieurs à la clôture", "purchases", "Recherche des passifs non enregistrés"),
    ("treas_statements", "Relevés bancaires de clôture et rapprochements", "treasury", "Existence et exactitude des soldes de trésorerie"),
    ("treas_confirm", "Confirmations bancaires", "treasury", "Existence, droits et engagements hors bilan"),
    ("inv_count", "État des stocks et procès-verbal d'inventaire", "inventory", "Existence et évaluation des stocks"),
    ("fa_register", "Tableau des immobilisations et des amortissements", "fixed_assets", "Existence, évaluation et séparation des exercices"),
    ("pay_journal", "Journal de paie et déclarations sociales", "payroll", "Exactitude des charges de personnel et exhaustivité des dettes sociales"),
    ("tax_returns", "Déclarations fiscales de l'exercice", "taxes", "Rapprochement des dettes et créances fiscales"),
    ("eq_movements", "Tableau de variation des capitaux propres et décision d'affectation", "equity", "Rapprochement des mouvements de capitaux propres"),
    ("debt_schedule", "Tableaux d'amortissement et confirmations des emprunts", "debt", "Exhaustivité et exactitude des dettes financières"),
    ("prov_detail", "Détail des provisions et état des litiges", "provisions", "Évaluation et exhaustivité des provisions"),
    ("third_detail", "Détail des comptes de tiers divers et comptes d'attente", "other_third", "Justification des soldes et apurement des comptes d'attente"),
    ("fin_detail", "Détail des charges et produits financiers (intérêts, écarts de change)", "financial", "Exactitude et séparation des exercices des opérations financières"),
    ("opl_detail", "Détail des autres charges et produits (HAO, reprises, cessions)", "other_pl", "Classification et réalité des éléments exceptionnels"),
    ("close_entries", "Liste des écritures de clôture et d'inventaire", "closing", "Examen des écritures de fin de période"),
]


# Niveau d'expérience MINIMAL suggéré par modèle de travail : hypothèse de travail, entièrement modifiable
# (réglage `min_experience_by_template` du dossier), soumise à validation professionnelle. Absent = aucune exigence.
MIN_EXPERIENCE_DEFAULTS: dict[str, str] = {
    "x_knowledge": "senior",
    "x_ic": "senior",
    "x_synthesis": "senior",
    "x_report": "senior",
    "x_final": "senior",
    "x_supervision": "senior",  # supervision continue : par nature confiée à un niveau senior (hypothèse à valider)
    "x_file_review": "senior",
}
MIN_EXPERIENCE_RISK_TASK = "confirmed"  # tout travail de réponse à un risque (modèles `risk:*`)
MIN_EXPERIENCE_WIDE_COVERAGE = "confirmed"  # tout travail de cycle couvrant au moins 4 assertions
