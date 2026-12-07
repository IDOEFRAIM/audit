# Étape III, LOT F — diagnostic de l'existant et architecture

## 1. Objets réutilisables
| Besoin | Existant | Usage |
|---|---|---|
| Risques, objectifs, contrôles consolidés | `plan_risk`, `ic_objective`, `ic_control` | références ; aucune copie |
| Réponses QCI, appréciations (conception / mise en œuvre / fonctionnement / séparation / autorisations / informatique) | `ic_qci_answer`, `ic_assessment` | sources de consolidation |
| Tests, résultats, exceptions, populations | `ic_test`, `ic_result`, `ic_exception`, `ic_population` | sources ; résultat brut conservé |
| Cumuls, autorisations, informatique, rapprochements, dépendances | `ic_sod_candidate`, `ic_auth_rule`, `ic_it_*` | sources |
| Preuves, documents | `kn_evidence`, `document`, `control/evid.py` | état et alertes (supprimée, inaccessible, modifiée) réutilisés |
| Point d'audit communiqué | `AuditFinding` (titre, observation, risque high/medium/low, recommandation, réponse, statut open/communicated/closed) | **communication seulement** (D11) |
| Suivi | `AuditFollowup` | non modifié ; lien `followup_id` préparé, aucun suivi créé (étape VII) |
| Programme, feuilles, revue | `AuditProcedure`, `AuditWorkpaper`, `AuditReview` | inchangés ; revue des constats = visas déclaratifs comme aux LOT C–E |
| Matrice, exports | `control/matrix.py`, `lotc_exports` (PDF/Excel) | matrice enrichie ; exports réutilisés |
| Contrat `lot-f-contract` (LOT D et E) | `lotd.lot_f_contract`, `lote.lot_f_contract` | alimente le centre de consolidation (limitations, lacunes) |

## 2. Extensions nécessaires (migration 0025, additive)
`ic_finding` (formulation structurée), `ic_finding_link` (association constat ↔ résultat : type, identifiant, version, empreinte, motif, auteur, preuves, limites), `ic_consol_decision` (décisions du centre de consolidation), `ic_recommendation` (propositions + réponses de la direction), `ic_communication` (instantané figé), `ic_report` (versions de rapports à contenu figé), `ic_cycle_conclusion` (appréciation motivée par cycle).

## 3. D11 — source de vérité
| Donnée | Source de vérité | Dérivé / copie |
|---|---|---|
| Titre, critère, condition, cause, effet, sévérité, qualification, recommandations, réponses | `ic_finding` / `ic_recommendation` | — |
| Communication (instantané, date, modalité, auteur) | `ic_communication` | — |
| `AuditFinding.title / observation / risk / recommendation / management_response / status` | dérivés de l'instantané **au moment de la communication explicite** | mis à jour à chaque nouvelle communication ; l'instantané antérieur est conservé |
| Suivi (`AuditFollowup`) | inchangé ; hors LOT F | `ic_recommendation.followup_id` seulement |
Une modification postérieure à la communication incrémente la version du constat (« modifié après communication ») sans réécrire l'instantané ni l'`AuditFinding` ; une nouvelle communication est un acte explicite.

## 4. Informations encore manquantes
Authentification (visas déclaratifs) ; données de coûts pour des impacts financiers (jamais estimés sans méthode) ; liens `AuditFollowup` (étape VII).

## 5. Risques de duplication écartés
Pas de second registre (risques, contrôles, preuves), pas de second programme de travail, pas de second suivi, pas de table de conclusions copiées pour la matrice (projection), pas de fusion de constats (regroupement par `issue_key` manuel, proposition déterministe).

## 6. Risques de régression et parades
`matrix.py` (clés additionnelles), `models.py` (import additif), `lotc_exports` (déjà paramétré), API `/control/lotf`. Suites LOT A–E relancées. Aucune migration existante modifiée.

## 7. Décisions de conception
- Centre de consolidation = **calcul** (catégories réelles : signal, lacune, limitation, contradiction, exception, faiblesse potentielle) ; décisions de l'auditeur conservées avec empreinte ; aucune création automatique.
- Confirmation : critère + source, condition, preuves, périmètre, période, limites, sévérité appréciée, résultat source associé, sources à jour ; cause inconnue et impact non quantifié admis ; aucune sévérité ni significativité calculée.
- Montants : Decimal, devise obligatoire, nature observé/estimation (méthode obligatoire pour une estimation), source obligatoire, **aucune somme**.
- Qualification, revue, communication et actualité sont quatre états indépendants.
- Rapport : contenu **figé** à la génération, versions conservées, deux niveaux (interne / direction), prévisualisation sans écriture, mention « DOCUMENT NON REVU », aucune transmission présumée.
- Matrice : projection du LOT A enrichie (`findings`, synthèse par cycle) ; contrôle partagé compté une fois.
