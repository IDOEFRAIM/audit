# Questionnaire de contrôle interne (LOT B) — guide utilisateur et règles métier

Espace : **Planification & Risques › Évaluation du contrôle interne › Questionnaire (QCI)** (`/audit/evaluation-controle`).
Le questionnaire aide l'auditeur à **documenter ce qu'il sait déjà** (étape II), à **repérer ce qui manque ou se contredit**, à **relier** ses réponses aux risques et aux contrôles consolidés (LOT A) et à **préparer** les travaux futurs. Il ne conclut sur rien.

## 1. Ce que le questionnaire n'est pas
- Une réponse **« Oui » ne démontre ni la conception, ni la mise en œuvre, ni l'efficacité** d'un contrôle, et ne **valide jamais** un contrôle consolidé.
- Une réponse **« Non » ne crée jamais de faiblesse** confirmée.
- Une **information absente n'est jamais « Non »** : elle reste « Non renseigné » (éventuellement « informations insuffisantes » ou « investigation en cours »).
- **Aucun score** : l'avancement mesure la complétude documentaire. Un questionnaire rempli à 100 % ne dit rien de l'efficacité du contrôle interne.
- Les formulations « **proposées par FinPilot** » viennent des 63 thèmes du document métier mais **ne le reproduisent pas** (ses formulations n'ont pas été fournies) ; elles ne sont pas validées professionnellement et ne sont pas les règles de l'entité auditée. Les cinq questions générales illustratives du document restent manquantes.

## 2. Démarrer
1. **Instancier** le questionnaire : crée les 63 questions de la bibliothèque (version `qci-0.1`) dans la mission. Opération idempotente. Une question d'un cycle **exclu de la planification** est créée « exclue » (décision du plan, rouvrable) ; aucune exclusion n'est déduite d'une information absente. La question G6 reprend le référentiel comptable réel de la mission.
2. **Adapter le périmètre** : retenir ou exclure une question (exclusion : justification obligatoire), ajouter une question **personnalisée** (code `X-001`…), une **question complémentaire** rattachée à une question (code `B8.1`), rattacher une question à **plusieurs cycles** (question transversale, une seule saisie) ou à des processus.

## 3. Répondre à une question
Ouvrir une question (tableau ou bouton « Ouvrir ») : le panneau « Informations de l'étape II » présente **déjà saisis** : ce qui est **prévu** (procédures, activités cartographiées, règles), **déclaré** (entretiens, délégations), **observé**, **documenté**, **corroboré**, **contradictoire**, **inconnu** — avec leurs limites. Les éléments non étiquetés sur le thème mais origines d'un contrôle consolidé relié au thème sont présentés avec leur voie d'accès. Rien n'est ressaisi.

La réponse est **de l'auditeur** :
| Champ | Règle |
|---|---|
| Réponse | Oui, Non, Non applicable, Non renseigné |
| État | Investigation en cours / Informations insuffisantes — **sans** valeur de réponse négative |
| Fondement | Déclaratif, Documenté, Observé, Corroboré (« issu d'un test conclu » : réservé aux futurs lots, refusé) |
| Non applicable | justification obligatoire |
| Déclaratif | identifier la déclaration : entretien, preuve ou déclarant |
| Documenté | référencer une preuve ou une procédure |
| Observé | référencer l'observation ou l'activité observée |
| Corroboré | au moins deux sources pertinentes de natures différentes |
| Oui / Non | un fondement est obligatoire ; « Non renseigné » n'en a pas |
Elle comporte aussi : observations, justification, sources (cases « Utiliser comme source »), preuves, **contrôles consolidés concernés (plusieurs possibles)**, risques, objectifs de contrôle, contradictions à garder visibles, informations manquantes, « aucun contrôle identifié » (situation **déclarée**, jamais déduite). Plusieurs questions peuvent concerner le même contrôle ; aucun contrôle n'est créé automatiquement.
Les fondements ne forment **pas** une échelle de fiabilité : une réponse observée n'est pas « plus corroborée » qu'une réponse déclarative.

## 4. Sources modifiées et reconfirmation
Chaque source utilisée mémorise sa **version** et son **empreinte**. Si la source change (déclaration, observation, procédure, règle, activité, système, contrôle consolidé, preuve) l'écran signale **précisément** la source, l'ancien et le nouveau texte. **Rien n'est mis à jour silencieusement** : la réponse est « à revoir ». L'auditeur peut :
- **reconfirmer** (justification de 10 caractères au moins) lorsque le changement ne remet pas en cause la réponse : références actualisées, ancien état conservé dans l'historique, nouvelle revue requise ;
- **modifier la réponse** (obligatoire si la source est supprimée).
Un simple **déplacement graphique** d'une activité de cartographie n'invalide rien. Une **nouvelle version de la bibliothèque** n'est jamais appliquée d'office : l'adoption est explicite, l'ancien texte est conservé, la réponse doit être reconfirmée.

## 5. Investigations complémentaires
Depuis une question : demande documentaire, question complémentaire, demande d'entretien, observation à réaliser, actualisation de l'étape II, point à approfondir, contrôle candidat, besoin de test, d'examen de la séparation des tâches, des autorisations, d'appréciation informatique. Les besoins déjà couverts par l'étape II (demande documentaire, observation, actualisation, point à approfondir) **créent l'élément de suivi existant** ; les autres sont des enregistrements de **préparation** : aucun test ni examen n'est réalisé (lots C, D, E). Le lien avec la question, la réponse et les sources est conservé.

## 6. Revue
Réponse : Brouillon → En revue → Revu ; **À revoir après modification** dès qu'elle change après revue ou qu'une source a changé. Revue du **questionnaire** : même logique, avec réserves documentables ; refusée tant qu'une réponse dont une source a changé n'est pas reconfirmée. **La revue du questionnaire n'est pas la validation du contrôle interne** et une réserve acceptée ne rend jamais une réponse insuffisamment étayée « positive ». Auteurs et revues sont déclaratifs.

## 7. Tableau de bord, vues et exports
- Indicateurs : questions applicables / renseignées / non applicables, réponses par fondement, contradictions ouvertes, informations manquantes, sources modifiées, réponses à revoir, investigations, réponses non reliées à un risque ou un contrôle ; avancement global, par cycle et par domaine.
- Tableau : N° | Question | Oui | Non | N-A | Non renseigné | Observations | Risques | Contrôles | Fondement | Revue ; filtres domaine, cycle (dont transversal), périmètre, réponse, fondement, alertes ; navigation question précédente / suivante.
- Exports **PDF** et **Excel** (global, par cycle, par domaine, par processus) : mission, périmètre, bibliothèque et versions, origine des formulations (les formulations FinPilot sont identifiables), réponses et fondements, observations, risques et contrôles, sources, contradictions, informations manquantes, demandes, historique, état de revue, limites. Aucune affirmation de conformité normative.

## 8. Préparation du LOT C
L'onglet « Préparation des tests (LOT C) » liste les contrôles consolidés reliés à des réponses, avec risques, objectifs, questions et réponses sources, contradictions, fréquence et responsable connus ou inconnus, justificatifs attendus, période, informations complémentaires nécessaires et justification. L'auditeur **retient** ou **écarte** (motif). **Aucun test, aucune taille d'échantillon, aucune conclusion** n'est produit.
