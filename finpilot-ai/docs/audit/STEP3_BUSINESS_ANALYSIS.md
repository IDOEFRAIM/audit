# Étape III — Analyse métier des cinq sous-étapes

Principe directeur : **une seule chaîne de travail autour d'un objet pivot — le contrôle** — et non cinq modules. L'auditeur ne saisit qu'une fois : ce que l'étape II a recueilli (risques, procédures, déclarations, observations, responsabilités, règles, délégations, systèmes, preuves) est **proposé** à l'étape III ; il confirme, relie, apprécie, teste et conclut. Les formulations du QCI proposées par FinPilot sont **distinguées** du référentiel fourni (les informations à recueillir, A–I) ; les libellés originaux restent manquants.

## 0. Objets métier transversaux (ils fonctionnent comme un système)
| Objet | Rôle | Réutilise | Nouveau ? |
|---|---|---|---|
| **Risque** | ce qui peut mal se passer | `plan_risk` (registre unique) + `kn_risk_link` | non |
| **Objectif de contrôle** | ce qui doit être vrai pour que le risque soit couvert (par assertion/cycle) | `plan_objective`, assertions, risque | oui (`ic_objective`) |
| **Contrôle** (consolidé) | identité stable d'un contrôle, ses origines prévue/déclarée/observée, son propriétaire, sa nature, sa fréquence déclarée, ses systèmes | textes des nœuds, étapes de procédures, déclarations, observations, contrôles SI | oui (`ic_control` + liens de provenance) |
| **Appréciation** (conception, fonctionnement, SI, SoD, autorisation) | jugement motivé de l'auditeur, versionné, avec preuves | preuves `kn_evidence` | oui (`ic_assessment` typé) |
| **Test** | travail exécuté pour apprécier le fonctionnement | `AuditProcedure` + `AuditWorkpaper` + échantillons + visas | lien mince (`ic_test`) |
| **Réponse QCI** | réponse à un thème, avec base déclarative / corroborée / issue d'un test | thèmes `reference.THEMES`, états de réponse | oui (`ic_qci_answer`) |
| **Constat** (faiblesse potentielle puis avérée) | condition, critère, cause, effet, sévérité, preuves | `AuditFinding` pour la communication | oui (`ic_finding`) lié à `AuditFinding` |
| **Preuve** | justification d'une conclusion | `kn_evidence`, `Document` | non (liée aux conclusions) |
| **Source** (lien vers l'étape II) | `{kind, id, empreinte à la saisie}` pour détecter « source modifiée » | `kn_dossier` fingerprints | oui (champ commun) |
Distinctions conservées partout : **information inconnue ≠ contrôle absent ≠ contrôle inefficace** ; **déclaré ≠ observé ≠ testé** ; **risque potentiel ≠ faiblesse avérée**.

## 1. Questionnaire de contrôle interne
- **Objectif métier** : recueillir, par thème, la description structurée des contrôles de l'entité et orienter les tests ; produire des réponses Oui / Non / N-A **motivées**.
- **Travaux de l'auditeur** : lire les informations déjà recueillies par thème, compléter les manques par des questions ciblées, formuler la réponse et l'observation, rattacher le risque, décider de la suite (test, SoD, SI).
- **Informations nécessaires** : par thème : déclarations, documents, procédures, activités, observations, contradictions.
- **Réutilisables (étape II)** : `qci-contract` (état, `linked`, `mapped`, contradictions, `missing`), entretiens, procédures, nœuds, preuves.
- **À collecter** : réponses structurées, questions complémentaires, confirmation d'une déclaration par une pièce.
- **Existant** : thèmes et états ; `AuditControl` historique (hors QCI).
- **Insuffisances** : pas d'objet « réponse » ; libellés originaux absents ; pas de lien réponse ↔ contrôle.
- **Objets** : `ic_qci_answer` (réponse), liens vers `ic_control`/`ic_objective`.
- **Relations** : alimente la liste des contrôles à consolider (§2), désigne les tests (§2), les cumuls (§3), les autorisations (§4), les systèmes (§5).
- **Automatisable** : pré-remplir l'état « déclaratif » ; lister les thèmes sans information ; rapprocher des champs structurés contradictoires ; compter la couverture ; **jamais** proposer Oui/Non.
- **Jugement** : la réponse, sa motivation, la prise en compte d'une contradiction.
- **Preuves** : déclaration citée (entretien + question), documents, observations.
- **Livrables intermédiaires** : QCI renseigné par cycle (colonnes Numéro / Question / Oui / Non / N-A / Observations / Risque).
- **Critères de validation** : chaque réponse a une base (déclarative, corroborée, issue d'un test) ; un « Oui » ne devient pas contrôle efficace ; un thème « non applicable » est motivé ; aucune réponse déduite d'une absence.

## 2. Tests de conformité (fonctionnement des contrôles)
- **Objectif** : obtenir des éléments probants sur le fonctionnement effectif d'un contrôle sur la période.
- **Travaux** : choisir les contrôles à tester (selon risque et conception), définir population, période, attributs, taille d'échantillon, exécuter, relever les exceptions, conclure.
- **Informations nécessaires** : contrôle (propriétaire, fréquence, preuve attendue), population, pièces.
- **Réutilisables** : contrôles identifiés (31 et 10 dans les deux dossiers), écarts procédure/pratique, divergences, preuves attendues (`expected_evidence`), règles de fréquence, calendrier.
- **À collecter** : populations (listes de transactions), pièces échantillonnées, résultats par attribut, exceptions et explications.
- **Existant** : `AuditProcedure` (programme, visas), `AuditWorkpaper` (feuille figée), `AuditSampleItem`, `mus.py`, `AuditReview`.
- **Insuffisances** : pas de test d'attributs ni de lien contrôle ↔ test ; pas de couverture de période ; une observation ponctuelle ne prouve pas l'efficacité.
- **Objets** : `ic_test` (contrôle, objectif, période, population, échantillon, attributs, résultats, conclusion) rattaché à `AuditProcedure`/`AuditWorkpaper`.
- **Relations** : dépend de la conception (§1), des ITGC pour les contrôles automatisés (§5), des autorisations attendues (§4) ; produit des constats.
- **Automatisable** : tirage d'échantillon reproductible (graine), comptage d'exceptions, taux observé, couverture de période, cohérence (test sans preuve, exception sans explication) ; **aucune extrapolation sans méthode choisie par l'auditeur**.
- **Jugement** : plan de test, étendue, évaluation d'une exception, conclusion (efficace / déficient / non conclu).
- **Preuves** : pièces testées, extraits système, feuilles de travail.
- **Livrables** : programme de tests par contrôle, feuilles de travail visées.
- **Validation** : visa préparateur et réviseur (déjà imposé par la clôture) ; conclusion motivée ; limites de l'échantillon écrites.

## 3. Vérification de la séparation des tâches
- **Objectif** : repérer les cumuls de responsabilités incompatibles et apprécier les contrôles compensatoires.
- **Travaux** : définir les couples de natures incompatibles pour le cycle, examiner les cumuls (personnes et fonctions), distinguer cumul potentiel et cumul avéré, conclure.
- **Nécessaire** : matrice des responsabilités, hiérarchie, délégations, accès systèmes.
- **Réutilisables** : `responsibilities/matrix` (`effective_by_person`, partage, affectation temporaire), cartographies, droits SI déclarés.
- **À collecter** : règles d'incompatibilité retenues, droits d'accès effectifs, confirmations.
- **Existant** : aucune détection (choix de l'étape II).
- **Insuffisances** : pas de règle d'incompatibilité ; pas de notion de **chaîne d'activités** (sur quel flux combiner) ; responsabilités peu peuplées.
- **Objets** : `ic_sod_rule` (couple de natures, périmètre cycle/processus, origine auditeur ou proposition FinPilot), `ic_sod_candidate` (cumul potentiel calculé), appréciation typée « SoD » avec contrôle compensatoire.
- **Relations** : exploite §1 (cartographie) et §5 (profils SI) ; alimente constats.
- **Automatisable** : calculer, pour chaque personne/fonction, les natures cumulées par cycle/processus et lister les **candidats** selon les règles retenues ; tenir compte des dates de validité ; **jamais** conclure.
- **Jugement** : pertinence de la règle, existence d'un contrôle compensatoire, caractère avéré, sévérité.
- **Preuves** : organigramme, droits d'accès, observations.
- **Livrables** : matrice de cumuls et décisions.
- **Validation** : chaque candidat clos par une décision motivée (écarté, compensé, avéré) ; informations manquantes signalées comme telles.

## 4. Revue des autorisations et validations
- **Objectif** : vérifier que les autorisations exigées par les règles de l'entité existent, sont données par l'autorité compétente et dans la limite des délégations.
- **Travaux** : lister les autorisations attendues (règle × opération), résoudre l'autorité à la date de l'opération (titulaire ou délégataire), tester des opérations, relever les écarts.
- **Nécessaire** : règles (autorité, périmètre, seuil + devise, validité, exceptions), délégations, opérations (population).
- **Réutilisables** : `rules`, `delegations`, `responsibilities` (autorisation/validation), contradictions (ex. commandes urgentes).
- **À collecter** : registre des autorisations effectives, montants/dates des opérations.
- **Existant** : aucun test de conformité aux autorisations.
- **Insuffisances** : seuils en texte ; délégation ↔ autorité non résolue ; pas de lien règle ↔ transaction.
- **Objets** : `ic_authorisation_expectation` (règle → autorité attendue, montants `Decimal` + devise, période), résultats rattachés à `ic_test`.
- **Relations** : s'appuie sur §3 (qui peut autoriser) ; produit des constats d'autorisation.
- **Automatisable** : résoudre l'autorité à une date, comparer montant/seuil (Decimal), détecter une autorisation hors validité ou hors périmètre ; **jamais** inventer un seuil.
- **Jugement** : interprétation d'une règle ambiguë, acceptabilité d'une exception, gravité.
- **Preuves** : pièces autorisées, notes de service, délégations écrites.
- **Livrables** : synthèse des autorisations testées, exceptions.
- **Validation** : règle formalisée / déclarée / observée distinguée ; exception expliquée.

## 5. Appréciation des contrôles informatiques
- **Objectif** : apprécier les contrôles généraux informatiques (accès, changements, exploitation/sauvegardes, interfaces) et la fiabilité des contrôles automatisés dont dépendent les tests.
- **Travaux** : par système significatif, documenter, apprécier la conception, tester, décider du degré de confiance dans les contrôles automatisés.
- **Nécessaire** : inventaire, profils, accès, changements, sauvegardes, interfaces, contrôles automatiques paramétrés.
- **Réutilisables** : `kn_system` (champs, contrôles identifiés, liens aux activités via `system_ids`), interfaces, incidents, manques déclarés.
- **À collecter** : paramétrages, listes d'utilisateurs, journaux de changements, rapports d'exception.
- **Existant** : référentiel de systèmes (étape II) ; aucune appréciation.
- **Insuffisances** : pas de lien contrôle ↔ système ; pas de domaines d'appréciation ; données rares.
- **Objets** : appréciation typée « SI » par système et domaine (`ic_assessment`), dépendance contrôle automatique → système.
- **Relations** : conditionne la confiance accordée aux contrôles automatisés testés en §2.
- **Automatisable** : lister les contrôles automatiques dépendant d'un système dont un domaine n'est pas apprécié ; signaler les champs manquants ; **jamais** conclure à l'efficacité.
- **Jugement** : conception et efficacité des ITGC, degré de confiance, tests complémentaires.
- **Preuves** : extraits de paramétrage, listes d'accès, tickets de changement.
- **Livrables** : synthèse par système et domaine.
- **Validation** : chaque domaine apprécié ou déclaré hors périmètre ; informations manquantes ≠ défaillance.

## Opérations déterministes vs jugement (synthèse)
| Déterministe (le logiciel) | Jugement exclusif de l'auditeur |
|---|---|
| Proposer des contrôles et objectifs candidats depuis l'étape II ; dédoublonnage **proposé** | Confirmer, fusionner, rejeter un contrôle ; formuler l'objectif |
| Tirage reproductible, comptage d'exceptions, taux, couverture de période | Taille, étendue, évaluation des exceptions, conclusion |
| Calcul des cumuls potentiels et des autorités à une date | Règle d'incompatibilité, caractère avéré, contrôle compensatoire |
| Cohérence (objectif sans contrôle, test sans preuve, source modifiée) | Sévérité, qualification en faiblesse, recommandation |
| Assemblage de la matrice des risques et des contrôles et du rapport | Appréciation globale du contrôle interne |
