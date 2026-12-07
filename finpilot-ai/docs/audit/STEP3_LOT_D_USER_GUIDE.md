# Séparation des tâches, autorisations et validations (LOT D) — guide utilisateur

Espace : **Évaluation du contrôle interne** › onglets **Séparation des tâches**, **Autorisations et validations**, **Risque et exports (LOT D)**.
Le logiciel détecte, calcule, rapproche et explique ; **l'auditeur examine, apprécie et conclut**. Aucun LLM, aucun score global, aucune faiblesse créée automatiquement.

## 1. Séparation des tâches
1. **Règles d'incompatibilité** : la bibliothèque FinPilot (version `sod-0.1`) est une **proposition non normative**. *Adopter* une règle ne l'applique pas ; *Activer* exige un motif (10 caractères). Une règle activée peut être modifiée (versionnée, justifiée), désactivée ou exclue (justification 15 caractères). Des règles propres à la mission peuvent être ajoutées.
2. **Analyse** : bouton « Exécuter l'analyse » (règles activées uniquement). Périmètres : processus (par défaut), cycle, transversal, chaîne d'activités, activité. Deux responsabilités dans deux processus indépendants **ne produisent pas** de candidat (la paire écartée reste visible avec son explication). Un processus non précisé donne « Informations insuffisantes ».
3. **Chevauchements** : dates connues et disjointes → aucun candidat (affectations successives) ; période commune → candidat avec la période (bornes incluses) ; date manquante → incertitude temporelle (jamais d'hypothèse).
4. **Candidats** : états À examiner, Informations insuffisantes, Incompatibilité potentielle, Cumul constaté (exige des éléments corroborants), Cumul écarté (exige des explications), Contrôle compensatoire identifié (exige un contrôle dont le fonctionnement est **vérifié**) ou à vérifier, Obsolète. Une décision se motive (20 caractères). Un contrôle compensatoire **ne supprime jamais** le candidat.
5. **Modifications** : une source ou une règle modifiée rend le candidat « modifié » ; la décision antérieure est **conservée** mais doit être **reconfirmée**. Un candidat qui n'est plus détecté devient obsolète (décision consultable).
6. **Tests** : depuis un candidat, créer ou relier un test du moteur du LOT C (population, attributs, résultats, exceptions). Signaler une situation pour le lot F (aucun constat n'est créé).
7. **Matrice** : vues personne, fonction, processus, cycle, temps ; « non renseigné » n'est jamais une absence certaine.

## 2. Autorisations et validations
1. **Règles structurées** : choisir une règle de l'étape II puis « Structurer ». Montant, devise, bornes (inclusives ou non), autorité(s), mode (simple, alternative, conjointe, successive), validation préalable, conditions exécutables sont **saisis par l'auditeur** ; un texte non exécutable rend la règle **ambiguë**. Contrôles : autorité manquante, devise manquante, seuil invalide, bornes incohérentes, dates, autorité supprimée, source modifiée (obsolète), chevauchements, lacunes, contradictions.
2. **Délégations** : structuration assistée depuis l'étape II, sans rien inventer ; alertes d'insuffisance documentaire (sans source ≠ invalide), délégations concurrentes, circulaires, pouvoirs supérieurs au délégant, sous-délégation non établie.
3. **Résolution des autorités** : opération + montant + devise + date (+ périmètre). États : autorité résolue, plusieurs possibles, autorisation multiple requise, règle ambiguë, délégation ambiguë, données insuffisantes, aucune règle documentée. Le chemin de résolution est expliqué pas à pas. Une devise différente reste **non résolue** (aucune conversion).
4. **Tests d'opérations** : dans l'onglet « Tests de conformité », attributs `auth_authority`, `auth_delegation`, `auth_joint`, `auth_successive`, `auth_before_exec`. Un résultat indéterminé (donnée manquante, règle ambiguë, devise différente) n'est **ni conforme ni exception**. Calculs à confirmer ou contester ; une règle modifiée rend le calcul obsolète sans le supprimer.
5. **Exceptions** : registre du LOT C (résultat brut conservé, décision de l'auditeur).

## 3. Appréciations
Séparation des tâches / autorisations : périmètre, période, risques, candidats, tests, exceptions, limites, conclusion motivée, revue par une autre personne. **Une conclusion positive ne repose jamais sur la seule absence de candidats ou d'exceptions.**

## 4. Risque lié au contrôle
- **Propositions** : examen → décision (accepter avec niveau retenu explicite, refuser motivé, demander un complément) → application par la planification (refusée si la planification est validée : ouvrir une révision).
- **Caractère provisoire** : décision explicite et revue ; « non provisoire » exige une appréciation revue ou une proposition acceptée portant sur le risque. Sans décision revue, le comportement historique est conservé.
- **Risque partagé entre processus** : lien existant sans copie (formulaire de l'onglet).

## 5. Exports (PDF et Excel)
Matrice des responsabilités, règles d'incompatibilité, candidats, fiches d'analyse, contrôles compensatoires, règles d'autorisation, délégations, résolutions, feuille de test des autorisations, exceptions, appréciations, synthèse. Aucune conformité normative n'est affirmée.
