# FinPilot — backlog UX résiduel

Ce qui **n'a pas été fait** dans la généralisation, ce qui n'a pas pu être vérifié, et les risques connus. Aucun élément n'est présenté comme réalisé s'il figure ici.

## A. Chantiers de la directive non réalisés
| # | Élément (réf. directive) | État | Pourquoi / prochaine étape |
|---|---|---|---|
| A1 | §10 Planification en « poste de pilotage » (vue d'ensemble, cycles, objectifs, risques, ressources, calendrier, validation) | **Non fait.** Seul le cadre commun (en-tête compact, menu, modes) s'applique | Écran de 990 lignes (`plan-view.tsx`) avec cinq modules ; à traiter écran par écran avec une carte des relations risques ↔ objectifs ↔ procédures ↔ tâches |
| A2 | §11 Fiche de l'entité, Systèmes, Responsabilités, Risques (étape II), Preuves, Revue du dossier, Contradictions | **Non migrés** vers liste + détail ancré | Gardent l'ancienne présentation (formulaires en cartes) dans le rail |
| A3 | §17 Séparation des tâches, §18 Autorisations, §19 Contrôles informatiques par système | **Non faits** | Ils profitent du cadre compact mais pas d'une refonte métier ; plus gros risque de régression (moteurs LOT D/E) |
| A4 | §20 Constat « espace continu » : création, association des résultats, rapprochement | **Partiel** : liste + fiche + contexte + rapport ; la création et l'association des résultats restent dans le centre de consolidation | Ajouter « Créer un constat » et « Associer un résultat » dans la fiche |
| A5 | §22 Clôture : refonte | **Partiel** : tableau de bord de validation refait (blocages d'intégrité distincts des limitations, livrables à revoir) ; onglets Cycles, Clôture et Preuves non refaits | |
| A6 | §23 Provenance : résultat d'attribut, réponse QCI, document, règle d'autorisation, délégation, système, appréciation, population, échantillon | **Non fait.** Objets couverts : preuve, contrôle, risque, objectif, procédure, entretien, observation, test, exception, constat | Étendre `resolve()` ; les listes correspondantes existent déjà |
| A7 | §24 Explorateur documentaire (recherche, filtres, classement, travaux liés) | **Non fait.** Seul l'aperçu d'un document est possible depuis la provenance | Écran `/documents` inchangé |
| A8 | §6 Revue : composant commun (préparateur, réviseur, réserves, historique) | **Non fait** | Les machines d'états diffèrent par objet ; à unifier visuellement sans toucher aux règles |
| A9 | §7 Tableaux : tri, colonnes redimensionnables et fixes, pagination, sélection, préférences | **Non fait** en général. Fait : en-tête fixe (`TableShell`), colonnes configurables et mémorisées (matrice uniquement), filtres mémorisés (registre des contrôles, matrice) | Aucune pagination ni virtualisation : 100 lignes × 8 colonnes se rendent sans difficulté ; non mesuré au-delà |
| A10 | §6 Documentation illustrée des composants | **Non fait** (texte seulement : `FINPILOT_DESIGN_SYSTEM.md`) | |
| A11 | §4 Conservation de la position dans les listes ; filtres du QCI | **Non fait** | Le dernier espace consulté et certains filtres sont mémorisés, pas le défilement |
| A12 | §8 Formulaires : harmonisation complète, protection des brouillons partout | **Partiel** : entretiens (brouillons), feuille de test (non enregistrés), cartographie ; pas les autres formulaires | |
| A13 | §23 Extension de lecture backend ciblée | **Partielle** : `GET …/control/lotc/tests-index` (14 Ko au lieu de 875 Ko) | La vue « Travaux à revoir » et le cockpit appellent encore des tableaux de bord serveur de 2 à 3,5 s ; un contrat de lecture consolidé est recommandé |

## B. Défauts et limites connus
- **Performance serveur de démonstration** : `control/dashboard` ≈ 2,7 s, `control/lotg/dashboard` ≈ 3,5 s, `control/lotc/tests` ≈ 2 s et 875 Ko (liste complète avec échantillons). Ils dominent l'ouverture de l'évaluation (3,5 s) et de la feuille de test (5,7 s). La barre du haut ne les charge plus (régression corrigée), mais la vue « Travaux à revoir » les appelle (progressif : les premières lignes s'affichent en moins de 0,5 s, la liste complète plus tard). Le serveur de démonstration traite les requêtes quasi en série : enchaîner deux écrans lourds le fait attendre.
- **Mode concentration** : masque le titre et la navigation contextuelle ; il ne cache pas les actions de la page. À qualifier avec des auditeurs.
- **Raccourcis de la feuille** : touches à une lettre, limitées à la cellule focalisée, ignorées avec Ctrl/Alt/Méta et en auto-répétition ; cellules calculées et feuille figée jamais modifiées au clavier. Non testé avec un clavier non français ni un lecteur d'écran.
- **Cartographie** : le serveur n'expose pas l'historique des versions (version et validation seulement) ; boucles longues peu lisibles (moteur d'agencement inchangé).
- **Provenance** : liens reconstitués côté interface à partir de onze listes (+ index des tests) ; sur un dossier de milliers d'objets, prévoir un contrat serveur.
- **Recherche de mission** : porte sur référence, intitulé, nom de document et cycle des objets chargés ; pas de recherche plein texte dans les contenus.
- **Faible contraste résiduel possible** : l'outil de mesure (axe-core) signale quelques éléments « à vérifier manuellement » (voir matrice de qualification) ; les contrastes d'états grisés (`non testé`) restent à contrôler visuellement.

- **Tests frontend instables par délai** : en configuration par défaut, sur une machine chargée, 2 à 5 tests (différents à chaque fois) dépassent 5 s ; 175/175 avec `--maxWorkers=6` ou `--testTimeout=30000`. À stabiliser dans la configuration.

## C. Ce qui n'a pas été qualifié
- Aucun essai avec de vrais auditeurs.
- Aucune vérification avec lecteur d'écran (NVDA, JAWS, VoiceOver) ni zoom 200 %, ni mode contraste élevé de l'OS.
- Aucune mesure sur de gros volumes (> 100 opérations, > 500 constats, > 5 000 objets).
- Aucune qualification sur navigateurs autres qu'Edge/Chromium.
- Parcours non exécutés : modifier le périmètre de planification, examiner un risque, consolider un contrôle, préparer un test, incompatibilité de responsabilités, autorisation, rapprochement informatique, créer un constat, examiner les réserves d'un cycle (voir matrice).

## D. Ordre de reprise conseillé
1. Contrat de lecture consolidé (cockpit, travaux à revoir, provenance) pour supprimer les 2 à 3,5 s de tableaux de bord.
2. Séparation des tâches, autorisations, contrôles informatiques (A3) sur le modèle liste + détail ancré.
3. Planification en poste de pilotage (A1).
4. Composants de revue communs (A8) et tableaux (A9).
5. Explorateur documentaire (A7) et extension de la provenance (A6).
6. Essais avec auditeurs, lecteur d'écran, gros volumes.
