# Étape III — LOT A : rapport d'implémentation, de qualification et de préparation du LOT B

Périmètre livré : **objectifs de contrôle, registre consolidé des contrôles, importation idempotente des contrôles candidats de l'étape II, provenance et détection des changements de source, première matrice des risques et des contrôles (projection documentaire), reprise assistée de l'ancien `AuditControl`, espace d'interface « Évaluation du contrôle interne ».**
Hors périmètre (non commencé) : QCI, tests de conformité, séparation des tâches, autorisations, ITGC, rapport des faiblesses, étapes IV à VII. Le LOT B n'est **pas** engagé.
Rien n'est commité, poussé ni déployé sur le pilote. Warimara n'est pas modifié. Aucun LLM, aucun agent.

## 1. Baseline et analyse préalable
Baseline : commit `fba4819` (étape II close) — 476 tests backend, 90 tests frontend, mypy/ruff propres. Analyse : `STEP3_EXISTING_DIAGNOSTIC.md`, `STEP3_BUSINESS_ANALYSIS.md`, `STEP3_REUSE_MATRIX.md`, `STEP3_ARCHITECTURE_PROPOSAL.md`. Arbitrages : `STEP3_DECISIONS_TO_ARBITRATE.md` (D1–D20 définitifs ; historique de la proposition initiale conservé ; D4 modifié).

## 2. Modèles et migration (additifs)
Migration `0020` (aucune table ni colonne existante modifiée ; aucun `drop`/`alter`) :
| Table | Rôle | Points clés |
|---|---|---|
| `ic_objective` | objectif de contrôle (distinct de l'objectif d'audit `plan_objective`, simplement référencé) | risques (`plan_risk`), assertions, cycles, processus ; origine `auditor` ou `library_proposal` + `library_version` ; statut proposé/retenu/écarté avec justification ; versions + historique |
| `ic_control` | contrôle consolidé à **identité stable** | relations n–n (objectifs, risques, cycles, processus, activités, acteurs, systèmes) ; type et mode ; fréquence + base ; « inconnu » déclaré (`unknown_fields`) ; statuts **indépendants** : identification, conception, mise en œuvre, fonctionnement, revue ; `version` + `history` ; `source_refs` (empreinte et version de chaque source liée) |
| `ic_candidate` | formulation d'origine issue de l'étape II ou de l'ancienne saisie | `source_key` unique par mission (idempotence) ; `text` + `text_history` ; contexte ; `source_state` ; `link_history` |

Aucun nouveau registre de risques, d'acteurs ou de documents : seules des références (`plan_risk`, `kn_actor`, `kn_process`, `kn_system`, `kn_evidence`) sont stockées. Suppression logique (`removed_at`) ; journal `plan_event` (entités `ic_*`).

## 3. Services et API (`/organizations/{org}/audits/{aid}/control/…`)
`app/control/` : `reference` (référentiels proposés), `sources` (énumération, empreintes, synchronisation, prise en compte, détection en lecture seule), `registry` (objectifs, contrôles, candidats), `matrix` (matrice, tableau de bord, reprise). Routeur `app/api/control.py` : `reference`, `dashboard`, `sync`, `candidates` (+ `confirm`, `link`, `dissociate`, `reject`, `restore`, `acknowledge`), `objectives` (+ `propose`, `decide`), `controls` (+ `review`, `drop`, `restore`, `merge`), `matrix`, `legacy`. Corps validés par liste blanche (champ inconnu : 422) ; champs d'efficacité **non modifiables** en LOT A.

## 4. Règles de conception appliquées (vérifiées par test)
- **États indépendants** : conception « non évaluée », mise en œuvre « non vérifiée », fonctionnement « non testé » — aucun n'en déduit un autre ; aucun champ d'efficacité accessible.
- **Absence de preuve ≠ conclusion positive** : un contrôle sans origine ni preuve ne peut pas être validé ; une validation est refusée tant qu'une source liée a changé sans prise en compte.
- **Inconnu ≠ absent ≠ inefficace** : `unknown_fields` déclare une information inconnue (jamais déduite) ; elle n'est pas comptée comme lacune ; une information renseignée ne peut pas être déclarée inconnue.
- **Lacune documentaire ≠ faiblesse** : la matrice ne produit aucune appréciation ; chaque lacune est étiquetée « documentaire ».
- **Similitude ≠ identité** : les rapprochements proposés (similitude textuelle) ne sont jamais appliqués ; l'auditeur confirme, associe ou fusionne.
- **Matrice = projection** calculée à la demande ; rien n'est stocké.
- **Étape II jamais modifiée** : l'étape III copie, ne réécrit pas ; vérifié (empreinte et contenu du dossier de l'étape II).
- **Niveaux de risque jamais modifiés** : `control_level`, `control_provisional`, `inherent_level`, `detection_level` inchangés (test de non-régression).

