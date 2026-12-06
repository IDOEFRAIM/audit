# Étape III — LOT B : questionnaire de contrôle interne — rapport d'implémentation et de qualification

Périmètre livré : **bibliothèque versionnée de 63 questions, instanciation contextualisée par mission, panneau de connaissances de l'étape II par nature, réponses avec fondement, historique et revue, détection des changements de source avec reconfirmation motivée, demandes complémentaires, tableau de bord de complétude, exports PDF / Excel, préparation du LOT C.**
Hors périmètre (non commencé) : tests de conformité, séparation des tâches, autorisations, ITGC, rapport des faiblesses (lots C à G). Le LOT C n'est **pas** engagé. Aucun LLM, aucun agent. Rien n'est poussé ni déployé ; **le LOT B n'est pas commité** (autorisation requise).

## 1. Clôture du LOT A (préalable)
Commit `66c4704` (« feat(audit): establish internal control registry and risk-control matrix »). Relevé exact avant commit : backend **500 réussis, 1 ignoré** ; frontend 98 ; migrations `upgrade head → downgrade 0019 → upgrade head` vérifiées. Vérifications navigateur : bandeau « Synchronisation en attente », bouton « Prendre en compte », conservation des anciennes versions, absence de validation implicite. **Défaut réel corrigé** : la prise en compte consignait l'entrée d'historique sans le texte précédent et laissait « validé » un contrôle dont une source avait changé (désormais : texte et version précédents conservés, contrôle rouvert). Détails : `STEP3_LOT_A_REPORT.md` §11. Exclus du commit : données de démonstration, `.claude/`, `qualification_runs.jsonl`, `qualification_*.json` régénérés par les tests.

## 2. Analyse préalable et extensions retenues
Relu : rapports et analyses des LOT A et étape III, référentiel des 63 thèmes (`app/knowledge/reference.py`), `qci-contract` (`graph.qci_contract`), modèles LOT A, mécanisme de provenance (`control/sources.py`), revue et versionnement, bibliothèque documentaire (`kn_evidence`), exports de l'étape II, composants frontend.
Extensions **strictement nécessaires** : (a) un instantané de mission des questions ; (b) la réponse avec historique ; (c) la demande complémentaire ; (d) la revue du questionnaire. **Réutilisés, non dupliqués** : `plan_risk`, `ic_control` / `ic_objective` (LOT A), `kn_*` (sources), `kn_evidence` (preuves), `kn_item` (demandes déjà couvertes par l'étape II, créées via le service existant), `plan_event` (journal), moteurs PDF (reportlab) et Excel (openpyxl), composants et hooks du LOT A. Aucun second registre de risques, de contrôles ou de preuves.

## 3. Modèles et migration `0021` (additive)
| Table | Rôle |
|---|---|
| `ic_qci_item` | **instantané de mission** d'une question : texte, description, instructions, preuves habituelles, assertions, cycles (plusieurs = transversale), processus, origine, `library_code` + `library_version`, `version` d'instantané, `text_history`, périmètre (proposée / retenue / exclue + motif + auteur) |
| `ic_qci_answer` | réponse unique par question : valeur, état, fondement, déclarant, observation, justification, `source_refs` (version, empreinte et texte lus), preuves, contrôles, risques, objectifs, contradictions, informations manquantes, « aucun contrôle identifié », revue, `history` |
| `ic_qci_followup` | demande complémentaire liée à la question, à l'instantané de réponse et aux sources ; lien optionnel vers l'élément de suivi `kn_item` |
| `ic_qci_dossier` | revue du questionnaire (statut, version, réserves, empreinte, historique) |
`downgrade` testé (suppression des quatre tables). Aucune table ni colonne existante modifiée.

## 4. Bibliothèque de questions (`control/qci_reference.py`)
63 questions fermées (une par thème : 6+10+8+8+8+7+6+5+5), versionnées (`_VERSIONS`, défaut 1), **marquées « proposée par FinPilot »**. Chaque question porte : code, domaine, thème source, intitulé, description, objectif de contrôle associé (proposition), cycles, assertions, instructions de l'auditeur, informations et preuves habituelles, questions complémentaires proposées, origine, version, statut « proposed ». La question B8 reprend exactement la formulation de l'exemple métier. Origines gérées : proposée FinPilot, fournie par un document métier (réservée : aucun document fourni), personnalisée par l'auditeur, adaptée (modification d'une formulation : ancien texte conservé).
**Versionnement** : l'instantané de mission garde le texte et la version exacts ; modifier la bibliothèque ne change **jamais** une question ni une réponse déjà enregistrées (testé avec une bibliothèque modifiée à chaud) ; `library_update_available` signale la nouvelle version ; `adopt-version` est explicite, conserve l'ancien texte et impose la reconfirmation.

