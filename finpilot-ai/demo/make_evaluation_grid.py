"""Génère la grille d'évaluation EXPORTABLE (Excel) destinée à l'auditeur : docs/audit/PLANNING_EVALUATION_GRID.xlsx.
Le fichier est VIERGE : aucune note, aucun commentaire, aucun résultat n'est prérempli (rien n'est simulé)."""

from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

OUT = Path(__file__).resolve().parents[1] / "docs" / "audit" / "PLANNING_EVALUATION_GRID.xlsx"
LEVELS = "1 - Inutilisable,2 - Insuffisant,3 - Acceptable avec corrections,4 - Satisfaisant,5 - Très satisfaisant,Non testé,Non applicable"
CRITERIA = ["Exactitude métier", "Utilité professionnelle", "Ergonomie", "Fiabilité", "Gain de temps potentiel", "Qualité des livrables"]
FEATURES = {
    "Périmètre": ["Pertinence des cycles proposés", "Qualité du rattachement des comptes (mapping)", "Facilité de correction du mapping (individuelle / groupée)",
                  "Gestion documentaire (checklist, statuts, échéances)", "Identification et justification des exclusions", "Traitement des données en devise étrangère"],
    "Objectifs": ["Pertinence des objectifs proposés", "Exactitude des assertions", "Exhaustivité de la bibliothèque", "Qualité de la couverture par les travaux (matrice de traçabilité)",
                  "Facilité de personnalisation (objectifs, décisions de couverture)"],
    "Risques majeurs": ["Qualité des signaux (niveaux, critères, limites)", "Pertinence des propositions de risques", "Distinction RI / RC / RND et grille RND",
                        "Seuils de signification", "Traçabilité signaux → risques → objectifs → travaux", "Pertinence des réponses envisagées",
                        "Traitement des propositions non examinées (décisions groupées, validation préliminaire)", "Fusion / scission de risques"],
    "Calendrier": ["Réalisme des charges (heures)", "Pertinence des travaux générés", "Faisabilité du calendrier (jours ouvrés, capacité)", "Dépendances et chemin critique",
                   "Réorganisation en cas d'imprévu (replanification)"],
    "Équipe": ["Pertinence des affectations proposées", "Compétences (obligatoires / souhaitables / vérifiées)", "Niveau d'expérience minimal", "Supervision et réviseurs",
               "Répartition des charges (capacité prévisionnelle)"],
    "Transversal": ["Validation globale et erreurs actionnables", "Versions, révision justifiée et historique", "Dossier PDF", "Classeur Excel", "Mode démonstration / prise en main"],
}


