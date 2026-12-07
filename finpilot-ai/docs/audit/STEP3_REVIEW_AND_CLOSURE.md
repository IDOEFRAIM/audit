# Étape III — revue, validation par cycle et clôture (LOT G)

Principe : **valider n'est pas conclure à l'efficacité**. La validation d'un cycle signifie « dossier revu dans son état documenté » ; un dossier peut être validé avec une appréciation **limitée** ou **impossible**. Aucun score global, aucune opinion d'audit, aucune communication obligatoire pour la clôture technique. Les identités des visas restent **déclaratives** (zone « Intervenant »).

## 1. Mécanismes de revue existants (consolidés, non remplacés)
| Objet | Mécanisme | États | Garde-fous communs |
|---|---|---|---|
| Appréciation de contrôle (LOT C/D/E) | soumission, revue, validation | brouillon → en revue → validé → rouvert / à revoir | réviseur ≠ rédacteurs ; réouverture motivée ; à revoir si la source change |
| Constat (LOT F) | soumission, commentaire, correction, approbation | brouillon → en revue → à corriger → approuvé | approbation par une autre personne ; communication = acte explicite |
| Rapport (LOT F) | transition d'état, révision | brouillon → revu → préparé → communiqué | « DOCUMENT NON REVU » tant que non revu ; contenu figé |
| **Cycle (LOT G)** | préparation, soumission, renvoi, validation, réouverture | en préparation → soumis → à corriger / validé → rouvert / à revoir après modification | validateur ≠ préparateur ; note ≥ 15 caractères ; blocages d'intégrité non contournables |
| **Étape III (LOT G)** | clôture technique, réouverture ciblée | ouverte → clôturée → rouverte | conditions de clôture ; instantané haché immuable |

Les mécanismes ne sont pas fusionnés : chacun porte sur un objet différent ; ils partagent les **règles** (autre personne, motif, historique non réécrit, signalement après modification).

## 2. Validation d'un cycle
1. **Périmètre** : seuls les cycles *inclus* par la planification se valident. Un cycle exclu ou sans objet reste identifié avec sa justification et n'est jamais compté comme évalué ni présenté comme satisfaisant. Un cycle « à revoir » dans la planification empêche la cohérence du périmètre (décision de planification à prendre).
2. **Soumission** : exige l'appréciation motivée du cycle (`ic_cycle_conclusion` : conclue, limitée ou impossible). Un cycle sans travaux ne peut pas être présenté comme terminé : il faut soit l'exclure en planification, soit enregistrer une appréciation « impossible » motivée.
3. **Validation** : validateur différent du préparateur ; note motivée ; aucun **blocage d'intégrité** ; chaque **travail en suspens** est soit traité (décision de consolidation) soit **conservé explicitement comme réserve** avec une justification (15 caractères au moins).
4. **Empreinte** : la validation enregistre l'empreinte du dossier (contrôles et versions, résultats des cinq sous-étapes, tests, constats, appréciation, éléments de consolidation, **versions des preuves effectivement citées par le cycle**). Toute modification ultérieure fait passer le cycle à « À revoir après modification » **sans réécrire** l'historique.
5. **Réouverture** motivée du cycle ; l'état validé précédent reste dans l'historique.

## 3. Classement des réserves (trois catégories distinctes)
- **Blocages d'intégrité** (à corriger ; aucune justification ne les contourne) : référence invalide, référence inter-mission, version de contrôle testée supérieure à la version courante, appréciation positive sans élément probant rattaché, communication d'une version postérieure au constat, rapport approuvé sans contenu figé.
- **Travaux en suspens** : exceptions, contradictions, signaux, faiblesses potentielles et lacunes sans décision ; sources modifiées ou supprimées. Traités ou conservés comme réserves.
- **Limitations légitimes** : limitations des travaux documentées (population non vérifiée, accès non obtenu). Elles se reportent dans une appréciation limitée ; ce ne sont ni des faiblesses ni des échecs.

## 4. Indicateurs descriptifs (aucun score)
Complétude documentaire (QCI répondu, contrôles appréciés en conception, preuves manquantes) ; avancement des travaux (tests prévus / exécutés / non conclus, exceptions ouvertes, faiblesses potentielles et confirmées) ; état de revue ; sources obsolètes. Ils sont **distincts** : un dossier complet peut aboutir à une appréciation défavorable ou limitée ; un contrôle partagé est compté une fois.

