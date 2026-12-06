"""Bibliotheque VERSIONNEE de questions du questionnaire de controle interne (LOT B).

Provenance : les 63 themes (6+10+8+8+8+7+6+5+5) viennent du document metier « Structure d'un questionnaire de controle
interne » (voir `app.knowledge.reference`). Les formulations ci-dessous sont des PROPOSITIONS de FinPilot elaborees a partir de
ces themes : elles ne reproduisent PAS le document metier original (dont les formulations n'ont pas ete fournies), ne sont pas
validees professionnellement et ne sont pas des regles internes de l'entite auditee. Les cinq questions generales
illustratives du document restent manquantes (aucune formulation inventee).

Versionnement : chaque question a un numero de version ; un questionnaire de mission en conserve un INSTANTANE (texte et
version exacts). Modifier cette bibliotheque ne modifie jamais une reponse enregistree : l'adoption d'une nouvelle version est
explicite, cote mission."""

from typing import Any

from app.control import reference as rf
from app.knowledge import reference as ref

LIBRARY_VERSION = "qci-0.1"
LIBRARY_STATUS = (
    "Formulations PROPOSÉES par FinPilot à partir des 63 thèmes du document métier : elles ne reproduisent pas ce document "
    "(dont les formulations n'ont pas été fournies), ne sont pas validées professionnellement et ne constituent pas les règles "
    "de l'entité auditée. Les cinq questions générales illustratives du document restent manquantes."
)
ORIGINS = {
    "finpilot_proposal": "Proposée par FinPilot",
    "business_document": "Fournie par un document métier",
    "auditor_custom": "Personnalisée par l'auditeur",
    "adapted": "Adaptée d'une version précédente",
}
VALUES = {"yes": "Oui", "no": "Non", "na": "Non applicable", "not_filled": "Non renseigné"}
FLAGS = {"investigating": "Investigation en cours", "insufficient": "Informations insuffisantes"}
BASES = {
    "declared": "Déclaratif",
    "documented": "Documenté",
    "observed": "Observé",
    "corroborated": "Corroboré",
    "test_result": "Issu d'un test conclu",
}
REVIEW_STATES = {
    "draft": "Brouillon",
    "in_review": "En revue",
    "reviewed": "Revu",
    "to_review": "À revoir après modification",
}
FOLLOWUP_KINDS = {
    "doc_request": "Demande documentaire",
    "complementary_question": "Question complémentaire",
    "interview_request": "Demande d'entretien",
    "observation_todo": "Observation à réaliser",
    "update_request": "Demande d'actualisation de l'étape II",
    "to_deepen": "Point à approfondir",
    "control_candidate": "Proposition de contrôle candidat",
    "test_need": "Besoin de test de conformité",
    "sod_need": "Besoin d'examen de la séparation des tâches",
    "authorisation_need": "Besoin d'examen des autorisations",
    "it_need": "Besoin d'appréciation informatique",
}
# besoins deja couverts par l'etape II : l'element de suivi correspondant (kn_item) est cree via le service existant
KN_KIND = {
    "doc_request": "doc_request",
    "observation_todo": "observation_todo",
    "update_request": "update_request",
    "to_deepen": "to_deepen",
}
FOLLOWUP_NOTE = "Demande de PRÉPARATION : aucun test, aucune évaluation de séparation des tâches, d'autorisation ou informatique n'est réalisé à ce stade (lots C, D, E)."

GROUP_INSTRUCTIONS = {
    "A": "Interroger la direction et consulter l'organigramme et les documents de gouvernance ; distinguer ce qui est écrit, déclaré et observé.",
    "B": "Suivre une opération du besoin au paiement ; distinguer le circuit prévu, le circuit déclaré par chaque interlocuteur et la pratique observée.",
    "C": "Suivre une vente de la commande à l'encaissement ; rapprocher les déclarations des responsables commercial et comptable.",
    "D": "Rapprocher les déclarations des responsables de caisse et de banque des pièces disponibles ; ne pas déduire une pratique d'un seul constat.",
    "E": "Confronter les déclarations des responsables RH et paie aux dossiers et états de paie disponibles.",
    "F": "Confronter le calendrier et les déclarations fiscales déclarés aux pièces disponibles ; ne pas présumer la législation applicable.",
    "G": "Confronter les déclarations du responsable comptable aux documents de justification et de clôture disponibles.",
    "H": "Confronter les déclarations des magasiniers et du responsable des stocks aux documents d'entrée, de sortie et d'inventaire.",
    "I": "Confronter les déclarations aux registres, aux pièces et aux inventaires disponibles.",
}
GENERIC_NOTE = (
    "Une réponse « Oui » reste déclarative tant qu'aucune pièce ni observation ne la corrobore ; elle ne démontre ni la conception, ni la mise en œuvre, "
    "ni l'efficacité d'un contrôle. Une information absente n'est jamais une réponse « Non »."
)

