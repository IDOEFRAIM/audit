# Préparation de l'étape III — contrat de données et couverture structurelle (deux dossiers fictifs)

Aucun développement métier de l'étape III n'est fait ici. Ce document décrit ce que l'étape II **transmet** : données, modèles, identifiants, provenance, manques légitimes, informations à collecter à l'étape III, informations à ne jamais ressaisir, mécanismes de détection des changements.
**Règle constante** : absence d'information ≠ absence de contrôle ≠ inefficacité du contrôle. Un contrôle prévu, déclaré ou observé reste « identifié » (`evaluated:false`, `qci_answer:null`, `residual_risk:null`).

Sources de lecture : `GET …/knowledge/step3/contract` (données), `…/step3/coverage` (couverture chiffrée, mesurée ci-dessous), `…/step3/reference-check?version=&fingerprint=` (changement de source), `…/qci-contract`, `…/risks/register`, `…/responsibilities/matrix`, `…/rules`, `…/systems`, `…/delegations`.

## Mesures (06/12/2026) — dossier 1 « Sahel Négoce Distribution » / dossier 2 « Atelier Industriel du Fleuve » (fictifs)
| Mesure | Dossier 1 (commerce) | Dossier 2 (industrie) |
|---|---|---|
| Thèmes du QCI : sans information / déclaratifs / corroborés | 36 / 25 / 2 | 59 / 3 / 1 |
| Thèmes reliés à une procédure ou une activité | 11 | 0 (aucun `theme_keys` posé sur les procédures et activités : manque légitime) |
| Contrôles identifiés (prévus / déclarés / observés) | 31 (7 / 20 / 4) | 10 (3 / 5 / 2) |
| … avec responsable / fréquence / preuve attendue | 30 / 2 / 6 | 10 / 0 / 1 |
| Responsabilités structurées (déclarées / observées) ; personnes multi-fonctions | 7 (5 / 2) ; 1 | 11 (8 / 3) ; 1 ; 1 partagée ; 1 temporaire |
| Règles internes (formalisées / déclarées) ; avec seuil ; avec autorité | 7 (7 / 0) ; 2 ; 0 | 5 (3 / 2) ; 2 ; 2 |
| Délégations (temporaires ; sans source) | 1 (0 ; 1) | 3 (2 ; 1) |
| Systèmes ; avec contrôles ; interfaces ; champs manquants / déclarés inconnus | 2 ; 1 ; 1 ; voir `coverage` | 3 ; 3 ; 2 ; 16 / 1 |
| Divergences ; écarts procédure/pratique ; contradictions ouvertes | 3 ; 1 ; 1 | 1 ; 1 ; 1 |
| Contrôles évalués (toutes sous-étapes) | **0** | **0** |

## 1. Questionnaire de contrôle interne
- **Données** : 63 thèmes (A–I), état de réponse, déclarations liées, éléments reliés (`mapped`), contradictions ouvertes, `missing`, non-applicabilité motivée, contexte du référentiel comptable.
- **Modèles/champs** : `KnInterview.questions[].theme_keys/structured`, `KnProcedure.theme_keys`, `KnProcess.nodes[].theme_keys`, `KnItem.theme_keys`, `KnEvidence.theme_keys`, `KnSheet.theme_marks`.
- **Relations/identifiants** : liens `{kind,id[,ref]}` (entretien + question, procédure, processus) ; ids stables.
- **Provenance/preuves** : `evidence_ids` → `kn_evidence` (document de la bibliothèque, version, page, limites, statut).
- **Manques légitimes** : 36 et 59 thèmes sans information = investigations non faites, pas de « Non ».
- **À collecter à l'étape III** : réponses Oui/Non/N-A, observations, risque associé, résultats de tests.
- **Sans ressaisie** : acteurs, activités, documents cités, contrôles déclarés, pièces, déclarations.
- **Limite** : libellés exacts des questions et 5 questions générales **jamais fournis** (explicitement manquants).

## 2. Tests de conformité
- **Données** : contrôles identifiés (origine, activité, responsable déclaré, fréquence déclarée, preuve attendue), écarts procédure/pratique (`procedure_gaps`), divergences, points `for_step3`, règles de type contrôle/fréquence.
- **Modèles** : `KnProcess.nodes[].controls`, `KnProcedure.steps[].control/rules/matrix`, `KnObservation.controls_observed/comparison`, `KnSystem.controls`.
- **Provenance** : `procedure_id`, `observation_id`, `interview_id`, `evidence_ids` dans chaque ligne.
- **Manques légitimes** : fréquence (2/31 et 0/10) et preuve attendue (6/31 et 1/10) inconnues = information à recueillir.
- **À collecter** : populations, échantillons, pièces testées, résultats, exceptions, conclusion par contrôle.
- **Sans ressaisie** : identification du contrôle, responsable, périmètre, fréquence déclarée, preuve attendue.
- **Limite** : une observation ponctuelle ne se généralise pas.

