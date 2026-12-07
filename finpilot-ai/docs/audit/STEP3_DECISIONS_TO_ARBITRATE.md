# Étape III — Registre des décisions (arbitrages définitifs et historique)

Ce document remplace la liste « décisions à arbitrer ». **Il conserve l'historique** : la section 3 reprend telle quelle la proposition initiale (analyse du 06/12/2026, avant arbitrage) ; la section 1 enregistre l'arbitrage définitif ; la section 2 trace ce qui a changé entre les deux. **M** = métier, **A** = architecture.

## 1. Arbitrages définitifs (D1 à D20) et prise en compte au LOT A

| # | Arbitrage définitif | Écart avec la proposition initiale | Lot | Effet dans le LOT A |
|---|---|---|---|---|
| D1 | Le contrôle est un **objet persistant à identité stable** (`ic_control`) ; le dédoublonnage reste proposé, jamais automatique | conforme | A | `ic_control` (id stable, versions, historique) ; rapprochement par l'auditeur (confirmer, associer, fusionner) |
| D2 | `AuditControl` : **historique conservé** et **reprise assistée** ; aucune correspondance automatique non confirmée | conforme | A / G | lecture seule intacte ; chaque ancienne ligne devient un candidat `legacy_control` ; bascule documentée |
| D3 | Libellés FinPilot admis **avec provenance et version conservées** | précisé : provenance et version obligatoires | A (B) | bibliothèque d'objectifs `lot-a-0.1` marquée « proposée » ; version stockée sur chaque objectif |
| D4 | **Types métier distincts, pas d'échelle sémantique unique** ; `low/moderate/high` conservé pour le registre de risques | **modifié** (la proposition initiale était une échelle unique de 3 niveaux alignée sur le registre) | A | aucun niveau de contrôle n'est créé : le LOT A ne manipule que des énumérations métier distinctes (type préventif/détectif, mode, base, états) ; le registre des risques n'est pas touché |
| D5 | Bibliothèque **minimale configurable** de règles d'incompatibilité, validée par l'auditeur | conforme | D | hors LOT A |
| D6 | Séparation des tâches **par processus**, extensible au transversal et à l'inter-processus | élargi | D | hors LOT A (les activités rattachées aux processus sont déjà stockées : `activity_refs`) |
| D7 | Échantillonnage **reproductible**, méthode et taille décidées par l'auditeur ; **vrai modèle de test d'attributs**, sans détourner MUS | précisé | C | hors LOT A |
| D8 | Couverture de période en **intervalles multiples** | conforme | C | hors LOT A |
| D9 | Réutilisation **obligatoire** de `AuditProcedure`/`AuditWorkpaper`/`AuditReview` | renforcé | C | hors LOT A ; aucun mécanisme parallèle créé |
| D10 | **Aucun changement automatique** du niveau de risque lié au contrôle | conforme | C | vérifié par test : `control_level`, `control_provisional` inchangés |
| D11 | Constats structurés **liés** à `AuditFinding`, sans dupliquer les conclusions | conforme | F | hors LOT A |
| D12 | `Decimal` + devise, règles conditionnelles, bornes explicites, autorisations multiples, délégations datées | élargi | D | hors LOT A |
| D13 | **Quatre domaines ITGC configurables** | conforme | E | hors LOT A (systèmes rattachables aux contrôles : `system_ids`) |
| D14 | La **nature** du contrôle est distincte de son **statut de vérification** | précisé | A / E | `execution_mode` (déclaré) séparé de `implementation_status` (« non vérifié ») |
| D15 | Rapport structuré distinguant faiblesses confirmées, limites, contradictions, informations manquantes | précisé | F | hors LOT A (la matrice sépare déjà lacune documentaire et faiblesse) |
| D16 | Authentification et rôles nécessaires avant usage professionnel, **hors périmètre immédiat** | précisé | — | limite maintenue : auteurs et validations déclaratifs |
| D17 | Référentiels **« proposés »** jusqu'à validation professionnelle effective | renforcé | A | mention « proposé » dans l'API (`referential_status`), le tableau de bord et chaque objectif |
| D18 | Traiter **progressivement** les éléments du backlog de l'étape II utiles à l'étape III | précisé | A, C, E | R12 (risque multi-processus) : couvert par `ic_control.process_ids`/`risk_ids` ; R10, R13 reportés (lots C, E) |
| D19 | Validation **par cycle**, avec synthèse globale ; un changement de contrôle partagé doit identifier les cycles touchés | renforcé | A / G | `affected_cycles` calculé et journalisé (`impacted`) à chaque modification, fusion ou rattachement |
| D20 | Contrôle **partagé** entre risques, objectifs, processus, cycles ; un test n'est réutilisable que si périmètre, période et **version du contrôle** le permettent | précisé | A / C | relations n–n ; `version` du contrôle incrémentée ; la réutilisation de tests relève du lot C |

