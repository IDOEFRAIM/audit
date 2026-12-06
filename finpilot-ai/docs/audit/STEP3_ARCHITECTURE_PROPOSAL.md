# Étape III — Proposition d'architecture et découpage en lots

**Proposition à arbitrer, non engagée.** Elle prolonge l'architecture réelle de FinPilot : package `app/<domaine>/{service,…}.py`, modèles SQLAlchemy additifs, migrations Alembic (prochaine : `0020`), journal `plan_event`, API sous `/organizations/{org}/audits/{aid}/…`, frontend `features/audit/*`. Aucun LLM, aucun nouvel agent.

## 1. Principes
1. **Le contrôle est l'objet pivot.** Les cinq sous-étapes sont des **vues et appréciations typées sur les mêmes objets**, pas cinq modules de saisie.
2. **Aucun second registre de risques / bibliothèque documentaire / référentiel organisationnel** : le risque reste `plan_risk` ; la preuve reste `kn_evidence`/`Document` ; les acteurs restent `kn_actor` ; les procédures de l'entité restent `kn_procedure`.
3. **Proposer, jamais décider** : le logiciel propose (contrôles candidats, objectifs, cumuls, autorités, échantillons) ; l'auditeur confirme et conclut.
4. **Chaque lien porte sa provenance et l'empreinte de la source** (détection « source modifiée »).
5. **Distinctions structurelles** : inconnu ≠ absent ≠ inefficace ; déclaré ≠ observé ≠ testé ; potentiel ≠ avéré.

