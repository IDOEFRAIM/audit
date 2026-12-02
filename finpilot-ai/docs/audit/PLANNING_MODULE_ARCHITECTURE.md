# Module de planification de mission (étape 1) — architecture

**Statut : implémenté et vérifié techniquement sur des données fictives (tests automatisés). Aucun auditeur ni expert-comptable ne l'a validé** : les bibliothèques (cycles, objectifs, travaux, grille de risque) sont des choix de conception de FinPilot, pas des exigences normatives. Aucune conformité ISA ou SYSCOHADA n'est affirmée. Rien n'est commité.

## 1. Ce qui existait, ce qui est réutilisé
| Existant | Réutilisation |
|---|---|
| `AuditEngagement` (mission) | **est** le dossier de mission : le nouveau module s'y rattache (`engagement_id`), aucune entité parallèle |
| Seuils de signification (`audit/planning.py`, `work.set_planning`, `work.benchmarks`) | le sous-module « seuil » appelle ce moteur (Decimal) : pas de second calcul |
| Feuilles maîtresses (`work.lead_schedule`), journal (`service.load_lines`), tests d'écritures (`audit/engine.py`), anomalies d'import | analyse financière préliminaire |
| Versions de données (`DataVersion`), imports (`ImportBatch`) | rattachement des analyses, propositions et documents à la version utilisée ; détection d'obsolescence |
| Client LLM (`ai/client.py`, `get_llm_client`), garde-fous de validation | reformulation facultative des justifications |
| Moteur PDF (`reports/pdf.py`, `reports/draft.py`) | dossier de planification |
| Contrôle interne (`AuditControl`) | un risque lié au contrôle n'est « non provisoire » que si un contrôle a été apprécié |

L'écran « Planification & Seuils » existant est conservé. Le nouvel écran est **« Dossier de planification »** (`/audit/plan`, panier 2). La route backend est `…/audits/{id}/plan` (la route `…/planning` des seuils existe déjà).

