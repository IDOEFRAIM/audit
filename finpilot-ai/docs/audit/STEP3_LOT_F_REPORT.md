# Étape III, LOT F — rapport (consolidation des constats, matrice, rapport des faiblesses)

## 1. Clôture du LOT E
Commit `de98ea4` (« feat(audit): implement information systems controls assessment »). Avant commit : suite backend complète 680 réussis / 1 ignoré / 0 échec ; frontend 139 réussis ; `mypy`, `ruff`, `tsc`, `eslint` propres ; correctifs préalables réalisés (preuves supprimées / inaccessibles / modifiées identifiées avec les travaux concernés, sans toucher aux conclusions historiques ; formulaires métier à la place du JSON ; qualification navigateur de la saisie d'un compte, d'un changement, d'une sauvegarde, d'un rapprochement, d'une appréciation, d'une revue ; persistance vérifiée). **État Git** : `3aaa0b4` (LOT D) et `de98ea4` (LOT E) sont **locaux, non poussés** ; `origin/main` est à `0876c33` (LOT C). Aucun push, aucun déploiement. Migrations 0020–0024 inchangées ; chaîne 0024 → 0025 → 0024 testée sur base réelle.
`lot-f-contract` (LOT D et E) : réutilisé par le centre de consolidation (limitations, lacunes, alertes) ; contrôlé par les tests des LOT D et E.

## 2. Livré
- **Migration 0025 (additive)** : `ic_finding`, `ic_finding_link`, `ic_consol_decision`, `ic_recommendation`, `ic_communication`, `ic_report`, `ic_cycle_conclusion` (aucune table existante modifiée ; aucun second registre).
- **Centre de consolidation** (`control/consol.py`) : éléments avec **catégorie réelle**, rapprochements **proposés** déterministes et idempotents, décisions conservées (empreinte), aucun constat créé automatiquement.
- **Constats** (`control/finding.py`) : critère / condition / cause (états dont **inconnue**) / effets (montants Decimal, devise, source, nature observé-estimation, méthode obligatoire pour une estimation, **jamais sommés**, non quantifié ≠ zéro) / sévérité appréciée et motivée / « significative » = décision motivée ; **confirmation conditionnée** ; associations tracées (type, version, empreinte, motif, auteur, preuves, limites) ; regroupement manuel et dissociation ; actualité (source modifiée / supprimée, preuve supprimée / inaccessible).
- **Recommandations et réponses de la direction** ; **revue** (soumission, commentaire, correction, approbation par une autre personne, réouverture motivée) ; **communication explicite** avec instantané figé et lien `AuditFinding` (D11).
- **Matrice complète** (projection enrichie des constats), **synthèse par cycle** (sans score, contrôle partagé compté une fois), **appréciation motivée par cycle** (conclu / limitée / impossible), **rapports** (interne / direction, prévisualisation sans écriture, contenu figé, versions, différences, mention « DOCUMENT NON REVU »), **12 exports** PDF/Excel, **contrat vers l'étape IV** (lecture seule).
- **API** `/control/lotf/…` ; **interface** (onglet « Constats et rapport », 4 sous-onglets) ; diagnostic, guide.

## 3. D11 — `ic_finding` / `AuditFinding`
Source de vérité de la formulation = `ic_finding` (+ `ic_recommendation`). `AuditFinding` n'est écrit qu'à l'opération **explicite** de communication (titre, observation, risque high/medium/low issu de la sévérité appréciée, recommandation, réponse, statut `communicated`) à partir de l'instantané figé (`ic_communication`). Une modification ultérieure n'altère ni l'instantané ni l'`AuditFinding` ; elle est signalée. `AuditFollowup` n'est pas utilisé (étape VII) ; `ic_recommendation.followup_id` est préparé.

## 4. Résultats des tests (réels)
Suite backend complète (exécution réelle) : **720 réussis, 1 ignoré, 0 échec** (dont 40 tests LOT F) ; `mypy` strict : aucun problème sur 177 fichiers ; `ruff check .` propre. Frontend complet : **17 fichiers, 146 tests réussis** (dont 7 tests LOT F) ; `tsc` et `eslint` (sources) propres.

