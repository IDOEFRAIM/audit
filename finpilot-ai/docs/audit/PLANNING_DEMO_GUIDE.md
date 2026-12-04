# Guide de démonstration — planification FinPilot (planning-v1.0-rc1)

> **Environnement de démonstration : données entièrement fictives. FinPilot n'a pas d'authentification.** N'y importez **aucune donnée réelle ni confidentielle** ; n'exposez pas cet environnement publiquement. Les validations enregistrées sont **déclaratives**, pas des signatures authentifiées. Chaque environnement de test a sa propre base : ne jamais pointer la démonstration vers `backend/data` ni `backend/data-pilot`.

## 1. Ce qui est fourni
Trois dossiers fictifs dans `fixtures/demo/` (régénérables : `python demo/make_fixtures.py`), chacun avec : présentation de l'entreprise, balance N-1, balance N, journal, lettre de mission fictive (PDF), organisation, équipe disponible (`equipe.json`), contraintes temporelles, documents complémentaires, `PRISE_EN_MAIN.md`.
| Dossier | Entreprise (fictive) | Intérêt |
|---|---|---|
| **A_commerciale** | Sahel Négoce Distribution | Découvrir les cinq modules ; situations plantées (doublon, vente de fin d'exercice, rupture de numérotation, compte d'attente, banque créditrice) et situations normales (loyers ronds) |
| **B_industrielle** | Atelier Industriel du Fleuve | Cycles importants, stocks de matières, immobilisations, financement ; variations plantées |
| **C_revision** | Comptoir du Golfe | Mission **déjà planifiée et validée (v1)** à réviser : nouvelle balance et journal (`*_revise*`), indisponibilité de l'associé 13-24/01/2025, échéance ramenée au 31/01/2025 |

## 2. Lancer l'environnement de démonstration
Prérequis : le dépôt, l'environnement Python (`~/.venvs/finpilot`) et Node déjà installés (voir le README du dépôt).
1. **Backend de démonstration** (WSL) : `bash demo/run-demo.sh` → port **8021**, base séparée `backend/data-demo`, mode démonstration (`/api/health` affiche `demo_mode: true`, `release: planning-v1.0-rc1`).
2. **Frontend de démonstration** (PowerShell) : `powershell -File demo/run-demo-frontend.ps1` → http://localhost:3021 (bandeau jaune « ENVIRONNEMENT DE DÉMONSTRATION »).
3. **Données** : voir les deux parcours ci-dessous.
Le seeder **refuse** de s'exécuter sur un serveur qui n'est pas en mode démonstration.

## 3. Parcours 1 — Découverte rapide (mission préconfigurée, ~30 min)
`python demo/seed_demo.py --mode quick` (idempotent) crée trois entreprises « [DÉMO] … » :
- **A** planifiée de bout en bout et **validée (v1)** : explorer chaque onglet, la matrice de traçabilité, le dossier PDF et l'Excel, ouvrir une révision justifiée.
- **B** préconfigurée jusqu'aux **propositions de risques (à examiner)** et aux travaux : constituer l'équipe, affecter, planifier, examiner les risques (décisions groupées possibles), valider (éventuellement à titre préliminaire).
- **C** validée (v1) : exécuter la révision (voir `fixtures/demo/C_revision/PRISE_EN_MAIN.md` et §5).

## 4. Parcours 2 — Parcours complet (création et importation, ~2 h)
`python demo/seed_demo.py --mode empty` (n'écrit rien). Dans l'interface :
1. **Dossiers & Paramètres** → créer l'entreprise (référentiel SYSCOHADA). 2. **Imports** → importer, dans l'ordre : `balance_n1_2023.csv`, `balance_n_2024.csv`, `journal_2024.csv` (assistant 3 étapes ; les colonnes sont reconnues). 3. **Accueil de la mission** → créer la mission (exercice 2024, devise XOF, seuil provisoire 5 000 000, justification). 4. **Planification & Risques › Dossier de planification** : renseigner « Intervenant ».
5. Périmètre : charger les cycles, inclure ceux qui ont des comptes, corriger un rattachement (ex. 601000 → Stocks), générer la checklist, renseigner l'échéance (Synthèse › Paramètres de la planification).
6. Objectifs : proposer, valider, consulter la traçabilité. 7. Risques : analyse préliminaire, seuil de signification, propositions de l'assistant, évaluer / rejeter / évaluer provisoirement (groupé). 8. Calendrier : travaux, équipe (profils de `equipe.json`), affectations, calendrier, réviseurs. 9. Indisponibilité → replanification. 10. Validation globale → revue → validation → PDF / Excel → révision justifiée.
Parcours chronométré possible : relever temps et manipulations dans `PLANNING_EVALUATION_GRID.xlsx` (feuille « Mesures de productivité »).

## 5. Dossier C — scénario de révision
Ouvrir une révision justifiée (Synthèse) → importer `journal_2024_revise.csv` en **remplacement** du journal (Imports) → l'analyse est signalée **périmée** → relancer l'analyse et lire la **comparaison avant/après** → déclarer l'indisponibilité de l'associé (Équipe) et examiner la replanification → ramener l'échéance au 31/01/2025 (Paramètres) et proposer un calendrier (conflits expliqués, jamais « rendus faisables ») → abaisser le seuil de signification → revalider (v2, v1 intacte).

## 6. Sauvegarde, restauration, remise à zéro
- **Sauvegarde** : arrêter le serveur de démonstration, copier `backend/data-demo/` (fichier SQLite et `uploads`) avec horodatage. **Restauration** : arrêter, remplacer `backend/data-demo/` par la copie, relancer.
- **Remise à zéro** : arrêter le serveur ; `bash demo/reset-demo.sh` (supprime **uniquement** `backend/data-demo`) ; relancer `demo/run-demo.sh` puis `seed_demo.py --mode quick`.
- Procédure générale de migration : `PLANNING_MIGRATION_PROCEDURE.md`.

## 7. Limites connues (à communiquer à l'auditeur)
Pas d'authentification ; une mission = une devise (données d'une autre devise exclues, signalées, décision documentée requise) ; limite d'import 200 000 lignes ; heures, seuils (variation 20 %, importance 5 %, revue 15 %), niveaux minimaux d'expérience et grille RND = **hypothèses configurables non validées** ; références ISA vérifiées mais mise en correspondance à valider (`PLANNING_ISA_REFERENCES.md`) ; faux positifs attendus (écritures de clôture, montants ronds) ; aucun agent IA : tout est déterministe.