## 2. Corrections transversales arrêtées avec les arbitrages (appliquées dès le LOT A)

1. **États de contrôle indépendants** : identification, conception, mise en œuvre, fonctionnement et revue sont des champs séparés ; aucun n'en déduit un autre.
2. **L'absence de preuve ne peut jamais fonder une conclusion positive** : en LOT A, aucun champ d'efficacité n'est modifiable ; la validation d'identification exige une origine ou une preuve.
3. **Suivi des changements de source dès le LOT A** : états `à jour / modifiée / supprimée / inaccessible / remplacée`, empreinte par formulation, aucune modification silencieuse.
4. **Identifiants stables, versions historiques, version précise de la source dans chaque lien** (`source_refs[].source_version`, `fingerprint`).
5. **Relations multiples** : un contrôle couvre plusieurs risques, objectifs, cycles, processus, activités, systèmes, acteurs.
6. **La matrice est une projection** calculée à la demande, jamais une seconde source de vérité ; ses lacunes sont documentaires.

## 3. Historique — proposition initiale avant arbitrage (06/12/2026, conservée telle quelle)

| # | Type | Décision | Options | Recommandation et raison | Bloque |
|---|---|---|---|---|---|
| D1 | A | Le **contrôle** devient-il un objet de premier rang (`ic_control`) ou reste-t-il une vue calculée sur les textes de l'étape II ? | (a) objet persistant avec origines ; (b) vue seulement | (a) : seule une identité stable permet tests, conclusions, preuves et détection de changement ; le dédoublonnage reste **proposé**, jamais automatique | Lot A |
| D2 | A | Sort de **`AuditControl`** historique (risque et contrôle en texte libre) | (a) lecture seule + reprise assistée ; (b) migration automatique ; (c) coexistence | (a) : (b) créerait des correspondances inventées ; (c) maintient un second registre de risques de fait | Lot A / G |
| D3 | M | **Libellés du QCI** : fournis ou propositions FinPilot | attendre le document ; ou utiliser des propositions marquées | démarrer avec propositions marquées (`wording_source`) ; remplacer dès réception du document | Lot B (non bloquant) |
| D4 | M | **Échelle de niveaux** (risque, conception, sévérité) | 3 niveaux alignés sur `low/moderate/high` ; ou 4 niveaux | 3 niveaux alignés sur le registre ; table de correspondance explicite avec `high/medium/low` des points d'audit | Lot A |
| D5 | M | Qui définit les **règles d'incompatibilité** (séparation des tâches) | auditeur seul ; bibliothèque proposée modifiable | bibliothèque minimale **proposée**, validée par l'auditeur ; aucune règle appliquée sans validation | Lot D |
| D6 | M | **Chaîne d'activités** sur laquelle combiner les natures | par cycle ; par processus ; par flux de transaction | par **processus**, avec option cycle ; le flux de transaction exige des données non disponibles | Lot D |
| D7 | M | **Méthode d'échantillonnage** des tests de contrôle | réutiliser tirage/MUS existants ; ajouter attributs fixes ; saisie libre motivée | tirage reproductible (graine) + taille et méthode choisies et justifiées par l'auditeur ; aucune table normative codée en dur | Lot C |
| D8 | M | **Couverture de période** et re-confirmation | période unique ; intervalles multiples | intervalles multiples par test, couverture calculée, report non automatique | Lot C |
| D9 | A | Les tests passent-ils par **`AuditProcedure`/feuilles de travail** | oui ; non | oui : visas et blocages de clôture existent déjà ; `ic_test` est un lien mince | Lot C |
| D10 | M | Effet des conclusions sur **`PlanRisk.control_level`** | automatique ; proposé ; aucun | **proposé seulement** | Lot C |
| D11 | A | **Constats** : lien avec `AuditFinding` | un objet unique ; deux objets liés | deux objets liés | Lot F |
| D12 | M | **Seuils et montants** : `Decimal` + devise | migration des textes ; saisie nouvelle uniquement | saisie structurée à l'étape III ; reprise assistée des valeurs texte | Lot D |
| D13 | M | **Périmètre des ITGC** | accès, changements, exploitation/sauvegardes, interfaces ; plus | ces quatre domaines, configurables | Lot E |
| D14 | M | **Automatique / manuel / dépendant d'un système** | déclarée ; observée | déclarée, statut « non vérifié » jusqu'à un test | Lot E |
| D15 | M | **Rapport des faiblesses** : structure et mentions | modèle libre ; trame figée | trame proposée ; mentions de non-conformité normative reprises du PDF actuel | Lot F |
| D16 | A | **Authentification et rôles** (limite R2) | hors périmètre ; rôles minimaux | rôles minimaux avant tout usage professionnel | avant usage professionnel |
| D17 | M | **Validation métier humaine** des référentiels et bibliothèques proposés | avant ou après les lots | avant d'ouvrir l'étape III à un usage réel ; « proposés » pendant le développement | Lot A |
| D18 | A | **Ordre vs backlog de l'étape II** (R10, R12, R13) | avant ; pendant | R12 et R13 avec les lots A/E ; R10 avant le lot C | Lots A, C, E |
| D19 | M | **Validation par cycle** | un dossier global ; un par cycle | un par cycle, avec synthèse globale | Lot G |
| D20 | A | **Contrôle commun à plusieurs risques/cycles** | un par cycle ; un partagé | contrôle partagé (n–n), test unique réutilisé si le périmètre le permet | Lot A |

