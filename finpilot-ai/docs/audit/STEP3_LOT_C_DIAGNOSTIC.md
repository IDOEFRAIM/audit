# Étape III — LOT C : diagnostic de l'existant et architecture retenue

Analyse du dépôt réel (après LOT A commité `66c4704` et LOT B). Distinctions imposées : réutilisable · à étendre · indépendant · risques de duplication · risques de régression.

## 1. Réutilisable tel quel
| Existant | Usage au LOT C |
|---|---|
| `ic_control` (versions, `history`, origines, `source_refs`) | contrôle testé ; version testée ; dates de changement du contrôle pour la couverture |
| `ic_objective`, `plan_risk` (registre unique) | objectifs et risques des appréciations et des tests (références uniquement) |
| QCI (`ic_qci_answer`, `lot-c-readiness`, `ic_qci_followup` « test_need ») | point de départ de la sélection des contrôles à tester ; décision retenir / écarter déjà tracée |
| Provenance (`control/sources.resolve`/`qci_sources.resolve`, empreintes hors disposition graphique) | sources des appréciations, des résultats et des populations ; alertes « source modifiée / supprimée » |
| `AuditProcedure` (statuts, visas préparateur ≠ réviseur) | **programme de travail** : chaque test de conformité est rattaché à une procédure `source="control_test"` |
| `AuditWorkpaper` + `AuditReview` | **instantané figé** (`kind="control_test"`) et conclusion de niveau feuille (vocabulaire de clôture existant) |
| `audit/work.py::blockers` | clôture : procédures terminées et visées ; feuilles concluantes — **non modifié, jamais affaibli** |
| `PlanTask` (responsable, dates, heures) | affectation, calendrier, échéance du test : lien `plan_task_id` en lecture |
| `kn_process` (nœuds, acteurs, documents, contrôles, version) | cheminement d'une transaction : lecture de la cartographie, pas d'édition |
| `kn_evidence` / `Document` | preuves (références) |
| `svc.load_lines` / journal importé | population issue du journal, sans seconde base comptable |
| `plan_event` (journal), `cm.record` | traçabilité des modifications |
| moteurs PDF / Excel (reportlab, openpyxl) | exports |

## 2. Nécessite une extension
- `AuditProcedure` : aucune colonne à ajouter ; la nature « test du contrôle interne » est portée par `source="control_test"` (colonne texte existante) et le préfixe de titre ; le lien test ↔ procédure est côté `ic_test`.
- `AuditWorkpaper` : nouveau `kind="control_test"` (colonne texte) ; `assess_workpapers` traite les types inconnus **par prudence comme impactés** si les données changent : comportement conservateur conservé.
- Calendrier : lecture du `PlanTask` rattaché ; aucune écriture.
- `PlanRisk.control_level` : **aucune écriture** ; propositions séparées (`ic_risk_proposal`).

## 3. Doit rester indépendant
- **Moteur MUS / `AuditSampleItem`** : sémantique monétaire (valeurs auditées, erreurs, projection) ; **non réutilisé** pour des attributs. Le LOT C a son propre modèle de résultats par élément × attribut, sans extrapolation monétaire.
- `AuditControl` historique : lecture seule, inchangé (transition §6).
- Étape II : jamais modifiée ; les associations de thèmes du LOT B sont des liens d'étape III.
- Lots D (séparation des tâches, autorisations) et E (ITGC) : seuls des **contrats de données** sont préparés.

## 4. Risques de duplication (et parades)
| Risque | Parade |
|---|---|
| Second programme de travail | tests liés à `AuditProcedure` ; aucun calendrier propre ; statuts de travail propres au test mais statut procédure synchronisé |
| Deux copies concurrentes des résultats | **source de vérité = tables `ic_result` / `ic_exception` (modifiables tant que le test n'est pas conclu)** ; `AuditWorkpaper` = instantané figé daté (jamais modifié, jamais source de calcul) ; un nouvel instantané se crée à chaque conclusion |
| Second registre de contrôles / risques | références `control_id`, `risk_ids` uniquement |
| Seconde base comptable | population = identifiants + champs utiles ; journal lu par référence à la version de données |
| Second éditeur de processus | cheminement stocké comme travail daté lié à `(process_id, version)`, affiché sur la cartographie existante (lecture) |

## 5. Risques de régression (et parades)
- Clôture (`blockers`) : tests de non-régression ; un test non conclu ou une procédure non visée continue de bloquer.
- `control_provisional` : **aucune modification du calcul** ; tests de caractérisation avant et après.
- Migrations : `0022` strictement additive.
- Frontend : l'espace LOT A/B est étendu par de nouveaux onglets ; aucun onglet existant n'est modifié.

## 6. `control_provisional` et `AuditControl` — analyse
`PlanRisk.out()` : `control_provisional = (control_level == "not_assessed") or (aucun AuditControl avec design != "not_assessed")`. Ainsi un niveau de contrôle saisi **mais** sans ancienne appréciation reste « provisoire ». Les nouvelles appréciations (LOT C) **ne modifient pas** cet état : une appréciation de conception ne suffit pas à lever le caractère provisoire (elle n'est pas une appréciation suffisante du risque lié au contrôle, D10). Stratégie de transition : (1) conserver le calcul historique inchangé (tests de caractérisation) ; (2) exposer une **vue d'information** `risk-basis` qui présente côte à côte, pour un risque, l'état historique et les appréciations du nouveau registre (conception, mise en œuvre, fonctionnement, tests, périmètres, périodes) ; (3) la bascule du calcul reste une décision explicite de planification (non réalisée au LOT C). Comportements : *mission historique* → inchangé ; *mission utilisant le nouveau registre* → états du nouveau registre visibles, `control_provisional` inchangé tant que la planification n'est pas révisée par l'auditeur.

## 7. Architecture retenue (migration `0022`, additive)
`ic_assessment` (conception / mise en œuvre / fonctionnement, versionnée) · `ic_walkthrough` (cheminement) · `ic_population` + `ic_pop_item` · `ic_test` + `ic_test_attribute` · `ic_sample` · `ic_result` · `ic_exception` · `ic_risk_proposal`. Services : `assess`, `walk`, `pop`, `sampling`, `tests` (plan, attributs, résultats, règles déterministes, exceptions, statistiques, couverture, conclusion, instantané, programme, revue), `lotc_exports`. API : `/control/lotc/…`.

## 8. Règles structurantes
Trois dimensions **indépendantes** (aucun champ ne se déduit d'un autre) ; tailles et méthodes **choisies et justifiées par l'auditeur** (aucune table normative) ; sélection reproductible par **empreinte SHA-256 (graine, référence)** indépendante de la version de Python ; sélection ciblée / manuelle **jamais présentée comme représentative** ; exceptions **jamais supprimées** (résultat brut conservé même expliquées) ; statistiques descriptives séparées (par attribut, par élément, complétude) ; couverture temporelle par union d'intervalles à bornes inclusives ; conclusion positive interdite sans résultats testés, sans éléments probants et sans justification ; aucune conclusion automatique, aucun score, aucune modification automatique du risque.
