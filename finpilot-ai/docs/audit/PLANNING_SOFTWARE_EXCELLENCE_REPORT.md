# Planification d'audit (étape 1) — rapport d'excellence logicielle (version finale de la phase)

Périmètre : Périmètre, Objectifs, Risques majeurs, Calendrier, Équipe — **sans LLM**. Aucun agent IA, LangGraph, AutoGen, étape 2+, ni modification de Warimara ; aucun déploiement sur le pilote. Rien n'est committé dans cette phase (le commit « deploy again » de l'utilisateur contient la phase précédente).
Statuts : PASS (prouvé par test/mesure) · PARTIAL · NOT DONE · NOT TESTED · NEEDS EXPERT VALIDATION. Données **synthétiques** ; aucune simulation n'est une validation humaine. Le nombre de tests n'est pas un indicateur de qualité : les preuves sont citées par priorité.

## Synthèse

| Priorité | Statut | Résumé |
|---|---|---|
| 0 Sécuriser | PASS (E501 : PARTIAL) | Diff relu ; 21 fichiers de tests restaurés (AST identique prouvé avant écriture) ; suites vertes. Exclusion E501 des modules `planning` conservée (129 lignes de prose, max 164 car.). |
| 1 Mapping + checklist | PASS | Corrections manuelles justifiées, groupées, historisées, persistantes à la réimportation ; 4 états ; checklist à 6 statuts. |
| 2 Couverture | PASS | Qualification assertion par assertion ; état « partiel » ; test indépendant du risque important d'un cycle exclu. |
| 3 Risques | PASS (hors UI de scission, devises NOT TESTED) | Fusion/scission, comparaison avant/après, cas limites de matérialité. |
| 4 Calendrier/équipe | PASS (CP-SAT NOT TESTED) | Chemin critique, replanification locale, défaut corrigé, réviseurs qualifiés. |
| 5 Performance | PASS jusqu'à 200 000 ; 500 000 refusé | Mesures réelles §5. |
| 6 Navigateur | PARTIAL | Parcours réel exécuté jusqu'à la replanification ; validation finale, PDF et Excel depuis l'UI non terminés. |
| 7 Exports | Excel PASS ; PDF NOT TESTED | PDF : rendu visuel impossible sans `poppler-utils` (autorisation demandée). |
| 8 Dossiers | PARTIAL | B, D, E ajoutés ; A, C existants ; F couvert par le scénario C (jeu non distinct). |
| 9 Validation pro | PARTIAL | Grille préparée ; titres ISA vérifiés, paragraphes NON vérifiés. |

Vérifications finales : backend suite complète + `ruff` + `mypy` (122 fichiers) verts ; frontend `tsc`, `eslint`, `vitest` (71) verts.

## P0 — Sécuriser les acquis
- État initial : formatage accidentel de 21 fichiers de tests (déjà dans l'historique).
- Correction : script `restore_tests.py` (scratchpad) : pour chaque fichier, comparaison `ast.dump` avec le commit `da6b685` ; écriture seulement si identique ; 21/21 restaurés, aucune commande Git destructive. Piège évité : lecture `git show` en UTF-8 explicite (en cp1252 tout paraissait « différent »).
- Limite : le dernier commit de l'utilisateur contient déjà ces fichiers ; la restauration est un changement non commité à relire. E501 : exclusion maintenue, mesurée (129 lignes, 100 % prose).
- Commit intermédiaire : **non fait** (autorisation requise) ; fichiers pertinents = tout `git status` hors `.next-*`.

## P1 — Mapping et checklist
- Avant : rattachement par préfixes seul, aucune correction, documents = liste simple.
- Après : `planning/mapping.py` (+ table `plan_account_override`, migration 0016). États : automatique / personnalisé / **à confirmer** (choix provisoire ou ambiguïté) / non reconnu. La correction prime tant que son cycle existe, est justifiée (≥ 10 car.), historisée (ancien → nouveau), survit à une réimportation (clé = numéro de compte). Impact calculé (cycles modifiés, importance avant/après, objectifs/risques/travaux conservés et à réexaminer) ; l'analyse enregistrée devient « périmée » (cache et empreinte de rattachement). Aucune décision supprimée.
- Checklist : `planning/checklist.py`, 24 modèles par cycle, statuts attendu/demandé/reçu/incomplet/validé/non applicable, dates de demande/réception/échéance, retard, vue « manquants », « non applicable » motivé, ajout manuel, modèle de bibliothèque non supprimable.
- Preuves : `test_planning_mapping.py` (8 tests). QA navigateur : correction d'un compte via l'UI (capture 01), checklist de 22 documents (02).
- Limites : ambiguïté par préfixes égaux impossible par construction (préfixes uniques) ; « à confirmer » provient donc des choix provisoires. Pas d'extraction de contenu des documents.

## P2 — Couverture qualifiée
- Problème : lien technique objectif→tâche ≠ couverture. Correction : `task_assertions` (assertions réellement traitées par le modèle) ; état **partiel** si une assertion n'est traitée par aucun travail ; liens qualifiés (justification, documents, limites : « couverture large » pour ≥ 4 assertions, heures = hypothèse) ; travail manuel = « non vérifiable », jamais présumé couvrant.
- Bibliothèque : **43 objectifs** de modèle (36 dans le parcours adaptatif réel), 14 cycles : test statique (chaque assertion a un modèle) + génération complète : 0 non couvert, 0 partiel. Dépendance ajoutée : collecte documentaire → prise de connaissance (observée en QA).
- Risque d'un cycle exclu : `excluded_cycle_risks` ; **erreur bloquante** si important (significatif ou RI élevé) sans décision ; décisions réintégrer / travail transversal (tâche sans cycle) / justifier ; test indépendant (le scénario n'inclut pas le cycle).
- Limite : la pertinence métier des modèles = NEEDS EXPERT VALIDATION (grille ligne 10).

