# FinPilot — matrice de qualification UX

Toutes les mesures sont **scriptées** (navigateur Edge piloté par un programme, dossier fictif Sahel Négoce Distribution). Ce ne sont **pas** des essais d'auditeurs et les durées sont des **durées machine**, jamais des temps de travail humain. Fichiers : `docs/ux/qualification/`.

## 1. Parcours de référence (§30)
| # | Parcours | Exécuté | Écriture réelle | Résultat / observation |
|---|---|---|---|---|
| 1 | Ouvrir la mission, identifier le travail prioritaire | Oui | non | Priorité lisible sans clic ; ≈ 0,9 s (machine) |
| 2 | Modifier le périmètre de planification | **Non** | | Planification non refaite |
| 3 | Examiner un risque | **Non** | | |
| 4 | Réaliser un entretien | Oui (lot précédent) | oui | 15 interactions pour créer et répondre à 3 questions |
| 5 | Documenter une observation | **Non rejoué** (formulaire refondu, tests unitaires) | | |
| 6 | Modifier et enregistrer un processus | **Oui** | **oui** | Brouillon : modifié, enregistré, relu après rechargement. Validé : avertissement visible, la modification archive la version et repasse en brouillon (v1 → v2) |
| 7 | Consolider un contrôle | **Non rejoué** | | |
| 8 | Répondre à plusieurs questions du QCI | Oui (lot précédent) | oui | 17 interactions pour 3 réponses |
| 9 | Préparer un test | **Non** (la feuille de qualification est préparée par script API) | | |
| 10 | Examiner vingt opérations | **Oui** | **oui** | 20 touches « C » = 20 résultats enregistrés côté serveur (avant correction : 3) |
| 11 | Consulter plusieurs pièces justificatives | **Oui** | non | 3 pièces, aperçu PDF dans la provenance |
| 12 | Documenter une exception | **Oui** | **oui** | Touche E, explication, enregistrement vérifié côté serveur |
| 13 | Incompatibilité de responsabilités | **Non** | | |
| 14 | Vérifier une autorisation | **Non** | | |
| 15 | Rapprochement informatique | **Non** | | |
| 16 | Créer un constat | **Non** | | |
| 17 | Soumettre le constat à revue | **Non** (soumission à revue testée sur la **feuille de test**, pas sur un constat) | | |
| 18 | Consulter la matrice | Affichage mesuré | non | |
| 19 | Prévisualiser un rapport | Oui | non | PDF réel intégré |
| 20 | Réserves d'un cycle | Affichage du tableau de bord (capture) | non | Parcours de validation non rejoué |

Ressaisies : aucune dans les parcours rejoués (la personne répondante est reprise d'une question à l'autre). Comparaison avec l'ancienne version : **aucune** (l'ancienne version n'a pas été rejouée ; aucun gain chiffré n'est affirmé).

## 2. Feuille de test de 100 opérations (copie fictive, §16)
Dossier : `demo/seed_step3_sheet100.py` — 100 factures, 8 attributs (6 règles déterministes, 2 vérifications manuelles), résultats calculés non confirmés, exceptions, non applicables, impossibles à tester, résultats incomplets, 3 pièces PDF. La feuille historique revue n'a pas été modifiée.

| Contrôle | Résultat (`feuille100_1366.json`, `feuille100_soumission.json`) |
|---|---|
| Ouverture (100 lignes) | OK |
| Saisie clavier sur 20 opérations | OK (20 / 20) |
| Exception documentée ; N et T avec explication | OK |
| Résultat calculé confirmé puis contesté | OK |
| Consultation de 3 pièces | OK |
| Panne réseau réelle (hors ligne) : cellule marquée, rien perdu, « Tout réessayer » | OK |
| Frappes rapides C, Suppr., C sur une cellule | OK (dernière valeur) |
| Rechargement | OK (20 résultats relus) |
| Conclusion « non concluante » puis soumission à revue | OK (`submitted`) |
| Feuille soumise : le clavier ne modifie rien | OK |

Défauts révélés par cette qualification et corrigés : voir `FINPILOT_UX_AUDIT.md` (mise à jour).

