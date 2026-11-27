# Guide de session pilote (45 à 60 minutes)

Complète [evaluation-comptable.md](evaluation-comptable.md) (protocole et grille) et [pilote.md](pilote.md) (lancement, attendus, limites). **Rien de ce qui est mesuré ici n'est une validation métier tant que le comptable ne l'a pas dit lui-même.**

## Avant l'arrivée (observateur, 15 min)
- **Sauvegarder** les données (`powershell -NoProfile -File pilot\backup.ps1`), puis lancer l'application (`powershell -NoProfile -File pilot\start.ps1`) ; arrêt avec `pilot\stop.ps1`. http://localhost:3001 ouvert, dossier **[SESSION]** sélectionné.
- Les dossiers « [PILOTE] Boutique Soleil » et « [PILOTE] Atelier Lumière » sont prêts avec leurs PDF : à n'ouvrir qu'en cas de blocage ou pour comparer.
- Fichiers à disposition : `fixtures/evaluation/journal_2024-01.csv`, `journal_2024-02.csv`, `journal_2024-02_corrige.csv`, `fixtures/pilot/journal_atelier_lumiere.xlsx`.
- Imprimer la grille (`evaluation-grille.csv`) et la fiche de problèmes (`pilote-fiche-problemes.csv`). Chronomètre. Pas de LLM lancé.
- Règle d'observation : **ne pas aider avant 2 minutes de blocage**, noter ce qui a été dit, ne jamais corriger un geste sans l'écrire.

## Déroulé
| Min | Étape | Contenu |
|---|---|---|
| 0–5 | Cadrage | Lire les limites (`pilote.md`) : aide à l'analyse, mapping non validé, données fictives, pas d'audit. Demander l'accord pour noter ses remarques. |
| 5–10 | Découverte libre | Il parcourt le menu sans consigne. Noter ce qu'il cherche, ce qu'il ne comprend pas. |
| 10–50 | Scénarios 1 à 6 | Voir ci-dessous (≈ 6 min chacun). |
| 50–55 | Scénario 7 (optionnel) ou 8 | Analyste déterministe, ou ses propres données anonymisées si l'accord est donné. |
| 55–60 | Questions de fin | Les 7 questions de `evaluation-comptable.md`, puis sa décision : utiliserait-il l'outil, à quelles conditions. |
Si le temps manque : prioriser 1, 2, 3, 5 et la question 7 ; reporter le reste à une seconde session.

## Scénarios, tâches et critères d'observation
Résultats attendus chiffrés : `pilote.md`. À chaque scénario : noter durée, aide donnée, remarques à voix haute, puis remplir la grille.

| # | Tâche donnée (oral, sans mode d'emploi) | Observer | Réussi si |
|---|---|---|---|
| 1 | « Importez janvier puis février dans le dossier [SESSION]. » | Trouve-t-il Imports ? Comprend-il l'aperçu, le mapping, les messages de validation ? Choisit-il le bon mode ? | V2 créée, 2 périodes visibles |
| 2 | « Expliquez-moi pourquoi les charges ont augmenté entre janvier et février. » | Trouve-t-il Investigations ? Lit-il la décomposition par compte ? Comprend-il « hypothèse non démontrée » ? Remonte-t-il aux écritures ? | Cite 601000 et 625000 et les montants attendus (+2 350 000) |
| 3 | « La facture A2 a été rectifiée : intégrez le fichier corrigé. » | Choisit-il « correction » et remplace-t-il le bon import ? Lit-il la note libre ? | V3 créée, ancienne investigation « Obsolète » |
| 4 | « Votre analyse est-elle encore valable ? Mettez-la à jour. » | Comprend-il le bandeau d'obsolescence, « Voir les changements », « Relancer » ? | Nouvelle analyse V3 (+1 950 000), ancienne conservée |
| 5 | « Préparez un rapport pour le client, ajoutez votre commentaire et une section, puis finalisez. » | Comprend-il brouillon, aperçu, finalisation ? Distingue-t-il ce qui est calculé et ce qu'il a écrit ? | PDF final avec version, commentaire étiqueté |
| 6 | Dossier B : « Importez le journal XLSX, que remarquez-vous ? » puis « comparez février et septembre ». | Voit-il l'écriture déséquilibrée, le doublon, février « incomplet », les salaires absents en mars ? Comprend-il « impossible » pour septembre ? | Détecte ERR1 et DUP ; ne lit pas « impossible » comme un zéro |
| 7 | (optionnel) « Posez trois questions à l'analyste. » | Confiance dans la réponse déterministe, utilité des faits sourcés, question inattendue mal routée | Réponse sourcée ; limites comprises |
| 8 | (si accord) Importer son export anonymisé. | Colonnes reconnues ? Messages d'erreur ? Chiffres cohérents avec ce qu'il sait du dossier ? | Import réalisé, chiffres commentés |

