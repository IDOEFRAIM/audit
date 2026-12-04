# Planification (étape 1) — rapport de préparation à l'évaluation professionnelle

Sans LLM, sans agent IA, sans étapes 2+, Warimara non modifié, **aucun déploiement ni action sur le pilote**. Rien n'est committé (commit préparé, voir §12). Données synthétiques ; aucune validation professionnelle n'a eu lieu.

## 1. État des cinq modules
| Module | État | Notes |
|---|---|---|
| Périmètre | PASS | Mapping corrigeable (4 états, historique, persistant à la réimportation), checklist documentaire, paramètres (échéance, calendrier, réglages), devises (exclusion signalée) |
| Objectifs | PASS | 43 modèles / 36 proposés dans le dossier commercial ; couverture qualifiée par assertion (état « partiel ») ; décisions justifiées |
| Risques majeurs | PASS | Fusion, **scission (API + interface)**, comparaison avant/après, grille RND versionnée, risque important d'un cycle exclu bloquant |
| Calendrier | PASS | Jours ouvrés, capacité, chemin critique, replanification cumulative, résolution de surcharge guidée |
| Équipe | PASS (règles à valider) | Compétence obligatoire/souhaitable/vérifiée/inconnue, niveau minimal d'expérience, supervision, capacité prévisionnelle sans dates |

## 2. Derniers défauts identifiés (cette phase)
1. Allocation : un junior recevait des travaux de connaissance/CI ; réaffectation avec compétence non vérifiée proposée.
2. Allocation sans dates : capacité non mesurée.
3. **Défaut trouvé en navigateur** : échéance de mission absente de l'interface (API seule).
4. Cas non résolus de l'allocation masqués après application.
5. Profils : compétences non éditables après création.
6. Replanification : décalages individuellement faisables mais empilés sur le même créneau (surcharge) — corrigé, test dédié.
7. Aucune action d'application d'une replanification dans l'interface ; aucune aide pour résoudre une surcharge.
8. Justification d'une révision préremplie par la note de validation précédente.
9. Erreurs bloquantes sans lien vers l'élément à corriger.
10. PDF : troncatures silencieuses de libellés (tâches, dépendances, faits), symbole « ● » rendu « ? », en-têtes d'assertions coupés, signaux limités à 40.
11. Excel : pas de filtres, impression en colonnes éclatées sur 66 pages, alignements.
12. « Supervision continue » et « Revue des dossiers » attribuables à un junior (niveaux minimaux manquants).
13. Données en devise étrangère exclues **sans signalement**.
14. Jeux de qualification : identifiants hors série qui noyaient le test des ruptures de numérotation (défaut de jeu, pas du logiciel ; corrigé et documenté ci-dessous).

## 3. Corrections effectuées
Règles d'affectation configurables (`assignment_rules`, `min_experience_by_template`), `eligibility`, `capacity_view`, tableau de capacité ; grille RND versionnée (`plan_risk_grid`, `grid_version` par risque validé) ; UI scission/fusion/grille/paramètres/réviseurs/déclarations d'indépendance cochables (une action, décision individuelle par case)/édition des compétences/résolution de surcharge/« Corriger dans … » ; replanification cumulative avec recherche de créneau ; PDF sans troncature, matrice « X » ; Excel filtres, paysage, une page de large, en-têtes répétés ; `foreign_currency` (analyse + validation) ; migration 0016.

## 4. Parcours navigateur intégral (instance isolée : backend 8011, frontend 3011, base temporaire)
Exécuté depuis l'interface réelle, **sans préremplir la mission par l'API** : création de l'entreprise ; import des trois fichiers par l'assistant d'import (3 étapes) ; création de la mission ; cycles (action groupée) ; correction de mapping ; checklist (3 statuts, refus d'un « non applicable » sans motif) ; 36 objectifs proposés puis validés ; analyse préliminaire ; seuil de signification documenté ; propositions de l'assistant acceptées ; 4 risques évalués et validés (1 significatif) ; 39 travaux (424 h) ; 3 profils, rôles, déclarations d'indépendance ; échéance ; affectations, calendrier, réviseurs ; indisponibilité déclarée ; décalages appliqués ; surcharge révélée puis résolue (réaffectations manuelles, puis recalcul des dates) ; **0 erreur bloquante** ; soumission, validation v1 ; export PDF/Excel (liens) ; ouverture d'une révision justifiée ; revalidation v2 ; rechargement et persistance vérifiés.
Précisions honnêtes : (a) les fichiers d'import ont été injectés dans le sélecteur de fichiers par script (le navigateur intégré ne sait pas choisir un fichier local) — les composants et contrôles de l'interface sont ceux d'un utilisateur ; (b) des macros JavaScript ont enchaîné des clics sur de vrais boutons ; le nombre exact de clics n'est donc pas un chronométrage humain ; (c) 4 risques seulement évalués sur 19 (les autres restent « proposés » : avertissements, non bloquants) ; (d) la **clôture formelle de la mission** (onglet Synthèse & Supervision) n'a pas été exécutée : elle dépend des procédures de l'étape suivante, hors périmètre. Mesure approximative : ~60 actions d'interface hors imports, 0 ressaisie, 6 actions groupées.
Ergonomie restante : « non applicable » d'une checklist exige de saisir d'abord le commentaire (message clair mais flux en deux temps) ; 15 risques à évaluer un par un.

