# Étape III, LOT D — rapport (séparation des tâches, autorisations et validations)

## 1. Clôture du LOT C
Commit `0876c33` (« feat(audit): implement control assessments and attribute testing workflow »), sans artefacts, données de démo ni fichiers locaux ; aucun push, aucun déploiement. Vérifications : voir §9 (suites de tests du LOT C intégrées à la non-régression).
**Migration 0021** : seule la base de démo avait reçu la version non amendée (réparée à la main) ; son schéma `ic_*` est équivalent à celui d'une base neuve (seul l'ordre des colonnes diffère). Les bases `data` et `data-pilot` sont à `0010`. Aucune réparation supplémentaire. Règle appliquée depuis : aucune migration déjà appliquée ou commitée n'est modifiée (0023 est nouvelle).

## 2. Livré
- **Modèles et migration 0023 (additive, testée en montée/descente sur base réelle)** : 5 tables, colonnes nullables sur `ic_assessment` et `ic_risk_proposal`.
- **Moteur de responsabilités** (`control/org.py`) : voies multiples dédupliquées et conservées, temporalité (disjoint / chevauchement / incertitude, bornes incluses), homonymes jamais fusionnés.
- **Séparation des tâches** (`control/sod.py`, `sod_reference.py`) : bibliothèque proposée (8 règles), adoption/activation motivées, détection idempotente, candidats, fiche, contrôles compensatoires, matrice 5 vues, tableau de bord.
- **Autorisations** (`control/authz.py`, `authrules.py`) : règles structurées (Decimal, bornes), 4 modes de validation + conditions + préalable, cohérence (chevauchements, lacunes, contradictions), délégations et leurs contrôles, résolution des autorités expliquée, 5 attributs `auth_*` branchés sur le moteur du LOT C.
- **Transverse** (`control/lotd.py`) : appréciations, workflow de proposition de risque, décisions sur le caractère provisoire, risque partagé, contrats LOT E et LOT F, enrichissement de la matrice.
- **API** `/control/lotd/…`, **12 exports** PDF/Excel, **interface** (3 onglets), guide et diagnostic.

## 3. Garde-fous vérifiés par tests
Aucune règle appliquée sans activation motivée ; candidat jamais supprimé par un contrôle compensatoire ; « identifié » exige un fonctionnement vérifié ; décision conservée et à reconfirmer après modification ; conclusion positive refusée sur la seule absence de candidats / d'exceptions ; contradiction non tranchée par le moteur ; devise différente non résolue ; donnée manquante → indéterminé (ni conforme ni exception) ; aucun `plan_risk` modifié avant application explicite ; `control_provisional` historique préservé ; un seul registre de risques / contrôles / tests ; isolation entre missions.

## 4. Résultats des tests (réels)
Suite backend complète (exécution réelle, avant le correctif ci-dessous) : **631 réussis, 1 ignoré, 1 échec** ; l'échec (`test_lot_d_and_e_contracts_are_data_only`, LOT C) venait du libellé du statut du contrat LOT D que j'avais réécrit sans la mention « aucun moteur » ; correction du libellé (aucune assertion affaiblie), puis relance de `test_control_lot_c.py` + `test_control_lot_d.py` : **99 réussis, 0 échec** (dont 60 tests LOT D). La suite complète n'a pas été relancée intégralement après ce correctif unique. `mypy` strict : aucun problème sur 164 fichiers ; `ruff` propre sur `app` et sur les tests LOT D. Frontend : 7 tests LOT D réussis ; `tsc` et `eslint` propres (suite frontend complète non relancée dans cette session).

## 5. Qualification
| Parcours | Type | Résultat |
|---|---|---|
| Sahel : cumul initiation/autorisation, processus non précisé, affectations successives, 3 règles à seuils fictifs (≤ 2 000 000 inclus ; ]2 000 000 ; 5 000 000] ; > 5 000 000 conjointe), délégation temporaire, bornes 1 999 999 / 2 000 000 / 2 000 001 / 5 000 001, devise différente | **script (API)** | résultats conformes aux attendus (résolus / multi_required / insufficient_data) |
| Atelier : cumul conservation/enregistrement, voies multiples, remplacement temporaire, deux règles contradictoires, droits informatiques inconnus | **script (API)** | 3 candidats ; contradiction → `rule_ambiguous` ; droits par personne « inconnus » (lot E) |
| Atelier : ouverture de l'onglet, liste des candidats, ouverture de la fiche, décision motivée « Incompatibilité potentielle » | **navigateur (manuel piloté)** | décision enregistrée et persistante (vérifiée par l'API) |
| 12 exports PDF/Excel sur la mission Atelier | **API** | 12/12 répondent 200 |
Limites de la qualification : la structuration des règles, la saisie des délégations, la revue et les tests d'autorisation par grille n'ont pas été parcourus à la main dans le navigateur (couverts par tests automatisés et script) ; aucune qualification ergonomique complète n'est revendiquée.