### Scénarios audit et documents (deuxième session, 45 à 60 minutes)
À faire sur le dossier **Atelier Lumière** (journal XLSX importé, 14 pièces) d'une **base pilote neuve** (rejouée par `journey.py`) : dans la base de développement du pilote actuelle, la facture D02 est déjà rattachée et une mission d'essai existe. Les chiffres attendus ont été recalculés à la main ; ils prouvent que le moteur calcule juste, pas que l'outil convient au métier.

| # | Tâche donnée (oral) | Observer | Réussi si |
|---|---|---|---|
| 9 | « Déposez la facture `fixtures/pilot/facture_fictive_D02.pdf`, vérifiez ce que l'outil a lu et rattachez-la à l'écriture correspondante. » | Trouve-t-il Documents ? Comprend-il que les champs lus sont des **propositions** à confirmer sous son nom ? Utilise-t-il la proposition de rapprochement ? | HT 296 610, TVA 53 390, TTC 350 000, référence TR-2024-0220 ; écriture D02 proposée (montant exact) ; rattachée par lui |
| 10 | « Quelle part des écritures a une pièce justificative ? » | Lit-il le taux en nombre **et** en montant ? Comprend-il « rattachée n'est pas probante » ? | 1 pièce sur 14 (7,14 %), 2,37 % du montant (350 000 sur 14 755 000) |
| 11 | « Importez ce fichier Excel d'écritures depuis la page Documents. » | Voit-il le bloc « Journal de saisie » ? Comprend-il le mapping, le contrôle, l'accord avant imputation ? | Import réalisé après son accord, rien d'imputé avant |
| 12 | « Ouvrez une mission d'audit, fixez le seuil, rédigez la prise de connaissance, saisissez un risque et son contrôle. » | Suit-il les 7 étapes du bandeau ? Comprend-il que le seuil vient de **son** choix de repère ? Que l'outil n'évalue pas le contrôle à sa place ? | Mission avec seuils planifiés, ≥ 1 section rédigée, 1 contrôle apprécié |
| 13 | « Lancez des tests d'écritures, concluez les feuilles, relevez une anomalie et un point d'audit, communiquez-le puis suivez-le. » | Lit-il « dépiste, ne prouve pas » ? Comprend-il le double visa (deux personnes) ? Le suivi après clôture ? | Feuilles conclues ; anomalie avec effet sur le résultat calculé ; point suivi avec échéance |
| 14 | « Produisez le dossier de synthèse. » | Relit-il le PDF : les sections correspondent-elles à sa pratique ? Que manque-t-il ? | PDF provisoire puis clôturé avec **sa** conclusion |

Questions de fin pour l'audit : la bibliothèque de procédures et les seuils (repères non normatifs) correspondent-ils à votre pratique ? Quels contrôles manquent ? Quel livrable attendez-vous (Word, lettre de recommandations) ? Un contrôle d'accès par utilisateur est-il indispensable ?

Points à surveiller dans tous les scénarios : confond-il « Données insuffisantes » avec zéro ? remarque-t-il l'avertissement de mapping ? prend-il une hypothèse pour un fait ? comprend-il la version de données (V1, V2, V3) ?

## Après la session (observateur, 15 min)
1. Compléter la grille et la fiche le jour même ; noter date, version de l'application (`/api/health`) et versions de données.
2. Classer les problèmes (gravité, priorité) ; relire les « bloquants » avec le développeur avant de recontacter le comptable.
3. Archiver hors Git si des données du comptable ont été saisies. Renommer `backend\data-pilot` en `data-pilot.bak-<date>` pour la session suivante, sans rien supprimer.
4. Appliquer les critères de décision de `pilote.md` et rédiger trois lignes : ce qui marche, ce qui bloque, la suite proposée.

## Fiche de problèmes
Une ligne par problème, remplie pendant la session (`pilote-fiche-problemes.csv`, vierge). Champs :
| Champ | Contenu |
|---|---|
| ID | P-01, P-02… |
| Scénario | 1 à 8 ou « libre » |
| Écran / action | où, ce qui était fait |
| Description | ce qui s'est passé, avec les mots du comptable |
| Reproduction | étapes, jeu de données, version de données |
| Attendu | ce que le comptable pensait obtenir |
| Gravité | **Bloquant** : chiffre faux, conclusion présentée comme certaine, donnée manquante en zéro, perte de données. **Important** : tâche impossible sans aide, message incompréhensible, mapping contesté. **Mineur** : vocabulaire, mise en page. |
| Impact métier | conséquence pour un vrai dossier (erreur de chiffre, perte de temps, risque de mauvaise interprétation) |
| Priorité | P1 avant tout nouvel essai / P2 prochaine itération / P3 plus tard |
| Origine | outil, données de test, consigne, compréhension du comptable |
| Statut | à analyser / confirmé / corrigé / refusé (avec raison) |
Observations déjà connues, à confirmer ou infirmer par le comptable : montants d'anomalies à 4 décimales ; synthèse de février du dossier B sans mention « incomplète » ; avertissement de mapping en fin de section d'investigation.
