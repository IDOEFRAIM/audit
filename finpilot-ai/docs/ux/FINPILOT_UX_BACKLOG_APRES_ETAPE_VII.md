# FinPilot — améliorations UX reportées après l'étape VII

Décision : le développement métier reprend à l'étape IV sur les fondations visuelles. Les éléments suivants sont **reportés**, pas abandonnés. Les défauts d'intégrité, pertes de données et régressions évidentes restent à corriger immédiatement.

## 1. Qualification
- Parcours de référence exhaustifs (10 des 20 jamais exécutés), mesures comparatives et benchmarks de productivité.
- Essais avec de vrais auditeurs.
- Audit complet d'accessibilité : lecteurs d'écran, zoom 200 %, ordre de focus, éléments qu'axe-core laisse « à vérifier ». Aucune conformité WCAG n'est revendiquée.
- Autres navigateurs, gros volumes (milliers d'opérations).

## 2. Performance
- Tableaux de bord serveur lents (1,5 à 3,5 s) ; matrice et ouverture de feuille de test 6 à 9 s sur la démonstration ; contrat de lecture consolidé (cockpit, travaux à revoir, provenance).
- Virtualisation des très grandes grilles.

## 3. Refontes d'interaction
- Planification en poste de pilotage (relations risques ↔ objectifs ↔ procédures ↔ tâches).
- Séparation des tâches, autorisations, contrôles informatiques : liste + détail ancré (seuls leurs tableaux de bord sont harmonisés).
- Prise de connaissance : fiche de l'entité, systèmes, responsabilités, risques, preuves, revue.
- Explorateur documentaire ; imports ; revue analytique ; assistant.
- Constat : création et association des résultats depuis la fiche.
- Clôture de l'étape III (onglets Cycles, Clôture, Preuves).

## 4. Composants
- Composant de revue commun (préparateur, réviseur, réserves, historique).
- Tableaux : tri, colonnes redimensionnables et configurables partout, sélection, préférences.
- Unification de `PageHeader` et `PageTitle` ; barre de filtres commune (le modèle `Toolbar` existe, les écrans ne l'utilisent pas encore).
- Remplacement des derniers boutons-filtres et cases à cocher hors modèle.
- Provenance : réponse QCI, résultat d'attribut, document, règle, délégation, système, appréciation, population, échantillon.
- Conservation de la position dans les listes et des filtres sur tous les écrans.

## 5. Contenus
- Textes d'aide longs en tête de certains écrans (planification, documents) à raccourcir.
- Libellés techniques résiduels pouvant venir du serveur (les références aux « lots » sont filtrées dans les précautions de lecture ; d'autres textes serveur n'ont pas tous été relus).
