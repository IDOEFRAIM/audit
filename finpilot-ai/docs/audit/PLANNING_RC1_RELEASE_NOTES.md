# Notes de version — planning-v1.0-rc1 (version candidate à l'évaluation professionnelle)

**Cette version n'est PAS prête pour la production.** Elle est destinée à l'évaluation par des auditeurs, sur un environnement de test, avec des données fictives.

## Identification
- Identifiant : **`planning-v1.0-rc1`** (exposé par `/api/health` : champ `release`).
- Base Git : `3eaf3d8` (« deploy again »). Les changements de cette candidate sont **dans l'arbre de travail, non committés** (aucun commit n'a été exécuté sans autorisation). L'identifiant de commit définitif sera à reporter ici après l'autorisation de commit ; tag proposé : `planning-v1.0-rc1`.
- Migrations : chaîne `0014 → 0015 → 0016` (voir `PLANNING_MIGRATION_PROCEDURE.md`).

## Contenu de la candidate (stabilisation, pas de nouvelle fonctionnalité)
- **Signaux** : niveaux observation descriptive / signal inhabituel / anomalie potentielle ; critères, limites et données justificatives affichés ; régularités (montants ronds récurrents, écritures de clôture usuelles) distinguées ; **une seule observation agrégée** pour les écritures de week-end sous le seuil de travail (pas de flot d'alertes) ; testé sur un jeu distinct de celui de conception.
- **Propositions de risques** : une proposition non examinée **bloque** la validation ; décisions groupées explicites (rejet motivé, évaluation provisoire documentée — jamais de validation groupée) ; **validation préliminaire** possible si les seules erreurs sont des propositions ouvertes, avec justification (≥ 30 caractères), consignée dans la version et visible dans le PDF (section « 10 bis » et mention « PRÉLIMINAIRE »).
- **Devises** : montants exclus séparés par devise, analyses non couvertes listées, **décision documentée obligatoire avant validation** (liée à l'état exact des données) ; mentionné dans l'analyse, la validation et le PDF. Aucune conversion.
- **Références ISA** vérifiées dans le manuel IAASB 2021 vol. 1 (`PLANNING_ISA_REFERENCES.md`) ; mise en correspondance à valider par un auditeur.
- **Démonstration** : mode isolé (`FINPILOT_DEMO_MODE`, bandeau permanent, seeder qui refuse un serveur non démo), trois dossiers fictifs (`fixtures/demo/`), remise à zéro, guide (`PLANNING_DEMO_GUIDE.md`).
- **Recette** : protocole complété, grille d'évaluation exportable vierge (`PLANNING_EVALUATION_GRID.xlsx`), registre des retours vierge (`PLANNING_FEEDBACK_REGISTER.md`).

## Vérifications finales (dernier passage)
| Contrôle | Résultat |
|---|---|
| Suite backend complète (`check.sh`) | **verte** |
| `ruff` | **vert** |
| `mypy` (122 fichiers) | **vert** |
| `tsc` / `eslint` | **verts** |
| `vitest` | **73 tests verts** |
| Migration (0013→head, 0016↔0015 avec données) | vert |
| Persistance, exports (PDF/Excel), révision/versions | verts (tests dédiés) |
| Planification critique (affectation, capacité, replanification, signaux, risques, devises, dossiers B/D/E, 4 dossiers de qualification) | verts |
| Seeder de démonstration | exécuté sur un serveur en mode démo ; **refus vérifié** sur un serveur non démo ; idempotence vérifiée |
Non refaits dans cette passe : rendu visuel PDF/Excel (validé à la phase précédente ; le PDF a depuis gagné la section « 10 bis », la mention préliminaire et la ligne « devises », vérifiées par test mais **non relues visuellement**), nouvelles mesures de performance (aucune modification des chemins coûteux ; les signaux ajoutent une relecture du journal pour le week-end : non mesurée).

## Limitations connues
Pas d'authentification ; une mission = une devise ; limite d'import 200 000 lignes ; capacité = indisponibilités déclarées seulement ; heures, seuils, niveaux minimaux d'expérience, grille RND = hypothèses non validées ; faux positifs attendus ; la clôture formelle de mission n'est pas testée ; Excel non ouvert dans Microsoft Excel ; jeux de qualification et de démonstration de petite taille ; **aucune validation professionnelle**.

## Instructions
Lancement, parcours, sauvegarde/restauration et remise à zéro : `PLANNING_DEMO_GUIDE.md`. Migration d'une base existante : `PLANNING_MIGRATION_PROCEDURE.md` (copie d'abord ; aucune action sur le pilote sans autorisation). Retours : `PLANNING_FEEDBACK_REGISTER.md`.

## Décision de clôture
Le développement fonctionnel de la planification est arrêté. Les prochaines évolutions seront décidées à partir des observations d'auditeurs (registre), pas d'hypothèses techniques. Aucune étape 2, aucun agent IA.
