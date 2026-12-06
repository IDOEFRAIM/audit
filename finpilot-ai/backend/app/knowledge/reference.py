"""Référentiel métier de l'étape II : thèmes d'information issus du document « Structure d'un questionnaire de
contrôle interne », contrats de données du futur QCI (étape III), statuts, guides et modèles de processus.

Provenance : les 63 thèmes (6+10+8+8+8+7+6+5+5) reprennent les informations à recueillir listées dans le cahier des
charges de l'étape II, elles-mêmes tirées du document métier fourni. Les questions ouvertes ci-dessous sont des
ADAPTATIONS de FinPilot destinées à comprendre les pratiques ; elles ne sont ni le libellé du document, ni une
bibliothèque exhaustive, ni professionnellement validées. Aucun formulaire ni moteur QCI n'est implémenté ici.
"""

from typing import Any

SOURCE = "Structure d'un questionnaire de contrôle interne (document métier fourni) — thèmes d'information"
NOTE = (
    "Référentiel métier initial, ni exhaustif ni validé professionnellement. Les questions ouvertes sont des "
    "adaptations de FinPilot destinées à comprendre le fonctionnement réel, pas à attribuer une note de contrôle interne."
)
ILLUSTRATIVE_NOTE = (
    "Le document mentionne aussi cinq questions illustrant la structure générale du QCI ; leur libellé n'a pas été "
    "fourni à FinPilot et n'est donc pas reproduit (aucune formulation inventée)."
)

# Colonnes du futur QCI (étape III) : contrat de données uniquement.
QCI_COLUMNS = ["Numéro", "Question de contrôle", "Oui", "Non", "N/A", "Observations", "Risque"]

# Distinction impérative des états d'une future réponse ; l'absence d'information n'est JAMAIS un « Non ».
ANSWER_STATES: dict[str, str] = {
    "not_filled": "Non renseignée",
    "declarative": "Réponse déclarative (entretien, déclaration)",
    "corroborated": "Réponse corroborée (observation ou pièce concordante)",
    "from_control_test": "Issue d'un futur test de contrôle (étape III)",
    "not_applicable": "Non applicable (justifié)",
}
EVIDENCE_STATUSES: dict[str, str] = {
    "declared": "Déclaré",
    "observed": "Observé",
    "documented": "Documenté",
    "corroborated": "Corroboré",
    "contradictory": "Contradictoire",
    "unverified": "Non vérifié",
}
SOURCE_TYPES: dict[str, str] = {
    "interview": "Entretien",
    "observation": "Observation",
    "procedure_manual": "Manuel de procédures",
    "org_chart": "Organigramme",
    "operational_document": "Document opérationnel",
    "accounting_document": "Pièce comptable",
    "transaction": "Transaction",
    "photo": "Photographie",
    "screenshot": "Capture d'écran",
    "prior_report": "Rapport antérieur",
    "system_extract": "Extrait de système informatique",
}

GROUPS: dict[str, tuple[str, str | None]] = {
    "A": ("Organisation et gouvernance", None),
    "B": ("Achats et fournisseurs", "purchases"),
    "C": ("Ventes et clients", "sales"),
    "D": ("Trésorerie", "treasury"),
    "E": ("Paie", "payroll"),
    "F": ("Fiscalité", "taxes"),
    "G": ("Comptabilité", None),
    "H": ("Stocks", "inventory"),
    "I": ("Immobilisations", "fixed_assets"),
}

