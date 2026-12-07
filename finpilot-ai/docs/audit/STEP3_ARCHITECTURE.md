# Étape III — architecture finale (évaluation du contrôle interne)

Remplace pour la lecture courante `STEP3_ARCHITECTURE_PROPOSAL.md` (conservé comme historique).

## 1. Chaîne fonctionnelle
Risque (`plan_risk`) → objectif de contrôle → contrôle (registre unique, identité stable) → questionnaire QCI → appréciations (conception, mise en œuvre, fonctionnement ; séparation des tâches, autorisations ; contrôles informatiques) → tests d'attributs (populations, échantillons reproductibles, exceptions) → consolidation (catégories non interchangeables) → constats → recommandations / réponses → communication explicite (`AuditFinding`) → matrice et rapports → **validation par cycle → clôture technique** → contrat de transmission vers l'étape IV.

## 2. Modules backend (`backend/app/control/`)
| Lot | Modules | API |
|---|---|---|
| A | `registry`, `objectives`, `candidates`, `matrix` | `/control/…` |
| B | `qci*` | `/control/qci/…` |
| C | `lotc`, `attrs`, `sampling`, `tests`, `lotc_exports` | `/control/lotc/…` |
| D | `org`, `sod`, `sod_reference`, `authz`, `authrules`, `lotd`, `lotd_exports` | `/control/lotd/…` |
| E | `itg`, `recon`, `lote`, `lote_exports` | `/control/lote/…` |
| F | `finding`, `consol`, `report`, `lotf_exports` | `/control/lotf/…` |
| **G** | **`closure`, `evid` (versions de preuves)** | **`/control/lotg/…`** |

Principes : logique métier dans les modules, API minces (liste blanche de champs), journalisation `cm.record`, auteurs déclaratifs, isolation par mission, aucun LLM, aucune règle cachée.

## 2 bis. Dépendances entre lots (audit LOT G)
- **Preuves** (`evid`) : lues par C (résultats), D (règles, délégations), E (comptes, enregistrements, interfaces), F (constats) et G (cycles). Détection unifiée : un seul journal, un seul calcul `evidence_problems` ; les constats ont été ajoutés comme porteurs de preuves.
- **Revue** : mécanismes par objet (voir `STEP3_REVIEW_AND_CLOSURE.md`) ; règles communes testées dans chaque lot.
- **Contrats « lot-f-contract » / `step4-contract`** : lecture seule ; le contrat final (`/control/lotg/step4-contract`) enrichit celui du LOT F.
- **`planning/common.py`** : `ids_in_mission` fige la version d'une preuve au moment de sa citation.
- **Aucune dépendance circulaire nouvelle** : `closure` importe `consol`, `finding`, `report`, `lotc`, `evid` ; aucun d'eux n'importe `closure`.

## 3. Frontend (`frontend/features/audit/`)
Onglets de « Évaluation du contrôle interne » : registre, matrice, QCI, tests, SoD, autorisations, risque (LOT D), contrôles informatiques, constats et rapport, **validation et clôture** (tableau de bord, validation des cycles, clôture, historique des preuves), reprise de l'historique.

## 4. Ce que l'étape III ne fait pas
Aucune efficacité calculée, aucun score, aucune opinion d'audit, aucune modification de niveau de risque ou de risque résiduel, aucun programme de travail, aucun test substantif, aucune conformité normative revendiquée. Voir `STEP3_RESIDUAL_BACKLOG.md`.
