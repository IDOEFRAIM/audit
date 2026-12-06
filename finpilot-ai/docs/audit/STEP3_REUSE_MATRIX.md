# Étape III — Matrice de réutilisation des données de l'étape II et continuité méthodologique

Démonstration à partir des deux dossiers fictifs : **D1** « Sahel Négoce Distribution » (commerce), **D2** « Atelier Industriel du Fleuve » (industrie). Les chiffres viennent de `step3/coverage` (06/12/2026).

## 1. Matrice de réutilisation (donnée de l'étape II → usage à l'étape III)
| Donnée de l'étape II (modèle · champ) | Sous-étape(s) | Usage | À ne pas ressaisir | Complément à collecter |
|---|---|---|---|---|
| Risque retenu / proposé (`plan_risk`, `kn_risk_link.sources/controls/process_ids`) | 1, 2 | point de départ des objectifs de contrôle ; priorisation des tests | titre, cycle, assertions, provenance | objectif de contrôle, niveau lié au contrôle (justifié) |
| Procédures et étapes (`kn_procedure.steps[].control`, `rules`, `version`) | 1, 2, 4 | contrôle **prévu** ; règle formalisée ; version source | étapes, contrôles prévus, règles | fréquence, preuve attendue, population |
| Entretiens (`questions[].structured.controls_declared`, réponses) | 1, 2 | contrôle **déclaré**, base « déclarative » du QCI | déclarations, répondant | confirmation par pièce |
| Observations (`controls_observed`, `comparison`, `*_practice`) | 2, 1 | pratique **observée** ; écart procédure/pratique | observations, limites | extension à l'exercice par test |
| Cartographies (`kn_process.nodes[]` : acteur, nature, documents, systèmes, sources) | 1, 2, 3, 5 | activités, responsabilités, enchaînement, systèmes par activité | graphe, couloirs, liens | activités non confirmées (modèle) |
| Matrice des responsabilités (`responsibilities/matrix`) | 3 | cumuls potentiels (personne × nature × cycle) | qui fait quoi, partage, temporaire | règles d'incompatibilité, droits effectifs |
| Règles internes (`rules` : autorité, périmètre, seuil+devise, validité, version) | 4, 2 | autorisation attendue | règle sourcée | montants/dates des opérations |
| Délégations (`delegations`) | 4, 3 | autorité compétente à une date | périmètre, validité, base, source | pièce justificative |
| Systèmes (`kn_system`) et contrôles SI identifiés | 5, 2 | périmètre ITGC ; dépendance des contrôles automatiques | fonction, responsables, interfaces, profils | paramétrages, accès, changements, sauvegardes |
| Preuves (`kn_evidence` + `Document`) | toutes | justification d'une conclusion | métadonnées, liens | pièces de test |
| Contradictions et points (`kn_item`) | 1, 2 | thèmes à approfondir, tests ciblés | déclarations conflictuelles | arbitrage par preuve |
| Thèmes QCI (`qci-contract`) | 1 | trame des réponses | état, éléments liés | réponses motivées |
| Revue et empreintes (`kn_dossier`, `reference-check`) | transversal | détection « source modifiée » | version/empreinte | actualisation demandée |

## 2. Chaîne de continuité — exemples réels et ruptures
Notation : ✔ donnée disponible · ◐ disponible mais insuffisante · ✘ rupture.