# (libellé de l'information à recueillir, question ouverte adaptée)
_T: dict[str, list[tuple[str, str]]] = {
    "A": [
        (
            "Existence et actualité de l'organigramme",
            "Existe-t-il un organigramme ? Qui l'a établi, quand a-t-il été mis à jour ?",
        ),
        (
            "Définition des responsabilités de chaque poste",
            "Comment les responsabilités de chaque poste sont-elles définies et communiquées ?",
        ),
        (
            "Existence de procédures écrites",
            "Quelles procédures sont écrites, lesquelles sont appliquées sans être écrites ?",
        ),
        (
            "Formalisation des délégations de pouvoirs",
            "Qui délègue quoi à qui, et comment ces délégations sont-elles formalisées ?",
        ),
        (
            "Répartition des fonctions potentiellement incompatibles",
            "Comment sont réparties l'initiation, l'autorisation, l'enregistrement et la garde ?",
        ),
        (
            "Fréquence de mise à jour des procédures",
            "À quelle occasion et par qui les procédures sont-elles mises à jour ?",
        ),
    ],
    "B": [
        ("Circuit des demandes d'achat", "Comment naît un besoin d'achat et qui prépare la demande ?"),
        ("Autorisation des demandes", "Qui peut autoriser une demande d'achat, et sur quelle base ?"),
        ("Sélection des fournisseurs", "Quels critères sont utilisés pour sélectionner un fournisseur ?"),
        ("Numérotation des bons de commande", "Comment une commande est-elle créée et numérotée ?"),
        (
            "Approbation des commandes",
            "Qui valide une commande, et comment sont traitées les commandes urgentes ?",
        ),
        (
            "Contrôle des marchandises à la réception",
            "Comment les marchandises sont-elles réceptionnées et contrôlées ?",
        ),
        ("Établissement des bons de réception", "Quels documents sont produits à la réception, par qui ?"),
        (
            "Rapprochement des factures, commandes et réceptions",
            "Comment les factures sont-elles traitées ? Qui les reçoit, qui rapproche, à quel moment, quels écarts, quelle preuve conservée ?",
        ),
        (
            "Autorisation des paiements",
            "Qui autorise les paiements fournisseurs et sur quels justificatifs ?",
        ),
        ("Identification des factures déjà payées", "Comment évite-t-on les paiements en double ?"),
    ],
    "C": [
        ("Autorisation des prestations", "Qui autorise la réalisation d'une prestation ou d'une vente ?"),
        (
            "Formalisation des contrats clients",
            "Comment les contrats clients sont-ils établis et conservés ?",
        ),
        (
            "Processus de facturation des prestations réalisées",
            "Comment une prestation réalisée devient-elle une facture ?",
        ),
        ("Numérotation chronologique des factures", "Comment les factures sont-elles numérotées ?"),
        (
            "Contrôle des factures avant transmission",
            "Qui contrôle une facture avant son envoi, et comment ?",
        ),
        (
            "Enregistrement des encaissements",
            "Comment les encaissements sont-ils reçus, enregistrés et affectés ?",
        ),
        ("Suivi des créances", "Comment les créances clients sont-elles suivies ?"),
        ("Relance des clients en retard", "Comment et par qui les clients en retard sont-ils relancés ?"),
    ],
    "D": [
        ("Responsable de la caisse", "Qui est responsable de la caisse et qui y a accès ?"),
        ("Justification des encaissements", "Comment les encaissements sont-ils justifiés ?"),
        (
            "Autorisation des dépenses de caisse",
            "Qui autorise une dépense de caisse, sur quels justificatifs ?",
        ),
        (
            "Existence d'un plafond de caisse",
            "Existe-t-il un plafond de caisse ? Quelle est la règle de l'entité ?",
        ),
        (
            "Organisation des contrôles physiques",
            "Comment et à quel rythme la caisse est-elle contrôlée physiquement ?",
        ),
        (
            "Fréquence des rapprochements bancaires",
            "À quel rythme les rapprochements bancaires sont-ils établis ?",
        ),
        (
            "Personne chargée de leur revue",
            "Qui revoit les rapprochements bancaires, et comment est-ce tracé ?",
        ),
        (
            "Sécurisation des moyens de paiement",
            "Comment les chéquiers, cartes et accès bancaires sont-ils sécurisés ?",
        ),
    ],
    "E": [
        (
            "Dossiers individuels des salariés",
            "Comment les dossiers individuels sont-ils constitués et tenus ?",
        ),
        ("Autorisation des recrutements", "Qui autorise un recrutement et comment est-ce documenté ?"),
        ("Communication des départs", "Comment les départs sont-ils communiqués à la paie ?"),
        ("Contrôle des absences et congés", "Comment les absences et congés sont-ils suivis et contrôlés ?"),
        ("Vérification des bulletins", "Qui vérifie les bulletins de paie avant validation ?"),
        (
            "Contrôle des retenues fiscales et sociales",
            "Comment les retenues fiscales et sociales sont-elles calculées et contrôlées ?",
        ),
        ("Validation de la paie", "Qui valide la paie, et sous quelle forme ?"),
        (
            "Rapprochement des virements avec la paie validée",
            "Comment les virements sont-ils rapprochés de la paie validée ?",
        ),
    ],
    "F": [
        ("Calendrier des obligations fiscales", "Existe-t-il un calendrier fiscal ? Qui le tient ?"),
        ("Préparation des déclarations", "Qui prépare les déclarations et à partir de quelles données ?"),
        ("Contrôle de la TVA", "Comment la TVA est-elle contrôlée avant déclaration ?"),
        ("Calcul des retenues à la source", "Comment les retenues à la source sont-elles calculées ?"),
        ("Revue des déclarations avant dépôt", "Qui revoit les déclarations avant dépôt ?"),
        (
            "Rapprochement des paiements avec les déclarations",
            "Comment les paiements sont-ils rapprochés des déclarations ?",
        ),
        (
            "Conservation des avis et correspondances fiscales",
            "Comment les avis et correspondances fiscales sont-ils conservés ?",
        ),
    ],
    "G": [
        (
            "Justification des écritures",
            "Comment les écritures sont-elles justifiées et par qui sont-elles saisies ?",
        ),
        ("Justification régulière des comptes", "À quel rythme les comptes sont-ils justifiés ?"),
        (
            "Analyse et apurement des comptes d'attente",
            "Comment les comptes d'attente sont-ils analysés et apurés ?",
        ),
        (
            "Traitement comptable des rapprochements bancaires",
            "Comment les écarts de rapprochement bancaire sont-ils comptabilisés ?",
        ),
        ("Contrôle des écritures de clôture", "Qui prépare et contrôle les écritures de clôture ?"),
        (
            "Référentiel utilisé pour établir les états financiers",
            "Quel référentiel comptable l'entité applique-t-elle pour ses états financiers ?",
        ),
    ],
    "H": [
        (
            "Enregistrement des entrées et sorties",
            "Comment les entrées et sorties de stock sont-elles enregistrées ?",
        ),
        ("Protection physique des stocks", "Comment les stocks sont-ils protégés physiquement ?"),
        ("Organisation des inventaires", "Comment les inventaires sont-ils organisés ?"),
        ("Analyse des écarts d'inventaire", "Comment les écarts d'inventaire sont-ils analysés et traités ?"),
        (
            "Identification des stocks obsolètes",
            "Comment les stocks obsolètes ou à rotation lente sont-ils identifiés ?",
        ),
    ],
    "I": [
        (
            "Pièces justificatives des immobilisations",
            "Quelles pièces justifient les acquisitions d'immobilisations ?",
        ),
        ("Registre des immobilisations", "Existe-t-il un registre des immobilisations ? Qui le tient ?"),
        (
            "Méthodes de calcul des amortissements",
            "Quelles méthodes d'amortissement l'entité applique-t-elle et qui les décide ?",
        ),
        ("Inventaires physiques", "Des inventaires physiques des immobilisations sont-ils réalisés ?"),
        ("Autorisation des sorties et cessions", "Qui autorise les sorties et cessions d'immobilisations ?"),
    ],
}


