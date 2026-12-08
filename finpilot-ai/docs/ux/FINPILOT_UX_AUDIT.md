# FinPilot — audit UX de l'existant

Périmètre examiné : navigation générale, accueil de mission, étape II (prise de connaissance), étape III (évaluation du contrôle interne, questionnaire QCI), éléments transversaux (barre du haut, tableaux, formulaires, états). Méthode : lecture du code frontend, puis parcours réel de l'application de démonstration (dossiers fictifs Sahel Négoce Distribution et Atelier Industriel du Fleuve) en 1366 × 768. Captures : `docs/ux/screens/before/` (avant) et `docs/ux/screens/after/` (après).

**Limites de cet audit.** Aucun test avec de vrais auditeurs. Les écrans de l'étape I (planification), des cycles, du rapprochement bancaire, des rapports et des imports ont été relus dans le code et ouverts, mais pas parcourus en profondeur : leurs constats sont marqués « à confirmer ». Les mesures ci-dessous sont comptées sur écran ou dans le code ; ce ne sont pas des chronométrages.

## 1. Constats, impact et état

Gravité : **A** bloque ou fait perdre du travail · **B** ralentit ou induit en erreur · **C** inconfort. « Traité » = corrigé dans les trois écrans pilotes ou dans le cadre commun ; « à propager » = même défaut ailleurs.

| # | Constat (observé) | Impact concret sur l'auditeur | G | État |
|---|---|---|---|---|
| 1 | Cinq « paniers » dont le contenu ne suit pas la méthode : l'évaluation du contrôle interne est rangée sous « Planification & Risques » avec 7 autres écrans ; l'étape « Mission & Cadrage » mélange documents, imports et accueil. | L'auditeur ne retrouve pas où se situe un travail dans la démarche ; le menu ne répond pas à « où suis-je ? ». | B | Traité (7 étapes) |
| 2 | Écrans historiques et nouveaux modules côte à côte sans distinction : « Prise de connaissance (notes libres) » / « Dossier de prise de connaissance » ; « Contrôle interne » / « Évaluation du contrôle interne ». | Risque de saisir au mauvais endroit. L'accueil affiche « Prise de connaissance : 0/7 sections rédigées » qui compte les *notes libres historiques*, pas le dossier réel (28 acteurs, 6 entretiens, 11 preuves) : l'avancement affiché est trompeur. | A | Étiquette « historique » posée ; **l'indicateur serveur reste à corriger** (hors périmètre : pas de changement de backend) |
| 3 | Bandeau « données fictives » en double (barre du haut + bandeau de contenu) et barre du haut sur deux lignes. | Le contenu utile commence à y = 200 px au lieu de 105 px sur un portable. | C | Traité |
| 4 | Accueil de mission : 5 cartes d'étape + 5 tuiles de chiffres + liste de missions ; une seule phrase « Par où commencer ». Rien sur les alertes, contradictions, décisions attendues. | Impossible de savoir en 10 secondes ce qui est urgent. Les 5 questions du poste de travail restent sans réponse. | A | Traité (cockpit) |
| 5 | Prise de connaissance : 14 boutons d'onglets sur deux lignes, sans regroupement ni compteurs. | L'auditeur ne voit pas ce qui est rempli ni ce qui attend ; 14 choix au même niveau. | B | Traité (rail groupé avec compteurs) |
| 6 | Entretiens : formulaire de création à sept champs affiché en permanence au-dessus de la liste ; chaque entretien est une carte avec **toutes** ses questions empilées, et chaque question porte cinq champs et cinq boutons. Un entretien de 10 questions ≈ 100 commandes à l'écran. | Défilement très long, perte de position, aucune vue d'ensemble de ce qui est répondu. La « Personne ayant répondu » est à ressaisir à chaque question. | A | Traité |
| 7 | Observations : formulaire de 14 champs sans libellé visible (texte indicatif qui disparaît à la saisie) au-dessus d'une liste de cartes. | Champs illisibles une fois remplis ; liste inexploitable au-delà de quelques observations. | A | Traité |
| 8 | Questionnaire QCI : quatre cartes de tableau de bord, un bandeau, un paragraphe, deux boutons, sept filtres : l'en-tête du tableau est **sous la ligne de flottaison** (au-delà de 768 px). | La tâche principale (répondre aux questions) n'est pas visible à l'ouverture. | A | Traité (tableau à y ≈ 460 px) |
| 9 | QCI : le détail d'une question s'ouvre **sous** le tableau. | L'auditeur perd sa position dans la liste pour répondre, puis remonte. | A | Traité (panneau ancré) |
| 10 | QCI : le formulaire de réponse présente douze champs d'un bloc (état, déclarant, justification, informations manquantes, trois listes de cases à cocher…). | La réponse essentielle (Oui/Non/N-A, fondement, observation) est noyée. | B | Traité (essentiel d'abord, compléments repliés, bouton Enregistrer toujours visible) |
| 11 | Vocabulaire interne exposé : « LOT C », « lot D »… dans des intitulés et textes visibles. | Mots sans sens pour l'auditeur. | B | Partiellement traité (QCI) ; **à propager** (≈ 10 fichiers de composants contiennent encore « lot » : à vérifier un par un entre libellé visible et commentaire) |
| 12 | Cartes très arrondies avec ombre partout, boutons d'action noirs, couleurs non codées (le bleu, le noir, l'ambre servent à tout). | Aucune hiérarchie visuelle ; les états ne se lisent pas par couleur. | C | Traité (tokens, orange = attention, rouge = blocage) |
| 13 | Champ « Intervenant » sans explication. | L'auditeur ne sait pas que ce nom est enregistré sur ses travaux et n'est pas authentifié. | B | Info-bulle ajoutée ; **l'authentification reste un chantier métier** (backlog B1) |
| 14 | Tableaux : en-têtes non fixes, pas de tri, pas de colonnes configurables, pas d'export en dehors du QCI, filtres perdus au changement d'écran. | Les registres volumineux (contrôles candidats, tests, constats) deviennent pénibles. | B | Partiel (en-tête fixe + densité sur QCI et Observations) ; **à propager** |
| 15 | Feedback d'enregistrement hétérogène (parfois rien, parfois un message), pas de signal de modification non enregistrée. | Doute sur ce qui est sauvegardé ; perte de saisie en quittant la page. | B | Partiel (entretiens : « Non enregistré », garde avant fermeture) |
| 16 | Aucun lien transversal « preuve → travaux qui l'utilisent → versions » depuis un objet métier ; l'historique des preuves n'est accessible que depuis Valider › Preuves. | Retrouver la preuve d'une conclusion demande de connaître le chemin. | B | **Non traité** (composant de provenance : voir plan) |
| 17 | Cartographie des processus : l'éditeur existe (React Flow) mais est incorporé dans une carte de la liste des processus. | Zone de dessin petite, pas de plein écran. | B | **Non traité** (à confirmer : écran non rouvert en profondeur) |
| 18 | Écrans de tests de conformité et de constats : onglets et formulaires génériques, pas de grille de travail. | Saisie lente, pas de navigation entre cellules. | B | **Non traité** |