## 2. Données (migration `0014`, additive, `downgrade` testé)
`plan_header` (1 par mission : nature, objectif général, échéance, profil de l'entité, paramètres du calendrier, statut métier, version) · `plan_cycle` · `plan_document` · `plan_objective` · `plan_risk` · `plan_auditor` (profil réutilisable, **pas un compte**) · `plan_member` · `plan_task` · `plan_proposal` · `plan_version` (instantanés) · `plan_event` (piste de modification, ajout seul).
Tables dans `persistence/planning_models.py`. Montants et heures en `Decimal` (stockage texte). Suppression toujours logique ou par statut.

**Isolation des missions** : chaque ligne porte `engagement_id` ; les services refusent tout lien (objectif, risque, dépendance, document, membre) vers une autre mission (`common.ids_in_mission`, `get_row`), et la validation globale rescanne ces liens. Les profils d'auditeurs sont partagés entre missions (par construction) ; les affectations, non.

## 3. Modules (`backend/app/planning/`)
| Fichier | Rôle |
|---|---|
| `library.py` | cycles (14), assertions (9), objectifs types par cycle, travaux types, rôles, niveaux. **Note de bibliothèque non normative** |
| `common.py` | dossier de planification, piste d'événements, règles d'édition (`ensure_editable`) |
| `scope.py` | **Module 1** : entité (champs indispensables / recommandés / facultatifs), nature (seul l'audit financier externe est « pris en charge »), cycles avec statut/justification, rattachement des comptes par préfixes (déterministe), poids et importance financière, incohérences, documents de référence |
| `objectives.py` | **Module 2** : génération idempotente depuis la bibliothèque (cycles inclus seulement), création manuelle, validation/rejet, couverture déterministe, matrice cycles–assertions |
| `risks.py` | **Module 3** : analyse préliminaire, seuil, registre et matrice des risques, propositions déterministes |
| `scheduler.py` | **Module 4** (moteur pur) : jours travaillés, charge, dépendances, circularité, conflits, faisabilité, proposition de dates |
| `tasks.py` | travaux prévisionnels, génération du programme, contrôle et application de dates |
| `team.py` | **Module 5** : profils, membres, contrôle d'affectation, tableau de charge, proposition d'allocation |
| `impact.py` | analyses d'impact (cycle ajouté, risque rehaussé, indisponibilité, nouvelle version de données) |
| `validation.py` | validation globale (erreur bloquante / avertissement / information) |
| `lifecycle.py` | revue, validation + instantané, révision, synthèse |
| `agent.py` | registre d'outils typés, orchestrateur, propositions, décisions |
| `pdf.py` | dossier PDF (20 sections) |

Chaîne de cohérence : **périmètre → objectifs → risques → travaux → calendrier → affectations**, par identifiants (`objective_ids`, `risk_ids`, `cycle_keys`, `depends_on`). Les liens inverses sont contrôlés (objectif sans travail, risque sans objectif, tâche sans raison d'être : aucune tâche générique n'est générée sans objectif ou risque déclencheur).

## 4. Garanties déterministes
- **Aucun montant produit par un LLM.** Tous les chiffres viennent des moteurs (Decimal) ; un LLM éventuel ne reformule que du texte.
- **Donnée manquante ≠ zéro.** Pas de balance N-1 → aucune variation calculée, motif affiché (`unavailable`). Pas de repère → calcul du seuil bloqué avec explication. Une absence de compte n'autorise pas « non applicable ».
- **Signal ≠ preuve ≠ fraude.** Chaque risque sépare *fait observé* (chiffres du moteur), *signal détecté*, *hypothèse à investiguer* (toujours « non démontrée ») et *évaluation professionnelle validée*. Origines : saisie manuelle, règle comptable, analyse déterministe, document, rapport précédent, proposition IA.
- **Risque d'audit** : `RA = RI × RC × RND` n'est qu'une relation conceptuelle ; niveaux qualitatifs seulement (Non évalué / Faible / Modéré / Élevé), aucun pourcentage. Le risque lié au contrôle reste « Non évalué » (« évaluation provisoire ») tant que l'auditeur ne l'a pas évalué **avec justification** ; il n'est jamais déduit d'une balance. La cible de non-détection est une **suggestion** d'une grille explicite (`risks.DETECTION_GRID`), modifiable, que l'auditeur fixe. La qualification « significatif » exige un jugement documenté.
- **Calendrier** : la journée de travail est un paramètre (pas de 8 h présumées) ; durée calendaire et charge distinguées ; calendrier impossible → explication et non planning irréalisable ; les tâches confirmées ne sont jamais déplacées sans confirmation explicite.
- **Équipe** : contraintes obligatoires (membre de la mission, indisponibilité, conflit d'intérêts bloquant, surcharge simulée) séparées des préférences (compétences, expérience, charge). Compétences non renseignées : signalées, jamais inventées. Réviseur ≠ responsable ; responsable ≠ contributeur.

## 5. Cycle de vie et versionnement
Statuts : Brouillon → En préparation → À compléter → En revue → À corriger → Validée → À réviser. Le statut métier est distinct de la complétude de chaque module (critères listés, jamais présentée comme une garantie de qualité).
- **Soumettre à la revue** exécute la validation globale. **Valider** exige l'état « en revue » et **zéro erreur bloquante**, fige un **instantané** (`plan_version`, avec la version de données) et incrémente la version.
- Planification validée : toute modification est refusée (409). **Ouvrir une révision** exige une justification (≥ 10 caractères) ; la validation suivante crée la version n+1 avec cette justification ; l'ancien instantané n'est jamais modifié.
- **Traçabilité** : chaque modification importante écrit un `plan_event` (entité, ancienne/nouvelle valeur, origine user/rule/agent/system, auteur, justification, version, éléments impactés).
- **Auteurs et validations sont déclaratifs** : l'application locale n'authentifie pas ; une validation n'est pas une signature.

## 6. Agent de planification
**Décision d'architecture : ni LangGraph ni AutoGen.** Le flux est séquentiel, borné, sans collaboration entre LLM. L'état persistant et la reprise sont obtenus par les tables `plan_proposal`/`plan_event`, sans nouvelle dépendance. Introduire LangGraph se justifierait si des flux conditionnels longs, parallèles ou asynchrones apparaissent ; AutoGen seulement si plusieurs agents spécialisés devaient réellement dialoguer. Sur CPU, chaque appel LLM coûte plusieurs minutes (voir `docs/llm.md`).

- **Registre fermé de 34 outils** (`agent.REGISTRY`), contrat unique `ToolResult` (statut ok/partial/blocked/error, données, sources, hypothèses, manques, avertissements, erreurs, métadonnées dont durée et version de données). Une exception devient une erreur typée, jamais un résultat. Appel direct en lecture : `POST …/plan/agent/tools/{nom}`.
- **Orchestration** (`agent.run`) : contexte → manques → outils → propositions → contrôle déterministe → présentation. Limites : 14 étapes, 30 s par défaut. Résultat partiel avec les raisons si une étape échoue. Une relance ne recrée pas les propositions identiques déjà en attente (reprise). Planification validée : aucune proposition.
- **Propositions** (`plan_proposal`) : cycles, objectifs, risques, travaux, affectations, dates, impacts ; chacune porte sources, hypothèses, version de données et de planification. Le contrôle écarte une proposition sans source, vide, ou dont la justification contient un nombre absent des données calculées.
- **Décisions** : accepter, modifier, rejeter (motif), demander une justification, demander une nouvelle analyse. Une proposition dont les données ont changé est **obsolète** : refusée (409) sauf reconnaissance explicite. L'application passe par les services métier (leurs règles s'appliquent).
- **LLM facultatif** (`use_llm`) : reformule la justification ; sortie rejetée si elle contient un nombre non fourni ; panne ou rejet → justification déterministe. Les données (libellés, documents) sont placées dans un bloc `<donnees>` du message utilisateur, nettoyées et tronquées, **jamais** dans l'instruction système ; aucune définition d'outil n'est envoyée au modèle ; hôte local par défaut.

## 7. Validation globale (`validation.validate_planning`)
Erreurs bloquantes : aucun périmètre ; cycle inclus sans objectif ; exclusion sans justification ou **exclusion significative non validée** ; compte significatif non rattaché ; seuil non documenté ; risque validé sans évaluation justifiée ; risque significatif sans réponse ; travail important sans responsable ; dépendance circulaire ; indisponibilité ou surcharge ; tâche après l'échéance ; dates incohérentes ; lien inter-missions.
Avertissements : entité incomplète, nature non prise en charge, risque sans objectif, évaluation non validée, analyse ou risque établis sur une ancienne version, revue absente, tâche sans responsable, document obsolète, proposition obsolète, décisions en attente. Informations : risque lié au contrôle non évalué, analyse non réalisée.

## 8. API (préfixe `/api`)
`GET /planning/library` · `GET|POST|PATCH /planning/auditors` (profils globaux) · sous `/organizations/{org}/audits/{id}/plan` : `` (synthèse), `scope`, `header`, `entity`, `cycles` (+ `seed`, `{k}`, `{k}/validate-exclusion`, `{k}/impact`), `mapping`, `documents` (+ `auto`), `objectives` (+ `generate`, `{id}/decision`), `analysis` (+ `run`), `materiality` (+ `specific`), `risks` (+ `{id}/decision|significant|impact`), `tasks` (+ `generate`, `{id}/assign`), `schedule/check|propose|apply`, `team`, `workload`, `allocation`, `impact/unavailability|data`, `agent/run`, `agent/tools/{nom}`, `proposals` (+ `{id}/decision`), `validation`, `submit-review`, `request-corrections`, `validate`, `revise`, `versions`, `events`, `report.pdf`.

## 9. Sécurité et robustesse
Entrées validées côté serveur (Pydantic `extra=forbid`, bornes, énumérations) ; fichiers importés via les mécanismes existants ; transactions par opération ; erreurs structurées ; aucune donnée comptable dans les journaux applicatifs ; PDF ne contenant que du texte nettoyé (`_clean`) ; `pdf.safe_cell` neutralise l'injection de formules pour tout futur export tableur ; contenu des documents traité comme non fiable. Dossier client archivé ou mission clôturée : écriture refusée.

## 10. Multi-utilisateur : faisabilité (non implémenté)
Le besoin 1 (le chef de mission organise et attribue pour plusieurs auditeurs) est implémenté. Le besoin 2 (plusieurs personnes connectées) **n'existe pas** : aucune authentification applicative ; le serveur déployé n'a qu'un mot de passe nginx partagé. Les modèles sont prêts à l'accueillir (auteur sur chaque événement, `plan_auditor` distinct d'un compte, `engagement_id` partout, révision optimiste possible), mais il faudrait : comptes et sessions, liaison compte ↔ `plan_auditor`, permissions par rôle et par affectation, contrôle de concurrence (SQLite mono-instance aujourd'hui) et une piste d'audit non modifiable. Ce n'est pas simulé.

## 11. Limites actuelles
- Bibliothèques génériques (non validées) ; estimations d'heures = hypothèses (aucun historique) ; grille de risque et seuils de variation (20 %) de travail.
- Le rattachement des comptes ne couvre que les comptes de la balance N (à défaut du journal) ; pas d'auxiliaire, pas de multi-devises ; comparaison N/N-1 sur soldes de clôture nets par compte.
- Charge répartie à parts égales sur les jours travaillés ; autres missions des intervenants non prises en compte ; dépendances « fin → début » seulement.
- L'analyse d'impact est indicative et lue à la demande ; elle ne se déclenche pas toute seule sur un réimport (la validation signale l'obsolescence).
- Pas de pièces jointes ni de commentaires multi-utilisateurs ; pas d'export Word/Excel de la planification.
- Interface : Gantt simple (barres), pas de glisser-déposer ; revue visuelle limitée (voir le rapport de vérification).
- Étapes 2 à 7 de la démarche (prise de connaissance, contrôle interne…) : écrans existants non reliés au dossier de planification ; contrats préparés (identifiants de cycle, objectifs, risques, travaux) mais pas d'intégration.

## 12. Préparation des étapes futures
`plan_risk.control_level` s'appuiera sur `AuditControl` (étape 3) ; `plan_task.step` référence les 7 étapes ; `plan_objective`/`plan_risk` portent les identifiants que les tests d'audit (étape 4) pourront citer ; `plan_version` fournit l'instantané de référence du rapport (étape 6).

## 13. Évolutions issues de la qualification
Voir [PLANNING_QUALIFICATION_REPORT.md](PLANNING_QUALIFICATION_REPORT.md) (13 défauts reproduits et corrigés, évaluation de l'agent, limites). Comportements modifiés depuis les sections ci-dessus :
- **Variations** lues dans le sens naturel du solde ; contrôle du sens des soldes ; un risque **par cycle** (signaux convergents rattachés) ; tests non discriminants (> 30 % de la population) écartés des signaux.
- **Objectifs** : génération « adaptative » (tout pour les cycles importants, priorité maximale seulement pour les autres, au moins un par cycle ; `scope: "all"` pour tout) ; décision groupée `objectives/bulk-decision`.
- **Réglages du dossier** (`PUT …/plan/header`, `settings`) : `variation_threshold_pct` (défaut 20, non normatif), `variation_threshold_by_cycle`, `importance_weight_pct` (défaut 5, appliqué au poids des soldes **ou** à la part d'activité du journal). Les changements sont tracés.
- **Propositions** : celles dont l'effet est déjà obtenu expirent ; les éléments de risque écartés (cycle inclus) ne sont pas re-proposés ; une replanification ne déplace pas les tâches déjà datées (`include_dated=false`) ; `allocation/apply` applique l'allocation avec les contrôles unitaires.
- **Validation** : constats répétitifs regroupés (`count`, `items`), `risk_without_task`, tâches et risques d'un cycle exclu signalés, décisions en attente détaillées.