## 6. Défauts constatés et corrigés
- Règle absente de la résolution lorsqu'une règle non exécutable (autorité supprimée) laissait un « aucune règle » trompeur → désormais « règle ambiguë ».
- `date` non sérialisable dans les données d'un calcul `auth_before_exec` → dates converties en ISO.
- Tests : contestation sans nouvelle valeur, suppressions HTTP 204 lues comme JSON, doublon d'import dans le test d'isolation (corrigés côté test).

## 7. Limites et points ouverts
- Les règles d'incompatibilité proposées et les attributs d'autorisation n'ont **fait l'objet d'aucune validation professionnelle** ; ils ne sont pas normatifs.
- Les droits informatiques par personne ne sont pas modélisés à l'étape II : le contrat LOT E signale « inconnu » ; aucun moteur ITGC.
- Auteurs et visas déclaratifs (pas d'authentification) : l'exigence « revue par une autre personne » repose sur le nom déclaré.
- Une conclusion de test d'autorisation reste soumise aux blocages de clôture existants (non affaiblis).
- Interface : structuration des règles et délégations par formulaire minimal (création depuis l'étape II) ; la saisie détaillée des seuils passe par l'API en attendant un formulaire dédié.
- Non traité : conversion de devises (hors périmètre), analyse de chaîne définie graphiquement, vue temporelle dans l'interface (disponible par API).

## 8. Préparation des lots E et F
| Donnée | Lot | Mise à disposition |
|---|---|---|
| Systèmes, profils déclarés, droits par personne inconnus, contrôles compensatoires dépendant d'un système, candidats nécessitant un examen informatique | E | `GET /control/lotd/lot-e-contract` |
| Candidats potentiels, cumuls constatés, exceptions d'autorisation, lacunes documentaires, appréciations, décisions, contrôles compensatoires, clé de problématique | F | `GET /control/lotd/lot-f-contract` (aucune faiblesse créée) |

## 9. Recommandation
**GO CONDITIONNEL pour le LOT E** : après (1) validation professionnelle des règles proposées, (2) décision sur l'authentification des visas, (3) formulaire dédié de structuration des seuils si l'usage le justifie. Le LOT E n'est pas engagé ; le LOT D n'est pas commité.

## 10. Vérifications de clôture (avant commit)
- **Suite backend complète** : 632 réussis, 1 ignoré, 0 échec ; `mypy` strict propre (164 fichiers) ; `ruff check .` propre (les tests des LOT C et D reçoivent les mêmes exceptions par fichier que les tests existants, F811 sur les fixtures importées). Après les derniers correctifs, `test_control_lot_d.py` relancé : 60 réussis.
- **Suite frontend complète** : 15 fichiers, 128 tests réussis (puis 129 avec le test de structuration des seuils) ; `tsc` et `eslint` (sources) propres.
- **Exports : contenu examiné** (texte PDF extrait, cellules Excel comptées) sur Sahel et Atelier. Défauts trouvés et corrigés : le symbole « ≤ » s'imprimait « ? » dans le PDF (libellés d'intervalles désormais en toutes lettres) ; la période d'un candidat s'affichait « None → en cours » (désormais « Incertitude temporelle… »). Limite : les identifiants de risques apparaissent encore en clair dans la fiche d'analyse.
- **Navigateur** (parcours **automatisé par script JavaScript dans le navigateur**, le volet étant trop étroit pour des clics fiables, donc pas un parcours manuel) : structuration d'un seuil (plafond modifié puis structuration validée) et création d'une délégation structurée (Atelier) ; persistance vérifiée par l'API après coup. Formulaires ajoutés à cette occasion : éditeur de règle (autorités, mode, bornes, devise, validité) et formulaire de délégation ; sélecteurs de risque et de processus (plus d'identifiants à taper). **Non parcouru** : grille de tests d'autorisation (aucun test d'autorisation dans la base de démo ; couverte par tests automatisés) et revue d'un candidat dans le navigateur (boutons ajoutés, couverts par tests).
- **R10, R12, `control_provisional`** : réellement implémentés et testés (workflow examen → décision → application via `planning.risks.update`, refus si planification validée ; lien risque↔processus par l'API existante avec formulaire dédié ; décision revue qui prévaut sur le calcul historique, comportement historique préservé sinon).
