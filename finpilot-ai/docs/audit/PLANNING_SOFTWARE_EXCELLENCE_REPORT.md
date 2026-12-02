# Planification d'audit (étape 1) — rapport d'excellence logicielle

Périmètre : cinq modules (Périmètre, Objectifs, Risques majeurs, Calendrier, Équipe), **sans LLM** (assistant déterministe conservé, aucun LangGraph/AutoGen, aucune étape 2 à 7, pas de multi-utilisateur). Warimara et le pilote n'ont pas été touchés. Rien n'est committé ni déployé.

Statuts : PASS (prouvé par test ou mesure), PARTIAL (fait en partie), NOT DONE / NOT TESTED (non réalisé ou non vérifié), NEEDS EXPERT VALIDATION (jugement professionnel requis). Les scénarios sont **synthétiques** ; aucune simulation n'est une validation humaine.

## 1. Résultat global

| Lot | Statut | Résumé |
|---|---|---|
| 0 Assainissement | PARTIAL | Suite backend complète, ruff, mypy, tsc, lint, vitest verts. Formatage des 21 fichiers de tests : effet de bord prouvé neutre (AST identique), mais exclusions E501 non réduites, pas de script de restauration. |
| 1 Périmètre | PARTIAL | Importance d'un cycle explicable (poids en balance OU activité du journal, seuils réglables). Non fait : corrections manuelles de mapping, comptes ambigus, checklist documentaire à statuts, reprise d'une mission précédente. |
| 2 Objectifs | PASS (hors UI avancée) | Bibliothèque multi-assertions, génération adaptative, décisions de couverture justifiées, matrice, validation en masse, objectifs personnalisés préservés. |
| 3 Risques | PARTIAL | Taxonomie de signaux, consolidation par cycle, métriques d'exception, écart d'ouverture, séquences de pièces, modèles de réponse aux risques. Non fait : fusion/scission manuelle, comparaison ancien/nouveau après changement de seuil, grilles RI/RC/RND configurables, tests de cas limites de matérialité (bases nulles/négatives). |
| 4 Calendrier | PARTIAL | Jours ouvrés, capacité, revues imputées. Non fait : chemin critique, tâches fixes/mobiles, comparaison de replanification locale, évaluation CP-SAT (OR-Tools non installé, pas de téléchargement sans accord). |
| 5 Équipe | PARTIAL | Réviseurs proposés en groupe, heures de revue dans la charge (exécution/revue/total). Compétences jamais présumées. Multi-utilisateur non implémenté (documenté). |
| 6 Cohérence | PARTIAL | Matrice de traçabilité (API + UI), validation agrégée. Analyse d'impact des 10 types de changement : non vérifiée de bout en bout. |
| 7 Ergonomie | NOT TESTED | Rejeu navigateur du scénario A avec métriques non refait sur cette itération ; captures de la phase précédente seulement. |
| 8 Performance | PASS (mesuré jusqu'à 200 000 lignes) | Voir §3. 500 000 lignes refusées par conception (limite d'import 200 000). |
| 9 Livrables | PARTIAL | Export Excel (nombres, sources/versions, neutralisation des formules) testé. Rendu visuel du PDF : NOT TESTED (aucun moteur de rendu installé). Vérification ISA sur sources officielles et grille de validation auditeur : NOT DONE. |
| 10 Qualification | PARTIAL | Dossiers A et C (tests). B, D, E, F : NOT DONE. |

## 2. Avant / après (jeu synthétique du scénario A)