# clef du theme -> (question fermee, assertions, informations/preuves habituellement recherchees, questions complementaires)
_Q: dict[str, tuple[str, list[str], list[str], list[str]]] = {
    "A1": (
        "L'entité dispose-t-elle d'un organigramme actualisé, connu des responsables ?",
        ["presentation"],
        ["Organigramme daté", "Note de nomination récente"],
        ["Qui l'a établi et à quelle date a-t-il été mis à jour ?"],
    ),
    "A2": (
        "Les responsabilités de chaque poste sont-elles définies par écrit et communiquées aux titulaires ?",
        ["presentation"],
        ["Fiches de poste", "Descriptions de fonctions"],
        ["Comment les changements de responsabilités sont-ils communiqués ?"],
    ),
    "A3": (
        "Les procédures significatives sont-elles formalisées par écrit ?",
        ["presentation"],
        ["Manuel de procédures", "Notes de service"],
        ["Quelles procédures sont appliquées sans être écrites ?"],
    ),
    "A4": (
        "Les délégations de pouvoirs sont-elles formalisées, datées et limitées dans leur périmètre ?",
        ["occurrence"],
        ["Actes de délégation", "Tableau des pouvoirs de signature"],
        ["Les délégations temporaires sont-elles documentées et leur durée contrôlée ?"],
    ),
    "A5": (
        "Les fonctions d'initiation, d'autorisation, d'enregistrement et de conservation sont-elles réparties entre des personnes distinctes ?",
        ["occurrence", "completeness"],
        ["Matrice des responsabilités", "Profils d'accès"],
        ["Existe-t-il des cumuls de fonctions, même temporaires ?"],
    ),
    "A6": (
        "Les procédures sont-elles revues et mises à jour à intervalles définis ?",
        ["presentation"],
        ["Historique des versions", "Dates de mise à jour"],
        ["Qui est responsable de leur mise à jour ?"],
    ),
    "B1": (
        "Les demandes d'achat suivent-elles un circuit défini, de l'expression du besoin à la préparation de la demande ?",
        ["occurrence"],
        ["Demandes d'achat", "Procédure d'achat"],
        ["Comment les besoins urgents sont-ils traités ?"],
    ),
    "B2": (
        "Les demandes d'achat sont-elles autorisées par une personne habilitée avant commande ?",
        ["occurrence"],
        ["Demandes visées", "Règle interne d'autorisation"],
        ["Sur quelle base et jusqu'à quel montant l'autorisation est-elle donnée ?"],
    ),
    "B3": (
        "Les fournisseurs sont-ils sélectionnés selon des critères définis et documentés ?",
        ["occurrence", "valuation"],
        ["Dossiers de consultation", "Liste des fournisseurs agréés"],
        ["Comment les fournisseurs nouveaux sont-ils référencés et leurs coordonnées bancaires contrôlées ?"],
    ),
    "B4": (
        "Les bons de commande sont-ils numérotés de façon continue et leur séquence contrôlée ?",
        ["completeness"],
        ["Registre ou séquence des bons de commande"],
        ["Qui contrôle la séquence et comment les trous sont-ils traités ?"],
    ),
    "B5": (
        "Les commandes sont-elles approuvées par une personne habilitée avant envoi au fournisseur ?",
        ["occurrence"],
        ["Bons de commande approuvés", "Règle interne d'approbation"],
        ["Comment les commandes urgentes ou verbales sont-elles régularisées ?"],
    ),
    "B6": (
        "Les marchandises reçues sont-elles contrôlées en quantité et en état au regard de la commande ?",
        ["existence", "completeness"],
        ["Bons de livraison annotés", "Rapports de réception"],
        ["Quelle preuve est conservée du contrôle à la réception ?"],
    ),
    "B7": (
        "Un bon de réception est-il établi pour toute marchandise reçue, par une personne distincte de celle qui commande ?",
        ["existence", "completeness"],
        ["Bons de réception numérotés"],
        ["Qui établit le bon de réception et à quel moment ?"],
    ),
    "B8": (
        "Les factures fournisseurs font-elles l'objet d'un rapprochement avec les bons de commande et les bons de réception avant paiement ?",
        ["occurrence", "completeness", "accuracy"],
        [
            "Factures annotées ou pointées",
            "États de rapprochement",
            "Bons de commande et de réception correspondants",
        ],
        [
            "Qui effectue le rapprochement et à quel moment ?",
            "Comment les écarts sont-ils traités et la preuve du rapprochement conservée ?",
        ],
    ),
    "B9": (
        "Les paiements fournisseurs sont-ils autorisés par une personne habilitée, après vérification de la facture rapprochée ?",
        ["occurrence"],
        ["Ordres de paiement", "Règle interne d'autorisation des paiements", "Délégations"],
        ["Existe-t-il des seuils d'autorisation ou une double validation ?"],
    ),
    "B10": (
        "Un dispositif permet-il d'identifier les factures déjà payées pour éviter les doubles paiements ?",
        ["occurrence", "accuracy"],
        ["Mention « payé » sur les factures", "Contrôle de doublons dans le journal"],
        ["Comment les doubles paiements éventuels sont-ils détectés ?"],
    ),
    "C1": (
        "Les prestations ou ventes sont-elles autorisées avant exécution selon des règles définies ?",
        ["occurrence"],
        ["Devis validés", "Règle interne d'autorisation"],
        ["Qui valide les devis et selon quels seuils ?"],
    ),
    "C2": (
        "Les contrats clients significatifs sont-ils formalisés par écrit et conservés ?",
        ["rights_obligations", "occurrence"],
        ["Contrats signés", "Conditions générales"],
        ["Comment les modifications de contrat sont-elles prises en compte ?"],
    ),
    "C3": (
        "La facturation des prestations réalisées s'appuie-t-elle sur des justificatifs de réalisation (livraison, service fait) ?",
        ["occurrence", "completeness", "cutoff"],
        ["Bons de livraison ou attestations", "Factures"],
        ["Comment la facturation des prestations en cours de période est-elle suivie ?"],
    ),
    "C4": (
        "Les factures de vente sont-elles numérotées chronologiquement et sans rupture de séquence ?",
        ["completeness"],
        ["Registre ou séquence des factures", "Paramétrage de la numérotation"],
        ["Qui contrôle la séquence et comment les annulations sont-elles traitées ?"],
    ),
    "C5": (
        "Les factures sont-elles relues avant transmission au client ?",
        ["accuracy"],
        ["Factures visées", "Procédure de relecture"],
        ["Qui relit et quelle trace est conservée ?"],
    ),
    "C6": (
        "Les encaissements sont-ils enregistrés rapidement et rapprochés des factures concernées ?",
        ["completeness", "accuracy"],
        ["Reçus numérotés", "Relevés bancaires", "Lettrage clients"],
        ["Comment les encaissements non identifiés sont-ils traités ?"],
    ),
    "C7": (
        "Un suivi régulier des créances clients est-il réalisé et documenté ?",
        ["valuation", "existence"],
        ["États des créances", "Balance âgée"],
        ["Qui suit les créances et à quelle fréquence ?"],
    ),
    "C8": (
        "Les clients en retard de paiement sont-ils relancés selon une procédure définie ?",
        ["valuation"],
        ["Relances", "Échéancier"],
        ["Comment les créances douteuses sont-elles identifiées ?"],
    ),
    "D1": (
        "Un responsable de la caisse est-il désigné, distinct de la personne qui enregistre les opérations ?",
        ["existence", "completeness"],
        ["Note de désignation", "Matrice des responsabilités"],
        ["Qui remplace le responsable en son absence ?"],
    ),
    "D2": (
        "Les encaissements en espèces sont-ils justifiés par des pièces numérotées ?",
        ["completeness", "occurrence"],
        ["Reçus numérotés", "Journal de caisse"],
        ["Comment les reçus annulés sont-ils traités ?"],
    ),
    "D3": (
        "Les dépenses de caisse sont-elles autorisées avant paiement par une personne habilitée ?",
        ["occurrence"],
        ["Bons de dépense visés", "Règle interne"],
        ["Quel plafond de dépense s'applique et par qui est-il fixé ?"],
    ),
    "D4": (
        "Un plafond de caisse est-il défini et respecté ?",
        ["existence"],
        ["Procédure de caisse", "États de caisse"],
        ["Comment les excédents sont-ils versés en banque ?"],
    ),
    "D5": (
        "Des contrôles physiques de la caisse sont-ils réalisés régulièrement par une personne indépendante ?",
        ["existence"],
        ["Procès-verbaux de comptage"],
        ["Quelle est la fréquence des comptages et qui les réalise ?"],
    ),
    "D6": (
        "Des rapprochements bancaires sont-ils établis à une fréquence définie ?",
        ["existence", "completeness"],
        ["États de rapprochement bancaire"],
        ["Quelle est la fréquence et qui les établit ?"],
    ),
    "D7": (
        "Les rapprochements bancaires sont-ils revus par une personne distincte de celle qui les établit ?",
        ["accuracy"],
        ["Rapprochements visés"],
        ["Quelle trace de la revue est conservée ?"],
    ),
    "D8": (
        "Les moyens de paiement (chéquiers, accès bancaires) sont-ils sécurisés et leur usage restreint à des personnes habilitées ?",
        ["occurrence"],
        ["Liste des signataires", "Procédure de conservation"],
        ["Quelles doubles signatures ou validations sont exigées pour les virements ?"],
    ),
    "E1": (
        "Un dossier individuel est-il tenu pour chaque salarié et tenu à jour ?",
        ["existence", "occurrence"],
        ["Dossiers du personnel", "Contrats"],
        ["Qui tient les dossiers et comment sont-ils mis à jour ?"],
    ),
    "E2": (
        "Les recrutements sont-ils autorisés avant l'embauche par une personne habilitée ?",
        ["occurrence"],
        ["Demandes de recrutement visées"],
        ["Comment les modifications de rémunération sont-elles autorisées ?"],
    ),
    "E3": (
        "Les départs de salariés sont-ils communiqués sans délai au service de paie ?",
        ["completeness", "cutoff"],
        ["Notifications de départ"],
        ["Comment est contrôlée l'absence de paiement après un départ ?"],
    ),
    "E4": (
        "Les absences et congés sont-ils suivis et contrôlés avant le calcul de la paie ?",
        ["accuracy", "completeness"],
        ["États d'absences", "Demandes de congé visées"],
        ["Qui valide les absences et comment sont-elles transmises à la paie ?"],
    ),
    "E5": (
        "Les bulletins de paie sont-ils vérifiés avant validation de la paie ?",
        ["accuracy"],
        ["Bulletins annotés", "États de contrôle de paie"],
        ["Quelle vérification est réalisée et par qui ?"],
    ),
    "E6": (
        "Les retenues fiscales et sociales sont-elles contrôlées avant paiement ?",
        ["accuracy", "completeness"],
        ["États de charges sociales et fiscales"],
        ["Comment les paramètres de calcul sont-ils mis à jour ?"],
    ),
    "E7": (
        "La paie est-elle validée par une personne habilitée avant les paiements ?",
        ["occurrence"],
        ["Visa de validation de la paie"],
        ["Qui valide et sur quels documents ?"],
    ),
    "E8": (
        "Les virements de paie sont-ils rapprochés de la paie validée ?",
        ["occurrence", "accuracy"],
        ["Ordres de virement", "État de paie validé"],
        ["Comment les écarts éventuels sont-ils traités ?"],
    ),
    "F1": (
        "L'entité tient-elle un calendrier de ses obligations fiscales ?",
        ["completeness", "cutoff"],
        ["Calendrier fiscal"],
        ["Qui est responsable du respect des échéances ?"],
    ),
    "F2": (
        "Les déclarations fiscales sont-elles préparées à partir de données comptables justifiées ?",
        ["accuracy", "completeness"],
        ["États préparatoires", "Déclarations"],
        ["Quelles sources alimentent les déclarations ?"],
    ),
    "F3": (
        "La TVA est-elle contrôlée (collectée, déductible) avant déclaration ?",
        ["accuracy", "completeness"],
        ["États de TVA", "Rapprochement avec la comptabilité"],
        ["Comment sont traités les écarts entre la comptabilité et la déclaration ?"],
    ),
    "F4": (
        "Les retenues à la source sont-elles calculées et contrôlées selon une procédure définie ?",
        ["accuracy", "completeness"],
        ["États de retenues"],
        ["Comment les paramètres applicables sont-ils déterminés ?"],
    ),
    "F5": (
        "Les déclarations sont-elles revues par une personne distincte du préparateur avant dépôt ?",
        ["accuracy"],
        ["Déclarations visées"],
        ["Quelle trace de revue est conservée ?"],
    ),
    "F6": (
        "Les paiements fiscaux sont-ils rapprochés des déclarations correspondantes ?",
        ["accuracy", "completeness"],
        ["Preuves de paiement", "Déclarations"],
        ["Comment les pénalités éventuelles sont-elles identifiées ?"],
    ),
    "F7": (
        "Les avis et correspondances de l'administration fiscale sont-ils conservés et suivis ?",
        ["completeness", "presentation"],
        ["Classement des avis", "Registre de suivi"],
        ["Qui répond aux demandes de l'administration ?"],
    ),
    "G1": (
        "Les écritures comptables sont-elles appuyées par des pièces justificatives et approuvées avant enregistrement lorsque nécessaire ?",
        ["occurrence", "accuracy"],
        ["Pièces comptables", "Journaux"],
        ["Comment les écritures manuelles sont-elles justifiées et revues ?"],
    ),
    "G2": (
        "Les comptes significatifs font-ils l'objet d'une justification régulière ?",
        ["existence", "accuracy"],
        ["États de justification des comptes"],
        ["Quelle est la fréquence de justification et qui la réalise ?"],
    ),
    "G3": (
        "Les comptes d'attente sont-ils analysés et apurés régulièrement ?",
        ["classification", "completeness"],
        ["Analyses des comptes d'attente"],
        ["Quel est le délai de régularisation et qui le suit ?"],
    ),
    "G4": (
        "Les rapprochements bancaires sont-ils traduits en écritures comptables lorsque nécessaire ?",
        ["completeness", "accuracy"],
        ["Écritures de régularisation"],
        ["Comment les éléments en suspens sont-ils comptabilisés ?"],
    ),
    "G5": (
        "Les écritures de clôture sont-elles contrôlées par une personne distincte de celle qui les enregistre ?",
        ["cutoff", "accuracy"],
        ["Journal des écritures de clôture", "Revue des écritures"],
        ["Quelle checklist de clôture est utilisée ?"],
    ),
    "G6": (
        "Le référentiel utilisé pour établir les états financiers est-il identifié et appliqué de façon documentée ?",
        ["presentation", "classification"],
        ["Dossier d'établissement des états financiers"],
        ["Quelles options ou écarts spécifiques sont retenus ?"],
    ),
    "H1": (
        "Les entrées et sorties de stock sont-elles enregistrées au moment des mouvements sur la base de documents numérotés ?",
        ["existence", "completeness"],
        ["Bons d'entrée et de sortie", "Mouvements de stock"],
        ["Comment les mouvements sont-ils contrôlés par rapport aux ordres de fabrication ou de vente ?"],
    ),
    "H2": (
        "Les stocks sont-ils protégés physiquement (accès restreint, locaux sécurisés) ?",
        ["existence"],
        ["Procédures d'accès", "Liste des détenteurs de clés"],
        ["Qui peut accéder aux stocks et comment sont tracés les accès ?"],
    ),
    "H3": (
        "Des inventaires physiques sont-ils organisés selon une procédure définie ?",
        ["existence", "completeness"],
        ["Instructions d'inventaire", "Feuilles de comptage"],
        ["Quelle est la fréquence des inventaires, tournants ou annuels ?"],
    ),
    "H4": (
        "Les écarts d'inventaire sont-ils analysés, justifiés et validés avant régularisation ?",
        ["existence", "valuation"],
        ["États d'écarts", "Validations"],
        ["Qui valide les ajustements et sur quelle base ?"],
    ),
    "H5": (
        "Les stocks obsolètes ou à rotation lente sont-ils identifiés régulièrement ?",
        ["valuation"],
        ["États de rotation", "Analyses de dépréciation"],
        ["Comment la dépréciation est-elle déterminée ?"],
    ),
    "I1": (
        "Les immobilisations sont-elles appuyées par des pièces justificatives (factures, titres de propriété) ?",
        ["existence", "rights_obligations"],
        ["Factures d'acquisition", "Titres de propriété"],
        ["Comment les pièces sont-elles conservées ?"],
    ),
    "I2": (
        "Un registre ou une liste détaillée des immobilisations est-il tenu à jour et rapproché de la comptabilité ?",
        ["existence", "completeness"],
        ["Registre des immobilisations", "Rapprochement avec la comptabilité"],
        ["Qui tient le registre et comment les sorties sont-elles enregistrées ?"],
    ),
    "I3": (
        "Les méthodes de calcul des amortissements sont-elles définies, documentées et appliquées de façon constante ?",
        ["valuation"],
        ["Tableau d'amortissement", "Politique comptable"],
        ["Comment les changements de méthode sont-ils autorisés ?"],
    ),
    "I4": (
        "Des inventaires physiques des immobilisations sont-ils réalisés régulièrement ?",
        ["existence"],
        ["Procès-verbaux d'inventaire"],
        ["Quelle est la fréquence et quels écarts ont été relevés ?"],
    ),
    "I5": (
        "Les sorties et cessions d'immobilisations sont-elles autorisées par une personne habilitée avant réalisation ?",
        ["occurrence", "rights_obligations"],
        ["Décisions de cession", "Règle interne d'autorisation"],
        ["Comment les cessions sont-elles comptabilisées ?"],
    ),
}