## 5. Versionnement (D1, D19, D20)
- Un **contrôle** garde son identifiant ; toute modification d'un champ « versionné » (intitulé, relations, type, mode, fréquence, déclencheur, documents attendus, exceptions, limites…) incrémente `version` et ajoute à `history` l'état précédent, l'auteur, la date, le détail champ par champ et la **raison** saisie. Une modification identique ne crée pas de version. Une modification d'un contrôle **validé** le **rouvre** (`reopened`) et journalise les **cycles concernés** (`impacted`, `affected_cycles`).
- La **fusion** conserve l'historique des deux contrôles (le contrôle absorbé est retiré logiquement et référencé).
- Un **objectif** est versionné de la même manière ; la bibliothèque proposée porte sa propre version (`lot-a-0.1`).
- Les modifications d'annotation (preuves) ne créent pas de version.

## 6. Provenance et changements de source (3.3, 3.4)
Chaque lien contrôle ↔ candidat mémorise la **version de la source** et l'**empreinte** de la formulation au moment du rattachement, plus le texte alors lu. Le candidat garde la formulation d'origine (`text_history`).
États : **à jour / modifiée / supprimée / inaccessible / remplacée**.
- *modifiée* : l'empreinte de la formulation et de son contexte (activité, responsable, documents, fréquence) a changé ;
- *supprimée* : la formulation ou sa ligne n'existe plus (ligne retirée) ;
- *inaccessible* : la ligne source est introuvable ;
- *remplacée* : une formulation identique apparaît sous une autre clé (déplacement) — état proposé, jamais une identité présumée.
Aucune modification silencieuse : les alertes persistent jusqu'à **prise en compte** par l'auditeur (tracée) ; la validation est bloquée tant qu'une alerte est ouverte. La **détection en lecture seule** (`pending_sync`) signale, avant toute synchronisation, que l'étape II a changé. La synchronisation est **idempotente** (clé `source_key`).
Limite connue : la *version* affichée d'une source n'évolue pas toujours quand son contenu change (ex. procédure sans changement de numéro de version) ; c'est pourquoi la détection repose sur l'empreinte du contenu, la version n'étant qu'une information.

## 7. Reprise de l'ancien `AuditControl` (D2) — stratégie de bascule
1. Les anciennes lignes restent lisibles et **intactes** (API `/controls`, onglet « Contrôle interne » inchangés) — testé.
2. Chaque ancienne ligne devient un **candidat** `legacy_control` (basis « historique ») portant le risque en texte libre, le niveau, la conception, le fonctionnement et le commentaire.
3. L'auditeur **confirme**, **associe** ou **écarte** ; rapprochements de contrôles et de risques proposés à titre indicatif seulement ; **le risque en texte libre n'est jamais converti**.
4. Une appréciation historique « efficace » n'est **jamais reprise comme validée** : le contrôle repris naît en brouillon, conception non évaluée ; la mention « à reconfirmer » est affichée.
5. `PlanRisk.control_provisional` continue de dépendre des anciennes saisies (compatibilité conservée, testée) tant que la bascule n'est pas décidée.
**Bascule proposée (non exécutée)** : après la reprise de toutes les lignes (tableau de bord : « à reprendre = 0 »), (a) geler l'écriture de l'ancien onglet (lecture seule), (b) faire dépendre `control_provisional` du nouveau registre, (c) conserver la table historique. Décision à prendre au LOT C (tests), car elle change le calcul affiché en planification.

