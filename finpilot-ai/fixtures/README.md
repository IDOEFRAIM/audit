# Fixtures

Jeux de données **de démonstration** (fictifs, XOF), utilisés par les tests.

- `journal_demo.csv` : 7 lignes, 3 pièces équilibrées (P001 vente 1 180 000 TTC dont TVA 180 000 ; P002 achat 400 000 ; P003 encaissement 1 180 000). Total débit = total crédit = 2 760 000. Produits (701) = 1 000 000 ; charges (601) = 400 000 ; résultat attendu = 600 000 (Phase 3).
- `balance_demo.csv` : balance de clôture 2024-12 équilibrée (débit = crédit = 10 200 000 XOF). Valeurs de référence calculées à la main : résultat = 4 000 000 − (2 500 000 + 1 800 000) = −300 000 ; fonds de roulement = 5 000 000 − 300 000 − 2 500 000 (matériel net de 281) = 2 200 000 ; BFR d'exploitation simplifié = 600 000 + 900 000 − 700 000 = 800 000 ; trésorerie = 1 400 000 (FRNG − BFR = trésorerie : vérifié).
