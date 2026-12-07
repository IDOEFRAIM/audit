# FinPilot — rapport des six pilotes UX (consolidation)

Statut : **pilotes à examiner ; la généralisation n'est pas engagée.** Rien n'est commité, poussé ni déployé.

## 1. État Git et séparation des chantiers
Dernier commit : `48ef64b` (LOT G et correctifs). **Aucune modification métier du LOT G n'est en attente** : tout le LOT G (`ed33ead`, `48ef64b`) est commité. Le reste de l'arbre se répartit ainsi (30 fichiers suivis modifiés, tous préservés) :

| Chantier | Fichiers | Remarque |
|---|---|---|
| **A. Présentation backend liée à l'UX** (1 fichier) | `backend/app/control/consol.py` | Libellés lisibles des appréciations dans le centre de consolidation ; l'empreinte historique est conservée (`_fpl`), donc les décisions déjà prises restent rattachées. Tests LOT F/G/durcissement : 86 verts. À commiter **à part**. |
| **B. UX — évaluation du contrôle interne (passe précédente)** | `control-view.tsx`, `control-lotc*.tsx`, `control-lotd/e/f/g.tsx`, `control-registry.tsx`, tests associés | |
| **C. UX — cadre commun et pilotes** | `components/*` (`ds.tsx`, `provenance.tsx`, `app-shell`, `topbar`, `ui/*`), `lib/nav.ts`, `features/audit/*` (cockpit, entretiens, QCI, feuille de test, constats, cartographie, steps), `app/globals.css`, tests | |
| **D. Documentation** | `docs/ux/*` | |
| Hors chantiers (non touchés) | `.claude/`, `docs/audit/exports_qa/*.png`, `docs/audit/qualification/*` non suivis | Fichiers préexistants non liés ; `qualification_*.json` restaurés. |

Proposition de commits futurs : (1) A seul, (2) B, (3) C (socle, puis pilotes), (4) D. Ne pas mêler A au code frontend.

**Écart à signaler.** Avant votre dernier message, j'avais déjà migré *Organisation* et *Procédures* (prise de connaissance) vers tableau + tiroir. Ces écrans appartiennent au pilote « prise de connaissance » ; je les ai conservés et rien n'a été propagé ailleurs depuis.

## 2. Revue des trois premiers pilotes (1366 × 768, 1280 × 720, 1920 × 1080)
| Pilote | Constat de la revue | Correction |
|---|---|---|
| Cockpit | Indicateur de l'étape II fondé sur les notes libres historiques (« 0/7 sections rédigées »), alors que le dossier compte 6 entretiens, 5 observations, 11 preuves | Voir §3 |
| Prise de connaissance | Le détail d'un entretien se trouvait sous la liste ; la cartographie était noyée dans le même cadre | Entretiens inchangés (liste + questions + éditeur) ; cartographie sortie du cadre (pilote 4) |
| QCI | Tableau déjà à y ≈ 460 px ; détail ancré ; libellés internes (« LOT C ») retirés | Liens du panneau de détail ouverts dans la provenance (contrôle, risque, objectif) |
| Transversal | Le bloc « Évaluation du contrôle interne » occupe ≈ 280 px de repères (titre, deux rangées de navigation) au-dessus du travail | **Non corrigé** (voir limites) |