| # | Lien demandé | Exemple D1 / D2 | État | Rupture ou précaution |
|---|---|---|---|---|
| 1 | **Risque → objectif de contrôle** | D1 : « Règlement de marchandises non réceptionnées » (retenu, modéré) → objectif attendu « tout paiement fournisseur correspond à une réception constatée » | ✘ | aucun objet « objectif de contrôle » ; le risque porte seulement `assertions`/`objective_ids` (objectifs d'audit) |
| 2 | **Procédure → contrôle prévu** | D1 : manuel d'achat v2, étape « Traitement de la facture » : *triple rapprochement avant paiement* ; D2 : P-07 « sortie uniquement sur OF » | ◐ | le contrôle n'est qu'une chaîne dans `steps[].control` : pas d'identité stable ni de fréquence ni de preuve attendue |
| 3 | **Entretien → contrôle déclaré** | D1 : responsable achats : « rapprochement facture/BC/BR avant paiement » ; comptable : « facture/BC seulement » | ◐ | deux formulations d'un même contrôle ; la contradiction est conservée mais le rapprochement des deux en **un** contrôle n'existe pas |
| 4 | **Observation → pratique observée** | D1 : facture F-2024-0912 sans bon de réception (divergence) ; D2 : 2 sorties sans OF sur 30 | ◐ | une observation ponctuelle ne prouve ni l'inefficacité ni l'efficacité ; la limite est écrite mais aucun objet n'en tire un **test** |
| 5 | **Cartographie → activité et responsabilité** | D2 : « Sortie de matières » (magasinier, nature conservation, GPAO, procédure P-07) | ✔ | 19/26 lignes de D1 sont des activités « de modèle » non confirmées (information manquante légitime) |
| 6 | **Matrice des responsabilités → incompatibilité potentielle** | D2 : Moussa Kane = responsable stocks + magasinier → natures conservation + enregistrement + contrôle (inventaire tournant) | ◐ | aucune règle d'incompatibilité ni chaîne d'activités : on ne sait pas quels couples sont « potentiels » |
| 7 | **Règle interne → autorisation attendue** | D2 : plafond du responsable achats 2 000 000 XOF, validation DI puis DG au-delà | ◐ | seuil en **texte** ; opération en texte ; pas de lien à une transaction testable |
| 8 | **Délégation → autorité compétente** | D2 : DAF → contrôleur de gestion du 01/03 au 31/03/2025 (paiements) ; DG → DI (permanente, sans source) | ◐ | pas de résolution « qui pouvait autoriser le jj/mm » ; une délégation sans source est signalée mais non traitée |
| 9 | **Système → contrôle informatique identifié** | D2 : GPAO « blocage d'une sortie supérieure au stock » (automatique, déclaré) ; journalisation manquante, sauvegardes déclarées inconnues | ◐ | le contrôle SI n'est pas relié à l'activité qu'il protège ; pas de dépendance contrôle automatique → ITGC |
| 10 | **Preuve → justification d'une conclusion** | D1 : preuves liées aux observations/entretiens | ✘ | aucune conclusion n'existe encore ; `AuditControl` historique n'a pas de preuve ; `AuditReview` ne vise que les feuilles de travail |

**Ruptures prioritaires** (à traiter par les objets transversaux) : R1 pas d'objectif de contrôle ; R2 contrôle non consolidé (quatre textes) ; R3 pas de règle d'incompatibilité ni de chaîne d'activités ; R4 seuils/opérations non numériques ; R5 délégation non résolue en autorité datée ; R6 pas de lien contrôle ↔ système ; R7 preuve non rattachée à une conclusion ; R8 le registre latent `AuditControl.risk` (texte) hors du registre unique.

## 3. Règles de prudence (à imposer par le logiciel, pas seulement par la méthode)
- Une réponse « Oui » au questionnaire reste **déclarative** tant qu'aucune pièce ni test ne la corrobore : elle ne crée pas de contrôle « existant et efficace ».
- Un contrôle **observé ponctuellement** reste « observé » ; son efficacité sur l'exercice n'est établie que par un test dont la couverture de période est mesurée.
- Un **risque potentiel** n'est pas une faiblesse : une faiblesse exige un constat (condition, critère, preuves) décidé par l'auditeur.
- Une **information inconnue** n'est jamais une réponse négative ; elle est une lacune à collecter ou à accepter par décision documentée.
- Le niveau de risque lié au contrôle (`plan_risk.control_level`) n'est **jamais** déduit automatiquement.
