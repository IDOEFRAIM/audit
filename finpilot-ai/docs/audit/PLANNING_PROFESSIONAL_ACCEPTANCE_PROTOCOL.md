# Protocole de recette professionnelle — planification FinPilot (étape 1)

Destiné à un chef de mission expérimenté, sans connaissance de l'architecture technique. **Ce protocole prépare l'évaluation ; il ne contient aucun résultat professionnel.** Les colonnes « observations » et « décision » sont à remplir par l'auditeur. FinPilot fonctionne ici **sans IA** : tout est déterministe ; les propositions du logiciel sont des aides, jamais des conclusions.

## 1. Le dossier fictif de démonstration
Entreprise commerciale fictive « Négoce Sahel Distribution » (XOF), exercice 2024, plan SYSCOHADA. Fichiers : `fixtures/planning/balance_n1_2023.csv`, `balance_n_2024.csv`, `journal_2024.csv` (827 lignes), `lettre_de_mission_fictive.pdf`, `presentation_entreprise_fictive.md`. Données entièrement synthétiques. Pour une seconde épreuve sur un jeu indépendant, utiliser les jeux de qualification générés par `backend/tests/qual_data.py` (commercial, services, industriel).

### Informations comptables disponibles
Balance N-1 (21 comptes), balance N (26 comptes), journal de l'exercice. **Absents volontairement** : fiche d'entité, organigramme, rapport précédent, procès-verbaux, contrôle interne documenté (le logiciel doit le signaler, pas l'inventer).
Situations plantées dans le dossier commercial (qualification) : écriture saisie deux fois, vente importante le 30/12, rupture de numérotation, compte d'attente 471, banque créditrice. Situations normales : loyers ronds mensuels, charges de personnel stables.

## 2. Prise en main (15 minutes)
1. Démarrer l'application (voir le guide d'installation du dépôt) ; ouvrir **Dossiers & Paramètres**, créer une entreprise (référentiel SYSCOHADA).
2. **Imports** : charger balance N-1, balance N, puis le journal (assistant en 3 étapes).
3. **Accueil de la mission** : créer la mission (intitulé, exercice, seuil provisoire, justification).
4. Menu **Planification & Risques › Dossier de planification** : cinq onglets (Périmètre, Objectifs, Risques majeurs, Calendrier des travaux, Équipe) + Synthèse. Renseigner votre nom dans « Intervenant » (déclaratif : l'application n'authentifie personne).

## 3. Travaux à réaliser
| # | Tâche | Résultat attendu |
|---|---|---|
| 1 | Charger la bibliothèque de cycles, inclure les cycles comportant des comptes (action groupée) | Cycles inclus ; cycles à comptes nuls restent « à examiner » |
| 2 | Rattacher le compte 601000 aux Stocks (recherche, sélection, justification) | Compte « Personnalisé » ; conséquences affichées ; aucune décision supprimée |
| 3 | Générer la checklist documentaire ; marquer 1 document « demandé », 1 « reçu », 1 « non applicable » (avec motif) | Statuts, dates et vue « manquants » cohérents ; « non applicable » refusé sans motif |
| 4 | Proposer puis valider les objectifs | 36 objectifs ; matrice de traçabilité : « programme non généré » tant qu'aucun travail n'existe |
| 5 | Lancer l'analyse préliminaire ; relancer avec un autre seuil de variation | Comparaison avant/après (signaux disparus/nouveaux) |
| 6 | Documenter le seuil de signification (repère, %, justification) | Seuils global / de travail / négligeable calculés ; montants exacts |
| 7 | Accepter les propositions de l'assistant ; évaluer 3 à 4 risques (RI, justification) ; qualifier 1 risque de significatif | Évaluations sous votre responsabilité ; niveau de non-détection suggéré par la grille |
| 8 | Consulter / modifier la grille RND (nouvelle version justifiée) | Les risques validés gardent la version de grille appliquée |
| 9 | Générer les travaux ; créer 3 profils (compétences déclarées / vérifiées) ; les ajouter avec un rôle | Budget horaire ; compétence inconnue jamais présumée |
| 10 | Fixer l'échéance (Synthèse › Paramètres) ; proposer et appliquer les responsables | Allocation prévisionnelle avec tableau de capacité ; cas non résolus expliqués |
| 11 | Proposer/appliquer le calendrier, puis les réviseurs | Aucun conflit bloquant ; réviseur ≠ exécutant |
| 12 | Déclarer une indisponibilité d'un intervenant ; examiner la replanification ; appliquer | Décalages/réaffectations proposés ; conflits irrésolubles nommés |
| 13 | Valider globalement (Synthèse) ; corriger via les boutons « Corriger dans … » ; soumettre à la revue ; valider | Version v1 figée |
| 14 | Exporter le PDF et l'Excel ; ouvrir une révision justifiée ; revalider | v2 ; v1 intacte |

