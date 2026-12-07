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

## 6. Clôture technique de l'étape III
Conditions : périmètre cohérent (aucun cycle « à revoir » en planification) ; intégrité référentielle ; tous les cycles inclus validés ; appréciation globale documentée ; travaux en suspens traités ou conservés (réserves de cycle) ; limitations documentées ; preuves et sources à jour ; matrice disponible ; au moins une version du rapport ; contrat étape IV disponible.
La **communication effective** du rapport n'est **pas** exigée. La clôture de l'étape III **n'est pas** la clôture définitive de la mission : les blocages du programme de travail restent applicables.
La clôture crée un **instantané** (contrôles, tests, constats, rapports, risques, empreintes de cycles, appréciation globale, versions de preuves) dont l'empreinte est enregistrée ; `immutable_check` signale toute altération. Ce n'est pas une copie modifiable des données métier.

## 7. Réouverture ciblée
Motivée ; **désigne les cycles** réellement concernés (jamais tous automatiquement) ; l'ancien instantané est conservé ; la clôture suivante produit un nouvel instantané (historique : clôture, réouverture, clôture…).

## 8. Reprise historique (D2)
`GET /control/lotg/legacy-status` : usages historiques d'`AuditControl`, contrôles du registre, décisions sur le caractère provisoire. `AuditControl` reste en lecture ; aucune ancienne appréciation n'est convertie en conclusion validée ; aucune table n'est supprimée. La reprise assistée (candidats `legacy_control`) est celle du LOT A.