## 5. Captures
`docs/audit/screenshots/qa/` : 01-11 (mapping, checklist, traçabilité, comparaison, calendrier, chemin critique, replanification, parcours validé v2, grille RND, import).

## 6. Qualification des exports
- **PDF** (Poppler, 12 pages, rendu visuel lu page par page) : couverture, pagination, marges, tableaux, matrice, programme, calendrier, affectations, justifications, sources, version, statut vérifiés. **Montants et contenus comparés à l'instantané validé** (script `verify_pdf` : 39/39 tâches et dates, 36 objectifs, 19 risques, 3 seuils : 0 écart). Limites : fiche d'entité non renseignée (affiché « Non renseigné »).
- **Excel** (ouvert dans LibreOffice, rendu 16 pages paysage) : 13 feuilles, en-têtes figés, filtres, largeurs, formats numériques, sources et versions. Non ouvert dans Microsoft Excel lui-même (Excel installé mais non piloté). 
- Volumineux : mission à 100 000 lignes : Excel 1,09 s, PDF 0,99 s.

## 7. Dossiers indépendants (`tests/qual_data.py`, graine fixe ; `test_planning_qualification.py`)
| Dossier | Mapping | Objectifs / couverture | Détection | Calendrier / validation |
|---|---|---|---|---|
| Commercial (20 comptes, journal ~280 lignes) | 0 erreur | 33 obj., 0 non couvert, 0 partiel | **5/6 plantés détectés** : doublon, vente de fin d'exercice, rupture de numérotation, compte d'attente, banque créditrice. **Manqué** : écriture du samedi 4,65 M (sous le seuil de travail : le test ne retient que les montants ≥ seuil) | faisable, 0 bloquant |
| Services (16 comptes, dossier propre) | 0 erreur | 26 obj. | 0 planté ; 9 signaux dont **faux positifs** : écritures de fin de période (dotation du 31/12) et montants ronds (acquisition, impôts, dotation) | faisable |
| Industriel (20 comptes) | 0 erreur | 33 obj. | 3/3 variations plantées (emprunt, matières, immobilisations) ; faux positif : fin de période | faisable |
| Révision d'une mission validée | — | — | nouveaux/modifiés/disparus identifiés après nouveau journal + seuil ; risques/travaux à réexaminer | v1 conservée, modification sans révision refusée (409), délai réduit déclaré **impossible**, nouvelle version non validable |
Aucune conclusion non démontrée (signaux ≤ « anomalie potentielle », aucun risque validé d'office, aucun mot « fraude »). Ajustements de jeux (documentés) : identifiants hors série et découvert insuffisant dans le dossier commercial, corrigés **avant** de relire les détections (défauts de construction du jeu) ; le signal manqué du week-end a été conservé.
Limite : jeux de 16 à 20 comptes, plus riches que les précédents mais encore petits ; ils ne prouvent pas la généralisation à des plans de comptes réels.

## 8. Performances (WSL2, 14 CPU, Python 3.14.6, SQLite local, API via TestClient ; 5 exécutions, médiane [min–max] ; certaines exécutions ont partagé la machine avec d'autres travaux → dispersion à lire avec prudence)
| Lignes | Import journal | Mapping 1ʳᵉ | Analyse | Assistant avec / sans cache | Synthèse avec / sans | Validation avec / sans | Pic mémoire | Base |
|---|---|---|---|---|---|---|---|---|
| 10 000 | 0,84 s [0,79–0,96] | 0,10 s | 0,42 s | 0,19 s / — | 0,07 s | 0,04 s | 181 Mo | 4,1 Mo |
| 100 000 | 10,96 s [9,2–15,2] | 1,63 s | 4,68 s [4,0–5,2] | 0,49 s / **21,4 s** [18,7–23,9] | 0,24 / 2,68 s | 0,17 / 1,68 s | 500 Mo | 34,7 Mo |
| 200 000 | 21,06 s [19,9–25,4] | 2,77 s | 8,35 s [7,3–9,4] | 0,73 s | 0,31 s | 0,27 s | 758 Mo | 68,5 Mo |
Limite 200 000 vérifiée : 199 999 et 200 000 acceptés ; **200 001 et 500 000 refusés** explicitement (« Trop de lignes (maximum 200000) », < 1,2 s). Goulet restant : l'assistant sans cache à 100 000 lignes (≈ 21 s) — non optimisé car le cache versionné est toujours actif en usage normal (invalidation testée : réimportation, seuils, paramètres, rattachement). Mesures antérieures à cette phase (assistant 0,24 s, import 7,3 s) : plus rapides à vide ; l'écart reflète la charge concurrente. Aucune dégradation structurelle constatée.

## 9. Tests
Backend : suite complète verte, `ruff` et `mypy` (122 fichiers) verts. Frontend : `tsc`, `eslint`, 72 tests verts. Migration : `test_planning_migration.py` (0013→head, 0016↔0015 avec données). Persistance/exports : tests d'export, de versions, de révision. Le nombre de tests n'est pas un indicateur de qualité : les preuves sont les parcours, rendus et mesures ci-dessus.

## 10. Migrations
0014→0016 testées sur bases isolées (montée, retour arrière à 0015, remontée). Les données propres à 0016 sont perdues au retour arrière → sauvegarde obligatoire. Procédure : `PLANNING_MIGRATION_PROCEDURE.md`. **Non testé** : copie réelle de la base pilote (autorisation requise).

## 11. Limitations restantes
Mission = une devise (exclusion signalée) ; pas d'authentification ; limite d'import 200 000 lignes ; capacité = indisponibilités déclarées seulement (autres missions inconnues) ; règles d'affectation, heures, seuils, grille RND = hypothèses non validées ; détection des écritures de week-end limitée par le seuil de travail ; faux positifs attendus (montants ronds légitimes, écritures de clôture) ; 15 risques évalués un par un ; CP-SAT non évalué ; clôture formelle de mission non testée ; références ISA 300/315/330/220 **non vérifiées** au niveau des paragraphes (ISA 320 recoupé sur la variante UK seulement) ; Excel non ouvert dans Microsoft Excel ; jeux de qualification de petite taille.

## 12. Conditions de déploiement (aucun déploiement effectué)
1. Autorisation écrite pour toucher le pilote. 2. Sauvegarde, test de migration sur une **copie** de la base pilote, vérification fonctionnelle, plan de restauration. 3. Backend et frontend redémarrés ensemble (nouvelles routes et colonnes). 4. Aucune autre modification.
Commit préparé (non exécuté) : tous les fichiers modifiés/ajoutés de `finpilot-ai/backend`, `finpilot-ai/frontend/features/audit`, `docs/audit` (hors `qualification_runs.jsonl` obsolète), message « Planification : affectation, grilles RND, mapping, checklist, qualification et exports » avec l'attribution requise.

## 13. À valider par un auditeur qualifié
Bibliothèque d'objectifs et assertions ; mapping SYSCOHADA ; modèles de travaux et heures ; règles de niveau minimal et de supervision ; grille RND ; seuils (variation 20 %, importance 5 %, revue 15 %) ; faux positifs/négatifs ; pertinence du dossier PDF/Excel ; références ISA (paragraphes). Voir `PLANNING_EXPERT_REVIEW_GRID.md` et `PLANNING_PROFESSIONAL_ACCEPTANCE_PROTOCOL.md`.

## 14. Verdict
**READY pour une évaluation professionnelle, sous conditions** : (i) logiciel stable sur les parcours testés, exports vérifiés visuellement, dossiers indépendants et performances mesurés, migration testée sur bases isolées ; (ii) l'évaluation doit se faire sur un environnement de test (pas le pilote) ; (iii) les limitations du §11 sont connues et communiquées à l'auditeur, en particulier que les hypothèses et références ISA ne sont pas validées. Ce verdict est **technique** : la validation métier reste entièrement à obtenir d'un auditeur qualifié. Aucune insuffisance critique connue n'est masquée ; les points restants (références ISA, clôture formelle, copie pilote) sont des prérequis de validation ou de déploiement, pas des blocages de l'évaluation en environnement de test.

---
## Addendum (2026-12-04) — stabilisation planning-v1.0-rc1
Voir `PLANNING_RC1_RELEASE_NOTES.md`. Points traités : niveaux et critères de signaux (jeu distinct), propositions de risques ouvertes bloquantes + validation préliminaire documentée, devises (montants par devise, décision documentée requise), références ISA vérifiées (`PLANNING_ISA_REFERENCES.md`), environnement et dossiers de démonstration, grille d'évaluation et registre des retours. Le verdict READY (évaluation professionnelle, sous conditions) est **maintenu** ; ISA 300/315/320/330/200/210/220/240 ne sont plus « non vérifiés ».
