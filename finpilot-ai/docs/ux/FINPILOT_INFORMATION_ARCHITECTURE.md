# FinPilot — architecture de l'information

## Grands principes (arrêtés avant l'étape IV)
1. **Une structure unique** : barre supérieure compacte · menu méthodologique (Espace mission + 7 étapes) · navigation contextuelle · en-tête d'une ligne · espace de travail · panneau de détail ou de provenance au besoin.
2. **Les sept étapes sont des entrées permanentes.** Une étape à venir remplit son entrée sans réorganiser le menu ; ce qui n'existe pas est dit (« partiel », « à venir »).
3. **Quatre niveaux de navigation, quatre styles** (voir design system §6). Une nouvelle étape utilise les niveaux 2 à 4 dans cet ordre, sans en inventer.
4. **Un emplacement principal par fonction** ; les écrans historiques restent accessibles, étiquetés.
5. **Trois modes** de densité du même cadre : standard, grand espace, concentration.
6. **Transversal** : vue d'ensemble, travaux à revoir (lecture), documents, recherche de mission, provenance.

## Principes
1. **La navigation suit la méthode d'audit** : sept étapes, dans l'ordre. Elles correspondent aux sept phases déjà suivies par le serveur (`/phases`), sans rien recalculer.
2. **Trois niveaux, jamais mélangés** : navigation principale (menu de gauche), navigation contextuelle (rail ou onglets sobres *à l'intérieur* d'une étape), actions (boutons de la page).
3. **Un emplacement principal par écran.** Les écrans historiques gardent un accès, signalés « historique ».
4. **Ce qui n'existe pas est dit** : « À venir » (écran non développé), « partiel » (étape IV non développée).
5. **Aucune donnée perdue** : toutes les adresses existantes restent valides.

## Menu principal

**Espace mission** (transversal)
| Entrée | Adresse | État |
|---|---|---|
| Vue d'ensemble de la mission | `/audit` | cockpit (pilote) |
| Documents | `/documents` | existant |
| Imports et balances | `/imports` | existant |
| Versions de balance | `/audit/versions` | existant |
| Travaux à revoir | — | **à venir** (écran non développé) |
| Dossiers et paramètres | `/dossiers` | existant |

**Démarche d'audit**
| # | Étape | Écrans | Remarque |
|---|---|---|---|
| 1 | Planification | Dossier de planification · Seuils et périodes · Revue analytique et diagnostic · Investigations | Le calendrier et l'équipe sont des modules du dossier de planification |
| 2 | Prise de connaissance | Dossier de prise de connaissance · *Notes libres (historique)* | |
| 3 | Évaluation du contrôle interne | Évaluation du contrôle interne · *Saisie des contrôles (historique)* | quatre moments : Préparer, Évaluer, Conclure, Valider |
| 4 | Tests d'audit — **partiel** | Contrôle des cycles · Rapprochement bancaire · Pièces et circularisation · Anomalies | L'étape IV n'est pas développée ; seuls les outils existants sont listés |
| 5 | Analyse des constats | Écarts d'audit · Points d'audit | |
| 6 | Rapport d'audit | Rapports · Synthèse et clôture | |
| 7 | Suivi des recommandations | Suivi des recommandations | |

Raccourcis : Alt + 1 à 7 ouvrent la première page de l'étape ; Alt + A ouvre l'assistant.

## Correspondance ancien → nouveau
| Ancien panier | Ancien écran | Nouvel emplacement |
|---|---|---|
| 1 Mission & Cadrage | Accueil de la mission | Espace mission › Vue d'ensemble |
| | Dossiers & Paramètres, Imports, Versions de balance, Documents | Espace mission |
| 2 Planification & Risques | Dossier de planification, Planification & Seuils, Vue d'ensemble & Diagnostic, Investigations | Étape 1 |
| | Dossier de prise de connaissance, Prise de connaissance (notes libres) | Étape 2 |
| | Contrôle interne, Évaluation du contrôle interne | Étape 3 |
| 3 Contrôle des Cycles | Contrôle des cycles, Rapprochement bancaire, Pièces & circularisation | Étape 4 |
| 4 Synthèse & Supervision | Anomalies | Étape 4 |
| | Écarts d'audit, Points d'audit | Étape 5 |
| 5 Rapports & Clôture | Rapports, Synthèse et clôture | Étape 6 |
| | Suivi des recommandations | Étape 7 |

## Navigation contextuelle (dans une étape)
- **Prise de connaissance** : rail vertical à gauche, quatre familles — *Connaître l'entité* (vue d'ensemble, fiche, organisation, systèmes, responsabilités), *Travaux de terrain* (entretiens, observations, procédures, processus), *Analyser* (risques, points à approfondir, thèmes), *Preuves et revue*. Compteurs et alerte orange sur les points ouverts.
- **Évaluation du contrôle interne** : Accueil + quatre moments (Préparer, Évaluer, Conclure, Valider), outils de l'étape en puces.
- Règle : jamais plus d'**une** rangée d'onglets sur une ligne ; au-delà de 7 destinations, un rail vertical groupé.

## Les cinq questions de l'auditeur → où se trouve la réponse
| Question | Réponse dans l'interface |
|---|---|
| Où suis-je ? | Fil d'Ariane (`2. Prise de connaissance / …`), entrée active du menu, titre de page |
| Qu'ai-je déjà réalisé ? | Tableau « Avancement de la démarche » (7 étapes, état fourni par le serveur) et compteurs du rail |
| Que dois-je faire maintenant ? | « À faire maintenant » : liste ordonnée, calculée à partir de compteurs réels du dossier |
| Quels problèmes demandent mon attention ? | Mêmes lignes marquées *Blocage* (rouge) ou *Attention* (orange) ; contradiction ouverte du QCI en rouge |
| Comment retrouver les preuves ? | Panneau « Retrouver mes preuves » ; (cible) panneau de provenance sur chaque objet |

## Écrans cibles non réalisés
Cartographie (plein écran, minimap, propriétés), feuille de tests de conformité en grille, liste/détail de constats avec prévisualisation de rapport, panneau de provenance transversal, écran « Travaux à revoir », vue de calendrier. Voir `FINPILOT_UX_JOURNEYS_AND_PLAN.md` pour les maquettes et l'ordre de réalisation.

---
## Mise à jour — généralisation (cadre commun)
- **« Travaux à revoir »** n'est plus « à venir » : `/audit/travaux-a-revoir`, vue de **lecture** qui agrège des états existants (revues en attente, corrections demandées, preuves modifiées, sources obsolètes, contradictions, décisions attendues, blocages, cycles à revoir) et renvoie au travail concerné. Elle ne crée aucune tâche : le programme de travail reste le seul système de tâches.
- **Modes de travail** (sélecteur dans la barre du haut, mémorisé par navigateur) : *Standard* (menu + repères), *Grand espace* (menu replié), *Concentration* (menu replié et titre/navigation contextuelle masqués). Le même cadre applicatif, aucune page indépendante. Le bouton « Menu » replie ou affiche le menu principal.
- **Dernier espace consulté** : l'onglet de l'évaluation du contrôle interne et le module de la prise de connaissance sont mémorisés **par mission et par session** (la clé contient l'identifiant de mission : jamais de données d'une autre mission).
- **Recherche dans la mission** (barre du haut) : référence, intitulé, nom de document, cycle ; ouvre le résultat dans le panneau de provenance.
- **Hauteurs d'en-tête** : le titre de page tient sur une ligne (la phrase d'aide passe dans l'icône ⓘ) ; la navigation de l'évaluation tient sur deux rangées sobres (étapes, outils) et n'est plus collante.