## 4. Points qui ne relèvent pas d'un arbitrage (contraintes permanentes)
Aucun LLM ni agent ; aucun second registre de risques, d'acteurs ou de documents ; aucune conformité normative ni validation professionnelle affirmée ; pas d'implémentation des étapes IV à VII ; pas de déploiement sur le pilote ; aucun commit ni push sans autorisation spécifique ; Warimara inchangé.

## 5. Suivi des arbitrages à la clôture de l'étape III (LOT G)
| # | Statut | Où |
|---|---|---|
| D1, D3, D4, D5, D6, D7, D8, D9, D10, D12, D13, D14, D15, D17, D20 | **Réalisés selon les rapports des lots A à F** (non réexaminés point par point au LOT G ; la suite de tests complète passe) | lots A à F |
| D2 | **Réalisé** : reprise assistée (LOT A) ; état de la reprise par mission en lecture (`legacy-status`, LOT G) ; aucune table supprimée, aucune ancienne appréciation convertie | A / G |
| D11 | **Réalisé** : `AuditFinding` n'est écrit qu'à la communication explicite | F |
| D16 | **Non réalisé volontairement** : authentification, identités et rôles — proposition rédigée dans `STEP3_RESIDUAL_BACKLOG.md` (B1) ; **à arbitrer avant tout usage professionnel** | — |
| D18 | **Partiellement** : R12 traité au lot A ; R10 et R13 prévus aux lots C et E (statut à reconfirmer dans les rapports de ces lots) ; reste du backlog étape II non repris ici | A, C, E |
| D19 | **Réalisé** : validation par cycle (`ic_cycle_validation`, réutilise `ic_cycle_conclusion`), contrôle partagé compté une fois, cycles touchés identifiés, réouverture ciblée | A / G |
| Nouveau | **À arbitrer** : granularité de la détection de modification des preuves (synchronisations) — acceptée telle quelle pour l'étape IV, voir A1 | G |
| Nouveau | **À arbitrer** : exports (PDF/Excel) de l'instantané de clôture | G |
