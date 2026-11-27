# Protocole d'évaluation avec un comptable (Phase 7 / Lot 6)

**Statut : protocole rédigé, AUCUNE évaluation réalisée.** Aucun résultat humain n'existe. Ne jamais écrire « validé par un comptable » tant que la grille ci-dessous n'a pas été remplie par une vraie personne. Les chiffres des scénarios sont vérifiés par un test automatique (`backend/tests/test_evaluation_scenarios.py`), pas supposés.

## Objectif
Savoir si l'outil est **utile, juste et compréhensible** pour un comptable, et recueillir ses corrections (seuils, regroupements, vocabulaire, mise en page). Ce n'est ni un audit de l'outil, ni une certification SYSCOHADA.

## Préparation (15 min, par le développeur)
1. Sauvegarder `backend/data/finpilot.db`, lancer backend + frontend (voir README), créer un dossier « Évaluation (fictif) » en choisissant le référentiel SYSCOHADA.
2. Le LLM est **facultatif** : l'évaluation se fait réponse déterministe (rédaction IA ≈ 1,5 à 5 min sur CPU). Ne le tester que dans le scénario 7, et seulement si le comptable le souhaite.
3. Données fictives fournies : `fixtures/evaluation/journal_2024-01.csv`, `journal_2024-02.csv`, `journal_2024-02_corrige.csv`.
4. Données réelles : uniquement anonymisées et avec l'accord du client du comptable ; elles restent en local (jamais dans Git).

## Scénarios (durée totale ≈ 60 min). Le comptable manipule, l'observateur note sans aider.
| # | Tâche donnée au comptable | Résultat attendu (vérifié par test) |
|---|---|---|
| 1 | Importer janvier puis février (`journal_2024-01.csv`, `journal_2024-02.csv`) | Validation sans erreur ; version de données V2 ; périodes 2024-01 et 2024-02 |
| 2 | Investiguer les **charges** de janvier à février | Charges 3 200 000 → 5 550 000 XOF, écart +2 350 000 (+73,4375 %) ; 601000 : +1 600 000, 625000 : +750 000 ; 622000 et 661000 : 0 ; réconciliation exacte ; hypothèses marquées « non démontrées » |
| 3 | La facture A2 est rectifiée : importer `journal_2024-02_corrige.csv` en mode **correction** (note libre) | Version V3 ; l'investigation du scénario 2 passe « Obsolète » avec le message V2 → V3 ; « Voir les changements » liste l'import remplacé |
| 4 | Relancer l'analyse obsolète | Nouvelle analyse sur V3 : charges 5 150 000, écart +1 950 000 (+60,9375 %) ; 601000 : +1 200 000 ; 625000 : +750 000 ; l'ancienne analyse reste consultable et inchangée |
| 5 | Créer un rapport éditable avec cette investigation, ajouter un commentaire et une section libre, aperçu PDF, finaliser | PDF « Version finale », « Données V3 », commentaire étiqueté « rédigé par l'utilisateur », SHA-256 des fichiers |
| 6 | Dossier avec une période absente (demander février-mars alors que mars n'existe pas) | Message « impossible », jamais de zéro inventé |
| 7 | (optionnel) Poser 3 questions à l'analyste (« pourquoi les charges augmentent ? », « détaille le compte 601000 », « et pour les produits ? ») | Réponse déterministe avec faits et lignes sources ; si IA : seules les réponses validées sont affichées |
| 8 | **Ses propres données anonymisées** (journal ou balance), 1 export de son logiciel habituel | À observer : colonnes reconnues ? erreurs d'import compréhensibles ? chiffres cohérents avec sa connaissance du dossier ? |

Les anomalies (écriture déséquilibrée, doublon) sont couvertes par le dossier B du pilote (`fixtures/pilot/journal_atelier_lumiere.xlsx`, scénario 6) ; les montants atypiques restent à observer sur les données du scénario 8. Guide de session détaillé : [pilote-session.md](pilote-session.md).

## Grille de retour (une ligne par scénario ; à remplir par l'observateur avec le comptable)
Échelle 1 (inutilisable) à 5 (satisfaisant), « n/a » si non testé.

| Scénario | Tâche réussie seul (oui / avec aide / non) | Durée (min) | Clarté (1-5) | Exactitude perçue (1-5) | Confiance (1-5) | Erreurs ou blocages observés | Corrections demandées |
|---|---|---|---|---|---|---|---|
| 1 | | | | | | | |
| 2 | | | | | | | |
| 3 | | | | | | | |
| 4 | | | | | | | |
| 5 | | | | | | | |
| 6 | | | | | | | |
| 7 | | | | | | | |
| 8 | | | | | | | |

Un modèle CSV vierge est fourni : `docs/evaluation-grille.csv`.

## Questions ouvertes à poser en fin de session
1. Quels agrégats et comparaisons manquent (N/N-1, trimestre, budget, marge, FRNG) ?
2. Quels seuils jugez-vous pertinents pour « variation significative » et « montant atypique » ?
3. Le mapping par préfixes SYSCOHADA correspond-il à vos regroupements ? Lesquels manquent ou sont faux ?
4. Quels exports vos clients fournissent-ils (logiciel, format, journal ou balance) ?
5. Le rapport remis à un client doit-il contenir autre chose (logo, page de garde, signature, ordre des sections) ?
6. Un chiffre ou une phrase vous a-t-il semblé faux, ambigu ou dangereux ? Lequel ?
7. Utiliseriez-vous cet outil sur un vrai dossier ? Sous quelles conditions ?

## Critères d'interprétation (PROPOSITION à valider avec le comptable, non des seuils établis)
- **Bloquant** : un chiffre faux ou incohérent avec ses données, une conclusion présentée comme certaine alors qu'elle ne l'est pas, une donnée manquante transformée en zéro.
- **Important** : tâche impossible sans aide, message incompréhensible, mapping SYSCOHADA contesté.
- **Mineur** : vocabulaire, mise en page, ordre des sections.
Décision : tout « bloquant » est corrigé avant un usage sur dossier réel ; la liste des « important » devient le Lot suivant.

## Après la session
1. Archiver la grille remplie (hors Git si elle contient des données clients), noter la date, la version de l'application et la version des données (`DataVersion`).
2. Reporter les corrections dans `docs/phase7.md` (section limites) et ouvrir un lot par catégorie « important ».
3. Ne publier aucun résultat chiffré (taux de satisfaction, etc.) sans les grilles réelles ; un seul comptable ne constitue pas une validation statistique.

## Limites de ce protocole
Un seul évaluateur prévu ; pas de chronométrage automatisé ; pas de mesure de la qualité rédactionnelle du LLM ; données fictives très petites (aucune mesure de performance sur gros volumes) ; l'observateur peut influencer le comptable.
