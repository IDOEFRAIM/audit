# Étape III — modèle de données (état final, lots A à G)

Aucun second registre (risques, contrôles, tests, programme de travail, référentiel organisationnel, bibliothèque documentaire). Les tables `ic_*` **prolongent** les objets existants (`plan_risk`, `kn_*`, `document`, `AuditProcedure`/`AuditWorkpaper`/`AuditReview`, `AuditFinding`) et ne les dupliquent pas. Migrations 0020 à 0026 additives ; **aucune migration appliquée n'a été modifiée**.

| Migration | Lot | Tables ajoutées |
|---|---|---|
| 0020 | A | `ic_objective`, `ic_control`, `ic_candidate` |
| 0021 | B | `ic_qci_item`, `ic_qci_answer`, `ic_qci_followup`, `ic_qci_dossier`, `ic_qci_theme_link` |
| 0022 | C | `ic_assessment`, `ic_walkthrough`, `ic_population`, `ic_pop_item`, `ic_test`, `ic_test_attribute`, `ic_sample`, `ic_result`, `ic_exception`, `ic_risk_proposal` |
| 0023 | D | `ic_sod_rule`, `ic_sod_candidate`, `ic_auth_rule`, `ic_auth_delegation`, `ic_risk_basis` |
| 0024 | E | `ic_it_scope`, `ic_it_account`, `ic_it_record`, `ic_it_interface`, `ic_it_recon`, `ic_it_dependency` |
| 0025 | F | `ic_finding`, `ic_finding_link`, `ic_consol_decision`, `ic_recommendation`, `ic_communication`, `ic_report`, `ic_cycle_conclusion` |
| **0026** | **G** | **`ic_evidence_version`, `ic_cycle_validation`, `ic_global_appraisal`, `ic_closure`** |

## Tables du LOT G
- `ic_evidence_version` : `evidence_id`, `seq`, `business_fp`, `admin_fp`, `doc_sha`, `kind` (initial · content · document · metadata · removed · inaccessible · restored), `detected_at`, `note`. Journal append-only ; ne contient pas la preuve.
- `ic_cycle_validation` : `cycle_key`, `state` (draft · in_review · to_fix · validated · reopened), `version`, `prepared_by`, `reviewer`, `review_note`, `reserves` (JSON), `validated_fp`, `validated_snapshot`, `history`. Un enregistrement par cycle et mission ; **ne remplace pas** `ic_cycle_conclusion` (appréciation motivée, LOT F).
- `ic_global_appraisal` : `content` (champs à liste blanche), `version`, `history`.
- `ic_closure` : `seq`, `kind` (closed · reopened), `snapshot` (JSON), `snapshot_hash`, `cycles` (réouverture ciblée), `reason`, `author`. Append-only.
Toutes portent `engagement_id` (isolation par mission), `created_by/at`, `updated_at`, `removed_at`.

## Relations principales
`plan_risk` ⟷ `ic_objective` ⟷ `ic_control` (n–n : risques, objectifs, processus, systèmes, cycles) → QCI → `ic_assessment` (conception / mise en œuvre / fonctionnement ; SoD, autorisation, IT) → `ic_test` → `ic_result` / `ic_exception` → `ic_finding` (+ liens) → `ic_recommendation`, `ic_communication` → `AuditFinding` (**communication seulement**, D11) → `ic_report` ; `ic_cycle_conclusion` → `ic_cycle_validation` → `ic_closure`.
`kn_evidence` ⟷ `document` (SHA) est l'unique référentiel de preuves ; `ic_evidence_version` n'en est que le journal.

## Intégrité
Contrôles de lecture (`closure.integrity`) : références invalides ou inter-missions, versions incohérentes, appréciation positive sans élément probant, communication postérieure au constat, rapport approuvé sans contenu figé. Mission fermée : écritures refusées (`ensure_open`). Montants : `Decimal` 4 décimales, devise et source, jamais sommés.