## 4. Questions d'évaluation (à compléter par l'auditeur)
Pour chacune, noter : Pertinent / À ajuster / Inadéquat + commentaire.
1. Les cycles et le rattachement des comptes reflètent-ils votre pratique SYSCOHADA ?
2. Les 36 objectifs proposés sont-ils pertinents, complets, excessifs ? Lesquels manquent ?
3. Les assertions retenues par cycle sont-elles les bonnes ?
4. Les signaux de l'analyse préliminaire sont-ils utiles ? Quels faux positifs / signaux manqués constatez-vous ?
5. Les modèles de travaux répondent-ils réellement aux assertions annoncées ? Les couvertures larges signalées sont-elles à scinder ?
6. Les heures proposées (hypothèses) sont-elles réalistes ? Quelle part de revue (15 % par défaut) retenez-vous ?
7. L'affectation (compétences obligatoires / souhaitables, niveau minimal d'expérience, supervision) est-elle acceptable ? Quelles règles configureriez-vous ?
8. Le calendrier (jours ouvrés, capacité, dépendances, chemin critique) est-il exploitable ?
9. La grille RND et la suggestion de risque de non-détection sont-elles acceptables ?
10. Le dossier PDF et le classeur Excel sont-ils utilisables tels quels pour votre cabinet ?

## 5. Grille de pertinence métier (1 = inadéquat, 5 = pleinement adéquat)
| Critère | 1 | 2 | 3 | 4 | 5 | Observations |
|---|---|---|---|---|---|---|
| Mapping SYSCOHADA | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Objectifs par cycle | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Couverture par assertion | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Analyse préliminaire / signaux | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Seuils de signification | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Modèles de travaux | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Estimations horaires | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Affectations et supervision | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Calendrier et planification des ressources | ☐ | ☐ | ☐ | ☐ | ☐ | |
| Qualité du dossier de planification | ☐ | ☐ | ☐ | ☐ | ☐ | |

## 6. Grille d'ergonomie
| Critère | Note 1-5 | Observations (écran, action, difficulté) |
|---|---|---|
| Lisibilité des écrans | | |
| Nombre de manipulations (trop nombreuses ?) | | |
| Clarté des messages d'erreur (savez-vous quoi faire ?) | | |
| Navigation entre risques, objectifs et travaux | | |
| Actions groupées disponibles / manquantes | | |
| Temps d'apprentissage | | |

## 7. Points de vigilance
- Les heures, le seuil de variation (20 %), le seuil d'importance (5 %), la part de revue (15 %), le niveau minimal d'expérience par modèle et la grille RND sont des **hypothèses configurables**, pas des normes.
- Aucune validation n'est une signature authentifiée (application locale, auteurs déclaratifs).
- Une mission = une devise ; les données d'une autre devise sont exclues et signalées.
- Limite d'import : 200 000 lignes de journal ; au-delà, refus explicite.
- Le logiciel ne conclut rien : un signal n'est ni une preuve ni une fraude.
- Un risque d'un cycle exclu doit recevoir une décision (réintégrer / travail transversal / justification).

## 8. Mesures de productivité (à relever)
| Mesure | Outils habituels | FinPilot |
|---|---|---|
| Durée totale de préparation du dossier de planification | | |
| Nombre de saisies / ressaisies | | |
| Nombre de risques ou objectifs omis puis ajoutés | | |
| Nombre de corrections après revue | | |
| Conflits de calendrier détectés tardivement | | |
| Qualité perçue du dossier final (1-5) | | |