def _build() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for g, rows in _T.items():
        label, cycle = GROUPS[g]
        for i, (info, q) in enumerate(rows, start=1):
            out.append(
                {
                    "key": f"{g}{i}",
                    "group": g,
                    "group_label": label,
                    "cycle_key": cycle,
                    "number": f"{g}.{i}",
                    "information": info,
                    "open_question": q,
                    "source": SOURCE,
                }
            )
    return out


THEMES: list[dict[str, Any]] = _build()
THEME_KEYS = {t["key"] for t in THEMES}
EXPECTED_COUNTS = {"A": 6, "B": 10, "C": 8, "D": 8, "E": 8, "F": 7, "G": 6, "H": 5, "I": 5}


def theme(key: str) -> dict[str, Any]:
    for t in THEMES:
        if t["key"] == key:
            return t
    raise KeyError(key)


def accounting_framework_question(framework: str | None) -> dict[str, Any]:
    """Thème G6 contextualisé : le document cite le SYSCOHADA ; la question reprend le référentiel RÉEL de la mission
    (déclaré dans la mission ou la planification), jamais un référentiel supposé."""
    fw = (framework or "").strip()
    if fw:
        text = (
            f"Le référentiel déclaré pour la mission est « {fw} ». L'entité l'applique-t-elle pour établir ses états "
            "financiers ? Quels écarts ou options spécifiques sont retenus ?"
        )
    else:
        text = (
            "Le référentiel comptable applicable à la mission n'est pas renseigné : l'identifier avant tout "
            "questionnement (le document métier cite le SYSCOHADA, mais ce n'est pas présumé applicable)."
        )
    return {"theme_key": "G6", "framework": fw or None, "question": text}


