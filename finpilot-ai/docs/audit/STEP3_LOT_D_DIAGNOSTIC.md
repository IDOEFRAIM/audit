# Étape III, LOT D — diagnostic de l'existant et architecture

## 1. Objets réutilisés (aucun nouveau référentiel)
| Besoin | Objet existant | Usage LOT D |
|---|---|---|
| Personnes, fonctions, hiérarchie | `kn_actor` (`function_ids`, `holder_ids`, `parent_id`) | lu ; liens personne↔fonction lus **des deux côtés**, sans doublon |
| Responsabilités | `kn_responsibility` (nature, base prévue/déclarée/observée, dates, partage, `delegated_from_id`) | lues |
| Activités | `kn_process.nodes` (catégorie, acteur, couloir, statut) | lues (voie « participation à une activité ») |
| Règles internes | `kn_procedure.rules` (texte libre + valeur/devise/autorité/validité) | **sources** de la structuration assistée (texte, indice, version, empreinte conservés) |
| Délégations | `kn_actor.delegations` (déclaratives, sans contrôle) | **sources** de la structuration assistée |
| Systèmes | `kn_system` | contrat LOT E |
| Risques / contrôles / appréciations | `plan_risk`, `ic_control`, `ic_assessment` | `ic_assessment` étendu (`kind` sod / authorization, colonne `ext`) |
| Tests, populations, échantillons, résultats, exceptions | `ic_test`, `ic_population`, `ic_sample`, `ic_result`, `ic_exception`, `audit_procedure`, `audit_workpaper` | **un seul moteur** : attributs `auth_*` ajoutés à `ic_test_attribute.rule` |
| Revue, provenance | visas déclaratifs, empreintes, `cm.record` | réutilisés |

## 2. Extensions strictement nécessaires (migration 0023, additive)
`ic_sod_rule`, `ic_sod_candidate`, `ic_auth_rule`, `ic_auth_delegation`, `ic_risk_basis` ; colonnes nullables `ic_assessment.ext`, `ic_risk_proposal.{decision_note, retained_level, decided_by, decided_at}`. Aucune table de population, d'échantillon, de test, de résultat, d'exception, de risque ou de contrôle (test de non-régression).

## 3. Risques de duplication écartés
- Pas de second registre organisationnel : la résolution des responsabilités est un **calcul** (`control/org.py`).
- Pas de second moteur de tests : les résultats d'autorisation sont des `ic_result` du test LOT C ; les exceptions des `ic_exception`.
- Pas de second stockage de conclusions : la matrice risques–contrôles reste une projection (`lotd.control_summary`).
- Les règles d'autorisation ne recopient pas l'étape II : lien procédure + indice + empreinte ; obsolescence calculée.

## 4. Décisions de conception
- Une responsabilité obtenue par plusieurs voies (directe, fonction, fonctions simultanées, partage, délégation, activité) n'apparaît qu'une fois, avec **toutes** ses voies.
- Chevauchements : disjonction **prouvée** par des dates connues, chevauchement prouvé par deux intervalles bornés, sinon **incertitude** (aucune hypothèse). Bornes incluses.
- Candidat : empreinte = (règle, sujet, périmètre) ; `input_hash` = données ; ré-exécution idempotente ; décision antérieure conservée et à reconfirmer si les données ou la règle changent ; obsolète si plus détecté.
- Autorisations : `Decimal`, devise explicite, aucune conversion, « aucune règle » ≠ « aucune autorisation requise », contradiction non résolue sans décision motivée, jamais « la plus restrictive ».
- `control_provisional` : calcul historique inchangé tant que la mission n'a pas de décision **revue** (`ic_risk_basis`) pour le risque ; état intermédiaire « transition ».
- Actualisation du risque : la proposition passe par examen → décision (niveau retenu explicite) → application par `planning.risks.update` (refusée si la planification est validée).
