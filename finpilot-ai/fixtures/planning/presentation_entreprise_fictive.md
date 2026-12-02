# Négoce Sahel Distribution SARL — ENTREPRISE ENTIÈREMENT FICTIVE (jeu d'essai de qualification)

Aucune donnée réelle. Tout ressemblance avec une entité existante est fortuite. Devise : FCFA (XOF). Référentiel : SYSCOHADA (déclaré, non validé).

## Présentation (informations préliminaires fournies par le client)
- **Activité** : négoce et distribution de produits de grande consommation auprès de grossistes et de supermarchés (Afrique de l'Ouest, zone fictive).
- **Forme juridique** : SARL, capital 100 000 000 FCFA. **Taille** : environ 20 salariés, un entrepôt loué et un camion de livraison.
- **Organisation** : un gérant, une comptable, un responsable des achats ; clôture manuelle sur tableur en fin d'exercice ; logiciel comptable local non précisé.
- **Environnement** : TVA non modélisée dans ce jeu d'essai (simplification assumée) ; aucune filiale ; un seul établissement.
- **Exercices** : N-1 = 2023 ; N = 2024 (01/01 → 31/12/2024). Travaux prévus de février à avril 2025 ; échéance contractuelle 30/04/2025.

## Documents fournis / manquants
| Document | État |
|---|---|
| Lettre de mission | fournie (fictive, PDF) |
| Balance générale N et N-1 | fournies (CSV) |
| Journal 2024 | fourni (CSV, inclut 6 lignes de janvier 2025) |
| Rapport d'audit précédent | **manquant** |
| Organigramme | **manquant** |
| Informations sur le contrôle interne | **manquantes** (non évaluable à ce stade) |

## Particularités à investiguer (plantées, non qualifiées d'irrégularité)
1. **Produits +59 % environ** (600 → 952 M) alors que les **créances clients diminuent** (140 → 102 M).
2. **Trois ventes de fin d'année** (27, 28 et 30/12 ; 145 M au total, montants ronds), dont deux **annulées par avoirs en janvier 2025**.
3. **Doublon potentiel** : règlement fournisseur de 12,5 M passé deux fois le 14/08.
4. **Compte d'attente 471000** : 18 M sans libellé ; **charge diverse de 12 M un dimanche**.
5. **Acquisition d'un camion (45 M) le 20/12** sans dotation prorata.
6. **Montants juste sous un seuil** (4 950 000 ×2) ; **trou de numérotation** dans le journal des ventes.
7. Stock en hausse de 37 % (95 → 130 M) ; dettes de paie de décembre non réglées au 31/12.
8. **Banque créditrice de 9,6 M au 31/12** (découvert ou classement à examiner) ; résultat N de 6,9 M contre 18 M en N-1.
9. **Ouverture N ≠ clôture N-1** pour le report à nouveau : écart = résultat N-1 affecté (explicable, à documenter).

Équipe fictive : un associé (responsable de mission), une auditrice senior, deux auditeurs juniors (voir `equipe_fictive.json`).