## 5. Appréciation globale
Texte structuré rédigé par l'auditeur (étendue des travaux, périmètres couverts, résultats, appréciations par cycle, faiblesses, compensations, limitations, contradictions, dépendances informatiques, travaux complémentaires, conséquences futures). Versionnée, historique conservé. **Aucune opinion d'audit, aucune opinion sur les états financiers.**

## 6. Clôture technique de l'étape III (conditions renforcées)
Conditions (toutes requises) :
1. **Périmètre cohérent** : aucun cycle « à revoir » en planification.
2. **Intégrité référentielle** : aucun blocage d'intégrité — **aucune réserve administrative ne le contourne** (testé, y compris un blocage apparu après la validation d'un cycle).
3. **Tous les cycles inclus validés** (et non « à revoir après modification »).
4. **Appréciation globale** documentée.
5. **Travaux en suspens** traités ou explicitement conservés (réserves de cycle).
6. **Limitations visibles** : listées dans l'état de clôture et figées dans l'instantané.
7. **Preuves et sources** : aucune modification, suppression ou inaccessibilité **sans réexamen explicite** ; une simple sauvegarde ne lève pas l'alerte ; les alertes réexaminées mais restées ouvertes (décision autre que « maintenue ») sont comptées à part.
8. **Matrice revue** : revue documentée (`POST …/matrix/review`, empreinte de la projection) **et conforme à l'état courant** ; toute modification ultérieure significative (contrôle, test, exception, constat, appréciation de cycle) la remet « à revoir ».
9. **Rapport des faiblesses revu et conforme aux constats retenus** : dernière version à l'état « revu » (ou au-delà) par une autre personne, **sans différence** avec l'état courant (faiblesses modifiées, retirées ou nouvellement confirmées, preuves modifiées). Une simple existence de rapport ne suffit plus.
10. **Contrat de transmission** vers l'étape IV disponible.
La **communication effective** du rapport reste **facultative**. Une appréciation **limitée** ou **impossible** correctement documentée reste admissible. La clôture de l'étape III n'est pas la clôture définitive de la mission : les blocages du programme de travail restent applicables (non modifiés par la clôture — testé).
L'**instantané** (contrôles, tests, constats, rapports, risques, empreintes de cycles, appréciation globale, limitations, empreinte de la matrice, état du rapport, **références de preuves avec empreintes**) est haché en **SHA-256** ; les anciens instantanés SHA-1 restent vérifiables et ne sont pas réécrits. Une empreinte détecte une altération non déclarée ; ce n'est pas une signature.

## 7. Réouverture ciblée
Motivée ; **désigne les cycles** réellement concernés (jamais tous automatiquement) ; l'ancien instantané est conservé ; la clôture suivante produit un nouvel instantané (historique : clôture, réouverture, clôture…).

## 8. Reprise historique d'`AuditControl` (D2) — adoption explicite
- **Mission ancienne non reprise** : fonctionnement inchangé (création et modification d'`AuditControl` autorisées ; le niveau de risque lié au contrôle continue de se calculer comme avant tant qu'aucune décision `ic_risk_basis` n'est prise).
- **Adoption explicite** (`POST …/lotg/legacy/adopt`, motif ≥ 15 caractères) : exige que **chaque ancienne saisie ait été traitée** (confirmée, associée à un contrôle existant ou écartée). Elle conserve un **instantané haché (SHA-256)** des décisions historiques et **bloque** dès lors `POST` et `PATCH` des anciens endpoints `AuditControl` (réponse 409 explicite) ; la consultation reste intacte ; le registre consolidé devient la source de référence. **Non révocable** au LOT G ; aucune ancienne appréciation n'est convertie en conclusion validée ; aucune table n'est supprimée.
- Les anciens endpoints concernés sont `POST /audits/{id}/controls` et `PATCH /audits/{id}/controls/{cid}` (il n'existe pas de suppression d'`AuditControl` dans l'API ; vérifié).
- Périmètre non traité : le calcul historique de `control_provisional` reste gouverné par les décisions `ic_risk_basis` (LOT D), risque par risque.

## 9. Réexamen des preuves
Voir `STEP3_PROVENANCE_AND_VERSIONING.md` §3 à §5. Une conclusion approuvée dont le fondement probant change repasse « à revoir » dès que le réexamen déclare qu'une nouvelle revue est nécessaire (ou qu'une reconfirmation motivée est faite) ; les appréciations de conception, mise en œuvre et fonctionnement (LOT C), les appréciations SoD/autorisation/IT, les résultats et exceptions de test (donc les tests) et les constats tiennent compte des alertes de preuve.