# Fonction interrogée -> (libellé, groupes de thèmes, informations complémentaires hors référentiel QCI)
GUIDES: dict[str, dict[str, Any]] = {
    "dg": {
        "label": "Direction générale",
        "groups": ["A"],
        "extra": [
            "Activités, marchés, stratégie et changements de l'exercice",
            "Principales sources de financement",
        ],
    },
    "daf": {
        "label": "Responsable administratif et financier",
        "groups": ["A", "D", "G", "F"],
        "extra": ["Gouvernance et reporting", "Clôture et arrêtés"],
    },
    "comptable": {"label": "Responsable comptable", "groups": ["G"], "extra": []},
    "achats": {"label": "Responsable achats", "groups": ["B"], "extra": []},
    "commercial": {
        "label": "Responsable commercial",
        "groups": ["C"],
        "extra": ["Principaux clients et marchés"],
    },
    "tresorerie": {"label": "Responsable trésorerie", "groups": ["D"], "extra": []},
    "stocks": {"label": "Responsable stocks", "groups": ["H"], "extra": []},
    "rh": {"label": "Responsable ressources humaines", "groups": ["E"], "extra": []},
    "fiscal": {"label": "Responsable fiscal", "groups": ["F"], "extra": []},
    "production": {
        "label": "Responsable production",
        "groups": ["H", "I"],
        "extra": ["Processus de production et prestations réalisées"],
    },
    "it": {
        "label": "Responsable informatique",
        "groups": [],
        "extra": [
            "Systèmes utilisés par cycle",
            "Droits d'accès et changements de systèmes",
            "Interfaces entre systèmes",
        ],
    },
}