## P3 — Risques
- Fusion (`risk_ops.merge`) : justification + base commune (assertion/compte/signal/catégorie) obligatoires, même cycle seulement refusé, cycles différents refusés ; sources « rejetées » avec filiation, preuves/travaux réassociés, niveau = le plus élevé, résultat « proposé ». Scission : toutes les preuves réparties, travaux réassociés (sinon à toutes les parties). Comparaison : `analysis/comparison` (nouveaux/disparus/modifiés, causes données/seuil/rattachement, risques et travaux à réexaminer), comparaison numérique (825 = 825.0000), validations jamais modifiées.
- Matérialité : bases absente/nulle/négative/déficit (valeur absolue + sens exposé), arrondis (333,33 × 0,5 % = 1,67), changement de taux tracé, seuil spécifique, repère modifié par nouvelles données → alerte, **seuils non recalculés automatiquement**.
- Preuves : `test_planning_risk_ops.py` (5). NOT TESTED : devises multiples. NOT DONE : UI de scission (API seule), grilles RI/RC/RND configurables.

## P4 — Calendrier et équipe
- Évaluation du moteur : heuristique de liste ; instances aléatoires reproductibles (`tests/perf_scheduling.py`, 10 graines). Écart de la durée à une borne inférieure (faible, positions fixes) : avant priorité critique 34 %/58 %/43 %/82 % (20/40/80/150 tâches) ; après 19,6 %/40,3 %/20,4 %/30,1 % ; < 0,04 s. Décision : OR-Tools **non installé et non nécessaire** à ce stade ; CP-SAT NOT TESTED (la borne est faible : l'écart réel à l'optimum est inconnu).
- **Défaut trouvé et corrigé** : le calendrier proposé pouvait enjamber une absence du responsable, puis le contrôle `owner_unavailable` bloquait la validation (révélé par la nouvelle priorité). Test dédié.
- Chemin critique (dépendances seules, marges) distinct du retard dû aux ressources/dates fixes (`delay_days`). Replanification locale (lecture seule) : réaffectation (contrôles + compétences vérifiées/non vérifiées) ou décalage (dépendances, nouveaux conflits, échéance), confirmés préservés, conflits irrésolubles nommés.
- Réviseurs : jamais l'exécutant, conflit bloquant exclu, disponible après la fin, heures de revue (15 %, hypothèse) ; équipe sans superviseur reconnue. Limite : l'allocation sans dates ne mesure pas la capacité (le calendrier révèle l'impossibilité) ; l'allocation a placé un junior sur des travaux de connaissance (QA) → NEEDS EXPERT VALIDATION.
- Preuves : `test_planning_schedule_quality.py` (9).

## P5 — Performance (WSL2, 14 CPU, Python 3.14.6, SQLite local, API via TestClient ; pas de temps navigateur)
| Lignes | Import journal | Mapping 1ʳᵉ | Analyse | Assistant avec/sans cache | Synthèse avec/sans | Base | Pic mémoire |
|---|---|---|---|---|---|---|---|
| 1 000 | 0,11 s | 0,05 s | 0,09 s | 0,25 / 0,64 s | 0,06 / 0,13 s | 1,1 Mo | 150 Mo |
| 10 000 | 1,27 s | 0,13 s | 0,51 s | 0,29 / 1,15 s | 0,08 / 0,32 s | 4,1 Mo | 180 Mo |
| 100 000 | 7,3 s | 1,08 s | 3,5 s | 0,24 / **20,4 s** | 0,07 / **3,2 s** | 34,7 Mo | 499 Mo |
Validation globale 100 000 : 0,03 s avec cache, 1,54 s sans. Limite : **199 999 et 200 000 lignes acceptés et validés** (8,6 s / 6,7 s, pic 758–835 Mo) ; **200 001 et 500 000 refusés** explicitement (HTTP « Trop de lignes (maximum 200000) », < 1,2 s). Limite non supprimée. Invalidation du cache : clé = version des données + paramètres + empreinte de rattachement ; testée (réimportation, seuil, paramètres, correction de mapping). Mesures uniques (pas de médiane) ; mémoire = pic du processus de test.

## P6 — Navigateur (instance isolée : backend 8011, frontend 3011, base temporaire)
Exécuté dans l'interface réelle : création de mission (6 champs, 1 clic), cycles (1 action groupée, ajoutée car 12 clics étaient nécessaires), correction de mapping (recherche, sélection, cible, justification, appliquer), checklist (1 clic → 22 documents), 36 objectifs proposés puis validés (2 clics), traçabilité (« Programme non généré : 36 », jamais « couvert »), analyse ×2 + comparaison (8 signaux disparus), 28 travaux (326 h), équipe (3 profils, 3 ajouts), 28 affectations, calendrier, chemin critique, 24 réviseurs (bouton ajouté, absent avant), indisponibilité → replanification (2 conflits irrésolubles, 1 réaffectation à compétences non vérifiées). Captures : `docs/audit/screenshots/qa/01…07`.
Préparé hors interface (API) : organisation et imports comptables (dossier client « existant »).
Mesures (approximatives, comptées à la main) : ~45 actions utilisateur, ~25 champs saisis, 0 ressaisie, 5 actions groupées ; l'ajout d'intervenants a été fait par script DOM (3 ajouts) — non compté en clics réels. **NOT DONE** : validation globale, revue, validation de la planification, PDF et Excel depuis l'UI, réouverture. À l'écran la validation montrait 2 erreurs bloquantes légitimes (seuil non documenté ; 3 tâches d'un responsable indisponible). Problèmes ergonomiques restants : 3 déclarations d'indépendance individuelles, select de statut de la checklist tronqué.
Tests frontend ajoutés (3) : correction de mapping groupée, checklist, décision de risque d'un cycle exclu.

## P7 — Exports
Excel (`openpyxl`, inspecté en lecture programmatique ; **pas ouvert dans Excel/LibreOffice**) : 13 feuilles, en-têtes figés, formats numériques `#,##0.00`, largeurs définies, sources et versions (mission, version des données, réglages), montants numériques, formules neutralisées. Défaut trouvé : aucun filtre de colonnes → ajouté et testé. NOT TESTED : lisibilité visuelle réelle.
PDF : rendu visuel **NOT TESTED**. Dépendance nécessaire : `poppler-utils` (`pdftoppm`) dans WSL (`sudo apt install poppler-utils`, ~quelques Mo) — **autorisation demandée**.

## P8 — Dossiers
B (services, sans stock) : le cycle stocks n'est pas proposé, aucun travail de stock, couverture complète. D (N seul, fiche vide) : motifs d'indisponibilité explicites, aucun signal sans données, validation impossible, calendrier refusé sans heures. E (13 cycles, 2 personnes, échéance courte) : calendrier déclaré impossible tâche par tâche, validation impossible, junior non réviseur. A/C : existants. F : scénario C (jeu de développement, non distinct) → PARTIAL. Données B/D/E distinctes mais minuscules (9 comptes).

## P9 — Validation professionnelle
`PLANNING_EXPERT_REVIEW_GRID.md` (20 lignes, nature N/P/L). Titres ISA 300/315/320/330 vérifiés (manuel IAASB 2021) ; **paragraphes et version 2026 non vérifiés**. Aucune validation revendiquée.

## Comparatif avant / après (jeu A)
| Mesure | Avant cette phase | Après |
|---|---|---|
| Couverture d'objectifs | lien technique | qualifiée par assertion (0 non couvert, 0 partiel sur 43) |
| Risque de cycle exclu | avertissement | erreur bloquante si important + 3 décisions |
| Rattachement | non corrigeable | corrigeable, justifié, historisé, persistant |
| Comparaison avant/après analyse | absente | disponible (UI incluse) |
| Calendrier | dates pouvant enjamber une absence ; écart 34–82 % | cohérent ; écart 20–40 % |
| Assistant 100 000 lignes | 26 s (avant cache) | 0,24 s ; 20 s sans cache |
| Réviseurs | manuels | proposition groupée (UI incluse) |

## Limites et reste à faire
Commit intermédiaire ; E501 ; devises ; UI de scission ; grilles RI/RC/RND configurables ; CP-SAT ; parcours navigateur complet jusqu'à la validation + PDF/Excel UI ; rendu PDF ; Excel dans un tableur ; paragraphes ISA ; dossier F distinct ; allocation consciente de la capacité sans dates ; adéquation expérience/complexité des affectations.
