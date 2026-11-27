# Pilote comptable — préparation technique

**Statut : version pilote préparée et vérifiée techniquement. Aucune validation métier n'a eu lieu.** Tous les jeux sont synthétiques ; un résultat « attendu » ici prouve que le moteur calcule comme une vérification indépendante, pas que l'outil est juste du point de vue d'un comptable.

## Lancer le pilote
Deux terminaux PowerShell, depuis `finpilot-ai/`. La base pilote est **séparée** de la base de développement (`backend/data-pilot/` contre `backend/data/`) ; ports 8001 / 3001 pour ne pas toucher aux serveurs de développement (8000 / 3000).

```powershell
wsl -d Ubuntu -- bash /mnt/c/Users/IDEM/numix/accounter/finpilot-ai/pilot/run-backend.sh
```
```powershell
powershell -NoProfile -File pilot\run-frontend.ps1
```
Ouvrir http://localhost:3001. Le premier lancement du frontend construit l'application (≈1 min) ; `-SkipBuild` réutilise le build.

**Remplir une base pilote neuve** (à ne faire que sur une base vide : le script crée les dossiers à chaque exécution) :
```powershell
wsl -d Ubuntu -- bash -c "cd /mnt/c/Users/IDEM/numix/accounter/finpilot-ai && ~/.venvs/finpilot/bin/python pilot/journey.py --base http://127.0.0.1:8001 --out pilot/out"
```
Le script rejoue tout le parcours (dossier → import → validation → analyse → investigation → commentaire → finalisation → PDF) sur les trois dossiers (A, B, C), compare chaque chiffre aux attendus indépendants (51 contrôles) et écrit les PDF d'exemple dans `pilot/out/` (non versionné). Il crée aussi le dossier vide « [SESSION] Dossier du comptable (fictif) ».

**Repartir de zéro sans rien supprimer** : arrêter les deux serveurs, renommer `backend\data-pilot` (par ex. `data-pilot.bak-<date>`), relancer le backend (la migration crée une base neuve), relancer `journey.py`.

**Inspecter la base pilote** : `python pilot/inspect_pilot.py` (lecture seule).

**LLM (facultatif)** : le pilote fonctionne sans. Réponses déterministes par défaut ; la rédaction IA est une option qui prend de 1,5 à 5 minutes sur ce CPU. Ne pas l'utiliser en démonstration, sauf si le comptable le demande (serveur llama-server : voir [llm.md](llm.md)). Le délai maximal d'attente est de 60 s dans le pilote : au-delà, la synthèse déterministe s'affiche.

