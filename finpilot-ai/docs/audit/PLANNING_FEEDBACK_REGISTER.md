# Registre des retours professionnels — planification (planning-v1.0-rc1)

**Registre VIERGE** : aucun retour n'a été recueilli à ce jour ; aucune ligne n'est simulée. Il se remplit pendant l'évaluation par un auditeur (une version tableur existe : `PLANNING_EVALUATION_GRID.xlsx`, feuille « Registre des retours »). Toute évolution future doit être justifiée par une ligne de ce registre.

## Niveaux de gravité
| Niveau | Définition |
|---|---|
| **P0** | Résultat financier incorrect, perte de données ou blocage critique |
| **P1** | Fonctionnalité métier incorrecte ou inutilisable |
| **P2** | Difficulté ergonomique ou inefficacité importante |
| **P3** | Amélioration secondaire |

## Statuts
Nouveau → Qualifié → En cours → Corrigé → Vérifié (ou Refusé / Reporté avec motif). Un P0 ou P1 bloque toute nouvelle évolution tant qu'il n'est pas qualifié.

## Modèle de fiche
| Champ | Contenu |
|---|---|
| Identifiant | `RET-AAAA-NNN` |
| Sous-étape | Périmètre / Objectifs / Risques majeurs / Calendrier / Équipe / Transversal |
| Description du problème | |
| Contexte | Dossier, version (`planning-v1.0-rc1`), données utilisées |
| Étapes de reproduction | 1… 2… 3… |
| Résultat observé | |
| Résultat attendu | |
| Impact métier | |
| Gravité | P0 / P1 / P2 / P3 |
| Preuve | Capture, fichier exporté |
| Statut | |
| Origine | Auditeur (nom, date) — jamais « interne » pour un retour métier |

## Registre
| Identifiant | Sous-étape | Description | Gravité | Statut | Preuve |
|---|---|---|---|---|---|
| *(aucun retour)* | | | | | |

## Règles de traitement
1. Chaque retour est reproduit sur le dossier de démonstration avant qualification.
2. Aucune correction sans fiche ; chaque correction cite son identifiant et ajoute un test.
3. Les retours contradictoires entre auditeurs sont consignés tels quels, sans arbitrage implicite.
4. Les demandes de nouvelles fonctionnalités sont classées P3 tant qu'elles ne s'appuient pas sur un problème observé en pratique.