## 8. Interface « Évaluation du contrôle interne » (`/audit/evaluation-controle`)
Six modules : tableau de bord (état de l'étape II, couverture, statuts non évalués, alertes de source, lacunes, synchronisation) ; objectifs de contrôle (propositions marquées « bibliothèque FinPilot », retenir / écarter avec justification) ; contrôles candidats (filtres, formulation d'origine, contexte, source, propositions de rapprochement, confirmer / associer / dissocier / écarter / rétablir / prendre en compte) ; registre (fiche, relations, provenance, historique, cycles concernés, revue, fusion, abandon) ; matrice (vues risque / objectif / contrôle / cycle / processus, filtres cycle, lacune, état de revue) ; reprise de l'historique. Aucun écran fictif : tout est alimenté par l'API. Lecture seule sans intervenant ou mission clôturée.

## 9. Tests
| Niveau | Résultat |
|---|---|
| Backend `tests/test_control_lot_a.py` (24 scénarios) | 24 réussis |
| Backend, suite complète (relevé exact, 06/12/2026) | **500 réussis, 1 ignoré** (476 existants + 24) ; 25 réussis dans `test_control_lot_a.py` après la clôture (un test ajouté) |
| Frontend `control-view.test.tsx` (8 tests) + non-régression | 98 réussis (90 existants + 8) |
| mypy strict (141 fichiers) / ruff / tsc / eslint | propres |
Scénarios couverts : migration additive ; synchronisation de toutes les origines ; idempotence ; bases (planifiée, déclarée, observée, historique) non mélangées ; confirmation ; origines multiples ; similitude proposée sans application ; dissociation / rejet / rétablissement avec historique ; fusion avec historiques et cycles ; changement de source jamais silencieux + étape II intacte + détection en lecture seule ; suppression et remplacement de source ; versionnement et réouverture ; inconnu déclaré ; validation exigeant origine ou preuve ; objectifs proposés idempotents et jamais retenus d'office ; liens limités au registre de la mission ; matrice (projection, lacunes documentaires, vues, filtres) ; tableau de bord sans efficacité ; reprise historique assistée ; compatibilité `control_provisional` ; registre de risques unique ; isolation par mission et listes blanches ; abandon et retrait.
Aucune assertion existante n'a été modifiée pour faire passer un nouveau test ; la seule modification d'un test existant est l'ajout de l'entrée de navigation « Évaluation du contrôle interne » dans la liste attendue de `app-shell.test.tsx`.

## 10. Qualification sur les deux dossiers fictifs
Distinction des modes de vérification : **[N]** navigateur (volet Navigateur de l'application, serveur de démonstration), **[A]** automatisé (tests), **[API]** appels directs à l'API (script `demo/seed_step3_lot_a.py`, résultats `qualification/step3_lot_a/api_results.json`).
**D1 « Sahel Négoce Distribution » — contrôle de rapprochement facture / commande / réception.**
- [API] 33 candidats importés (cartographies, procédures, entretiens, observations, systèmes) ; second import : 0 création (idempotence).
- [API] objectif de contrôle « Tout paiement fournisseur correspond à une réception constatée » lié au risque retenu « Règlement de marchandises non réceptionnées » ; contrôle « Triple rapprochement facture, bon de commande et bon de réception avant paiement » créé à partir de l'étape de procédure (prévue) et de l'entretien du responsable achats (déclaré).
- [N] la formulation observée (« Rapprochement facture / bon de commande ») et celle du comptable (à deux termes) sont **restées candidates** avec proposition de rapprochement (score 0,62, « non une identité ») ; la formulation observée a été associée au contrôle depuis l'interface : le panneau de provenance affiche trois origines (prévue, observée, déclarée) avec leurs bases distinctes. La déclaration à deux termes du comptable est volontairement laissée à l'auditeur (contradiction à traiter, non masquée).
- [N] modification de l'étape de procédure (ajout d'un visa) : le tableau de bord affiche d'abord la **synchronisation en attente** (détection en lecture seule, ajoutée à la suite de cette qualification), puis après synchronisation une alerte « Source modifiée » avec ancien et nouveau texte ; la validation est refusée tant que le changement n'est pas pris en compte.
- [N] statuts affichés : conception non évaluée, mise en œuvre non vérifiée, fonctionnement non testé ; matrice : le risque retenu a un objectif et un contrôle ; le second risque (proposé) apparaît avec des lacunes documentaires.
**D2 « Atelier Industriel du Fleuve » — sortie de matières + contrôles informatiques liés.**
- [API] 14 candidats ; objectif lié au risque retenu « Consommations de matières non rattachées à une production » ; contrôle « Sortie de matières uniquement sur ordre de fabrication » (procédure + entretien) et contrôle « Blocage automatique des sorties supérieures au stock (GPAO) » (cartographie observée, procédure, entretien, système ; mode *automatique déclaré* ; système GPAO rattaché), conception / mise en œuvre / fonctionnement non évalués.
- [API] matrice par processus : le contrôle GPAO apparaît sous le processus « Production » ; le contrôle de sortie sur OF figure sous « Sans processus » (l'étape de procédure n'est pas reliée à un processus dans les données) — information manquante légitime, non comblée.
- [API] 10 risques restent sans objectif ni contrôle : lacunes documentaires, sans aucune appréciation.
Rien n'a été validé ; aucune efficacité n'a été affichée ni calculée.