## Périmètre vérifié (21/11/2026)
| Vérification | Résultat |
|---|---|
| Tests backend | 243 passés avant ajouts du pilote ; 245 avec les 2 tests pilote (1 test d'intégration LLM exclu volontairement) |
| Tests frontend (Vitest) | 19 passés |
| ruff, mypy, ESLint, typecheck, build | sans erreur |
| Parcours complet sur la base pilote (serveur réel, ports 8001/3001) | 51/51 contrôles (rejoués en test ; dossier C ajouté à la base pilote : 11/11) |
| Contrôle visuel navigateur | dossier, analyses (avertissement mapping visible), investigations, rapports |
| Contrôle visuel PDF (rendu des pages en image) | 2 rapports relus ; un défaut corrigé (voir plus bas) |
| Git | rien commité ; aucun fichier sensible dans ce qui serait ajouté (voir plus bas) |
Écart avec les chiffres annoncés : aucun (243 et 19 retrouvés).

### Défauts trouvés pendant la préparation (corrigés, sans nouvelle fonctionnalité)
1. **Graphique des PDF tronqué** : l'axe ne partait pas de zéro, donc la barre des charges de janvier (3 200 000) était invisible dans le rapport A. Axe ancré à zéro (rapport rapide et rapport éditable).
2. **Avertissement « mapping SYSCOHADA non validé » absent de la page Analyses** (présent dans l'API, les investigations et les PDF). Ajouté en bandeau.

### Observations non corrigées (à mettre dans la fiche de session si le comptable les confirme)
- Les descriptions d'anomalies affichent des montants à 4 décimales (« écart 20000.0000 XOF »).
- Dans le rapport B, la synthèse chiffrée de février ne porte pas de mention « période incomplète » (elle figure dans l'investigation et dans la liste des anomalies).
- L'avertissement de mapping apparaît à la fin de la section d'investigation du PDF, pas en tête de rapport.

## Hygiène du dépôt (aucun commit effectué)
Dépôt Git sans aucun commit ; tout `finpilot-ai/` est non suivi. Exclus par `.gitignore` : `backend/.env`, `backend/data/`, `backend/data-pilot/` (bases SQLite, sauvegardes, fichiers importés, PDF générés), `*.db`, `*.bak*`, `*.gguf` (modèles LLM), `*.log`, `pilot/out/` (PDF d'exemple), `frontend/.next*`, `node_modules`, caches. Vérifié par `git add -n` : 170 fichiers, tous du code, des tests, de la documentation ou des données **fictives** (`fixtures/`). Aucun `.env`, base, modèle ou PDF.

## Jeux de démonstration (`fixtures/`)
| Dossier | Fichiers | Ce qu'il illustre |
|---|---|---|
| **A — Boutique Soleil SARL (fictif)**, commerce, XOF | `evaluation/journal_2024-01.csv`, `journal_2024-02.csv`, `journal_2024-02_corrige.csv` (CSV) | Hausse des charges, correction d'un import (V2 → V3), analyse obsolète puis recalculée, indicateurs de bilan « Données insuffisantes » (journal seul) |
| **B — Atelier Lumière SA (fictif)**, services, XOF | `pilot/journal_atelier_lumiere.xlsx` (XLSX, 3 mois, 30 lignes) | Pièce déséquilibrée (ERR1), doublon (DUP), compte de salaires absent en mars, période inexistante |
| **C — Groupe Horizon SA (fictif)**, bilan, XOF | `pilot/balance_2023-12.csv`, `balance_2024-12.csv` (CSV) | Étape 6 : sans classification, dimensions de bilan « Non évalué » ; avec la classification de démonstration, FRNG, BFR, trésorerie, liquidité, autonomie, endettement (attendus dans `expected.json`), rapprochement FRNG − BFR = trésorerie vérifié |
| Dossier vide **[SESSION]** | — | Terrain du comptable pour les scénarios 1 à 5 |
Régénération : `python pilot/datasets.py` (écrit le XLSX et `fixtures/pilot/expected.json`). Un test vérifie que `expected.json` est à jour.

## Résultats attendus (calculés par `pilot/datasets.py`, bibliothèque standard + Decimal, sans le moteur ni le LLM)
Convention : produits = Σ(crédit − débit) des comptes 7* ; charges = Σ(débit − crédit) des comptes 6*.

**Dossier A**
| Période | Produits | Charges | Résultat |
|---|---|---|---|
| 2024-01 | 5 000 000 | 3 200 000 | 1 800 000 |
| 2024-02 (V2, avant correction) | 5 200 000 | 5 550 000 | −350 000 |
| 2024-02 (V3, après correction) | 5 200 000 | 5 150 000 | 50 000 |
- Investigation charges janv.→févr. : V2 = +2 350 000 (+73,4375 %), 601000 +1 600 000, 625000 +750 000 ; V3 = +1 950 000 (+60,9375 %), 601000 +1 200 000, 625000 +750 000. Comptes 622000 et 661000 : contribution 0. Réconciliation exacte.
- Trésorerie, créances, dettes, FRNG, BFR, liquidité : « Données insuffisantes » (jamais 0).

**Dossier B**
| Période | Produits | Charges | Résultat |
|---|---|---|---|
| 2024-01 | 3 000 000 | 1 690 000 | 1 310 000 |
| 2024-02 | 3 300 000 | 2 165 000 | 1 135 000 |
| 2024-03 | 3 900 000 | 700 000 | 3 200 000 |
- Charges janv.→févr. : +475 000 (+28,1065 %) = 624000 +350 000, 625000 +120 000, 628000 +5 000 ; 622000 et 661000 : 0. Février signalé « incomplet » (ERR1 déséquilibrée : débit 120 000, crédit 100 000).
- Charges févr.→mars : −1 465 000 = 661000 −1 200 000 (compte absent en mars, signalé comme tel), 624000 −350 000, 625000 −120 000, 628000 +205 000 (dont un doublon de 100 000).
- Anomalies attendues : écriture non équilibrée (ERR1), lignes identiques (DUP), plus des signaux statistiques et des écritures de week-end (à vérifier, pas des irrégularités).
- Investigation sur une période inexistante (ex. 2024-09) : « impossible », sans zéro inventé.
Les valeurs exactes sont dans `fixtures/pilot/expected.json`.

## Exemples de rapports PDF
`pilot/out/rapport_A_boutique_soleil.pdf` (4 pages) et `pilot/out/rapport_B_atelier_lumiere.pdf` (7 pages), produits par le parcours et relus visuellement. Ils portent la version de données, un commentaire étiqueté « rédigé par l'utilisateur », et ne sont pas un modèle de mise en page validé.

## Limites à annoncer au comptable
1. Outil d'**aide à l'analyse** : ni audit, ni certification, ni avis comptable ou fiscal.
2. **Mapping SYSCOHADA simplifié par préfixes de comptes**, non validé : c'est justement ce qu'on vous demande de juger. Aucune conformité SYSCOHADA n'est affirmée.
3. Aucun chiffre n'a été validé par un comptable ; les « attendus » sont des calculs de contrôle sur des données fictives.
4. Un journal seul ne donne pas les soldes de bilan : les indicateurs correspondants affichent « Données insuffisantes » ; ils ne sont jamais remplacés par zéro.
5. Les hypothèses d'une investigation sont génériques et marquées « non démontrées » ; l'outil ne conclut jamais à une cause.
6. L'analyste IA est facultatif et lent sur cette machine (plusieurs minutes) ; la session se fait en mode déterministe.
7. Application **mono-utilisateur local**, sans contrôle d'accès ; ne pas y mettre de données clients non anonymisées sans accord ; rien ne sort de la machine.
8. Comparaisons limitées à deux périodes de même granularité ; pas de N/N-1 automatique ni de budget.
9. Détection d'impact des corrections conservatrice (par période), pas par compte.
10. Aucune mesure de performance sur de gros volumes ; fichiers testés : quelques dizaines de lignes.
11. Mise en page du rapport PDF non relue par un professionnel ; export Word non disponible.

## Critères pour décider d'une deuxième itération (PROPOSITION à valider avec vous)
**Prêt pour une deuxième itération de développement ciblée si, à l'issue de la session :**
- aucun problème de gravité **bloquante** n'est resté sans cause identifiée (chiffre faux par rapport aux données, conclusion présentée comme certaine, donnée manquante transformée en zéro) ;
- au moins 6 scénarios sur 8 sont réalisés par le comptable seul ou avec une aide minimale ;
- le comptable juge exacts les chiffres de sa propre extraction (scénario 8) ou les écarts sont expliqués (mapping, format d'export) ;
- il formule au moins une condition d'usage réelle, même restrictive.
**Pas prêt, retour au correctif avant tout nouveau test si :** un chiffre faux est confirmé, l'import de son export réel échoue sans message exploitable, ou il juge l'outil inutilisable sans refonte (dans ce cas : décision produit, pas seulement technique).
**Ne pas conclure** à partir d'un seul comptable à une validation statistique ou à une conformité réglementaire.