## 5. Services, règles et API (`/control/qci/…`)
`control/qci.py` (instanciation, réponses, revue, demandes, tableau de bord, préparation du LOT C), `control/qci_sources.py` (résolution des sources, empreintes, panneau de connaissances), `control/qci_exports.py`, `api/control_qci.py`.
Règles appliquées et testées : voir `STEP3_LOT_B_USER_GUIDE.md` §1 et §3. Rappel des principales : aucune réponse déduite ; Non applicable motivé ; fondement déclaratif / documenté / observé / corroboré vérifié par les sources ; « test conclu » refusé ; absence d'information ≠ « Non » ; « Oui » ne valide aucun contrôle ; « Non » ne crée aucune faiblesse ; historique conservé à chaque modification ; liens limités à la mission ; listes blanches.
**Provenance** : chaque source utilisée mémorise `kind`, `id`, `ref`, `version`, libellé, texte et **empreinte** (réponse d'interview, observation, procédure, règle, activité de cartographie, preuve, système, délégation, responsabilité, contrôle consolidé, risque, point de suivi). Les empreintes **excluent la disposition graphique** (x, y, dimensions). États d'alerte : modifiée, supprimée ; la reconfirmation exige une justification et est refusée si une source est supprimée.
**Contextualisation** : questions des cycles exclus du plan créées « exclues » (décision explicite du plan) ; la question G6 reprend le référentiel comptable déclaré ; cycles signalés si le plan évolue après instanciation (`cycle_excluded_in_plan`, jamais appliqué silencieusement) ; panneau de connaissances par thème avec risques et contrôles suggérés (même thème ou même cycle).

## 6. Interface
Onglet **Questionnaire (QCI)** dans l'espace LOT A : instanciation, indicateurs, vue tabulaire demandée, filtres, détail avec panneau de connaissances, panneau risques et contrôles reliés, alertes de source et reconfirmation, historique, formulations antérieures, demandes complémentaires, revue, exports, préparation du LOT C. Guide : `STEP3_LOT_B_USER_GUIDE.md`.

## 7. Tests (relevés réels)
| Niveau | Résultat observé |
|---|---|
| Backend, suite complète (relevé de clôture) | **533 réussis, 1 ignoré** (500 avant LOT B + 1 test de clôture LOT A + 32 tests LOT B) |
| Frontend (vitest) | **110 réussis** (98 + 12 tests de composants QCI) |
| ruff (backend) | propre |
| mypy strict | propre |
| tsc / eslint (frontend) | propres |

Couverture des 30 exigences (backend `test_control_lot_b.py`, 32 tests) : instanciation contextualisée ; cycles inclus / exclus ; question transversale sans duplication ; questions personnalisées et complémentaires ; provenance des formulations ; versionnement de la bibliothèque et adoption explicite ; conservation de l'historique ; réutilisation de l'étape II (dont éléments non étiquetés remontés via un contrôle consolidé) ; association à plusieurs contrôles et risques ; Oui déclaratif sans validation de contrôle ; Non sans conclusion ; non-applicabilité motivée ; inconnu ≠ Non ; contradiction conservée ; réponse corroborée ; modification et suppression de source ; reconfirmation motivée ; déplacement graphique sans invalidation ; demandes complémentaires (objets existants réutilisés) ; propositions du LOT C sans test ; avancement ; absence de score ; revue et historique ; exports PDF et Excel (global, cycle, domaine, processus) ; isolation entre missions ; intégrité référentielle ; non-régression LOT A et étape II (suite complète). Frontend `control-qci.test.tsx` (12 tests de composants) : instanciation, tableau de bord, colonnes du tableau, filtres, panneau de connaissances, alertes et reconfirmation, enregistrement d'une réponse (fondement, sources, contradictions), demande complémentaire, préparation du LOT C, lecture seule.
Aucune assertion existante n'a été modifiée.

## 8. Qualification sur les deux dossiers fictifs
**[N]** navigateur (volet Navigateur, serveur de démonstration) · **[S]** parcours piloté par script (`demo/seed_step3_lot_b.py`) · **[API]** appels directs (résultats : `qualification/step3_lot_b/`).
**Sahel Négoce Distribution**
- [API] 63 questions instanciées (idempotent). 30 thèmes ont des informations de l'étape II ; 33 n'en ont aucune (résultat légitime : « inconnu », jamais « Non »).
- [N] **Exemple métier B8 (triple rapprochement)** : le panneau présente la procédure (v3) et l'activité cartographiée (prévu), les **trois déclarations** (dont celle du comptable à deux termes, contradictoire avec celle du responsable achats), l'**observation de la facture sans bon de réception** avec sa limite (« une seule facture observée »), la contradiction, le risque « Règlement de marchandises non réceptionnées » et le contrôle consolidé du LOT A. **Défaut trouvé et corrigé** : l'observation n'avait aucun thème à l'étape II, donc B8 ne la présentait pas ; elle est désormais remontée via le contrôle consolidé relié au thème, avec sa voie d'accès affichée.
- [S] Réponses saisies (exemples d'auditeur, non exhaustifs) : B8 « Non » fondée sur l'observation, justification (observation ponctuelle, à étendre par test), informations manquantes, demande documentaire ; B9 « Oui » déclaratif ; C4 « Oui » corroboré (déclaration + extrait de 20 factures) ; D6 « Non renseigné — informations insuffisantes » (état d'octobre absent). **59 questions restent non renseignées** (dont D6, signalée « informations insuffisantes »).
- [N] Réponse B10 saisie à la main dans l'interface : l'enregistrement a d'abord été **refusé** parce que la source cochée était une procédure (une réponse déclarative doit identifier la déclaration) — la règle est visible pour l'auditeur ; après sélection de l'entretien, l'enregistrement a réussi. **Persistance après rechargement** vérifiée (B8, B9, B10, C4 présentes). Préparation du LOT C : le contrôle de triple rapprochement est proposé avec fréquence inconnue, contradiction, informations manquantes, sans test ni échantillon.
- [API] Exports PDF et Excel (global, cycle, domaine) : contenus vérifiés (formulations « Proposée par FinPilot », réponses, fondements, sources, limites).
**Atelier Industriel du Fleuve**
- [API] 63 questions + 1 question personnalisée transversale (sorties de matières et paiements, cycles stocks et achats) ; 15 thèmes avec informations.
- [S] H1 « Oui » déclaratif avec **contradiction conservée** (deux sorties sans ordre de fabrication) reliée aux deux contrôles consolidés du LOT A (sortie sur OF, blocage GPAO) ; H3 « Oui » corroboré (déclaration + observation) ; H2 et A5 « investigation en cours » ; B9 « Oui » déclaratif (plafond et délégations) avec demande d'examen des autorisations ; A5 avec besoin d'examen de la séparation des tâches (cumul responsable des stocks / magasinier), enregistré comme **préparation** du LOT D.
- [N] Panneaux (connaissances, risques et contrôles reliés, demandes, historique) et tableau de bord vérifiés ; la question transversale n'existe qu'une fois.
Rien n'a été validé ; aucune efficacité n'a été affichée ni calculée ; les questionnaires n'ont pas été complétés artificiellement.

## 9. Matrice de préparation du LOT C
| Besoin du LOT C | Fourni par le LOT B / A | Source | Reste à faire (lot C) |
|---|---|---|---|
| Contrôle à tester | `ic_control` (identité, version) | LOT A | — |
| Risques et objectifs | liens du contrôle | LOT A | — |
| Questions et réponses sources | `lot-c-readiness.questions` | LOT B | — |
| Contradictions | réponses + étape II | LOT B | arbitrage par pièce |
| Fréquence, responsable, justificatifs attendus | champs du contrôle (ou « inconnu ») | LOT A | collecter si inconnus |
| Période | période de la mission | mission | découpage en intervalles (D8) |
| Informations complémentaires nécessaires | `missing` | LOT B | — |
| Décision de l'auditeur | `ic_qci_followup` « test_need » (retenir / écarter motivé) | LOT B | création du test (D9 : `AuditProcedure`) |
| Population, méthode, taille d'échantillon, attributs, exceptions | **non fournis volontairement** | — | lot C (D7) |

## 10. Limites restantes
1. Formulations **proposées**, non validées professionnellement ; pas de document métier fourni (D3, D17) ; cinq questions illustratives manquantes.
2. Une seule question par thème : certains thèmes appellent plusieurs questions fines (à ajouter par l'auditeur ou aux versions suivantes).
3. Le rapprochement entre thèmes de l'étape II et questions dépend de l'étiquetage de l'étape II ; les éléments non étiquetés sont remontés via un contrôle consolidé relié au thème **ou par une association assistée de l'auditeur** (table `ic_qci_theme_link`, étape II non modifiée, aucune classification automatique).
4. Pas de rôles ni d'authentification : auteurs et revues déclaratifs (D16).
5. La détection de changement est calculée à la lecture (pas de notification) ; l'écran signale les réponses concernées mais n'envoie rien.
6. ~~Contradictions non filtrées par cycle~~ **corrigé à la clôture** : le tableau de bord est filtrable par cycle et par domaine ; une contradiction de l'étape II sans cycle n'est jamais attribuée à un cycle (comptée à part et signalée).
7. L'export par processus repose sur le rattachement des questions aux processus (renseigné par l'auditeur) ; en l'absence de rattachement il est vide.
8. Les dates et l'ordre de revue ne sont pas contrôlés par des rôles (préparateur / réviseur distincts non imposés).
9. Les 63 thèmes sont rattachés à un seul cycle ; les questions transversales sont celles des domaines A et G et les questions personnalisées multi-cycles.

## 11. Recommandation
**GO CONDITIONNEL** pour le LOT C. Conditions : (1) faire valider par un professionnel les formulations, objectifs et instructions proposés avant tout usage réel (D17) ; (2) décider du traitement des rôles minimaux (D16) avant un usage professionnel ; (3) confirmer la politique d'étiquetage des thèmes à l'étape II (les informations non étiquetées sont moins visibles). Aucun point bloquant technique n'est connu : le registre des contrôles, la provenance, la revue et les préparations sont en place. **Le LOT C n'est pas engagé et attend une instruction explicite.**


## 12. Clôture du LOT B (ajouts avant commit)
- **Défaut de portée corrigé** : tableau de bord QCI filtrable (`?cycle=&domain=`) ; `contradictions` = celles des réponses du périmètre + celles de l'étape II dont le cycle est celui du filtre ; les contradictions sans cycle sont comptées à part (`step2_without_cycle`) et affichées comme telles.
- **Association assistée des thèmes** : `GET items/{id}/untagged` (éléments sans thème du même cycle, simple aide à la recherche), `POST items/{id}/theme-links`, `DELETE theme-links/{id}` ; l'élément associé apparaît dans le panneau de connaissances avec la mention « Associé au thème … par … (étape II non modifiée) ». Aucune classification automatique, aucune écriture dans l'étape II (testé : étiquettes et empreinte du dossier inchangées).
- Parcours de revue, reconfirmation, conservation des versions, cohérence des exports et propositions du LOT C : couverts par la suite (aucune nouvelle campagne de qualification lancée).
- Preuves de qualification (`qualification/step3_lot_b/`) : **non versionnées** (artefacts générés).