## 2. Ce que l'audit n'a pas pu établir
- La vitesse réelle d'exécution des parcours par un auditeur (aucun chronométrage).
- Les écrans non rouverts en profondeur (étape I, cycles, rapprochement, rapports, imports) : leurs défauts supposés (formulaires longs, onglets multiples) sont des hypothèses fondées sur le code.
- L'accessibilité réelle au clavier et aux lecteurs d'écran : les composants du design system suivent les attributs ARIA de base (rôles, `aria-current`, `aria-label`, focus visible) mais aucun test avec un outil d'assistance n'a été fait.
- La lisibilité sur grand écran (seul 1366 × 768 a été vérifié).

## 3. Mesures comparatives sur écran (1366 × 768)

| Mesure | Avant | Après | Source |
|---|---|---|---|
| Hauteur occupée par les bandeaux et la barre du haut | ≈ 108 px, plus un second bandeau « fictives » dans le contenu | ≈ 72 px, un seul bandeau | captures |
| Début du contenu de la page d'accueil | titre à y ≈ 200 px | titre à y ≈ 105 px | captures `before/mission.png`, `after/mission.png` |
| Éléments d'action sur l'accueil | 1 lien « Par où commencer » | 4 à 7 actions classées, chacune à un clic de son écran | code `buildTodos` + tests |
| Onglets de la prise de connaissance | 14 boutons sur 2 lignes | 14 entrées regroupées en 4 familles, avec compteurs | captures |
| Commandes visibles pour répondre à 1 question d'entretien (entretien de 10 questions) | ≈ 100 | ≈ 5 (une question à la fois, compléments repliés) | code |
| Ressaisie de « Personne ayant répondu » | à chaque question | une fois par entretien (reprise de la question précédente) | test |
| QCI : en-tête du tableau | sous la ligne de flottaison (> 768 px) | y ≈ 460 px | captures |
| QCI : ouvrir une question | détail sous le tableau (défilement) | panneau à droite, tableau visible | captures |

---
## Mise à jour — défauts révélés par la qualification réelle (feuille de 100 opérations)
| Défaut | Impact | Correction |
|---|---|---|
| Saisie rapide : l'avance de focus attendait la réponse du serveur ; 20 touches « C » n'enregistraient que 3 opérations | Résultats perdus en silence | Avance immédiate ; une requête par cellule avec file de la dernière valeur |
| Chaque enregistrement relisait la grille entière (840 Ko) | Lenteur, risque d'écraser l'affichage | Relecture unique quand plus rien n'est en cours ; valeurs saisies affichées jusqu'à confirmation |
| Contestation d'un résultat calculé : valeur pré-remplie « exception » | Contestation par inadvertance | Choix explicite obligatoire (liste vide, bouton inactif) |
| Barre du haut chargeait deux tableaux de bord serveur de 2 à 3,5 s sur **tous** les écrans | Écrans gelés ≈ 30 s (régression introduite pendant ce lot) | La barre n'utilise que des lectures légères ; les indicateurs lourds restent au cockpit |
| Provenance : liste complète des tests (875 Ko, 1,3 s) | Ouverture lente | Index de lecture `tests-index` (14 Ko) |
| Aperçu de pièce : type de fichier non reconnu (nom d'origine non lu) | Pas d'aperçu PDF | Lecture de `original_name`/`mime` |
| Écran « Travaux à revoir » : attente de 11 sources avant d'afficher | Écran vide jusqu'à 30 s | Affichage progressif au fil des réponses |
| Icône ⓘ du cockpit sans rôle (axe : `aria-prohibited-attr`), référence de constat sélectionné à 4,35:1 (axe : `color-contrast`) | Accessibilité | `role="img"`, teinte plus foncée |
