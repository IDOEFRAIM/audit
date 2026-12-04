# Grille de revue pour un auditeur qualifié — planification (étape 1)

**Aucune validation professionnelle n'a eu lieu.** Ce document prépare la revue ; il ne revendique ni conformité ni validation. Chaque ligne se note : Conforme / À ajuster / Inadéquat, avec commentaire.

Nature de chaque élément : **N** = exigence normative (norme), **P** = pratique professionnelle courante, **L** = choix de conception du logiciel (hypothèse réglable, sans autorité normative).

## Références ISA — état de vérification
Vérifié (titres, source officielle IAASB/IFAC, manuel 2021 vol. 1, recherche du 2026-12-03) : ISA 300 « Planning an Audit of Financial Statements » ; ISA 315 (Revised 2019) « Identifying and Assessing the Risks of Material Misstatement » ; ISA 320 « Materiality in Planning and Performing an Audit » ; ISA 330 « The Auditor's Responses to Assessed Risks ». Sources : [manuel IAASB 2021 vol. 1](https://www.ifac.org/system/files/publications/files/IAASB-2021-Handbook-Volume-1.pdf), [manuel 2020 vol. 1](https://www.ifac.org/_flysystem/azure-private/publications/files/IAASB-2020-Handbook-Volume-1.pdf).
> **MISE À JOUR (2026-12-04, après téléchargement autorisé du manuel IAASB 2021 vol. 1)** : les paragraphes ISA 200, 210, 220, 240, 300, 315 (rév. 2019), 320 et 330 sont désormais **vérifiés dans le texte officiel** — voir `PLANNING_ISA_REFERENCES.md`, qui remplace le paragraphe « statut réel » ci-dessous (conservé pour l'historique).

**Vérification des paragraphes (état antérieur, remplacé)** — statut réel :
- **ISA 320** : recoupement partiel sur le texte **ISA (UK) 320** (variante britannique du FRC, PDF officiel, *pas* le texte IAASB) : §8 objectif (appliquer la notion de seuil de signification en planification et en exécution) ; §10 détermination du seuil de signification pour les états financiers pris dans leur ensemble lors de l'établissement de la stratégie d'audit ; §11 seuil de signification pour les travaux (performance materiality) ; §12 révision au fil de l'audit ; §13 abaissement du seuil pour des postes particuliers ; §14 documentation. Structure à confirmer sur le texte IAASB (variante UK ≠ texte IAASB).
- **ISA 300, 315 (rév. 2019), 330, 220 (rév.)** : paragraphes **NON VÉRIFIÉS**. Le manuel IAASB 2021 dépasse la limite de lecture (10 Mo) ; la page IAASB d'ISA 315 renvoie à une acceptation de conditions d'utilisation que je n'ai pas acceptée à la place de l'utilisateur ; les pages ISA 300/320/330 de l'IAASB ne sont pas joignables par les adresses essayées. Aucun numéro de paragraphe n'est donc affirmé pour ces normes dans ce document.
- **Dates d'application** : ISA 315 (rév. 2019) — audits d'états financiers pour les périodes ouvertes à compter du 15 décembre 2021 (source secondaire : communiqué IAASB et ICAEW ; à confirmer sur le texte). ISA (UK) 320 : édition « Revised June 2016, updated September 2025 » (FRC). Autres dates : non vérifiées.
- **À faire par l'utilisateur ou l'auditeur** : télécharger ISA 300, 315, 330, 220 sur le site de l'IAASB (acceptation des conditions) et valider les renvois ci-dessous ; pertinence pour SYSCOHADA/OHADA (non traitée par l'IAASB) à apprécier par l'auditeur.

Légende de la colonne « Nature » : **N** exigence normative (norme) · **P** pratique professionnelle · **L** choix logiciel · **H** hypothèse configurable · **J** jugement professionnel requis.

## Grille
| # | Élément à évaluer | Nature | Où le voir dans FinPilot | Question à l'auditeur |
|---|---|---|---|---|
| 1 | Mapping SYSCOHADA des comptes aux cycles (préfixes) | L | Périmètre › Rattachement ; `library.CYCLES` | Les préfixes reflètent-ils le plan comptable ? Comptes mal classés ? |
| 2 | Bibliothèque des 43 objectifs par cycle | L/P | Objectifs ; `OBJECTIVE_TEMPLATES` | Complète, pertinente, trop détaillée ? |
| 3 | Assertions retenues par cycle | N/P (ISA 315/330) | Matrice cycles–assertions | Assertions usuelles par cycle adéquates ? |
| 4 | Importance d'un cycle (poids ≥ 5 % OU activité du journal ≥ 5 %) | L | Périmètre ; réglage `importance_weight_pct` | Seuil et critère acceptables ? |
| 5 | Seuil de variation (20 %) et lecture en sens naturel | L | Risques › Analyse | Pertinent par cycle ? Seuils spécifiques utiles ? |
| 6 | Taxonomie des signaux (descriptif → anomalie potentielle) | L | Analyse préliminaire | Vocabulaire et niveaux adéquats ? |
| 7 | Facteurs de risque et catégories | P (ISA 315) | Risques | Facteurs manquants ? |
| 8 | Grilles qualitatives RI / RC / RND | P | Risques | Grille de détection suggérée acceptable ? (non configurable aujourd'hui) |
| 9 | Seuils de signification (repères, pourcentages, arrondis) | N/P (ISA 320) | Risques › Seuil | Repères et fourchettes ; traitement base nulle/négative/déficit |
| 10 | Modèles de travaux (assertions traitées par modèle) | L/P (ISA 330) | Matrice de traçabilité ; `CYCLE_TASKS` | Le modèle répond-il réellement à l'assertion ? Couvertures larges (≥ 4 assertions) à détailler |
| 11 | Modèles de réponse aux risques (12) | L/P | `RISK_TASKS` | Procédures, documents et livrables adéquats ? |
| 12 | Règles de couverture (partielle, non applicable, provisoire) | L | Traçabilité et couverture | Décisions justifiées suffisantes ? |
| 13 | Risque d'un cycle exclu (réintégrer / travail transversal / justifier) | L/P | Objectifs › Traçabilité | Traitement acceptable ? |
| 14 | Estimations horaires (hypothèses) | L | Calendrier | Heures réalistes par taille de mission ? |
| 15 | Part d'heures de revue (15 %) | L | Réglage `review_hours_ratio` | Taux adéquat ? |
| 16 | Affectations (compétences non renseignées jamais présumées) | L | Équipe | L'allocation place-t-elle un junior sur des travaux de connaissance/CI (observé en QA) ? |
| 17 | Supervision : réviseur ≠ exécutant, rôle de supervision, après la tâche | P (ISA 220) | Équipe › réviseurs | Règles suffisantes ? |
| 18 | Checklist documentaire par cycle | L/P | Périmètre › Checklist | Documents manquants / superflus ? |
| 19 | Dossier de planification (PDF, Excel, versions) | L/P (ISA 300) | Exports | Contenu et traçabilité suffisants pour la revue ? |
| 20 | Limites déclarées (auteurs déclaratifs, pas d'authentification) | L | Pied de page | Acceptable pour votre usage ? |