## 11. Non-régression et clôture du LOT A
Relevé exact : backend **500 réussis, 1 ignoré** avant la clôture ; frontend 98 réussis ; migrations `upgrade head` → `downgrade 0019` → `upgrade head` vérifiés sur base vierge (tête `0020`). Régressions analysées : `PlanRisk.control_provisional` (inchangé, testé) ; clôture `audit/work.py::blockers` (non modifiée) ; étape II (empreintes et contenu intacts) ; navigation (une entrée ajoutée) ; échelles de niveaux (aucune conversion).
**Vérifications de clôture dans le navigateur (serveur de démonstration, Sahel)** : le bandeau « Synchronisation en attente » s'affiche après modification de l'étape II et disparaît après synchronisation ; le bouton « Prendre en compte le changement » du panneau de provenance fonctionne ; la prise en compte conserve les anciennes versions (historique du candidat : deux formulations antérieures ; historique du contrôle : texte précédent et texte courant) ; le contrôle reste en brouillon (aucune validation implicite).
**Défaut corrigé à la clôture** : la prise en compte consignait l'entrée d'historique sans le texte précédent, et laissait « validé » un contrôle dont une source avait changé. Désormais l'historique du contrôle conserve texte et version précédents, et un contrôle validé est **rouvert** par la prise en compte (nouvelle revue requise).

## 12. Limites restantes
1. Auteurs et visas déclaratifs (pas d'authentification) — D16.
2. Référentiels « proposés » (bibliothèque d'objectifs `lot-a-0.1`) non validés professionnellement — D17.
3. La similitude textuelle est volontairement simple : deux formulations sémantiquement proches mais textuellement éloignées ne sont pas proposées ; le rapprochement reste manuel.
4. Le suivi de source repose sur l'empreinte du contenu relevé ; une source de l'étape II modifiée sans changement de numéro de version est détectée, mais le libellé de version reste inchangé.
5. Une formulation remise à l'identique après modification reste « modifiée » jusqu'à prise en compte (choix prudent).
6. Les contrôles liés aux systèmes ne sont pas rapprochés d'une analyse des domaines ITGC (lot E).
7. La matrice n'est pas encore exportable (PDF / Excel) ; elle l'est en lecture API et à l'écran.
8. La bascule de `control_provisional` vers le nouveau registre n'est pas réalisée (décision documentée §7).
9. Les liens contrôle ↔ activité ne reposent que sur les origines de type cartographie ; les procédures sans processus relié apparaissent « sans processus ».

## 13. Préparation du LOT B (rapport de disponibilité) — non engagé
Disponible : contrôle à identité stable, versionné, avec origines, relations aux risques / objectifs / processus / acteurs / systèmes, statuts séparés, bases déclarée / observée / prévue, alertes de source, matrice documentaire, reprise historique.
À faire avant ou avec le LOT B (QCI) : (1) valider avec un professionnel la bibliothèque d'objectifs et fixer les libellés du QCI (D3, D17) ; (2) décider du rattachement du QCI aux thèmes de l'étape II (`qci-contract`) et à `ic_control` (une réponse « oui » doit rester déclarative) ; (3) trancher l'export de la matrice ; (4) traiter R10 (appréciation motivée du risque) avant le lot C ; (5) décider de la bascule de `control_provisional`.
Points de vigilance : ne pas introduire de calcul d'efficacité avant le lot C ; ne pas dupliquer `AuditProcedure` pour les tests ; réutiliser `source_refs` pour toute nouvelle conclusion.
**Le LOT B n'a pas été engagé et attend une instruction explicite.**