| Mesure | Avant | Après | Preuve |
|---|---|---|---|
| Objectifs sans travail | 17 | 0 | `test_planning_scenario.py`, `test_planning_excellence.py` |
| Travaux générés | 24 | 38+ (un travail couvre plusieurs assertions ; pas une tâche par objectif) | idem |
| Risques sans travail de réponse | non mesuré | 0 (12 modèles de réponse, dont clôture, doublons, ruptures de séquence, comptes d'attente, écarts balance/journal) | `test_risk_response_templates_cover_journal_risks` |
| Réviseurs | affectation manuelle (~20 actions) | proposition groupée + application en un appel | `test_review_hours_and_grouped_reviewers` |
| Heures de revue | absentes de la charge | 15 % (hypothèse réglable, 0–1) placées après la fin du travail | idem |
| Appels d'écriture du scénario | 146 | réduits (allocation/réviseurs/calendrier appliqués en bloc) ; chiffre exact non remesuré | `planning_scenario.py` |
| Conflits de calendrier | non mesuré | non mesuré | — |

## 3. Performance (API, TestClient, SQLite local ; pas de temps navigateur)

Machine : WSL2, 14 CPU, Python 3.14. Harnais : `python -m tests.perf_planning 1000 10000 100000`. Mesures à 100 000 lignes : synthèse 4,49 → 0,05 s, validation 2,44 → 0,03 s, assistant 26,1 → 0,14 s, mapping (1ʳᵉ lecture) 2,2 → 1,04 s, analyse préliminaire 6,9 → 2,9 s. Causes : relectures répétées du journal ; corrections : lecture par colonnes et cache en mémoire **indexé sur la version des données et les paramètres** (jamais servi après changement ; testé). Limites : un seul processus, cache perdu au redémarrage ; 500 000 lignes non testées (import refusé par conception) ; temps frontend non mesurés.

## 4. Défauts corrigés (cause → correction)

- 17 objectifs sans travail : modèles de travaux à une assertion → modèles multi-assertions couvrant toute la bibliothèque, tous cycles.
- Risques sans réponse : aucun modèle → `RISK_TASKS` avec déclencheurs (`journal:*`, `variation:*`, `unusual_balance`, `opening_gap`, `balance_journal_gap`…), documents, livrable, risques/objectifs liés.
- Séquences de pièces non détectées pour « VT-2024-0050 » → expression régulière généralisée (testée).
- Réviseurs bloqués par une règle de rang trop stricte et par l'indisponibilité pendant le travail → rang = préférence expliquée ; disponibilité vérifiée après la fin du travail.
- Variations lues en signe brut → lues dans le sens naturel du solde, sans pourcentage si base nulle ou changement de sens.
- Excel : formules injectées (`=…`, `+…`, `@…`) neutralisées (préfixe + type chaîne explicite), montants numériques.

## 5. Architecture réelle

Voir `PLANNING_MODULE_ARCHITECTURE.md`. Ajouts : `planning/coverage.py` (matrice, décisions), `planning/cache.py`, `planning/xlsx_export.py`, migration `0015_plan_objective_coverage` (colonnes `coverage_status`, `coverage_note`). Routes : `GET /plan/coverage`, `POST /plan/objectives/{id}/coverage`, `POST /plan/objectives/bulk-decision`, `GET|POST /plan/reviewers[/apply]`, `POST /plan/allocation/apply`, `GET /plan/export.xlsx`. UI : carte « Traçabilité et couverture » (filtre par état, décisions justifiées), lien Export Excel.

## 6. Tests et vérifications (réels)

Backend : suite complète + ruff + mypy (118 fichiers) verts ; nouveaux tests ciblés dans `test_planning_excellence.py` (8 : séquences, couverture/décisions, réponses aux risques, taxonomie, réviseurs/heures, réviseurs sans supervision, export Excel, cache). Frontend : tsc, eslint, vitest (68) verts. Pas de test frontend dédié à la carte de traçabilité ; vérification navigateur de cette carte : NOT TESTED.

## 7. Limites connues

- Heures de revue (15 %), seuil de variation (20 %), poids d'importance (5 %) : **hypothèses non normatives**, réglables, à valider.
- Cache valable dans un seul processus. Pas d'authentification : auteurs déclaratifs.
- Pas de rendu PDF visuel vérifié ; pas de comparaison heuristique/CP-SAT.

## 8. Points à valider par un auditeur qualifié (NEEDS EXPERT VALIDATION)

Bibliothèque d'objectifs et d'assertions ; modèles de réponse et heures ; critères d'importance des cycles ; taxonomie des signaux ; règles de supervision/réviseur ; références ISA (non vérifiées sur sources officielles dans cette itération).

## 9. Reste à faire (ordre proposé)

1. Lot 1 : corrections de mapping et comptes ambigus, checklist documentaire à statuts.
2. Lot 3 : fusion/scission de risques, comparaison ancien/nouveau, tests de matérialité (bases nulles/négatives).
3. Lot 4 : chemin critique et replanification locale comparée.
4. Lot 7/10 : rejeu navigateur mesuré, dossiers B, D, E, F.
5. Lot 9 : rendu PDF visuel (outil de rendu à installer sur accord), grille de validation et références ISA.
6. Lot 0 : réduire les exclusions E501 ; script de restauration ciblé des tests formatés (à relire avant exécution).