Vérifié par tests automatisés : `Échap` ferme le panneau ancré ; l'indicateur « Non enregistré » apparaît et la fermeture de l'onglet est protégée ; les garde-fous (« Oui ne démontre rien ») sont conservés. **Non vérifié** : lecteur d'écran, contraste mesuré à l'outil (les teintes utilisées respectent l'ordre de grandeur AA, sans mesure).

## 3. Cockpit fiabilisé
- Les états des étapes II et III sont calculés à partir des **travaux réels** (contrats existants, aucune extension backend) : étape II = entretiens, observations, procédures, processus, preuves et état de revue du dossier ; étape III = contrôles consolidés, questionnaire (renseignées / total), candidats à traiter, clôture. Chaque détail porte une bulle « ⓘ » qui explique la base du calcul et dit que ce n'est jamais une mesure d'efficacité.
- « Terminée » exige un dossier validé **et** à jour (`needs_review` faux).
- La barre du haut (n/7) utilise la même source que le cockpit.
- Ajouts : périmètre (cycles inclus / exclus justifiés / à revoir), travaux à revoir (dossier modifié depuis validation), sources et preuves modifiées (alerte de réexamen), décisions attendues (candidats), blocages réels, prochaine action.
- Tests : `steps.test.ts` (3), `mission-cockpit.test.ts` (4) et le test d'intégration de l'accueil.

## 4. Panneau transversal de provenance (`components/provenance.tsx`)
- Ouverture latérale sans bloquer la saisie (le contenu est repoussé, rien n'est démonté) ; **redimensionnable** (poignée, flèches clavier) ; navigation entre objets liés avec **pile et « ← Retour »** ; `Échap` ferme.
- Objets : preuve, contrôle, risque, objectif, procédure, entretien, observation, test, exception, constat. Informations absentes affichées « **Inconnu** » (jamais inventées) ; objet supprimé : message explicite.
- Versions de preuve (journal existant), réexamens enregistrés, notes de revue, historique des objets.
- **Aperçu de document** (image / PDF) pour les documents déjà dans le dossier : aucune bibliothèque nouvelle.
- **Réexamen explicite** : le panneau réutilise le formulaire existant (`AlertRow`, identique à l'écran Valider) ; toute consultation est en lecture seule ; test automatisé : ouvrir et parcourir une preuve en alerte n'envoie **aucune** requête d'écriture.
- Points d'entrée branchés : panneau de détail du QCI, feuille de test (pièces d'un résultat), contexte d'un constat, propriétés d'une activité de cartographie.
- **Limite connue** : les liens sont reconstitués côté interface à partir de onze listes existantes (aucune extension backend). Au volume de la démo c'est instantané ; sur des dossiers de plusieurs milliers d'objets, un point d'entrée de lecture dédié sera préférable.

## 5. Design system unifié
`control-ui.tsx` a été **supprimé** et fusionné dans `components/ds.tsx` (un seul module). `Field` est remplacé par `FormRow` (mêmes usages, plus l'erreur et le champ requis). Nomenclature :

| Composant demandé | Réalisation | Statut |
|---|---|---|
| PageHeader | `PageTitle` (`ds`) et `PageHeader` (`ui/card`, écrans non migrés) | deux formes ; à fusionner à la généralisation |
| WorkspaceLayout | `WorkspaceLayout` | **nouveau**, utilisé par Constats |
| DataTable | `TableShell` (en-tête fixe, défilement, densité) | tri et colonnes configurables non faits |
| FilterBar | `FilterBar` (`understanding-common`) + filtres du QCI | à extraire dans `ds` |
| DetailPanel | `DockedPanel` | ok |
| FormDrawer | `Drawer` + `FormRow` | ok |
| EvidencePanel | `ProvenancePanel` | ok |
| StatusIndicator | `Pill`, `Stat` | ok |
| ReviewPanel | formulaires de revue propres à chaque objet | **non unifié** |
| HistoryPanel | `HistoryPanel` | **nouveau** |
| EmptyState / ErrorState | `EmptyState`, `ErrorState` | **nouveau** (ErrorState) |
| SaveIndicator | `SaveIndicator` | **nouveau**, utilisé par la feuille de test |
| ConfirmationDialog | `ConfirmationDialog` | **nouveau, non encore utilisé** par un écran |

## 6. Les trois nouveaux pilotes
**Pilote 4 — Cartographie** (`understanding-view.tsx` › Processus, `process-flow.tsx` mode `studio`, moteur React Flow inchangé) : liste des cartographies à gauche, diagramme central, **panneau de propriétés à droite** (aucun défilement pour modifier une activité), barre d'outils compacte, **Ajuster à la vue**, **Plein écran** (API Fullscreen), zoom et minimap existants, enregistrement explicite avec « Modifications non enregistrées » et protection de fermeture, validation déclarative motivée, vue tabulaire repliée, lien vers la provenance des risques et preuves de l'activité. Sort du rail pour occuper la largeur. *Limites* : l'historique des versions n'est pas exposé par le serveur (version et validation seulement) ; « accès aux contrôles » se limite aux contrôles identifiés saisis dans l'activité.

**Pilote 5 — Feuille de test** (`control-lotc-sheet.tsx`, services LOT C inchangés) : grille `role="grid"` à en-tête fixe ; une cellule = un résultat d'attribut ; **flèches, Début/Fin** ; **C** conforme, **E** exception, **N** non applicable, **T** impossible à tester, **Suppr.** non testé, **Entrée** détail, **Échap** ; « conforme » et « non testé » s'enregistrent immédiatement avec avance automatique à l'opération suivante ; les trois autres demandent l'explication dans le **panneau de détail** (même règles qu'avant : une information absente n'est pas une exception) ; résultats **calculés** jamais modifiés au clavier (confirmation ou contestation explicite) ; exceptions repérées par ligne rouge **et** symbole ; statistiques compactes ; indicateur d'enregistrement ; pièces d'un résultat ouvertes dans la provenance ; accès à la conclusion et à la revue. Mode « focus » : compteurs et sous-onglets masqués quand un test est ouvert.

**Pilote 6 — Constats et rapports** (`control-lotf-workspace.tsx`) : trois zones (liste filtrable avec ↑ ↓ · fiche de travail avec les cinq sections existantes · contexte : statuts indépendants et objets liés ouverts dans la provenance). **Les fiches déjà ouvertes restent montées** : passer d'un constat à l'autre ne perd aucun brouillon. Onglet **Rapport et prévisualisation** : rendu PDF réel du rapport généré, sélecteur de version, **état distinct** Brouillon → Revu → Préparé → Communication enregistrée, mention « DOCUMENT NON REVU » conservée, rappel qu'aucune communication n'est automatique. La revue et la communication restent dans « Rapports et exports ».

## 7. Mesures des parcours
**Ce sont des mesures scriptées (navigateur piloté par un programme), pas des essais d'auditeurs.** Les durées machine (jusqu'à plusieurs secondes) contiennent des attentes volontaires et **ne représentent pas un temps humain** : elles ne sont pas comparées. Seules les interactions (clics, saisies, touches, comptées par le script), les changements de page et les erreurs sont retenus. Fichiers : `docs/ux/mesures_<résolution>.json`.

| Parcours | Interactions | Changements de page | Erreurs du script | Résolutions où exécuté |
|---|---|---|---|---|
| 1. Ouvrir la mission, identifier un travail prioritaire | 0 pour lire (1 clic pour l'ouvrir) | 1 | aucune | 1280×720, 1366×768, 1920×1080 |
| 2. Créer un entretien, répondre à 3 questions | 15 | 1 | aucune (après correction du script : attente du chargement des guides) | 1366×768 |
| 4. Modifier un processus | 3 (sélection, saisie, bouton Enregistrer actif) | 1 | aucune ; **enregistrement non exécuté** (processus validé : il archiverait la version) | 1366×768 |
| 5. Répondre à 3 questions du QCI | 17 | 1 | aucune | 1366×768 |
| 6. Examiner dix opérations d'une feuille | 15 (ouverture, focus, 9 flèches, détail) | 1 | aucune ; **lecture seule** (la seule feuille de la démo est revue, donc figée) | 3 résolutions |
| 10. Prévisualiser un rapport | 4 | 1 | aucune | 3 résolutions |
| 3. Documenter une observation | non mesuré | | | |
| 7. Consulter une preuve pendant un test | non mesuré (aucune cellule de la démo n'a de pièce rattachée) | | | |
| 8. Documenter une exception | non mesuré (feuille figée) | | | |
| 9. Créer un constat | non mesuré | | | |

Ressaisies : la personne répondante d'un entretien n'est saisie qu'une fois (test automatisé). Interruptions : aucune observée. **Aucune comparaison chiffrée avec l'ancienne interface** : l'ancienne version n'a pas été rejouée au script et je n'affirme pas de gain en nombre de clics.

**Effets sur la démo** : ces mesures ont écrit des données fictives dans la base de démonstration (trois entretiens dont un sans question, plusieurs réponses du QCI). Elles n'affectent ni le code ni les dossiers d'audit réels.

## 8. Captures
`docs/ux/screens/after_1280x720/`, `after_1366x768/`, `after_1920x1080/` : p1 cockpit, p2 entretiens, p3 QCI (détail ouvert), p4 cartographie, p5 feuille de test, p6 constats. Données de la démo, **non réduites** : 12 opérations, 63 questions, constats réels.
**Captures « avant »** : seules existent celles de `screens/before/` (accueil, prise de connaissance, évaluation, pour l'organisation précédente). **Il n'existe pas de capture « avant » pour le QCI, les entretiens, la feuille de test, la cartographie, les constats** : je n'en présente pas.

## 9. Défauts constatés et corrigés pendant ce lot
1. La feuille de test commençait sous la ligne de flottaison (compteurs, onglets, en-tête de test) → mode focus.
2. L'espace de cartographie était trop petit (rail + liste + barre) → sortie du rail, liste étroite, panneau de propriétés dédié.
3. Les liens de provenance affichaient « Contrôle 1 », « Risque 2 » → intitulés réels (cache partagé).
4. Message « feuille figée » perdu lors du refactor, détecté par un test existant → rétabli.
5. Effet React (`set-state-in-effect`) dans la grille → position dérivée.
6. Indicateur d'avancement de l'étape II trompeur → corrigé (§3).
7. Script de mesure : course au chargement des guides (non un défaut de l'application) → attente ajoutée.

## 10. Limites restantes
- Repères de la page « Évaluation du contrôle interne » (≈ 280 px) au-dessus de la feuille de test et du QCI : à réduire (barre unique ou rail) lors de la généralisation.
- La provenance joint les listes côté interface ; pas d'objets « résultat d'attribut », « réponse QCI » ni « document » comme noeud d'entrée propre.
- Panneau de provenance non redimensionnable à la souris sur tactile ; non testé au lecteur d'écran.
- Feuille de test : une seule feuille dans la démo (figée) : l'édition au clavier est vérifiée par tests automatisés, pas en conditions réelles d'un auditeur sur plusieurs dizaines d'opérations ; filtres non conservés au changement de page ; pas de tri ni de colonnes configurables ; raccourcis à une lettre limités à la cellule focalisée.
- Constats : création d'un constat et revue restent dans le centre de consolidation et l'onglet « Rapports et exports ».
- Cartographie : disposition automatique des boucles perfectible (moteur inchangé).
- Contraste : non mesuré à l'outil ; état « non testé » en gris clair (`·`) à surveiller.
- Aucun essai avec un auditeur.

## 11. Plan de généralisation (après validation de la direction)
1. Unifier `PageHeader`/`PageTitle`, extraire `FilterBar`, ajouter tri et colonnes configurables à `TableShell`, composant de revue commun.
2. Compacter les repères de l'étape III (rail ou barre unique) ; conserver filtres et position par écran.
3. Étendre la provenance (objets « résultat », « réponse QCI », « document ») et envisager un point d'entrée de lecture backend si le volume l'exige.
4. Migrer SoD, autorisations, contrôles informatiques, matrice sur le schéma liste + détail ancré.
5. Étapes 1, 4 (cycles, rapprochement), 5 à 7 ; « Travaux à revoir ».
6. Qualification : essais avec auditeurs, lecteur d'écran, contraste mesuré, grand écran.

## 12. Vérifications
Frontend : 168 tests verts (22 fichiers), `tsc` propre, `eslint` sans erreur (un avertissement : balise `<img>` de l'aperçu de document). Backend : 86 tests verts (LOT F, G, durcissement). Application de démonstration reconstruite et parcourue aux trois résolutions.