# Modèles de processus inspirés des thèmes QCI : (libellé, catégorie de responsabilité, thème lié)
RESPONSIBILITY_CATEGORIES: dict[str, str] = {
    "initiation": "Initiation",
    "execution": "Exécution",
    "authorisation": "Autorisation",
    "validation": "Validation",
    "recording": "Enregistrement",
    "custody": "Garde / conservation",
    "control": "Contrôle",
    "reconciliation": "Rapprochement",
    "review": "Revue",
}
PROCESS_TEMPLATES: dict[str, list[tuple[str, str, str]]] = {
    "purchases": [
        ("Expression du besoin", "initiation", "B1"),
        ("Demande d'achat", "initiation", "B1"),
        ("Autorisation", "authorisation", "B2"),
        ("Sélection du fournisseur", "execution", "B3"),
        ("Création du bon de commande", "execution", "B4"),
        ("Approbation", "validation", "B5"),
        ("Réception", "custody", "B6"),
        ("Contrôle de réception", "control", "B6"),
        ("Établissement du bon de réception", "recording", "B7"),
        ("Réception de la facture", "recording", "B8"),
        ("Rapprochement des documents", "reconciliation", "B8"),
        ("Comptabilisation", "recording", "B8"),
        ("Autorisation du paiement", "authorisation", "B9"),
        ("Paiement", "execution", "B9"),
        ("Identification de la facture payée", "recording", "B10"),
        ("Archivage", "custody", "B10"),
    ],
    "sales": [
        ("Demande du client", "initiation", "C1"),
        ("Formalisation du contrat", "recording", "C2"),
        ("Autorisation de la prestation", "authorisation", "C1"),
        ("Réalisation de la prestation", "execution", "C3"),
        ("Facturation", "execution", "C3"),
        ("Contrôle de la facture", "control", "C5"),
        ("Transmission au client", "execution", "C5"),
        ("Enregistrement de la créance", "recording", "C6"),
        ("Encaissement", "execution", "C6"),
        ("Suivi et relance", "review", "C7"),
    ],
    "treasury": [
        ("Demande d'encaissement ou de décaissement", "initiation", "D3"),
        ("Justification", "control", "D2"),
        ("Autorisation", "authorisation", "D3"),
        ("Exécution", "execution", "D8"),
        ("Enregistrement", "recording", "D2"),
        ("Rapprochement", "reconciliation", "D6"),
        ("Revue", "review", "D7"),
    ],
    "payroll": [
        ("Recrutement", "initiation", "E2"),
        ("Constitution du dossier salarié", "recording", "E1"),
        ("Collecte des éléments de paie", "recording", "E4"),
        ("Contrôle des absences", "control", "E4"),
        ("Calcul de la paie", "execution", "E5"),
        ("Vérification", "control", "E5"),
        ("Validation", "validation", "E7"),
        ("Virement", "execution", "E8"),
        ("Rapprochement", "reconciliation", "E8"),
        ("Comptabilisation", "recording", "E6"),
    ],
    "taxes": [
        ("Identification de l'obligation", "initiation", "F1"),
        ("Collecte des données", "recording", "F2"),
        ("Préparation de la déclaration", "execution", "F2"),
        ("Contrôle", "control", "F3"),
        ("Revue", "review", "F5"),
        ("Dépôt", "execution", "F5"),
        ("Paiement", "execution", "F6"),
        ("Rapprochement", "reconciliation", "F6"),
        ("Archivage", "custody", "F7"),
    ],
    "accounting": [
        ("Réception des pièces", "recording", "G1"),
        ("Vérification", "control", "G1"),
        ("Enregistrement", "recording", "G1"),
        ("Justification des comptes", "control", "G2"),
        ("Rapprochements", "reconciliation", "G4"),
        ("Analyse des comptes d'attente", "control", "G3"),
        ("Écritures de clôture", "execution", "G5"),
        ("Revue", "review", "G5"),
        ("Production des états financiers", "execution", "G6"),
    ],
    "inventory": [
        ("Réception", "custody", "H1"),
        ("Enregistrement des entrées", "recording", "H1"),
        ("Stockage", "custody", "H2"),
        ("Sorties", "execution", "H1"),
        ("Inventaire", "control", "H3"),
        ("Analyse des écarts", "review", "H4"),
        ("Identification des stocks obsolètes", "review", "H5"),
    ],
    "fixed_assets": [
        ("Acquisition", "initiation", "I1"),
        ("Autorisation", "authorisation", "I1"),
        ("Réception", "custody", "I1"),
        ("Enregistrement au registre", "recording", "I2"),
        ("Amortissement", "execution", "I3"),
        ("Inventaire", "control", "I4"),
        ("Sortie ou cession", "initiation", "I5"),
        ("Autorisation de sortie", "authorisation", "I5"),
        ("Mise à jour comptable", "recording", "I2"),
    ],
}
TEMPLATE_NOTE = (
    "Modèle inspiré des thèmes du document QCI : point de départ à adapter, qui ne décrit pas le processus réel de "
    "l'entité. Les étapes issues du modèle restent « à confirmer » tant qu'une source ne les établit pas."
)
