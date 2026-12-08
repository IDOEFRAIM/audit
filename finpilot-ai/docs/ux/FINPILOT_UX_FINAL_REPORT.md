# FinPilot — rapport de généralisation UX/UI

**Verdict : la refonte n'est PAS techniquement terminée** au sens des critères de sortie (§36). Le cadre commun, la feuille de test, la matrice, le registre des contrôles, la validation (tableau de bord), les travaux à revoir et la provenance ont avancé et sont qualifiés ; la planification, la séparation des tâches, les autorisations, les contrôles informatiques, l'explorateur documentaire et le composant de revue ne le sont pas (voir `FINPILOT_UX_RESIDUAL_BACKLOG.md`). Rien n'est commité, poussé ni déployé. Aucun essai avec de vrais auditeurs.

## 1. Critères de sortie
| Critère | État |
|---|---|
| Navigation cohérente | Oui pour le menu et les étapes ; sous-navigations de l'étape III encore à deux niveaux d'onglets sur SoD, IT, validation |
| Design system commun | Partiel (deux formes de titre ; barres de filtres et revue non unifiées) |
| Vocabulaire professionnel | Amélioré : plus de JSON ni de clés techniques sur les tableaux de bord SoD, autorisations et IT ; références « LOT » retirées des textes visibles repérés. D'autres textes venant du serveur peuvent subsister |
| Espace de travail prioritaire | Oui sur QCI, registre, matrice ; feuille de test encore à 373 px |
| Tableaux exploitables | Partiel (en-têtes fixes ; pas de tri général) |
| Formulaires intuitifs | Partiel |
| Preuves facilement consultables | Oui (provenance, aperçu PDF) |
| Brouillons protégés | Partiel |
| Travaux de revue accessibles | Oui (« Travaux à revoir ») |
| Fonctionnalités existantes opérationnelles | Suites complètes vertes (voir matrice) |
| Parcours critiques réellement exécutés | Partiel : 8 parcours sur 20 exécutés (dont la feuille de test et la cartographie avec écritures réelles), 2 affichages seulement, 10 non exécutés |
| Suites complètes | Backend 767/1 ignoré ; frontend 175/175 (instabilité de délai en configuration par défaut) |
| Limites documentées | Oui |