def main() -> None:
    wb = openpyxl.Workbook()
    head = PatternFill("solid", fgColor="DCE6F1")
    ws = wb.active
    assert ws is not None
    ws.title = "Évaluation"
    cols = ["Module", "Fonctionnalité", *CRITERIA, "Commentaire", "Défaut constaté", "Correction souhaitée", "Priorité (P0-P3)", "Exemple concret"]
    ws.append(cols)
    for m, feats in FEATURES.items():
        for f in feats:
            ws.append([m, f])
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = head
        c.alignment = Alignment(wrap_text=True, vertical="top")
    dv = DataValidation(type="list", formula1=f'"{LEVELS}"', allow_blank=True)
    pv = DataValidation(type="list", formula1='"P0,P1,P2,P3"', allow_blank=True)
    ws.add_data_validation(dv)
    ws.add_data_validation(pv)
    n = ws.max_row
    dv.add(f"C2:{get_column_letter(1 + len(CRITERIA))}{n}")
    pv.add(f"{get_column_letter(3 + len(CRITERIA) + 2)}2:{get_column_letter(3 + len(CRITERIA) + 2)}{n}")
    for i, w in enumerate([16, 52, *[18] * len(CRITERIA), 40, 36, 36, 12, 40], 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    leg = wb.create_sheet("Légende")
    for r in [("Niveau", "Signification"), ("1 - Inutilisable", "Ne peut pas être utilisé en pratique"), ("2 - Insuffisant", "Résultats ou usage insuffisants"),
              ("3 - Acceptable avec corrections", "Utilisable après corrections identifiées"), ("4 - Satisfaisant", "Utilisable en l'état"), ("5 - Très satisfaisant", "Apporte une valeur nette"),
              ("Non testé", "Non évalué"), ("Non applicable", "Hors de votre pratique"), ("", ""),
              ("Priorité", "P0 résultat financier incorrect, perte de données ou blocage critique ; P1 fonctionnalité métier incorrecte ou inutilisable ; P2 difficulté ergonomique ou inefficacité importante ; P3 amélioration secondaire"),
              ("", ""), ("Distinguer", "Une fonctionnalité peut être techniquement correcte mais inutile dans votre pratique : le noter dans « Utilité professionnelle » et expliquer dans « Commentaire ».")]:
        leg.append(list(r))
    leg.column_dimensions["A"].width = 34
    leg.column_dimensions["B"].width = 110
    reg = wb.create_sheet("Registre des retours")
    reg.append(["Identifiant", "Sous-étape", "Description du problème", "Contexte", "Étapes de reproduction", "Résultat observé", "Résultat attendu", "Impact métier", "Gravité (P0-P3)", "Preuve (capture, fichier)", "Statut"])
    for c in reg[1]:
        c.font = Font(bold=True)
        c.fill = head
    sv = DataValidation(type="list", formula1='"Périmètre,Objectifs,Risques majeurs,Calendrier,Équipe,Transversal"', allow_blank=True)
    gv = DataValidation(type="list", formula1='"P0,P1,P2,P3"', allow_blank=True)
    st = DataValidation(type="list", formula1='"Nouveau,Qualifié,En cours,Corrigé,Vérifié,Refusé,Reporté"', allow_blank=True)
    for d, col in ((sv, "B"), (gv, "I"), (st, "K")):
        reg.add_data_validation(d)
        d.add(f"{col}2:{col}300")
    for i in range(1, 12):
        reg.column_dimensions[get_column_letter(i)].width = 28
    prod = wb.create_sheet("Mesures de productivité")
    prod.append(["Mesure", "Outils habituels du cabinet", "FinPilot", "Observations"])
    for m in ["Temps total", "Temps par sous-étape : Périmètre", "Temps par sous-étape : Objectifs", "Temps par sous-étape : Risques majeurs", "Temps par sous-étape : Calendrier",
              "Temps par sous-étape : Équipe", "Nombre de documents manipulés", "Nombre de ressaisies", "Nombre de corrections après revue", "Risques pertinents identifiés",
              "Objectifs insuffisamment couverts", "Incohérences détectées", "Qualité du calendrier (1-5)", "Qualité du dossier final (1-5)"]:
        prod.append([m])
    for c in prod[1]:
        c.font = Font(bold=True)
        c.fill = head
    for i, w in enumerate([46, 30, 30, 50], 1):
        prod.column_dimensions[get_column_letter(i)].width = w
    q = wb.create_sheet("Questionnaire")
    q.append(["Question", "Réponse de l'auditeur"])
    for t in ["Quelles tâches FinPilot vous a-t-il réellement facilitées ?", "Quelles tâches avez-vous préféré réaliser manuellement ?", "Quelles informations vous ont manqué ?",
              "Quels résultats vous paraissent incorrects ?", "Quelles fonctionnalités sont superflues ?", "Quelles fonctionnalités vous empêchent encore d'utiliser FinPilot au quotidien ?",
              "Utiliseriez-vous FinPilot pour votre prochaine mission ? Pourquoi ?"]:
        q.append([t])
    q.column_dimensions["A"].width = 80
    q.column_dimensions["B"].width = 100
    for c in q[1]:
        c.font = Font(bold=True)
        c.fill = head
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print("écrit :", OUT)


if __name__ == "__main__":
    main()