## 5. Qualification
| Parcours | Type | Résultat |
|---|---|---|
| Sahel : consolidation (15 éléments : 1 contradiction, 3 exceptions, 2 lacunes, 5 limitations, 1 potentiel, 3 signaux), constat potentiel créé depuis une exception avec critère, condition, preuve fictive, périmètre, limites et recommandation ; population non vérifiée classée **limitation** | **script (API)** | cause « inconnue » conservée ; aucune faiblesse générée automatiquement |
| Atelier : limitation informatique (paramétrage GPAO inspectable seulement via le prestataire) requalifiée en **limitation des travaux**, distincte d'une faiblesse ; prévisualisation de rapport : 0 faiblesse confirmée, 3 limitations | **script (API)** | conforme |
| Sahel : sévérité appréciée, **confirmation** (justification de l'auditeur), soumission à revue, **auto-approbation refusée**, réponse de la direction « accord partiel » (fictive), prévisualisation (1 faiblesse confirmée retenue), génération du rapport (v1, **« DOCUMENT NON REVU — BROUILLON »**), matrice | **navigateur (script JavaScript dans la page, pas de parcours manuel)** | persistance vérifiée après coup par l'API (constat confirmé / en revue / modérée, réponse, rapport v1) |
| 12 exports PDF/Excel sur Sahel et Atelier | **API + examen du contenu** (texte PDF extrait, cellules Excel) | contenu non vide, aucune valeur « None », aucun symbole « ≠ » ou « ≤ » mal rendu ; les « ? » restants désignent des dates inconnues |
Limites de la qualification : la confirmation du constat de démonstration repose sur une preuve **fictive** créée pour le scénario (titre seul) ; non parcouru dans le navigateur : approbation par un second intervenant (nom déclaratif distinct), préparation puis **communication explicite** et lien `AuditFinding`, dissociation, regroupement, révision du rapport et modification d'une preuve après revue (couverts par tests automatisés, pas par un parcours navigateur) ; aucune qualification ergonomique complète n'est revendiquée. Le constat de démonstration n'est pas relié à un contrôle (la colonne « Constats » de la matrice reste vide pour lui).

## 6. Défauts constatés et corrigés
Typage / lint de la première écriture (champs de sévérité, variables d'exception, import du modèle de conclusion) ; sélecteur de test ambigu côté frontend ; ligne de test trop longue pour le shell Windows (fichier de test écrit par l'outil). Aucune assertion existante affaiblie.

## 7. Backlog résiduel et limites
- Authentification : approbation / revue par « une autre personne » reposant sur un nom déclaré.
- Fiche de constat : saisie compacte (pas de panneau de provenance dédié, ni de comparaison côte à côte de deux problématiques ; la comparaison passe par les propositions et le regroupement).
- Impacts financiers : aucun calcul d'agrégation (volontaire) ; pas de conversion de devises.
- Détection de modification d'une preuve : approximative (date de modification de la preuve postérieure à la dernière édition de l'objet).
- Pas de liaison vers `AuditFollowup` (étape VII) ; pas de génération Word.
- Parcours navigateur manuel complet et qualification ergonomique restent à réaliser (LOT G).
- Les trames de rapport sont configurables mais ne sont pas validées professionnellement.

## 8. Contrat vers l'étape IV et matrice de préparation du LOT G
`GET /control/lotf/step4-contract` (lecture seule). Pour le LOT G : validation par cycle (`ic_cycle_conclusion` + états de revue), qualification transversale (chaîne QCI → test → constat → rapport), consolidation des mécanismes de revue (visas déclaratifs → authentification), clôture de l'étape III (aucune clôture prématurée ici).

## 9. Recommandation
**GO CONDITIONNEL pour le LOT G** : validation professionnelle des trames et échelles, décision sur l'authentification des visas, parcours manuel complet (confirmation, revue par un second intervenant, communication explicite, révision de rapport). Le LOT G n'est pas engagé ; le LOT F n'est pas commité.

## 10. Compléments de clôture (LOT G, partie I)
- **Continuité métier corrigée** (script `demo/seed_step3_lot_g.py`, API) : le constat de Sahel est relié au contrôle « Triple rapprochement », au risque et à l'objectif correspondants, avec une **pièce fictive réelle** (PDF contenant la fiche de rapprochement F-2024-007 : facture, bon de commande, écart de 180 000 XOF, bon de réception non retrouvé) ; il apparaît dans la matrice pour ce contrôle ; la fraîcheur reste « à jour ». Un constat peut rester sans contrôle lorsqu'il porte sur une absence de dispositif (cas autorisé, testé).
- **Parcours de communication dans le navigateur avec clics et saisies pilotés par l'outil de navigation** (pas de script JavaScript injecté pour ce parcours) sur Sahel : soumission à revue → **auto-approbation refusée (message affiché)** → changement d'intervenant (zone « Intervenant », identité déclarative) → demande de correction motivée → correction par le préparateur (source du critère) → nouvelle soumission → **approbation par un second intervenant** → préparation → **communication explicitement enregistrée** (modalité saisie) → `AuditFinding` créé (statut `communicated`, risque `medium`) → instantané conservé (critère corrigé) → modification ultérieure (limites) : **« À revoir après modification »**, instantané inchangé → **nouvelle version du rapport (v2 « Version révisée », « DOCUMENT NON REVU »)**. Les identités saisies restent déclaratives.
- État Git avant commit : `3aaa0b4` (LOT D) et `de98ea4` (LOT E) locaux, non poussés ; `origin/main` à `0876c33`.