## 3. Séparation des tâches
- **Données** : `responsibilities/matrix` — lignes issues de la **table de responsabilités** (`KnResponsibility`) ET des activités cartographiées, **sans dépendre du diagramme** ; nature (initiation, exécution, autorisation, validation, enregistrement, conservation, contrôle, rapprochement, revue), base prévue/déclarée/observée, partage, affectation temporaire (`valid_from/valid_to`, `delegated_from_id`), sources et preuves ; `effective_by_person` (une personne hérite des responsabilités de ses fonctions sans duplication) ; hiérarchie et rôles (`KnActor`).
- **Provenance** : `sources[]`, `evidence_ids[]`, `process_id/node_id`.
- **Manques légitimes** : activités « de modèle » sans acteur ; responsabilités non encore recueillies.
- **À collecter** : règles d'incompatibilité retenues, droits d'accès effectifs, constats.
- **Sans ressaisie** : qui fait quoi, hiérarchie, cumuls de fonctions, délégations.
- **Limite** : aucun moteur de détection d'incompatibilités (`incompatibility_detection: non développée`).

## 4. Autorisations et validations
- **Données** : `rules` — chaque règle porte type, texte, autorité compétente, nature d'opération, périmètre, seuil et devise (si connus), validité, exceptions, justificatifs attendus, **procédure et version sources**, et une **base** : règle formalisée / pratique déclarée / pratique observée ; `delegations` (périmètre, bénéficiaire, validité, base, source) ; `stale_version` signale une règle antérieure à la version courante de sa procédure.
- **Provenance** : `source` obligatoire de la règle, `evidence_ids`, `procedure_id`.
- **Manques légitimes** : seuil, devise, validité absents = **inconnus** (jamais supposés) ; délégation sans source signalée (`without_source`).
- **À collecter** : autorisations effectives, seuils réellement appliqués, populations à tester.
- **Sans ressaisie** : règles sourcées, délégations déclarées, contradictions.
- **Limite** : aucun test de conformité aux autorisations.

## 5. Contrôles informatiques
- **Données** : référentiel `KnSystem` — nom, type, fonction, responsables métier/technique, cycles et processus (liens issus des cartographies : `used_in_activities`), profils utilisateurs, gestion des accès, interfaces (vers d'autres systèmes), données financières, sauvegardes, journalisation, procédures de modification, incidents, **contrôles informatiques identifiés** (nature automatique/manuelle/inconnue, origine), preuves, sources ; statut par champ (déclaré/observé/documenté/non vérifié/aucun déclaré) ; **manquant ≠ inconnu déclaré ≠ aucun déclaré**. Une activité peut référencer plusieurs systèmes (`nodes[].system_ids`).
- **Provenance** : `sources[]`, `evidence_ids[]`, `field_status`.
- **Manques légitimes** : 16 champs manquants et 1 déclaré inconnu (dossier 2) = informations à recueillir, pas des défaillances.
- **À collecter** : inventaire exhaustif, accès, changements, sauvegardes, contrôles automatiques réellement paramétrés, exceptions.
- **Sans ressaisie** : systèmes, interfaces, profils, contrôles identifiés, liens aux activités.
- **Limite** : aucune appréciation ; la distinction contrôle automatique/manuel dépend des déclarations.

## Détection des modifications du dossier source
Empreinte par module (`sheet, actors, evidence, interviews, observations, procedures, processes, items, risks, systems, responsibilities`) ; `processes` hache le **contenu métier** (la disposition x/y est exclue) ; `reference-check` compare la `(version, empreinte)` mémorisée par l'étape III ; une modification après validation positionne `needs_review` et nomme les modules modifiés ; `POST …/step3/update-requests` consigne un besoin d'actualisation sans rien modifier.

## Synthèse de préparation
| Sous-étape | État | Motif |
|---|---|---|
| 1. QCI | **Prête** | contrat complet et testé ; thèmes vides = lacunes d'investigation |
| 2. Tests de conformité | **Prête** | contrôles identifiés + écarts préliminaires ; fréquences/preuves à compléter |
| 3. Séparation des tâches | **Prête (structure)** | matrice indépendante du diagramme, multi-fonctions, partage, temporaire ; peu peuplée, sans détection |
| 4. Autorisations/validations | **Prête (structure)** | règles formalisées/déclarées/observées, autorité, seuil+devise, validité, versions ; données rares |
| 5. Contrôles informatiques | **Prête (structure)** | référentiel de systèmes et contrôles identifiés ; peu de données réelles, par construction du jeu fictif |
