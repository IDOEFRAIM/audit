# Étape III — Diagnostic de l'existant (code réel)

Analyse faite sur le dépôt au commit `fba4819` (clôture de l'étape II). **Aucune implémentation de l'étape III** n'est engagée. Les chemins cités existent dans le dépôt.

## 1. Ce que l'étape III doit produire
Cinq sous-étapes : (1) questionnaire de contrôle interne (QCI), (2) tests de conformité, (3) vérification de la séparation des tâches, (4) revue des autorisations et validations, (5) appréciation des contrôles informatiques. Deux livrables : **matrice des risques et des contrôles** et **rapport des faiblesses du contrôle interne**.

## 2. Fonctionnalités historiques de contrôle interne (avant l'étape II)
| Élément | Où | Ce qu'il fait réellement | Limite pour l'étape III |
|---|---|---|---|
| `AuditControl` (table `audit_control`) | `persistence/models.py`, `audit/method.py`, `api/audit_method.py` (`/controls`), UI `method-tabs.tsx::ControlsTab`, page `/audit/controle-interne` | Une ligne = **un risque en texte libre** + **un contrôle en texte libre** + `design` (`effective|deficient|not_assessed`) + `operating` (`effective|deficient|not_tested`) + `procedure_id` + commentaire. `controls_summary` compte | **Second « registre de risques » de fait** (le risque est une chaîne, non relié à `plan_risk`) ; pas d'identité stable du contrôle ; pas de preuve, pas de source de l'étape II, pas de versionnement ; échelle de risque `high/medium/low` ≠ celle du registre (`low/moderate/high`) |
| `AuditProcedure` (programme de travail) | `models.py`, `audit/work.py` (`init_program`, `add_procedure`, `run_procedure`, `sign`), bibliothèque `audit/planning.py::LIBRARY`, UI `program-tab.tsx` | Procédures **de l'auditeur** par cycle : assertions, `test_code` (moteur d'analyse), statut, feuilles liées, **visas préparateur et réviseur** | Aucun lien au contrôle testé ni au risque du registre unique ; homonymie avec `KnProcedure` (procédure **de l'entité**) |
| `AuditWorkpaper` / `AuditReview` / `AuditSampleItem` | `models.py`, `audit/work.py`, `audit/mus.py`, `audit/engine.py` | Feuille de travail **figée** (résultat d'un test ou d'un échantillon, version de données), conclusions nominatives en ajout seul, valeurs auditées d'échantillon (MUS) | Conçus pour des tests **sur données comptables**, pas pour des tests de fonctionnement d'un contrôle (attributs, population, exceptions) |
| `AuditFinding` / `AuditFollowup` | `models.py`, `audit/work.py::findings`, `audit/method.py::followups`, UI `findings-tabs.tsx` | Point d'audit (constat, risque `high/medium/low`, recommandation, réponse de la direction) et journal de suivi ; statut `open|communicated|closed` | Aucune distinction **faiblesse de conception / de fonctionnement / séparation / autorisation / informatique** ; pas de lien au contrôle ni aux tests ; pas de critère/cause/effet structurés |
| Planification : `PlanRisk.control_level` / `detection_level` | `planning/risks.py` (`out`, `update`, `detection_suggestion`) | Niveau de risque lié au contrôle saisi **avec justification** ; suggestion de risque de non-détection par grille ; `control_provisional` vrai si aucun `AuditControl.design` apprécié | La dépendance au `AuditControl` historique devra être redirigée vers les nouveaux objets (sinon contradiction) |
| `plan_task` types « Analyse du contrôle interne », « Contrôles de trésorerie/stocks… » | `planning/library.py::WORK_TYPES` | Tâches planifiées, calendrier, affectations | Les nouveaux travaux de l'étape III doivent se rattacher à ces tâches (réutilisation du calendrier) |
| Clôture : `audit/work.py::blockers` | idem | Une mission ne se clôture pas avec une procédure du programme non terminée ou sans visas | Les tests de contrôle doivent passer par `AuditProcedure` pour bénéficier de ces garde-fous |

## 3. Contrat de données hérité de l'étape II (réutilisable tel quel)
Endpoints `…/knowledge/step3/contract`, `…/step3/coverage`, `…/step3/reference-check`, `…/qci-contract`, `…/responsibilities/matrix`, `…/rules`, `…/delegations`, `…/systems`, `…/risks/register`, `…/dossier` (état de revue et empreintes). Modèles : `kn_actor`, `kn_responsibility`, `kn_procedure` (étapes, règles, matrice procédure/pratique, versions), `kn_process` (nœuds : responsabilités, contrôles texte, systèmes, sources), `kn_system` (contrôles informatiques identifiés), `kn_interview` (déclarations, `controls_declared`), `kn_observation` (`controls_observed`, comparaison), `kn_evidence` (document de la bibliothèque), `kn_item` (contradictions, points, demandes), `kn_risk_link` (risque ↔ processus, sources, contrôles identifiés), `kn_dossier` (revue, empreintes). Registre unique : `plan_risk` (étape I) + objectifs `plan_objective`, assertions, cycles `plan_cycle`.

## 4. Insuffisances structurelles constatées (code réel)
1. **Le contrôle n'est pas un objet de premier rang.** Il existe sous quatre formes de texte libre non reliées : `kn_process.nodes[].controls`, `kn_procedure.steps[].control`, `kn_interview.questions[].structured.controls_declared`, `kn_observation.controls_observed`, `kn_system.controls[]`, plus `AuditControl.control`. Un même contrôle apparaît avec des formulations différentes (dossier 1 : « Triple rapprochement avant paiement » / « Rapprochement facture / bon de commande »).
2. **Pas d'objectif de contrôle** : un risque porte `assertions` et `objective_ids` (objectifs d'audit de l'étape I) mais rien ne dit « ce que le contrôle doit garantir ».
3. **Deux registres de risques latents** : `AuditControl.risk` (texte) et `AuditFinding.risk` (niveau) hors du registre unique.
4. **Aucun objet « test de fonctionnement d'un contrôle »** (population, période, attributs, échantillon, exceptions) ; les feuilles de travail existantes sont orientées balance/journal.
5. **Aucune règle d'incompatibilité** (volontairement) ni notion de **chaîne d'activités** sur laquelle la combiner (même cycle ? même flux de transactions ?).
6. **Seuils de règles non numériques** (`value` texte) : un test d'autorisation nécessitera des montants `Decimal` + devise.
7. **Délégation ↔ autorité** : `to` texte, `to_id` facultatif ; pas de résolution « qui pouvait autoriser à la date D ».
8. **Pas de preuve attachée à une conclusion** (seulement à des éléments de l'étape II) ; `AuditReview` se rattache à une feuille de travail.
9. **Collision de vocabulaire** : « procédure » (entité, `KnProcedure`) vs « procédure du programme » (auditeur, `AuditProcedure`) ; `risk_level` `high/medium/low` vs `low/moderate/high`.
10. **Aucun suivi des sources par lien** : l'étape II détecte les changements par module, mais un objet de l'étape III devra mémoriser l'empreinte **de chaque source utilisée** pour signaler « source modifiée depuis ».

## 5. Réutilisation obligatoire (pas de duplication)
`plan_risk` (registre unique), `plan_objective`/assertions, `kn_*` (organisation, cartographies, preuves, procédures, systèmes), `Document`/`DocumentLink` (bibliothèque documentaire), `AuditProcedure`+`AuditWorkpaper`+`AuditReview`+`AuditSampleItem`+`mus.py` (programme, feuilles, échantillons, visas), `AuditFinding`+`AuditFollowup` (communication et suivi des points), `plan_event` (journal), `plan_task` (calendrier), moteurs PDF/Excel existants (`reports/pdf.py`, `planning/pdf.py`, `xlsx_export.py`, `audit/report.py`), mécanismes de revue/validation et d'empreinte de `knowledge/review.py`.

## 6. Risques de régression identifiés
- `PlanRisk.out()` : `control_provisional` dépend d'`AuditControl` : toute évolution doit conserver le comportement actuel tant que l'étape III n'est pas livrée.
- `audit/work.py::blockers` : ne pas affaiblir les conditions de clôture.
- Étape II : les nouveaux objets ne doivent modifier ni les empreintes de l'étape II ni la sémantique `needs_review`.
- Frontend : `audit-view.tsx` (onglets `controls`, `knowledge`, `understanding`) et `nav.ts`.
- Échelles de niveaux : toute conversion entre `high/medium/low` et `low/moderate/high` doit être explicite et testée.