## 2. Ce qui a été fait
**Cadre** : titre de page sur une ligne ; navigation de l'évaluation compacte et non collante ; modes *Standard / Grand espace / Concentration* ; menu repliable ; recherche dans la mission ; dernier espace consulté mémorisé par mission ; barre du haut compacte.
**Feuille de test** : saisie robuste (une requête par cellule, avance immédiate, échecs marqués et rejouables, garde de fermeture), colonne de référence fixe, contestation explicite, dossier de 100 opérations modifiable.
**Matrice** : tableau à colonnes essentielles et complémentaires (mémorisées), recherche, filtres, détail dépliable, liens vers la provenance, export Excel.
**Registre des contrôles** : tableau filtrable (filtres mémorisés), détail ancré, accès à la provenance.
**Validation** : états des cycles comptés, trois encadrés distincts (blocages d'intégrité, travaux en suspens, limitations légitimes), périmètre, livrables à revoir.
**Travaux à revoir** : vue transversale de lecture, affichage progressif.
**Provenance** : index de tests léger (extension de lecture backend), aperçu de pièces, focus rendu à la fermeture.
**Cartographie** : avertissement explicite sur une cartographie validée ; modification et enregistrement réels vérifiés.
**SoD, autorisations, IT** : seulement les compteurs réécrits en langage métier.

## 3. Modifications backend (présentation, lecture seule)
- `GET …/control/lotc/tests-index` (`app/control/ctest.py::index`, `app/api/control_lotc.py`) : projection légère des tests et exceptions ; test `test_tests_index_is_a_light_read_only_projection`. Aucune règle métier, aucune écriture, aucune migration.
- Script de démonstration : `demo/seed_step3_sheet100.py` (refuse tout serveur hors démonstration ; idempotent ; `SHEET_SUFFIX` pour une copie).

## 4. Défauts constatés et corrigés
Voir la mise à jour de `FINPILOT_UX_AUDIT.md`. Les plus importants : saisie rapide qui perdait des résultats (3 enregistrés sur 20) ; contestation pré-remplie ; **régression introduite pendant ce lot** (la barre du haut chargeait des tableaux de bord lents sur tous les écrans, écrans gelés ≈ 30 s) ; tableaux de bord affichant du JSON brut ; aperçu de pièces inopérant ; contraste du texte de chargement.

## 5. Captures, vidéo, mesures
- Captures : `screens/finales_{1280x720,1366x768,1920x1080}/` (01 cockpit, 02 planification, 03 entretiens, 04 observations, 05 procédures, 06 cartographie, 07 registre, 08 QCI, 09 feuille, 10 SoD, 11 autorisations, 12 IT, 13 matrice, 14 constats, 15 rapport, 16 validation, 17 documents, 18 travaux à revoir, 19 registre avec provenance). Registre des risques et calendrier : inclus dans la planification, **pas de capture séparée**.
- Vidéo : `video/demo_parcours_metier.gif` (13 images d'un parcours continu : cockpit, programme, feuille de 100 opérations, saisie clavier, exception, pièce, constats, rapport). **Limite** : c'est un GIF d'images successives d'un parcours réellement exécuté, pas un enregistrement vidéo fluide (aucun outil d'encodage disponible).
- Mesures : `qualification/` ; matrice : `FINPILOT_UX_QUALIFICATION_MATRIX.md`.
- **Données de démonstration** : les captures contiennent des éléments créés par les mesures (entretiens « de mesure scripté », « Debug entretien », réponses QCI, une cartographie de qualification, la copie B soumise à revue). Pour repartir propre : réinitialiser la base de démonstration (`demo/reset-demo.sh`) puis relancer les scripts de peuplement.
- Les scripts de mesure ne sont pas versionnés (ils vivaient hors du dépôt) : les résultats le sont.

## 6. Proposition de découpage des commits (rien n'est commité)
1. **Backend** — `feat(api): light read-only test index for provenance` : `backend/app/api/control_lotc.py`, `backend/app/control/ctest.py`, `backend/tests/test_control_lot_c.py`.
2. **Démo** — `chore(demo): writable 100-operation test sheet` : `demo/seed_step3_sheet100.py`.
3. **Frontend, cadre** — `feat(ux): compact frame, work modes, persisted workspace, mission search` : `lib/work-mode.tsx`, `lib/use-persistent.ts`, `components/*`, `globals.css`, `lib/nav.ts`, `vitest.setup.ts`, `control-view.tsx`.
4. **Frontend, feuille de test** — `fix(ux): robust keyboard entry in the test sheet` : `control-lotc-*`.
5. **Frontend, espaces** — `feat(ux): review queue, control registry, matrix, validation board` : `review-queue*`, `app/audit/travaux-a-revoir/`, `control-registry.tsx`, `control-matrix.tsx`, `control-lotg.tsx`, `control-common.tsx`, `control-lotd/e.tsx`, `understanding-view.tsx`, `method-tabs.tsx`, `mission-cockpit.tsx`, `audit-view.tsx`.
6. **Documentation** — `docs/ux/` (≈ 25 Mo avec les captures : décider si les images doivent être versionnées).

## 7. Suite proposée
Voir `FINPILOT_UX_RESIDUAL_BACKLOG.md` §D : contrat de lecture consolidé, puis SoD / autorisations / IT, puis planification.

---
## Rectification de périmètre (fondations visuelles avant l'étape IV)
Le périmètre a été recentré : valider les fondations visuelles, pas finir l'expérience utilisateur. Les critères de sortie du §1 ci-dessus sont **reportés après l'étape VII** (`FINPILOT_UX_BACKLOG_APRES_ETAPE_VII.md`).
Fait dans ce recentrage : jetons et tailles arrêtés ; styles de base des tableaux et formulaires appliqués à toute l'application ; quatre niveaux de navigation à styles distincts ; formes des pastilles et boutons unifiées ; icônes lucide (plus d'emoji) ; chiffres de la planification en bande unique ; tableaux de bord SoD, autorisations et informatique réécrits en langage métier (des libellés anglais subsistaient) ; références « lot » retirées des précautions de lecture ; modèles de pages (`components/templates.tsx`) et galerie `/design-system`.
Captures : `screens/fondations_1366x768/` et `screens/planche_coherence.png` (état précédent : `screens/finales_1366x768/`). Vérifié à 1366 × 768 uniquement ; les captures 1280 et 1920 datent d'avant ce recentrage.
Tests : frontend 177/177 (25 fichiers, délai par test porté à 20 s dans la configuration), `tsc` propre, `eslint` sans erreur. Backend inchangé depuis la suite complète (767 passés, 1 ignoré).