## 2. Modèle de données (tables préfixées `ic_`, additives)
Champs communs (`_Row` de l'étape II) : `id`, `engagement_id`, `created_by/at`, `updated_at`, `removed_at` ; auteurs déclaratifs (limite R2).
| Table | Contenu essentiel | Liens (références, pas de copie) |
|---|---|---|
| `ic_objective` | énoncé, assertions, cycle, origine (`auditor` \| `finpilot_proposal`), statut | `risk_ids` (plan_risk), `plan_objective_ids` |
| `ic_control` | énoncé consolidé, nature (préventif/détectif ; manuel/automatique/dépendant SI), fréquence déclarée, propriétaire, cycle, statut, version | `objective_ids`, `risk_ids`, `process/node_refs`, `system_ids`, `owner_actor_id` |
| `ic_control_origin` | une ligne par origine : `kind` (`procedure_step`, `node_control`, `interview_declared`, `observation`, `system_control`, `legacy_control`), `basis` (prévu/déclaré/observé), texte d'origine, **empreinte de la source** | source `{kind,id[,ref]}` |
| `ic_qci_answer` | thème (clé A1…I5), réponse (`yes/no/na/unanswered`), base (`declarative/corroborated/from_test`), observation, motivation, **libellé affiché** + `wording_source` (`provided`/`finpilot_proposal`) | `control_ids`, `risk_ids`, `evidence_ids` |
| `ic_assessment` | **type** (`design`, `operating`, `sod`, `authorisation`, `it_domain`), objet visé, résultat (`suitable/partial/unsuitable/not_assessed`), motivation, version, statut de revue | `control_id` ou `system_id`+domaine, `evidence_ids`, sources |
| `ic_test` | contrôle, objectif, période couverte, population (description + effectif), attributs, méthode d'échantillonnage choisie, résultats, exceptions, conclusion (`effective/deficient/not_concluded`), limites | `audit_procedure_id`, `workpaper_ids`, `evidence_ids` |
| `ic_sod_rule` | couple de natures incompatibles, périmètre (cycle/processus), origine, validité | — |
| `ic_sod_candidate` | cumul potentiel **calculé** (acteur, natures, périmètre, base), décision (`open/dismissed/compensated/confirmed`) + motivation | `rule_id`, lignes de la matrice, `compensating_control_id` |
| `ic_authorisation_expectation` | règle source, opération, autorité attendue, seuil `Decimal` + devise, période | `rule` (kn_procedure.rules[i]), délégation(s) |
| `ic_finding` | type (conception, fonctionnement, séparation, autorisation, informatique), condition, critère, cause, effet, sévérité (jugement), statut | `risk_ids`, `control_id`, `test_ids`, `assessment_ids`, `evidence_ids`, `audit_finding_id` (communication) |
| Champ commun `source_refs` | `[{kind,id,fingerprint}]` sur chaque objet ci-dessus | `kn_*` |
Reprise de l'existant : `AuditControl` (texte) → **reprise assistée** vers `ic_control`/`ic_objective` (jamais automatique), puis lecture seule.

## 3. États et transitions
- **Contrôle** : `candidate` (proposé depuis l'étape II) → `identified` (confirmé par l'auditeur) → `design_assessed` → `tested` → `concluded` ; transversal : `source_changed` (une source de l'étape II a changé) → retour à `identified` ou confirmation motivée ; `dropped` (motivé).
- **Test** : `planned` → `in_progress` → `executed` → `reviewed` (visas préparateur + réviseur, comme `AuditProcedure`) → `concluded`.
- **Constat** : `potential` (candidat issu d'une appréciation) → `confirmed` | `dismissed` (motivé) → `communicated` (lié à un `AuditFinding`) → suivi (`AuditFollowup`).
- **Candidat SoD / autorisation** : `open` → `dismissed` | `compensated` | `confirmed`.
- **Réponse QCI** : `unanswered` → `declarative` → `corroborated` → `from_test` (réservé aux réponses adossées à un test conclu) ; `na` motivé.
- **Dossier d'évaluation** (par cycle) : `draft` → `in_review` → `validated` → `reopened`, mêmes règles que `kn_dossier` (décision documentée si réserves).

## 4. Traçabilité, validation, versionnement
- Tout changement journalisé dans `plan_event` (entités `ic_*`), comme `kn_*`.
- **Versionnement** : une appréciation/un test/un contrôle validé qui change archive sa version (`history`) et repasse en brouillon (modèle `KnProcess`/`KnProcedure`).
- **Validation** : réutilise `review.py` (empreintes par module, `needs_review`, décision sur réserves ≥ 30 caractères) en ajoutant les modules `ic_*`.
- **Preuves** : une conclusion exige au moins une preuve ou une **justification explicite d'absence** ; les preuves sont référencées (pas dupliquées) ; un test cite les pièces testées.

## 5. Gestion des modifications provenant de l'étape II
Chaque `source_refs[i]` mémorise l'empreinte **de l'élément source** (procédure+version, contenu métier d'un nœud, règle, délégation, système, déclaration). Un service `refresh_sources` compare : élément modifié → objet `source_changed` + `kn_item` de type `update_request` existant ; **jamais de modification silencieuse** d'une appréciation ; la mise en page graphique est exclue (déjà le cas). Réutilise `reference-check` pour le niveau dossier.

## 6. Règles déterministes (aucune IA)
Liste fermée, toutes testables : candidats de contrôles depuis l'étape II (+ dédoublonnage **proposé** par normalisation de texte, jamais fusion automatique) ; objectifs candidats par (assertion × catégorie de risque) à partir de bibliothèques `reference`/`library` existantes ; tirage reproductible (graine) ; calcul d'exceptions, taux, couverture de période ; cumuls potentiels selon `ic_sod_rule` et dates de validité ; autorité à une date (titulaire/délégation) ; comparaison montant/seuil en `Decimal` ; cohérence (objectif sans contrôle, contrôle sans propriétaire, test sans preuve, source modifiée, thème sans base) ; assemblage de la matrice et du rapport. **Rien ne calcule un niveau de risque lié au contrôle, une efficacité ou une sévérité.**

## 7. Relations risques ↔ contrôles ↔ tests ↔ constats
`plan_risk` 1—n `ic_objective` n—n ; `ic_objective` n—n `ic_control` ; `ic_control` 1—n `ic_test` ; `ic_test`/`ic_assessment` n—n `ic_finding` ; `ic_finding` 0..1—1 `AuditFinding` (lettre de recommandations). La **matrice des risques et des contrôles** est une **vue** : risque × objectif × contrôle × conception × tests × constats, par cycle, avec statuts, lacunes explicites (objectif sans contrôle = « lacune à documenter », jamais « faiblesse » automatiquement).

## 8. Interfaces utilisateur
Un espace **« Évaluation du contrôle interne »** (à côté de « Prise de connaissance ») centré sur le contrôle : onglets **Contrôles** (consolidation et propositions), **Matrice** (risques × contrôles), **QCI** (vue par cycle/thème avec provenance), **Tests**, **Séparation des tâches**, **Autorisations**, **Systèmes**, **Constats**, **Revue**. Un panneau « Provenance » (étape II) en lecture seule dans chaque fiche ; navigation par liens ; filtres existants (`FilterBar`) ; éditeur de cartographie réutilisé en lecture pour situer un contrôle. L'onglet historique `controls` devient lecture seule après reprise.

## 9. Exports
Réutilisent `knowledge/exports.py`, `planning/pdf.py`, `audit/report.py`, `xlsx_export.py` : **Matrice des risques et des contrôles** (PDF et Excel, filtre de cycle, statut et version du dossier, lacunes explicites) et **Rapport des faiblesses du contrôle interne** (constats confirmés, preuves, recommandations, réponses de la direction via `AuditFinding`, limites et informations manquantes distinctes des faiblesses). Mentions : aucune conformité normative, validations déclaratives.

## 10. Migrations
`0020` : `ic_objective`, `ic_control`, `ic_control_origin`, `ic_qci_answer` ; `0021` : `ic_assessment`, `ic_test` ; `0022` : `ic_sod_rule`, `ic_sod_candidate`, `ic_authorisation_expectation` ; `0023` : `ic_finding`. Additives ; aucune table existante modifiée ; retour arrière testé comme `test_migration_0017…`. Éventuel `PlanRisk` : aucune colonne ajoutée (la dépendance à `AuditControl` du statut `control_provisional` est redirigée en code, pas en schéma).

## 11. Stratégie de tests
Garde-fous métier (aucun Oui/Non déduit ; observé ≠ efficace ; inconnu ≠ négatif ; potentiel ≠ avéré ; pas de niveau de risque automatique) ; déterminisme (même entrée → même sortie, graine) ; intégrité référentielle et isolation entre missions ; détection de source modifiée ; transitions et visas ; migrations ; **non-régression** étapes I et II et clôture (`blockers`) ; tests de composant des écrans ; deux campagnes de qualification (dossiers D1 et D2 enrichis) avec distinction des modes manuel / navigateur piloté / API ; qualification des exports (lecture, provenance, filtres).

## 12. Risques de régression et parades
| Risque | Parade |
|---|---|
| `PlanRisk.control_provisional` dépend d'`AuditControl` | garder le comportement jusqu'à la reprise ; test de caractérisation avant tout changement |
| Clôture de mission (`blockers`) | tests de contrôle **via `AuditProcedure`** ; test de non-affaiblissement |
| Empreintes/`needs_review` de l'étape II | aucun nouveau champ dans les modules existants ; modules `ic_*` séparés |
| Échelles de niveau hétérogènes | table de correspondance unique, testée |
| Homonymie « procédure » | libellés UI distincts (« Procédure de l'entité » / « Programme de travail ») |
| Duplication des référentiels | revue d'architecture par lot : aucune table copiant `plan_risk`, `kn_evidence`, `kn_actor` |

## 13. Référentiel QCI : fourni ≠ proposé
Le référentiel **fourni** = les 9 groupes et 63 thèmes d'informations à recueillir (`reference.THEMES`, provenance `SOURCE`). Les **formulations de questions** sont des propositions de FinPilot (`wording_source = finpilot_proposal`), jamais présentées comme le texte original. Les libellés originaux et les 5 questions générales restent **explicitement manquants** (backlog R1) ; leur fourniture se traduira par un simple renseignement de `wording_source = provided`, sans migration de structure.

## 14. Découpage proposé en lots de développement (verticaux autour du contrôle)
| Lot | Contenu | Livre | Dépend de |
|---|---|---|---|
| **A — Socle** | `ic_objective`, `ic_control`, `ic_control_origin`, sources avec empreintes, propositions déterministes depuis l'étape II, **matrice des risques et des contrôles en lecture** | le pivot et la matrice (déjà utile) | étape II |
| **B — QCI** | `ic_qci_answer`, vue par cycle/thème avec provenance, réponses motivées, états | QCI renseigné sans ressaisie | A |
| **C — Conception et tests** | `ic_assessment` (conception, fonctionnement), `ic_test` relié à `AuditProcedure`/feuilles/échantillons, couverture de période, visas | tests de conformité | A, B |
| **D — Séparation et autorisations** | `ic_sod_rule`/`candidate`, `ic_authorisation_expectation`, résolution d'autorité datée, seuils `Decimal` | sous-étapes 3 et 4 sur le pivot | A, C ; backlog R10/R12 utiles |
| **E — Systèmes d'information** | appréciation par système et domaine, dépendance contrôle automatique → ITGC | sous-étape 5 | A, C ; R13 |
| **F — Constats et rapport** | `ic_finding`, lien `AuditFinding`, **rapport des faiblesses**, **exports de la matrice** | les deux livrables | A–E |
| **G — Changements et qualification** | `refresh_sources`, revue/validation par cycle, reprise assistée d'`AuditControl`, 2 campagnes, documentation | clôture de l'étape III | A–F |
Chaque lot : migration, services, API, UI, tests, documentation, **revue anti-duplication** ; aucun lot n'introduit d'IA.


---

## Mise à jour après arbitrages définitifs (LOT A implémenté)

Cette section **complète sans effacer** la proposition ci-dessus ; en cas de divergence, elle prévaut.

1. **Échelles (D4 modifié)** : pas d'échelle sémantique unique. Le registre de risques garde `low/moderate/high` ; le LOT A n'introduit aucun niveau de contrôle, seulement des énumérations métier distinctes (type préventif/détectif, mode d'exécution, base prévue/déclarée/observée/documentée/historique, états de revue et de source).
2. **États de contrôle indépendants** : `identification_status`, `design_status`, `implementation_status`, `operating_status`, `review_state` ; aucun ne se déduit d'un autre ; en LOT A conception, mise en œuvre et fonctionnement restent « non évalué / non vérifié / non testé ».
3. **L'absence de preuve ne fonde jamais une conclusion positive** : validation d'identification impossible sans origine ou preuve, ni avec une source modifiée non prise en compte.
4. **Suivi des sources dès le LOT A** : `ic_candidate` (copie tracée de chaque formulation de l'étape II ou de l'ancienne saisie), `source_key` unique, empreinte, états à jour / modifiée / supprimée / inaccessible / remplacée, prise en compte tracée, détection en lecture seule.
5. **Identifiants stables, versions historiques, version de source dans chaque lien** : `ic_control.version/history`, `ic_control.source_refs[]` (`source_version`, `fingerprint`, texte lu, auteur, date).
6. **Relations multiples** : risques, objectifs, cycles, processus, activités, acteurs, systèmes (listes JSON de références, jamais de duplication d'objets).
7. **La matrice est une projection** (`GET …/control/matrix`), non persistée ; les lacunes sont documentaires.
8. **Écarts avec la proposition initiale** : les tables `ic_test`, `ic_conclusion`, `ic_finding`, `ic_rule`… ne sont pas créées (lots B à G) ; `ic_objective`, `ic_control`, `ic_candidate` sont les trois seules tables du LOT A ; la bibliothèque d'objectifs est une constante versionnée (`app/control/reference.py`), pas une table.
