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
# Travaux par cycle : (cle, intitule, type, etape, heures d'hypothese, competences, assertion declenchante)
# Une tache n'est proposee que si le cycle est inclus ET qu'un objectif ou un risque non rejete porte
# l'assertion declenchante : pas de tache generique sans raison.
CYCLE_TASKS: dict[str, list[tuple[str, str, str, str, str, list[str], str]]] = {
    "purchases": [
        (
            "pur_cutoff_liab",
            "Recherche de dettes fournisseurs non enregistrées (factures après clôture)",
            "tests_purchases",
            "tests",
            "16",
            ["achats"],
            "completeness",
        ),
        (
            "pur_occ",
            "Examen de la réalité des achats significatifs",
            "tests_purchases",
            "tests",
            "20",
            ["achats"],
            "occurrence",
        ),
        (
            "pur_cut",
            "Contrôle du rattachement des charges à l'exercice",
            "tests_purchases",
            "tests",
            "10",
            ["achats"],
            "cutoff",
        ),
    ],
    "sales": [
        (
            "sal_occ",
            "Revue des ventes significatives et de leur réalité",
            "tests_sales",
            "tests",
            "20",
            ["ventes"],
            "occurrence",
        ),
        (
            "sal_cut",
            "Contrôle de la séparation des exercices sur les ventes",
            "tests_sales",
            "tests",
            "12",
            ["ventes"],
            "cutoff",
        ),
        (
            "sal_exist",
            "Circularisation ou rapprochement des principaux soldes clients",
            "tests_sales",
            "tests",
            "16",
            ["ventes"],
            "existence",
        ),
        (
            "sal_val",
            "Revue des créances anciennes et des dépréciations",
            "tests_sales",
            "tests",
            "8",
            ["ventes"],
            "valuation",
        ),
    ],
    "treasury": [
        (
            "tre_recon",
            "Rapprochements bancaires et confirmations de soldes",
            "tests_treasury",
            "tests",
            "12",
            ["trésorerie"],
            "existence",
        ),
        (
            "tre_acc",
            "Contrôle de l'exactitude des soldes de trésorerie",
            "tests_treasury",
            "tests",
            "6",
            ["trésorerie"],
            "accuracy",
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
            "existence",
        ),
        (
            "inv_val",
            "Contrôle de la valorisation et des dépréciations des stocks",
            "tests_inventory",
            "tests",
            "16",
            ["stocks"],
            "valuation",
        ),
    ],
    "fixed_assets": [
        (
            "fa_mov",
            "Examen des acquisitions et cessions significatives",
            "tests_fixed_assets",
            "tests",
            "12",
            ["immobilisations"],
            "accuracy",
        ),
        (
            "fa_dep",
            "Recalcul des amortissements et revue des dépréciations",
            "tests_fixed_assets",
            "tests",
            "8",
            ["immobilisations"],
            "valuation",
        ),
    ],
    "payroll": [
        (
            "pay_recon",
            "Rapprochement de la masse salariale avec les états de paie",
            "specific",
            "tests",
            "10",
            ["paie"],
            "accuracy",
        ),
    ],
    "taxes": [
        (
            "tax_recon",
            "Rapprochement des soldes fiscaux avec les déclarations",
            "specific",
            "tests",
            "8",
            ["fiscalité"],
            "accuracy",
        ),
    ],
    "equity": [
        (
            "eq_review",
            "Rapprochement des capitaux propres avec statuts et décisions",
            "specific",
            "tests",
            "6",
            [],
            "existence",
        ),
    ],
    "debt": [
        (
            "debt_conf",
            "Confirmation des emprunts et recalcul des intérêts",
            "specific",
            "tests",
            "8",
            [],
            "existence",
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
            "completeness",
        ),
    ],
}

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
