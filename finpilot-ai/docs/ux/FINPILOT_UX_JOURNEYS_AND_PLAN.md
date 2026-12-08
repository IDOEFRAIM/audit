# FinPilot — parcours, maquettes, risques et plan de refonte

## 1. Cartographie des douze parcours de référence
Pour chaque parcours : ce qui a été **mesuré** (compté sur l'écran réel ou dans le code), ce qui est seulement **analysé** (lecture du code, non rejoué), et les obstacles restants. « Actions » = clics et saisies obligatoires ; « écrans » = changements de page ; « ressaisies » = information déjà connue du logiciel que l'auditeur retape. Aucun chronométrage.

| # | Parcours | Statut | Avant → après (pilotes) | Obstacles restants |
|---|---|---|---|---|
| 1 | Ouvrir une mission et comprendre son état | **Mesuré** | 0 clic de lecture dans les deux cas ; avant : état en 5 cartes + 5 chiffres, aucune priorité, indicateur « prise de connaissance » trompeur. Après : 4 à 7 actions classées (blocage, contradiction, alerte, décision, reprise), chacune à 1 clic de son écran ; fil d'Ariane et menu à 7 étapes | L'indicateur d'avancement de l'étape 2 vient du serveur et compte les notes libres historiques (hors périmètre backend) |
| 2 | Identifier un risque nécessitant un travail | Analysé | Le cockpit signale contradictions et points ouverts ; le registre des risques reste dans « Prise de connaissance › Risques » | Pas de vue transversale des risques non couverts |
| 3 | Préparer et réaliser un entretien | **Mesuré** | Menu → *Entretiens* (2 clics, identique). Avant : formulaire de 7 champs toujours visible, cartes de questions empilées ; la personne répondante se ressaisit à chaque question. Après : « Préparer un entretien » (tiroir : 1 champ requis + 3 sélecteurs), liste, questions et éditeur ensemble ; 1 ressaisie évitée par question | Pas de gabarit de compte rendu ; documents demandés non reliés au suivi documentaire |
| 4 | Documenter une observation | **Mesuré** (formulaire) | Avant : 14 champs sans libellé visible. Après : tiroir avec 4 champs, pratique observée, comparaison, explication ; 8 champs complémentaires repliés ; liste en tableau avec pastille de comparaison | La conversion observation → point à approfondir n'est pas reprise (existe côté entretiens) |
| 5 | Consulter et modifier une cartographie | Analysé | Non traité : l'éditeur est dans une carte de la liste des processus | Plein écran, minimap, propriétés, bibliothèque d'éléments (voir maquette B) |
| 6 | Consolider un contrôle | Analysé (pass précédente) | Décision inline avec motif à côté de l'action (étape 3) | Hors pilotes |
| 7 | Répondre au QCI avec les connaissances disponibles | **Mesuré** | Avant : tableau sous la ligne de flottaison, détail sous le tableau (défilement aller-retour), 12 champs d'un bloc. Après : tableau à y ≈ 460 px, détail à droite sans perdre la position, essentiel visible (Oui/Non/N-A, fondement, observation), Enregistrer toujours visible, ← → pour enchaîner | Le panneau « Informations de l'étape II » (ce que le dossier dit déjà) est en bas du panneau : à remonter près de la question |
| 8 | Préparer et exécuter un test | Analysé | Non traité | Grille de saisie (maquette A) |
| 9 | Documenter une exception | Analysé | Non traité | Idem |
| 10 | Formuler un constat | Analysé (pass précédente) | Fiche en sections repliables (étape 3) | Liste + détail + prévisualisation (maquette C) |
| 11 | Soumettre un travail à revue | Analysé | Revue par module, vocabulaire variable (« En revue », « Revu », « Validé ») | Composant de revue commun |
| 12 | Générer les livrables | Analysé | Exports dispersés (QCI, rapports, synthèse) | Centre de livrables par étape |

## 2. Maquettes proposées (écrans non encore construits)
Les trois écrans pilotes sont opérationnels (captures `screens/after/`). Les maquettes ci-dessous sont des **propositions à valider**, pas du code.

**A. Tests de conformité — feuille de travail**
```
┌ Programme › Achats › Triple rapprochement ─────────── [Exporter] [Soumettre à revue] ┐
│ Échantillon : 25 pièces · tirage du 12/11 · graine 4821 (reproductible)               │
├────────────────────────────────────────────────────────────┬──────────────────────────┤
│ N°  Pièce        Att.1 Att.2 Att.3 Att.4  Exception? Preuve │ Détail de la ligne 14     │
│ 12  F-0912        ✓     ✓     ✗     ✓      ● Oui      PDF   │ Attribut 3 : bon de       │
│ 13  F-0913        ✓     ✓     ✓     ✓      —          PDF   │ réception absent          │
│ 14 ▶F-0914        ✓     ✓     ✗     ✓      ● Oui      —     │ [Documenter l'exception]  │
│ (Tab/flèches : cellule suivante · Espace : coche · Échap : fermer)                      │
├────────────────────────────────────────────────────────────┴──────────────────────────┤
│ Statistiques descriptives : 25 testés · 2 exceptions (8 %) · aucune conclusion calculée │
│ Conclusion de l'auditeur : [ ………………………………… ]            Revue : à faire              │
└───────────────────────────────────────────────────────────────────────────────────────┘
```
**B. Cartographie** : zone de dessin pleine largeur ; barre d'outils fixe en haut (sélection, ajouter, relier, zoom, ajuster, plein écran) ; bibliothèque d'éléments à gauche (repliable) ; panneau de propriétés à droite (ouvert sur sélection) ; minimap en bas à droite ; sélecteur de processus en tête. Réutilise `process-flow.tsx` (React Flow) sans réécriture du moteur.

**C. Constats et rapport** : liste des constats à gauche (état, sévérité, cycle) ; fiche à droite en sections (décrire, qualifier, recommandations, revue) ; onglet « Prévisualisation du rapport » (rendu PDF réel) ; preuves liées en pied de fiche.

**D. Panneau de provenance (transversal)** : tiroir à droite ouvert depuis tout objet (réponse, résultat, constat) : risque → objectif → contrôle → procédure → déclaration → observation → document → preuve → version → contradiction → historique → état de revue. L'alerte « preuve modifiée » y reste visible avec le bouton de réexamen explicite (aucun bouton « ignorer »). Ouvre en superposition : le travail en cours n'est pas perdu.

## 3. Risques de régression
| Risque | Parade |
|---|---|
| Un écran perdu dans la nouvelle navigation | Test automatisé : 11 adresses clés présentes ; chaque adresse unique ; adresses existantes inchangées |
| Un garde-fou masqué par simplification (ex. « Oui ne démontre rien », réexamen explicite) | Textes conservés (tests QCI inchangés sur ces mentions) ; revue manuelle à chaque écran migré |
| Brouillons perdus à la fermeture | `useUnsavedGuard` + « Non enregistré » ; à étendre aux autres formulaires |
| Compartimentation du clavier (tiroirs, panneaux) | Échap testé ; focus à vérifier avec un outil d'assistance (non fait) |
| Régression visuelle sur les écrans non migrés (couleur marine, cartes à petits rayons appliquées globalement) | Contrôle visuel de chaque écran à la migration ; aucune logique modifiée |
| Désalignement serveur / interface sur l'avancement (cf. constat 2) | Corriger la source dans une étape backend dédiée, jamais masquer |
| Suppression des deux kits concurrents trop tôt | Unifier `control-ui.tsx` et `ds.tsx` après validation de l'orientation |

Vérifications faites : frontend : 162 tests verts (20 fichiers), `tsc` et `eslint` propres, application de démonstration parcourue dans le navigateur à 1366 × 768. **Non fait** : tests sur lecteur d'écran, test sur grand écran, essai avec des utilisateurs.

## 4. Propagation — lot 1 (après validation de l'orientation)
Fait : Organisation (tableau + tiroir de création), Procédures (création en tiroir, champs complémentaires repliés, liste conservée), vocabulaire interne retiré d'un texte visible (autorisations). Tests : 162 verts. **Reste, dans l'ordre du plan ci-dessous** : socle commun, panneau de provenance, tests de conformité, SoD/autorisations/IT, processus et cartographie, étapes 1 et 5 à 7, espace « Travaux à revoir ». Les fiches de procédure restent denses (étapes, règles, matrice) : à reprendre avec le panneau de détail.

## 5. Plan de refonte progressive
1. **Validation** de l'orientation sur les trois pilotes (cette livraison). Aucun commit sans accord.
2. **Socle** (court) : unifier `control-ui.tsx` dans `ds.tsx` ; tableau de travail à colonnes configurables, tri et filtres persistants ; composants de revue et d'historique ; modale de confirmation.
3. **Panneau de provenance** (D) et unification des alertes de preuve.
4. **Étape 3, suite** : Programme et feuille de tests de conformité (A), SoD/autorisations/IT en liste + détail ancré, matrice.
5. **Étape 2, suite** : procédures, processus et cartographie (B), risques, preuves ; conversion observation → point à approfondir.
6. **Étape 1** : planification en parcours (objectifs, risques, cycles, calendrier, équipe, programme).
7. **Étapes 5 à 7** : constats et rapport (C), suivi.
8. **Espace mission** : « Travaux à revoir » (écran transversal), calendrier, livrables par étape.
9. **Qualité** : accessibilité clavier et lecteur d'écran, grand écran, essais avec auditeurs, ajustements.
Chaque étape se livre écran par écran, avec ses tests et ses captures avant/après.

---
## Mise à jour — généralisation
Parcours rejoués avec écritures réelles : feuille de 100 opérations (saisie, exception, calcul confirmé et contesté, pièces, panne réseau, rechargement, soumission) et cartographie (brouillon et validée). État des 20 parcours de référence : `FINPILOT_UX_QUALIFICATION_MATRIX.md` §1. Ordre de reprise : `FINPILOT_UX_RESIDUAL_BACKLOG.md` §D.
