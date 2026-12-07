# Préparation de l'étape IV — contrat de transmission et conditions

**Aucun développement de l'étape IV n'est engagé.** Ce document décrit ce que l'étape III met à disposition, ses limites et les conditions de démarrage.

## 1. Contrat de lecture (`GET …/control/lotg/step4-contract`, lecture seule)
- **Identification** : mission, exercice, devise, cadre comptable (non renseigné dans la mission : information à fournir), cycles (inclus / exclus avec justification), version du dossier (séquence de clôture), empreinte de l'instantané, état de l'étape III.
- **Risques** (extension du contrat F) : identifiant stable, assertions, niveau inhérent, appréciation du risque lié au contrôle (décision `ic_risk_basis` conservée, **provisoire** ou non), contrôles et conclusions rattachés, tests et périodes, faiblesses, limitations.
- **Validation par cycle** : états lisibles.
- **Sémantique courant / historique** : une conclusion « actuelle » est celle de la dernière version non obsolète ; les appréciations obsolètes et non concluantes sont listées ; **aucune appréciation non concluante n'est convertie** en conclusion favorable ou défavorable.
- **Travaux futurs** : éléments en suspens, limitations, périmètres non couverts ; décisions de nature, calendrier, étendue et taille d'échantillon **réservées à l'auditeur**.
- **Empreinte SHA-256** (sérialisation canonique ; `fingerprint_algo`) du contrat pour détecter un changement depuis la lecture. Une empreinte n'est pas une signature électronique.

## 2. Ce que l'étape IV peut supposer
Identifiants stables (risque, contrôle, constat, cycle) ; versions et empreintes (SHA-256 ; anciennes SHA-1 vérifiables) ; **version de preuve utilisée par chaque travail** (`evidence_refs` des instantanés) ; distinction courant / obsolète ; périmètre explicite ; niveaux de risque **inchangés** par l'étape III (D10) ; limites documentées.

## 3. Ce que l'étape IV ne doit pas supposer
Qu'un cycle « validé » signifie contrôles efficaces ; qu'une preuve citée est inchangée sans consulter les alertes de preuve (une sauvegarde n'acquitte rien) ; qu'une absence de faiblesse confirmée signifie efficacité ; qu'un niveau de risque a été révisé ; que les identités de visa sont authentifiées ; que les référentiels « proposés » sont validés ; que la clôture technique vaut clôture de mission.

## 4. Conditions de démarrage (décision B)
1. Arbitrage des points B1 à B5 du backlog, ou acceptation explicite de leurs limites pour un développement non professionnel.
2. Confirmation que l'étape IV consomme **uniquement** le contrat versionné et ne duplique ni registre de risques, ni registre de contrôles, ni programme de travail.
3. Définition du lien avec le programme de travail existant (`AuditProcedure`) : à concevoir à l'étape IV, hors étape III.
4. Revue du LOT G (commit `ed33ead`, poussé) et des derniers correctifs (non commités à la rédaction de ce document).