## 9. Protocole comparatif
Choisir **deux dossiers comparables** (taille, secteur, complexité) A et B. Planifier A avec les outils habituels du cabinet, B avec FinPilot (puis, si possible, inverser sur deux autres dossiers pour neutraliser l'effet dossier/ordre). Pour chaque planification : chronométrer ; compter les manipulations ; faire relire le dossier par un réviseur indépendant (même grille) en relevant omissions et corrections ; comparer la qualité finale (grille §5). Consigner les résultats **uniquement par l'auditeur** ; ne rien extrapoler d'un seul couple de dossiers.

## 10. Observations et recommandations de l'auditeur
Points forts : ………………………………………………………………………………………
Insuffisances bloquantes : ………………………………………………………………………
Améliorations prioritaires : ………………………………………………………………………
Décision : ☐ utilisable en l'état pour un essai ☐ utilisable après corrections ☐ non utilisable
Auditeur (nom, fonction, date) : ……………………………………………

---
## 11. Évaluation indépendante de chaque module (complément — planning-v1.0-rc1)
L'auditeur peut évaluer chaque module **séparément** (un même dossier de démonstration suffit : voir `PLANNING_DEMO_GUIDE.md`). Pour chaque point : niveau 1-5, « Non testé » ou « Non applicable », commentaire (feuille « Évaluation » de `PLANNING_EVALUATION_GRID.xlsx`).
- **Périmètre** : pertinence des cycles ; qualité du mapping ; facilité de correction (individuelle / groupée) ; gestion documentaire (checklist) ; identification et justification des exclusions ; traitement des données en devise étrangère.
- **Objectifs** : pertinence des objectifs ; exactitude des assertions ; exhaustivité ; qualité de la couverture par les travaux ; facilité de personnalisation.
- **Risques majeurs** : qualité des signaux (niveau, critères, limites, données justificatives) ; pertinence des propositions ; distinction RI / RC / RND ; seuils de signification ; traçabilité ; pertinence des réponses envisagées ; traitement des propositions non examinées.
- **Calendrier** : réalisme des charges ; pertinence des travaux ; faisabilité ; dépendances ; réorganisation en cas d'imprévu.
- **Équipe** : pertinence des affectations ; compétences ; expérience ; supervision ; répartition des charges.

## 12. Grille d'évaluation exportable
`docs/audit/PLANNING_EVALUATION_GRID.xlsx` (vierge, générée par `demo/make_evaluation_grid.py`) : niveaux 1 Inutilisable · 2 Insuffisant · 3 Acceptable avec corrections · 4 Satisfaisant · 5 Très satisfaisant · Non testé · Non applicable ; six critères évalués **séparément** (exactitude métier, utilité professionnelle, ergonomie, fiabilité, gain de temps potentiel, qualité des livrables) afin de repérer une fonctionnalité techniquement correcte mais inutile dans votre pratique ; colonnes commentaire, défaut constaté, correction souhaitée, priorité P0-P3, exemple concret ; feuilles « Registre des retours », « Mesures de productivité » et « Questionnaire ».

## 13. Mesure de la valeur réelle
Procédure comparative (§9) avec deux dossiers de complexité comparable ; mesures : temps total et par sous-étape, documents manipulés, ressaisies, corrections, risques pertinents identifiés, objectifs insuffisamment couverts, incohérences détectées, qualité du calendrier et du dossier final. **Aucune réponse, aucun gain de productivité n'est simulé ou pré-rempli** : les cellules restent vides jusqu'à la saisie par l'auditeur.

## 14. Sécurité et confidentialité de la démonstration
Pas d'authentification (limite à rappeler à chaque séance) ; données **synthétiques uniquement** ; ne pas exposer publiquement l'environnement ; ne pas importer de données réelles dans un environnement non sécurisé ; validations **déclaratives**, pas des signatures ; données isolées par environnement (`data-demo` ≠ `data` ≠ `data-pilot`). L'authentification fera l'objet d'une décision distincte avant tout usage collaboratif réel.

## 15. Traitement des retours
Registre : `PLANNING_FEEDBACK_REGISTER.md` (P0-P3). Les prochaines évolutions doivent être justifiées par ces observations.