## 3. Performance (1366 × 768, `performance_1366.json`, serveur de démonstration local)
| Mesure | Durée machine |
|---|---|
| Cockpit : liste « À faire » | 0,9 s |
| Cockpit : indicateurs réels des étapes II et III | 5,8 s (2,9 s à une autre exécution) |
| Évaluation : accueil prêt | 4,2 s |
| QCI : questionnaire (63 questions) / détail / question suivante | 0,17 / 0,18 / 0,44 s |
| Provenance : recherche puis ouverture d'un contrôle | 1,2 s |
| Feuille de test : ouverture 100 × 8 | **8,0 s** (5,7 s à une autre exécution) |
| Feuille de test : 30 flèches ↓ (dont ≈ 60 ms d'attente par touche imposée par le script) | 2,7 s |
| Feuille de test : sauvegarde d'un résultat | 0,12 s |
| Matrice : affichage | **8,5 s** |
| Rapport : prévisualisation | 0,5 s |
| Travaux à revoir : premier affichage (la liste se complète ensuite) | 0,4 s |

Lenteurs démontrées **non résolues** : ouverture de la feuille, matrice, évaluation et cockpit complet. Cause principale côté serveur (`control/dashboard` 1,5 à 2,7 s, `control/lotg/dashboard` 2 à 3,5 s, liste complète des tests ≈ 875 Ko). Corrigé : la barre du haut ne charge plus ces tableaux de bord ; la provenance utilise un index léger (14 Ko). La variance entre exécutions est forte (machine partagée) : à prendre comme ordre de grandeur.

## 4. Accessibilité (axe-core 4.14.1, étiquettes WCAG 2 A/AA, 1366 × 768, `accessibilite_axe_1366.json`)
- **Contrôle de l'outil** : des éléments volontairement fautifs sont bien détectés (3 violations).
- **11 écrans** (cockpit, entretiens, cartographie, QCI avec détail, feuille de test, feuille avec détail, matrice, constats, validation, travaux à revoir, documents) : **0 violation détectée** par l'outil après corrections.
- **À vérifier manuellement** (l'outil ne peut pas conclure) : contrastes de quelques éléments (jusqu'à 64 sur le QCI avec détail ouvert), libellés visibles différents du nom accessible (2), un attribut ARIA.
- Clavier testé par programmes : navigation dans la grille, Échap des panneaux, focus rendu à l'élément d'origine à la fermeture de la provenance (implémenté, non mesuré par l'outil).
- **Non vérifié** : lecteurs d'écran, zoom 200 %, ordre de focus complet écran par écran. **Aucune conformité WCAG n'est revendiquée.**

## 5. Résolutions (`mise_en_page_*.json`, captures `screens/finales_*`)
18 écrans capturés à 1280 × 720, 1366 × 768 et 1920 × 1080 (plus le registre avec provenance ouverte).
- **Aucun défilement horizontal de page** sur les 19 états mesurés, aux trois résolutions.
- Barre du haut : 73 px (bandeau de démonstration compris) ; 109 à 125 px quand le panneau de provenance est ouvert (elle passe sur deux lignes).
- Début du premier tableau de travail à 1366 × 768 : QCI **355 px**, feuille de test **373 px**, registre **245 px**, matrice **325 px**. Objectif proposé : ≤ 360 px ; la feuille de test le dépasse encore (en-tête de test et onglets internes).

## 6. Tests de non-régression
| Suite | Résultat |
|---|---|
| Backend complet (`pytest`) | **767 passés, 1 ignoré** |
| Frontend (`vitest`, 23 fichiers) | **175 / 175** avec `--maxWorkers=6` ou `--testTimeout=30000`. Avec la configuration par défaut, sur cette machine chargée, 2 à 5 tests dépassent le délai de 5 s (différents d'une exécution à l'autre) : instabilité de délai, à traiter |
| `tsc` / `eslint` | propres (1 avertissement : balise `<img>` de l'aperçu de document) ; backend `ruff` propre, `mypy` propre sur les fichiers modifiés |

Protections vérifiées par les suites existantes : isolation des missions, réexamen explicite des preuves (aucune écriture à la consultation), feuille figée, résultats calculés, revue par une autre personne, clôture et réouverture.
