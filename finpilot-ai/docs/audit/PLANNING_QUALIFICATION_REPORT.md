# Module de planification — rapport de qualification et de durcissement

**Périmètre : étape 1 (planification) uniquement.** Environnement : dossier synthétique *Négoce Sahel Distribution (FICTIF)*, bases et serveurs de test isolés. **Le serveur pilote n'a pas été touché** (ports 8001 et 3001 vérifiés actifs et inchangés ; qualification sur les ports 8011 et 3011, arrêtés ensuite). Rien n'est commité ni déployé.

Légende : **PASS** vérifié avec preuve · **PARTIAL** incomplet · **FAIL** problème reproduit · **NOT TESTED** non vérifié · **NEEDS EXPERT VALIDATION** jugement professionnel requis. *Implémenté ≠ testé ≠ utilisable ≠ validé professionnellement* : chaque ligne précise lequel de ces niveaux est atteint.

## 1. Résumé de l'état réel

Le module permet de **préparer de bout en bout** une planification sur un dossier réaliste (scénario A rejoué par l'API réelle, 146 écritures en 5 s) et de **la faire évoluer** (scénario C). La qualification a toutefois révélé **13 défauts réels**, tous reproduits puis corrigés (§9), dont certains **invalidaient la lecture métier** : variations de cycle calculées sur un net sans signification (« ventes −84 % » alors que les produits augmentent de 59 %), 35 risques en doublon issus de 7 tests d'écritures, un test « au-dessus du seuil » à 734 exceptions pris pour un signal, banque créditrice non détectée, risques non reliés aux objectifs, 126 avertissements illisibles.

Ce qui reste vrai après correction :
- **Utilisable** pour préparer et documenter une planification préliminaire, avec traçabilité, sans chiffre inventé ni conclusion d'audit.
- **Pas validé professionnellement** : bibliothèques, grilles, seuils et estimations sont des choix de conception (§8).
- **L'agent n'est pas « agentique » au sens fort** : c'est un pipeline déterministe borné qui appelle des outils (§11). Il ne comprend aucune demande en langage libre.
- **Vérification visuelle du PDF impossible** ici (aucun moteur de rendu PDF) : contrôle structurel et textuel seulement.
- **Test réel du LLM : NOT TESTED** (aucun modèle disponible ni autorisé ; 0 appel LLM dans cette campagne).

## 2. Migration 0014 sur base isolée — **PASS** (base de test) / **NOT TESTED** (copie du pilote)

Test automatisé reproductible : `backend/tests/test_planning_migration.py`.

| Étape demandée | Résultat | Preuve |
|---|---|---|
| 1. Reconstituer l'état antérieur | base migrée à `0013` ; absence des 11 tables `plan_*` vérifiée ; l'ancien code fonctionne dessus | test |
| 2. Données existantes | organisation SYSCOHADA, 3 imports (balances N-1, N, journal : > 800 écritures), 1 mission | test |
| 3. Appliquer 0014 | `upgrade head` | test |
| 4. Préservation | **comptage de toutes les tables existantes identique avant/après** ; `integrity_check = ok` ; `foreign_key_check` vide ; mission et feuille maîtresse renvoyées à l'identique | test |
| 5. Contraintes | clés étrangères `plan_* → audit_engagement / organization / plan_auditor` ; index uniques (cycle par mission, membre par mission, version par mission) ; **insertion d'une tâche sur une mission inexistante refusée** (`IntegrityError`) ; colonnes des modèles = colonnes migrées (aucune dérive) | test |
| 6. Nouvelle planification | cycles, objectifs créés sur la base migrée | test |
| 7-8. Redémarrage et persistance | nouvelle application + nouvelle connexion sur le même fichier : données identiques | test |
| 9. Sauvegarde / restauration | sauvegarde par l'API de sauvegarde SQLite (méthode du script de déploiement) avant migration et après planification ; restauration : l'ajout postérieur disparaît, la mission est identique ; restauration de la sauvegarde d'avant migration puis re-migration : mêmes comptes | test |
| Retour arrière | `downgrade 0013` : données existantes intactes, tables de planification retirées (**la planification saisie est perdue**) | test |

**Risques pour le pilote (10)** : (a) le pilote n'est pas migré et sa révision exacte est inconnue : il appliquera **0011 à 0014 d'un coup** ; (b) **aucun essai sur une copie réelle de la base pilote** (NOT TESTED) ; (c) sauvegarder avant (fichier `.db` + WAL), arrêter le service pendant la migration ; (d) le `downgrade` détruit les données de planification : à éviter en production, restaurer la sauvegarde à la place ; (e) SQLite mono-instance : pas de migration à chaud ; (f) les rôles (partner, manager…) et la bibliothèque sont dans le code, pas en base : un changement de bibliothèque ne migre pas les données déjà créées.

## 3. Jeu de données et scénario A — **PASS** (API) / **PARTIAL** (interface)

Jeu : `fixtures/planning/` (généré par `generate.py`, graine fixe). Entreprise commerciale fictive, FCFA, SYSCOHADA, exercices 2023 et 2024, balance N-1 (soldes de clôture), journal 2024 double-entrée (**826 lignes, 411 pièces**) et **balance N calculée à partir de N-1 et du journal** (équilibrée, aucun ajustement pour satisfaire un test), lettre de mission PDF fictive, présentation, équipe de quatre. Particularités plantées et **détectées** : produits +59 % avec clients −27 % ; 3 ventes de fin d'année (145 M) dont 2 annulées en janvier ; doublon de règlement ; compte d'attente 471 sans libellé ; charge diverse un dimanche ; camion acquis le 20/12 ; montants juste sous un seuil ; trou de numérotation ; **banque créditrice de 9,6 M** (non prévue au départ, détectée après correction) ; écart d'ouverture du report à nouveau (affectation du résultat).

Parcours rejoué (`backend/tests/test_planning_scenario.py::test_scenario_a_full_mission`) :

| Étape | Constat |
|---|---|
| 1 Périmètre | mapping `balance 2024-12`, 0 compte non rattaché ; trésorerie « importante » grâce à l'**activité** (0,44 % du solde mais gros flux) ; cycle *Provisions* exclu avec justification (aucun compte 19x) ; *Stocks* laissé « à examiner » ; documents importés référencés ; lettre de mission déposée puis associée |
| 2 Objectifs | 34 objectifs (génération adaptative) ; un modifié, un spécifique ajouté, un rejeté avec motif ; couverture sans erreur |
| 3 Risques | analyse : 27 signaux ; 17 risques proposés, **10 retenus** (modification de la proposition), évalués, validés ; 1 risque significatif justifié ; contrôle interne **« Non évalué – provisoire » pour les 10** ; cible RND suggérée (grille), jamais imposée |
| 4 Calendrier | 24 travaux (23 modèles + 1 entretien manuel) ; 264 h (hypothèses) ; dépendances ; faisabilité |
| 5 Équipe | 4 intervenants, cycles attribués, allocation proposée (23) puis appliquée, réviseurs ≠ responsables, aucune surcharge ; indisponibilités respectées |
| Finalisation | validation globale : erreurs 13 → 1 → 0 → 1 → 0 → 0 au fil des étapes ; soumission, validation, version 1 ; PDF ; **redémarrage** (nouvelle application sur le même fichier) : synthèse, risques, tâches et instantané v1 **identiques** |

Mesures (jeu synthétique, **pas un gain de productivité validé** auprès de professionnels) : **146 écritures** (dont 43 attributions, 32 décisions d'objectifs, 20 opérations sur les risques), 25 lectures, **5 s** de traitement machine (le temps d'un humain n'est pas mesuré). Après correction, les 32 décisions d'objectifs se font en **une action** (validation groupée) et les 23 attributions de responsables en **une action** (« appliquer l'allocation ») ; les 20 réviseurs restent désignés tâche par tâche. Objectifs proposés 34 / validés 31 ; risques proposés 17 / retenus 10 (7 écartés par le responsable : 41 % de la proposition à corriger) ; travaux proposés 23 / exploitables 23 (heures = hypothèses à confirmer).
« Fermer puis rouvrir la mission » : interprété comme **redémarrer l'application et rouvrir** (la clôture d'audit est une opération distincte et irréversible, hors planification) — vérifié, y compris **dans le navigateur** (rechargement : « Validée v1 » conservé).

Dans le navigateur, **seuls la soumission à la revue, la validation et le rechargement ont été cliqués** ; le reste du parcours (cycles, objectifs, risques, attributions) a été rejoué par l'API et **seulement consulté** à l'écran. Les formulaires n'ont donc pas tous été exercés à la main (**PARTIAL**).

## 4. Scénario C — **PASS** (API) avec limites

`test_scenario_c_changes_after_planning`, à partir d'une planification validée (ouverture d'une révision justifiée obligatoire : toute modification est refusée sinon).

| Évolution | Constat |
|---|---|
| Ajout du cycle **stocks** | l'analyse d'impact liste 5 objectifs à définir (4 assertions), 2 risques à examiner (signaux déjà calculés), 2 travaux (40 h d'hypothèse), compétence « stocks », capacité restante de l'équipe (518 h) ; validation **bloquée** (cycle inclus sans objectif) ; l'assistant propose objectifs et risques, puis (2ᵉ passe) les travaux ; allocation : **seule la titulaire de « stocks »** est proposée ; calendrier : **seules les nouvelles tâches sont datées** ; **aucune tâche ni objectif existant, personnalisé ou non, n'est modifié** (comparaison avant/après) |
| **Retrait** d'un cycle planifié (paie) | objectifs, tâches et risques rattachés **signalés** (3 constats), exclusion significative **à valider** (erreur bloquante), **rien supprimé**, historique (ancien → nouveau statut) conservé |
| Seuil de signification modifié | analyse préliminaire marquée **périmée** avec motif (« seuil de travail modifié ») |
| Évaluation de risque modifiée | validation du risque annulée ; impact : travaux à réexaminer et heures concernées |
| Indisponibilité de la senior | 7 tâches touchées, options de réaffectation listées ; **1 tâche sans solution signalée explicitement** ; aucune tâche modifiée |
| Balance corrigée réimportée | version précédente conservée ; analyse, risques, seuils, documents et propositions marqués à réévaluer |
| Délai réduit (au 14/02) | 22 tâches signalées « après l'échéance » (erreur bloquante) |

Limites : les travaux d'un nouveau cycle exigent **deux passes** de l'assistant (§11) ; les modifications de seuil n'entraînent pas de réévaluation automatique du niveau des risques.

## 5. Vérification visuelle dans un navigateur — **PARTIAL**

Navigateur intégré, fenêtre 1440×1000, serveurs isolés. Les six onglets ont été ouverts sur le dossier A. **Captures** : `docs/audit/screenshots/` (`avant-*` constats initiaux, `apres-*` après correction).

| Zone | Constat « chef de mission » | Statut |
|---|---|---|
| Synthèse | claire ; « Décisions en attente » **sans détail** et **comptées deux fois** (7 contre 5) | corrigé : liste dépliable, comptage unique |
| Périmètre | clés techniques ; bouton « Exclu » actif sans justification (erreur après clic) ; poids sur deux lignes ; aucun moyen d'associer une lettre de mission | corrigé : boutons inactifs tant que la justification (≥ 10 car.) manque, libellés, formulaire de documents |
| Objectifs | clés techniques (« purchases ») ; 32 validations une à une | corrigé : libellés, validation groupée, génération adaptative |
| Risques | montants à 4 décimales (« 18900000.0000 ») ; clés techniques | corrigé (capture `apres-05`) |
| Calendrier | réviseur non modifiable ; dépendances invisibles ; Gantt sans repères ni couleurs | corrigé : sélecteur de réviseur, colonne « Après », Gantt coloré par responsable avec semaines (capture `apres-07`) |
| Équipe | cycles attribués et indisponibilités invisibles, aucun moyen de déclarer une indisponibilité | corrigé : colonnes, formulaire et panneau d'impact |

**Non revu visuellement après correction** : le formulaire de documents, la validation groupée, le bouton « Appliquer l'allocation », les sélecteurs de réviseur et le panneau d'indisponibilité (vérifiés par `tsc`, lint et tests Vitest seulement). Tableaux très larges (risques) : lecture correcte à 1440 px ; **téléphone et tablette non vérifiés**. Chargement : états « Chargement… » visibles ; états vides non tous parcourus ; messages d'erreur : testés par Vitest, non provoqués à la main.

## 6. Dossier PDF — **PARTIAL**

Généré depuis le scénario A **validé** : `docs/audit/qualification/dossier_planification_scenario_A_validee_v1.pdf` (9 pages A4). **Aucun rendu visuel n'a pu être réalisé** (pas de `pdftoppm` ; le navigateur télécharge le PDF ; Edge sans afficheur en mode sans tête) : **pagination, lisibilité des tableaux et mise en page non vérifiées visuellement.**
Contrôle textuel/structurel : statut « PLANIFICATION VALIDÉE » en pied et sur la garde ; version de planification (v1) et empreinte des données ; les 20 sections ; chaque titre de tâche et de risque de l'instantané v1 retrouvé dans le texte du PDF (test automatique) ; aucun montant à 4 décimales ; libellés de cycles.
Défauts trouvés et corrigés : page « 1. Conventions » quasi vide après la garde (fusionnée) ; analyse préliminaire imprimée en `clé=valeur` illisible (remplacée par la phrase du moteur + source) ; clés techniques de cycles ; colonne « Dépend de » en nombre (remplacée par les prédécesseurs). Reste : deux occurrences de clés techniques en sources ; **la correspondance exacte avec la version enregistrée est vérifiée sur les titres, pas sur chaque valeur**.

## 7. Problèmes métier identifiés (tous reproduits)

1. Variation de **cycle** calculée sur un net sans signification (actif + produit) : « ventes −84 % ». 2. Variation d'un compte lue avec le signe comptable : **hausse de produits affichée en baisse**. 3. Test « éléments au-dessus du seuil » (734 exceptions sur 826 lignes) traité comme signal d'anomalie. 4. **35 risques** pour 7 tests et 4 comptes d'un même cycle (doublons de titres identiques). 5. Banque **créditrice** non détectée (aucun contrôle de sens de solde) ; faux positif sur 603 corrigé. 6. Importance d'un cycle ignorant le volume d'activité (la trésorerie « sans importance »). 7. Risques de cycle **non reliés aux objectifs** (≈ 20 avertissements). 8. Un cycle peu important pouvait n'avoir **aucun objectif** (erreur bloquante) après la limitation de génération. 9. **Risque sans aucun travail prévisionnel non détecté** (demande n° 10 de la campagne). 10. Propositions de l'assistant **re-proposées** après avoir été écartées ou rendues sans objet. 11. Replanification qui **déplaçait des tâches déjà datées**. 12. Tâches et risques d'un cycle **retiré** non signalés. 13. Seuil de variation (20 %) et seuil d'importance (5 %) **figés** : désormais réglables (global et par cycle), tracés, avec le choix explicite de l'auditeur prioritaire.

## 8. Pertinence métier des bibliothèques — **NEEDS EXPERT VALIDATION**

Audit interne des bibliothèques (cycles, assertions, objectifs, facteurs de risque, travaux, rôles, grille, heures) :
- **Mapping SYSCOHADA** : préfixes de travail (ex. 15 reste en capitaux propres, 603 en stocks, 49 en autres tiers) ; classes 8 et 9 non traitées ; plan de comptes non chargé : **à valider**. Le rattachement est déterministe, modifiable, jamais produit par un LLM.
- **Distinctions** : RI / RC (la RC reste « Non évalué – provisoire » tant qu'elle n'est pas évaluée avec justification ; jamais déduite d'une balance : vérifié sur les 10 risques du scénario A) ; risque d'anomalies significatives vs risque de non-détection (grille explicite *suggestion*, `risks.DETECTION_GRID`) ; **risque significatif** (jugement documenté obligatoire) vs **montant significatif** (seuils calculés) ; signal / hypothèse (« non démontrée ») / preuve ; planification préliminaire vs conclusion (aucune conclusion produite).
- **Écarts constatés** : la distinction RI/RC ne s'appuie pas sur le module de contrôle interne existant (étape 3) sauf pour le drapeau « provisoire » ; les 17 objectifs sans travail montrent une **bibliothèque de travaux incomplète** (1 à 4 modèles par cycle, aucun pour les risques d'écritures) ; estimations horaires = hypothèses sans historique ; grille RND volontairement simple (niveau le plus élevé de RI/RC).
- **Références normatives** : non vérifiées auprès de sources officielles dans cet environnement (aucun accès demandé) ; la bibliothèque se présente comme « inspirée de la pratique courante et des notions ISA 300/315/320/330 », sans reprendre d'exigence, et **le dit dans l'outil et dans le PDF**. **NOT TESTED** : exactitude des références ISA (à faire par un auditeur qualifié).
- **À valider impérativement par un auditeur qualifié** : choix des cycles et préfixes ; objectifs et assertions par cycle ; seuil de variation et d'importance ; grille RND ; pourcentages de seuil de signification ; heures types ; rôles et règles de revue ; formulation de l'objectif général ; tout niveau de risque (jamais un résultat automatique).

## 9. Corrections effectuées (liste)

Moteur : variations lues dans le sens naturel du solde (`risks._account_variation`) ; contrôle de sens des soldes (`_unusual_sign`) ; tests non discriminants (> 30 % de la population) écartés des signaux ; consolidation d'un risque par cycle avec **signaux convergents** (fin de période et contre-passations rattachés aux ventes/achats) ; règles pour capitaux propres, emprunts, fiscalité, autres tiers, autres produits ; rattachement automatique risque→objectifs du cycle ; importance par poids **ou activité**, seuils réglables et tracés ; analyse périmée aussi si le seuil de travail change ; génération d'objectifs adaptative (au moins un par cycle) + validation groupée ; propositions sans objet expirées ; éléments écartés non re-proposés ; couverture risque→travaux ; replanification qui conserve les tâches datées ; tâches et risques d'un cycle retiré signalés ; constats de validation regroupés par type avec détail dépliable (126 avertissements initiaux → 3 avertissements et 2 informations sur le scénario A) ; « décisions en attente » détaillées et comptées une fois ; montants et heures lisibles ; libellés de cycles ; PDF (§6) ; interface (§5) ; endpoint « appliquer l'allocation ».
Non corrigé : voir §14.
**Incident de ma part** : un `ruff format tests` a **reformaté 21 fichiers de tests existants** (formatage seul, 1 079 lignes) ; la restauration (`git checkout -- backend/tests`) a été **refusée par le garde-fou** et non contournée ; un `# noqa` a dû être déplacé dans `tests/test_funds.py` pour garder ruff vert. **À faire par vous : `git checkout -- backend/tests`** puis rejouer la suite (les fichiers de tests de ce travail sont non suivis et ne sont pas concernés).

## 10. Résultats des tests après correction

- Backend : **394 tests** collectés et passés (360 avant le module ; 385 à la livraison précédente ; l'éventuel test d'intégration LLM reste exclu par défaut), `ruff` et `mypy` sans erreur (115 fichiers). Nouveaux : `test_planning` (29), `test_planning_scenario` (2), `test_planning_migration` (2), `test_agent_campaign` (1).
- Frontend : `tsc` et lint propres, **68 tests** passés (inchangé en nombre ; les composants modifiés restent couverts par les 4 tests de planification).
- **Exclusion E501** : `app/planning/*`, `app/api/planning.py`, `app/persistence/planning_models.py`. **PARTIAL — trop large** : ~100 lignes dépassent 110 caractères, environ 60 % sont de la prose (docstrings, messages, textes de bibliothèque) mais le reste est du code (listes en compréhension, f-strings composées) ; la règle masque donc aussi des lignes de code longues. Recommandation : la réduire à `library.py` et aux docstrings, découper le reste (`agent.py` 26 lignes, `risks.py` 24, `pdf.py` 13). Pas de masquage d'autres règles.
- Régressions : aucune détectée sur la suite existante (hors incident ci-dessus).

## 11. Évaluation de l'agent — preuves issues du code

| Question | Réponse | Preuve |
|---|---|---|
| Qui sélectionne les outils ? | **Le code**, pas le modèle : séquence écrite en dur | `agent.run` (agent.py:676-840) enchaîne `step("identify_accounting_cycles")` :721, `ob.candidates` :741, `step("analyze_period_variations")` :756, `step("estimate_workload")` :779, allocation :803, calendrier :832 |
| Qui détermine l'ordre ? | Idem : ordre fixe, avec gardes `if included`, `if tk.tasks`, `if tm.members` | agent.py:718-840 |
| Stratégie différente selon les données ? | **Peu** : branches conditionnelles (aucun cycle inclus, pas d'équipe, plan validé, pas de N-1) mais pas de stratégie alternative | `run` ; `propose_risks` |
| Détecte un manque d'information ? | **Oui, par règles** : `unavailable`, `skipped`, `missing` des outils | `risks.compute_preliminary`, `ToolResult.missing` |
| S'adapte après un résultat inattendu ? | **Non** : un résultat partiel est retourné, aucun replanning ni outil de repli | `run`, `call` (agent.py:78) |
| Analyse plusieurs signaux conjointement ? | **Une règle codée en dur** (fin de période + contre-passations → risque ventes/achats) | `risks.propose_risks` :622 |
| Remet en question une proposition ? | **Contrôle déterministe** (structure, sources, nombres) ; aucune auto-critique | `check_proposal` :570 |
| Révise son plan ? | **Non** ; peut expirer une proposition devenue sans objet | `expire_redundant` :514 |
| Explique ses décisions ? | **Oui, structuré** : sources, faits, seuils ; pas d'explication rédigée | `PlanRisk.evidence`, `proposal_out` |
| Reprend une mission partiellement préparée ? | **Oui** (états persistés, propositions identiques non recréées) | `_add` :617 |
| Comprend une demande libre ? | **Non** : aucune interface de langage libre ; le LLM ne fait que reformuler une justification | `_llm_rewrite` :602 |

**Conclusion : pipeline déterministe borné avec garde-fous solides, pas un agent autonome.** C'est un choix cohérent avec les contraintes (moteur calcule, humain décide), mais l'appellation « agent » est généreuse.

### Campagne de 10 demandes (`test_agent_campaign.py`, données dans `docs/audit/qualification/metrics.jsonl`)

**0 appel LLM, aucun modèle réel ni simulé** : le chemin LLM n'est **pas testé ici** (les tests de `test_planning.py` l'exercent avec un faux client). Pour chaque demande : chemin d'exécution réel le plus proche, outils, résultats, manques, limites, latence (de 0 à 1,7 s).

| # | Demande | Résultat | Statut |
|---|---|---|---|
| 1 | Préparer la planification à partir des documents | 5 passes et 5 décisions humaines pour obtenir cycles, objectifs, risques, travaux ; **le contenu des documents n'est jamais lu** | PARTIAL |
| 2 | Cycles les plus importants et pourquoi | poids et signaux bruts ; **aucun classement ni explication** | PARTIAL |
| 3 | Travaux possibles sans contrôle interne | travaux générés indépendamment de l'état du contrôle interne (RC bien « non évalué ») | PARTIAL |
| 4 | CA en hausse, créances en baisse : quelles informations demander ? | le fait cite les deux variations ; **liste d'informations statique** par cycle, non déduite du motif | PARTIAL |
| 5 | Écritures inhabituelles à la clôture : quoi réexaminer ? | signaux rattachés au risque des ventes ; **pas de liste « à réexaminer »** ; pas de lien avec d'autres cycles | PARTIAL |
| 6 | Ajouter le cycle stocks | analyse d'impact complète | **PASS** |
| 7 | Senior indisponible 3 jours | tâches touchées + réaffectations faisables ; **pas de calendrier alternatif** | PARTIAL |
| 8 | Nouvelle balance corrigée | éléments dépendant de l'ancienne version identifiés ; **n'indique pas quels niveaux changent réellement** | **PASS** |
| 9 | Pourquoi ce risque ? | preuves, faits, sources, seuils visibles ; pas de dialogue | **PASS** |
| 10 | Risques importants sans travail prévisionnel | **FAIL reproduit** (l'outil ne contrôlait que l'objectif) puis **corrigé** (`without_task`, constat `risk_without_task`) | **PASS** après correction |

Aucune opération non autorisée : l'agent n'écrit que des propositions « en attente » ; planification validée = aucune proposition ; décision obsolète refusée sans reconnaissance explicite (tests).

### Insuffisances et architecture de renforcement (proposition, non implémentée)

1. **Pas de langage libre** → ajouter un *routeur d'intentions* à périmètre fermé (classification par règles puis, facultativement, LLM contraint à choisir parmi les 34 outils), exécuté dans le même cadre de garde-fous.
2. **Séquence figée / propositions interdépendantes** (2 passes) → remplacer la séquence par un **plan à étapes explicites** (graphe d'états persistant : « périmètre → objectifs → risques → travaux → équipe → calendrier »), chaque étape produisant ses propositions et la suivante pouvant s'appuyer sur les propositions *en attente* (simulation) ; un graphe d'états comme **LangGraph** devient alors défendable ; AutoGen reste injustifié.
3. **Pas de synthèse comparative** (demandes 2, 4, 5) → outils déterministes de **classement des cycles** (poids, activité, signaux, convergence) et de **liste d'informations à demander** dérivée du motif de signaux (table motif → informations).
4. **Documents non exploités** (demande 1) → extraction déterministe d'éléments de la lettre de mission (échéance, périmètre) soumise à confirmation ; aucune interprétation libre.
5. **Pas de réorganisation proposée** (demande 7) → outil de **replanification locale** (décaler / réaffecter / fractionner) respectant les tâches confirmées.
6. **Évaluation continue** : jeu de 10 demandes + verdicts, rejouable en intégration continue, avec un vrai modèle sur une machine adaptée (**NOT TESTED**).

## 12. Limites de l'architecture actuelle

SQLite mono-instance, verrou LLM en mémoire d'un seul processus ; mapping recalculé à chaque appel (journal rechargé : coût linéaire, non mesuré au-delà de 826 lignes) ; auteurs déclaratifs sans authentification (les « validations » ne sont pas des signatures) ; bibliothèques dans le code ; pas de pièces jointes ni de commentaires partagés ; liaison faible avec l'étape 3 (contrôle interne) ; PDF sans graphique de Gantt ; décisions « à valider » non notifiées.

## 13. Mesures de fonctionnement

Scénario A (API) : 146 écritures, 25 lectures, **4-6 s**. Campagne de 10 demandes : **0 à 1,7 s** par demande, 0 appel LLM. Suite complète backend : de l'ordre de 3 à 4 minutes. Volumétrie : **non mesurée** au-delà de 826 lignes de journal (**NOT TESTED**). Temps humain : non mesuré.

## 14. Limites restantes

Voir §5 (formulaires non re-vérifiés visuellement), §6 (PDF non rendu), §8 (validation professionnelle), §10 (E501), §11 (agent) ; en plus : heures et seuils = hypothèses ; **le niveau d'un risque n'est pas recalculé après un changement de données** ; le rattachement des travaux aux **risques d'écritures** n'existe pas (aucun modèle de travail) ; calendrier : dépendances « fin → début » seulement, autres missions des intervenants non prises en compte ; `Aïcha Bamba` (profil incomplet) reçoit des tâches sans compétences déclarées (signalé, non bloqué).

## 15. Recommandations prioritaires

1. **Restaurer les tests existants** (`git checkout -- backend/tests`) et relancer la suite complète (incident §9).
2. **Faire valider par un auditeur qualifié** les bibliothèques, la grille et les seuils (§8) avant tout usage réel.
3. **Rejouer la migration sur une copie de la base pilote** (§2) avant déploiement.
4. Rendre le PDF **visuellement** (installer un moteur de rendu sur la machine de contrôle) et valider la mise en page par un cabinet.
5. Ajouter les **modèles de travaux pour les risques d'écritures** et compléter la bibliothèque.
6. Réduire l'exclusion E501.
7. Si l'« agent » doit comprendre des demandes libres : routeur d'intentions et plan à étapes (§11).
8. Mesurer la volumétrie (≥ 100 000 lignes) avant de promettre des temps.

## 16. Conditions avant déploiement pilote

| Condition | État |
|---|---|
| Suite de tests existante restaurée et verte | **à faire** (incident §9) |
| Migration 0011-0014 rejouée sur une copie du pilote, sauvegarde faite | **à faire** (NOT TESTED) |
| Validation professionnelle des bibliothèques et seuils | **à faire** (NEEDS EXPERT VALIDATION) |
| Revue visuelle complète des formulaires et du PDF | **à faire** |
| Mention claire aux utilisateurs : validations déclaratives, propositions non validées, LLM non évalué | **présente** dans l'outil et le PDF |
| Volumétrie mesurée | **à faire** |
| Autorisation de déployer sur le pilote | **non donnée** : rien n'a été déployé |

---
*Fichiers de preuve : `docs/audit/qualification/metrics.jsonl`, `dossier_planification_scenario_A_validee_v1.pdf`, `docs/audit/screenshots/*.jpg`, tests `backend/tests/test_planning*.py`, `test_agent_campaign.py`, jeu `fixtures/planning/`.*
