# Constats, matrice et rapport des faiblesses (LOT F) — guide utilisateur

Espace : **Évaluation du contrôle interne › Constats et rapport**. Le logiciel rassemble, rapproche (en proposition), vérifie la cohérence et assemble ; **l'auditeur qualifie, apprécie, recommande et valide**. Aucun LLM, aucune fusion, aucune qualification, sévérité ou communication automatique.

## 1. Catégories (non interchangeables)
Signal · lacune documentaire · limitation des travaux · contradiction · exception · faiblesse potentielle · faiblesse confirmée · point communiqué. Une exception n'est pas une faiblesse ; une information manquante ne démontre pas l'absence d'un contrôle ; un contrôle non testé n'est pas inefficace ; une limitation reste une limitation.

## 2. Centre de consolidation
Liste les résultats des cinq sous-étapes **avec leur catégorie réelle** (QCI négatifs ou « Oui » sans preuve, contradictions, appréciations négatives, tests déficients ou non conclus, exceptions, cumuls, rapprochements confirmés, dépendances non évaluées, limitations, preuves manquantes ou modifiées). Les **rapprochements proposés** (contrôle, risque, objectif, système, processus, exception ou clé commune) ne sont jamais appliqués automatiquement. Actions : créer un constat potentiel (motif obligatoire), écarter, reporter, classer en limitation ou en lacune, demander une investigation (décisions conservées avec l'empreinte de l'élément).

## 3. Registre et fiche de constat
- **Formulation** : critère (texte + source), condition constatée, cause (confirmée / déclarée / supposée / à approfondir / **inconnue**), effets (montants Decimal avec **devise, source et nature observé/estimation ; une estimation exige sa méthode ; jamais de somme ; un impact non quantifié n'est jamais zéro**), périmètre, période, limites, contrôles compensatoires (ils n'annulent pas le constat).
- **Sévérité** : faible / modérée / élevée (convention interne non normative), toujours **appréciée et motivée** par l'auditeur ; « significative » = décision motivée distincte.
- **Confirmation** : exige critère + source, condition, preuves, périmètre, période, limites, au moins un résultat source associé, sévérité appréciée, sources à jour. Une cause inconnue et un effet non quantifié sont admis. Sinon : maintenir potentiel, requalifier en limitation ou en lacune, ou écarter (motif obligatoire).
- **Associations** : chaque résultat source associé conserve type, identifiant, version, empreinte, date de consultation, motif, auteur, preuves et limites ; **dissocier ne supprime jamais le résultat source** ; un résultat peut contribuer à plusieurs constats. Regroupement manuel par clé de problématique, dissociable.
- **États indépendants** : qualification · revue · communication · actualité (source modifiée / supprimée, preuve supprimée ou inaccessible).

## 4. Recommandations et réponses
Recommandations proposées par l'auditeur (plusieurs par constat). Réponse de la direction : accord, accord partiel, désaccord, clarification, non reçue ; interlocuteur obligatoire (identité déclarative). **Aucun accord n'est présumé** ; la réponse ne modifie jamais l'appréciation ; une action annoncée n'est pas une action vérifiée ; aucun suivi n'est créé (étape VII).

## 5. Revue et communication
Soumission, commentaire, correction, approbation par **une autre personne** (nom déclaratif), réouverture motivée. La **communication est un acte explicite** : préparation (constat confirmé **et** revu) puis communication (modalité effective renseignée). Elle fige un **instantané** et crée ou met à jour l'`AuditFinding` (champs dérivés, source de vérité = constat structuré). Une modification ultérieure est signalée (« modifié après communication ») sans réécrire l'instantané ; une nouvelle communication est un nouvel acte.

## 6. Matrice et synthèses par cycle
Projection du registre des contrôles avec évaluations (conception, mise en œuvre, fonctionnement), tests, exceptions et constats ; contrôle partagé compté une fois ; **aucun score** ; « l'absence de faiblesse confirmée ne démontre pas l'efficacité ». L'appréciation par cycle est motivée (conclu, limitée, impossible).

## 7. Rapports
Dossier interne (potentiels, hypothèses, contradictions, historique) ou rapport destiné à la direction (faiblesses **confirmées** retenues ; hypothèses et commentaires internes exclus). Sections configurables ; **prévisualisation sans écriture** ; contenu **figé** à la génération, versions conservées, différences avec l'état courant ; mention « DOCUMENT NON REVU » tant que le rapport n'est pas revu ; un document généré n'est ni certifié ni transmis. 12 exports PDF/Excel.

## 8. Contrat vers l'étape IV
`GET /control/lotf/step4-contract` : lecture seule (risques, assertions, contrôles et conclusions, tests et périodes, faiblesses, limitations, appréciation du risque lié au contrôle, points à approfondir). Aucun test substantif, aucune modification du programme, aucune décision sur la nature, le calendrier ou l'étendue.
