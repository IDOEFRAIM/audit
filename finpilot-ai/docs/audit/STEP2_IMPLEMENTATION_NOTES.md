# Étape II — Notes d'implémentation (prise de connaissance de l'entité)

Statut : **non commité, non déployé, sans validation professionnelle.** Voir `STEP2_DIAGNOSTIC.md` (existant), `STEP2_RULES_AND_DATA_CONTRACTS.md`, `STEP2_USER_GUIDE.md`, `STEP3_READINESS.md` et `qualification/STEP2_QUALIFICATION_REPORT.md` (résultats réels, matrice PASS/PARTIAL/FAIL/BLOCKED, décision).

Le brief reçu était tronqué au LOT 6.9 ; la suite (6.9 → 12) a été fournie ensuite sous forme de **reconstruction** signalée comme telle par son auteur : elle a été appliquée telle quelle.

## Périmètre livré
| Lot | Livré | Où |
|---|---|---|
| 0 | Diagnostic et baseline | `STEP2_DIAGNOSTIC.md` |
| 1 | Référentiel de 63 thèmes (6/10/8/8/8/7/6/5/5) avec provenance, contrat QCI (états de réponse), contexte du référentiel comptable | `app/knowledge/reference.py`, `GET …/knowledge/qci-contract` |
| 2 | Fiche d'entité fusionnée avec la planification, référentiel organisationnel (entité ≠ auditeurs), preuves multi-liens, analyse d'impact | `service.py`, `graph.py` |
| 3 | 11 guides d'entretien, préparation, réponses structurées, conversions, contradictions | `service.py`, UI Entretiens / Points |
| 4 | 16 modèles d'observation, comparaison, registre des divergences | `service.py`, UI Observations |
| 5 | Procédures : statuts, étapes, règles sourcées, matrice procédure/pratique, versions, impact | `service.py`, `graph.procedure_impact`, UI Procédures |
| 6 | Cartographie : modèle unique, **8 modèles complets (LOT 6.7)**, contrôles structurels (6.9), validation, **éditeur React Flow** + table synchronisée | `graph.py`, `frontend/features/audit/process-flow.tsx` |
| 7 | Risques : registre unique, signal → proposition → retenu, similaires, rapprochements documentés, révision de la planification | `risks.py`, `kn_risk_link` |
| 8 | Contrats de données de l'étape III, correspondance QCI, contrôles identifiés | `contract.py` |
| 9 | Tableau de bord, réserves, revue / validation / réouverture, exports PDF et Excel | `review.py`, `exports.py` |
| 10 | UI : 11 onglets (dont Preuves, Risques, Revue) | `understanding-*.tsx`, `process-flow.tsx` |
| 8b | Systèmes d'information, responsabilités structurées, règles et délégations (migration 0019), couverture `step3/coverage` | `structure.py`, `contract.py`, `understanding-systems.tsx` |
| 11–12 | Tests, migrations 0017 / 0018 / 0019, documents | `tests/test_knowledge*.py`, `migrations/versions/` |

## Dépendance introduite (autorisée explicitement)
`@xyflow/react` (React Flow, MIT), version **12.x** (la 13.0 change l'API des changements d'éléments ; la 12 est la version stable répandue). Étude : `STEP2_SWIMLANE_EDITOR_STUDY.md`.

## Défauts trouvés et corrigés pendant la qualification
1. **Erreur 500 sur toute date ISO** reçue en JSON (entretien, observation, preuve, procédure) : conversion explicite ajoutée (`service.coerce`) + test de non-régression.
2. **Modèles de processus abrégés** (10/8/6/7/5/5/4/5 activités) alors que le LOT 6.7 en demande 16/10/7/10/9/9/7/9 : remplacés par les séquences complètes.
3. **Exports incomplets ou en codes techniques** (`function`, `planned`, `held`…, contradictions et réserves absentes, conditions de liens et sources non citées, dates ISO) : refonte des exports ; pagination et pied de page identifiant version et empreinte.
4. **Promotion d'un signal** : les sources d'origine étaient perdues (corrigé pour les futures promotions ; les données de démonstration antérieures conservent un risque dont la source est le signal).
5. **Rapprochement des risques** limité aux « similaires » détectés : toute paire de risques est désormais rapprochable manuellement ; la détection ajoute « source commune » et un seuil de titre plus bas.
6. **Validation d'une cartographie avec justification pré-écrite** (UI) : supprimée, la justification est saisie par l'auditeur.
7. **Lien invalide non supprimable** depuis l'éditeur : panneau d'alerte avec suppression.
8. **Conversion d'une réponse d'entretien en risque** sans cycle ni intitulé : cycle hérité de l'entretien, intitulé modifiable.

## Limites connues (non masquées)
- Les 5 questions « illustrant la structure générale » du QCI n'ont jamais été fournies ; les libellés des questions ouvertes sont des adaptations de FinPilot.
- UI : pas de filtres avancés, pas de calendrier des entretiens, pas d'export du compte rendu d'entretien, pas de comparaison visuelle entre versions de procédure, pas de sélecteur de documents de la bibliothèque (le lien `document_id` existe côté API).
- Cartographie : exports PDF/Excel **tabulaires** (pas d'image du diagramme) ; processus « prévu / déclaré / observé / validé » représentés par le **statut des activités**, pas par quatre cartes distinctes.
- Reprise des anciennes rubriques libres (`AuditEngagement.knowledge`) : non migrée, aucune correspondance inventée.
- Auteurs et validations **déclaratifs** (pas d'authentification) : les « droits existants » (LOT 9.4) ne sont pas applicables.
- Contrôles informatiques : peu de données, aucun modèle dédié (voir `STEP3_READINESS.md`).

## Consolidation (campagne 2)
Éditeur : logique pure `process-model.ts` testée ; déplacement graphique sans effet métier ; diagramme dans le PDF (`diagram.py`) ; filtres, calendrier, compte rendu d'entretien, sélecteur de documents, navigation entre éléments liés. Défauts 11 à 14 : voir le rapport de qualification. Frontend : 90 tests ; backend : 476 tests.
