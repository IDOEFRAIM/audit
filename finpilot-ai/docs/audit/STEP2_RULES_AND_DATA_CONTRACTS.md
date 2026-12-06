# Étape II — Règles métier et contrats de données

Toutes les règles sont déterministes (aucun LLM). Auteurs et validations sont **déclaratifs** (pas d'authentification). Références : code dans `backend/app/knowledge/`, API sous `/api/organizations/{org}/audits/{aid}/knowledge/…`.

## Règles métier (garde-fous testés)
1. **Absence d'information ≠ réponse négative** : les 63 thèmes démarrent « non renseigné » ; `qci_answer` reste `null` ; l'état « issu d'un test de contrôle » n'est jamais produit à l'étape II.
2. **Déclaré ≠ contrôle efficace** : un contrôle identifié (prévu / déclaré / observé) porte `evaluated:false` ; aucun risque résiduel (`residual_risk:null`).
3. **Registre de risques unique** (`plan_risk`) : signal (`kn_item` `risk_signal`) → proposition (`proposed`, origine `knowledge`, niveau « non évalué ») → retenu (décision de l'auditeur : niveau inhérent + justification ≥ 10 car.). Rapprochement de risques similaires = signalement + décision documentée, **jamais de fusion**.
4. **Planification validée jamais modifiée en silence** : une proposition de risque devient un signal ; une *proposition de révision* (`plan_revision`) n'ouvre une révision (`lifecycle.revise`) que sur décision justifiée.
5. **Contradictions** conservées côte à côte (≥ 2 sources) ; clôture avec résolution ≥ 10 car. ; le logiciel ne tranche pas.
6. **Observation ponctuelle non généralisée** ; divergence exige une note de comparaison.
7. **Procédures** : règles de l'entité avec source obligatoire, aucun seuil inventé ; changement de version archivé ; impact indicatif sur cartographies/risques (`GET …/procedures/{id}/impact`).
8. **Cartographie** : modèle unique (graphe + table). Contrôles structurels : *erreurs bloquantes* = connexion invalide, référence inexistante/supprimée ; *avertissements* = acteur inconnu, isolée, branche sans issue alternative, **condition manquante**, **branche sans suite (dead_end)**, **sans fin**, **sans début**, inaccessible, **sans source / source invalidée** ; *infos* = catégorie absente, modèle non confirmé. Les boucles métier sont autorisées (seule la boucle sur soi-même est refusée).
9. **Dossier** : brouillon → en revue → validé ; réserves (éléments ouverts, divergences, thèmes non renseignés…) exigent une **décision documentée ≥ 30 car.** ; empreintes par module : toute modification après validation est détectée (`needs_review`) ; réouverture motivée ; historique des versions conservé.
10. **Non-applicabilité** d'un thème motivée (≥ 10 car.).

## Contrats de données pour l'étape III (lecture seule)
- `GET …/qci-contract` : par thème `answer_state`, `linked` (déclaré/corroboré), `mapped` (procédures, activités, points : plusieurs-à-plusieurs), `contradictions_open`, `missing`, justification de non-applicabilité. Colonnes futures : Numéro / Question / Oui / Non / N-A / Observations / Risque.
- `GET …/step3/contract` : cycles, acteurs (responsabilités, délégations déclarées), processus (id, **version**, statut, nœuds, liens), **matrice activités × responsabilités** (+ catégories par acteur, données préparatoires sans détection d'incompatibilité), règles internes, **contrôles identifiés** (origine, responsable déclaré, fréquence déclarée, preuve attendue, risques), documents/preuves, divergences, risques (retenus / à examiner / signaux), éléments `for_step3`, demandes d'actualisation.
- `GET …/step3/reference-check?version=&fingerprint=` : l'étape III mémorise `(version, empreinte)` du dossier consulté ; la réponse indique si la source a changé. `POST …/step3/update-requests` : demande d'actualisation (aucune modification).
- Identifiants stables ; références plutôt que recopies.

## Données (migrations additives 0017 et 0018)
`kn_sheet`, `kn_actor`, `kn_evidence`, `kn_interview`, `kn_observation`, `kn_procedure`, `kn_process`, `kn_item` (0017) ; `kn_risk_link` (complément de `plan_risk` : processus, activités, sources, contrôles identifiés, causes/conséquences, rapprochements) et `kn_dossier` (état de revue, versions) (0018). Aucune table ni colonne de la planification n'est modifiée. Retour arrière : supprime uniquement les tables `kn_*` (sauvegarder `backend/data` avant). Journal : `plan_event` (entités `kn_*`).

## Exports
`GET …/export.pdf` et `…/export.xlsx` (filtre `?cycle_key=`) : moteurs existants (reportlab, openpyxl) ; état, version et empreinte du dossier ; mention « non validé » ; textes neutralisés contre l'injection de formules.

## Compléments (campagne de consolidation) — données structurées pour les sous-étapes 3 à 5
- **Migration 0019** (additive, réversible) : `kn_system` (référentiel des systèmes d'information) et `kn_responsibility` (responsabilités structurées). Les nœuds de cartographie gagnent `system_ids`.
- **Systèmes** (`/systems`) : champs documentables listés dans `STEP3_READINESS.md` §5 ; une information est *renseignée*, *manquante*, *déclarée inconnue* (`declared_unknown`) ou *aucune déclarée* (`field_status = none_declared`) — quatre états distincts ; une information renseignée ne peut pas être déclarée inconnue ; les contrôles informatiques sont identifiés (`controls_evaluated:false`).
- **Responsabilités** (`/responsibilities`, `/responsibilities/matrix`) : acteur (fonction ou personne), activité, nature, base (prévue/déclarée/observée), partage (`shared_with`), affectation temporaire (`valid_from/valid_to`), délégant, sources/preuves ; la matrice agrège table + activités cartographiées et expose `effective_by_person`. Aucune détection d'incompatibilité.
- **Délégations** (`actor.delegations[]`) : périmètre obligatoire ; bénéficiaire/titulaire (ids), validité, base (formalisée/déclarée/observée), source ; `GET /delegations` à plat avec `temporary` et `without_source`.
- **Règles internes** (`procedure.rules[]`, `GET /rules`) : type, texte, **source obligatoire**, base (formalisée/déclarée/observée), autorité (acteur), opération, périmètre, seuil + devise (devise refusée sans seuil), validité (début ≤ fin), exceptions, justificatifs attendus, `procedure_version` (posée à la création, `stale_version` si la procédure a changé). Aucun seuil n'est inventé ; aucun test de conformité.
- **Cartographies** : un déplacement graphique seul ne modifie ni le contenu métier, ni la version, ni la validation, ni l'empreinte du dossier (`business_signature`, événement `layout`) ; déposer une activité dans un **autre** couloir lui affecte l'acteur du couloir (donnée métier, tracée).
- **Exports** : le PDF inclut le diagramme (couloirs, activités, décisions, liens étiquetés, renvois) découpé en segments ; compte rendu individuel d'entretien : `GET /interviews/{id}/minutes.pdf` ; calendrier de la mission réutilisé : `GET /calendar`.