# versions de questions : un numero par question (defaut 1). Une evolution de formulation incremente le numero ICI ; les
# questionnaires de mission en conservent l'instantane tant que l'auditeur n'adopte pas explicitement la nouvelle version.
_VERSIONS: dict[str, int] = {}
_TRANSVERSAL_GROUPS = {"A", "G"}


def library() -> list[dict[str, Any]]:
    """Questions de la bibliotheque (version courante). Les 63 themes y sont presents exactement une fois."""
    out = []
    for i, t in enumerate(ref.THEMES):
        q, assertions, evid, follow = _Q[t["key"]]
        hint = rf.OBJECTIVE_LIBRARY.get(assertions[0], {}).get("title") if assertions else None
        if t["key"] == "B8":
            hint = "Tout paiement fournisseur correspond à une réception constatée"
        out.append(
            {
                "code": t["key"], "number": t["number"], "theme_key": t["key"], "domain": t["group"], "domain_label": t["group_label"],
                "question": q, "description": f"Thème du document métier : {t['information']}.",
                "instructions": GROUP_INSTRUCTIONS[t["group"]], "typical_evidence": evid, "suggested_followups": follow,
                "objective_hint": hint, "assertions": assertions,
                "cycle_keys": [t["cycle_key"]] if t["cycle_key"] else [], "transversal": t["group"] in _TRANSVERSAL_GROUPS,
                "origin": "finpilot_proposal", "version": _VERSIONS.get(t["key"], 1), "status": "proposed", "position": i,
            }
        )  # fmt: skip
    return out


def get(code: str) -> dict[str, Any] | None:
    return next((q for q in library() if q["code"] == code), None)


def meta() -> dict[str, Any]:
    return {
        "library_version": LIBRARY_VERSION, "library_status": LIBRARY_STATUS, "count": len(_Q), "origins": ORIGINS, "values": VALUES,
        "flags": FLAGS, "bases": BASES, "review_states": REVIEW_STATES, "followup_kinds": FOLLOWUP_KINDS, "followup_note": FOLLOWUP_NOTE,
        "generic_note": GENERIC_NOTE, "domains": {g: v[0] for g, v in ref.GROUPS.items()},
        "illustrative_note": ref.ILLUSTRATIVE_NOTE,
    }  # fmt: skip
