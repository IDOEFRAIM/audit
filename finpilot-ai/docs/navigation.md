# Navigation et ergonomie

Règle d'or : **une seule source de vérité pour la navigation**. L'interface suit le déroulement d'une mission d'audit en cinq **paniers** chronologiques, présentés uniquement dans la barre latérale ; les **5 étapes d'avancement** de la mission sont ces mêmes cinq paniers. La logique métier ne change pas ; le seul ajout côté serveur est une lecture, le grand livre d'un compte.

| Panier = étape | Écrans (dans l'ordre méthodologique) |
|---|---|
| 1. Mission & Cadrage | **Accueil de la mission** · Dossiers & Paramètres · Imports · Versions de balance · Documents |
| 2. Planification & Risques | **Dossier de planification** · Prise de connaissance · Vue d'ensemble & Diagnostic · Planification & Seuils · Contrôle interne · Investigations |
| 3. Contrôle des Cycles | Contrôle des cycles · Rapprochement bancaire · Pièces & circularisation |
| 4. Synthèse & Supervision | Anomalies · Écarts d'audit · Points d'audit |
| 5. Rapports & Clôture | Rapports · Synthèse et clôture · Suivi des recommandations |

La définition unique est dans `frontend/lib/nav.ts`.

## Disposition
- **Barre latérale** : trois écrans épinglés, ceux qu'on consulte en continu (Vue d'ensemble & Diagnostic, Contrôle des cycles, Anomalies), puis les cinq paniers ; seul le panier actif est déplié, et un panier à écran unique s'ouvre directement (le panier 3 en a trois). Aucun raccourci ni statut technique en bas. Sur téléphone, elle se replie derrière ☰.
- **Barre supérieure fixe** (sur tous les écrans) : `● Dossier client ▾ › Mission active ▾ | période | seuil global | avancement n/5`, le champ Intervenant et ✨ Assistant Audit. Le point devant le dossier est vert quand le serveur d'analyse répond, rouge sinon.
- **Accueil de la mission** (`/audit`, destination de `/` et du logo) : les 5 étapes avec leur état factuel, « par où commencer » (la première étape non faite), les chiffres clés, les points bloquants avant clôture, puis la liste des missions. Les anciens écrans « Dossier » et « Paramètres » sont réunis dans **Dossiers & Paramètres** (`/dossiers`) ; les anciennes adresses y redirigent.
- **Vue d'ensemble & Diagnostic** (`/revue-analytique`) : vue d'ensemble, analyses financières et diagnostic en sections repliables.

## Contrôle des cycles : poste de travail en 3 colonnes
Chaque colonne défile seule ; tout reste visible côte à côte (écran large ; en colonne sur petit écran).
1. **Cycles (≈ 20 %)** : liste verticale, pastille de statut (À faire, En cours, Validé selon les procédures faites), avancement n/m et badge d'alerte « 2 ≥ seuil ». Un clic change de cycle.
2. **Feuille maîtresse (≈ 40 %)** : `Compte | Libellé | N | N-1 | Var %` du cycle choisi ; le détail (variation, part du seuil, mouvement du journal, signalements) est dans l'infobulle de la ligne. Un clic sur un compte ouvre son **grand livre** dans un tiroir : écritures du journal de la période de la mission, solde cumulé, totaux. C'est la lecture seule `GET /organizations/{org}/audits/{id}/ledger?account=…`, sans solde d'ouverture, qui l'indique.
3. **Diligences & visas (≈ 40 %)** : programme de travail du cycle avec les visas préparateur / revue, feuilles de travail et échantillons rattachés, tests d'écritures (section repliable) et le bouton **+ Proposer un ajustement**, qui ouvre le formulaire d'écart d'audit (écriture de correction, cycle déjà renseigné) sans quitter le cycle. L'écart apparaît ensuite dans Écarts d'audit.

## Lisibilité
- **Anomalies** : tableau compact (Gravité · Type · Compte & détail · Actions), les plus graves en tête ; détail et lignes sources dans un tiroir.
- **Mentions techniques dans une icône (i)** : limites de l'outil, « pas une fraude », « non certifié »… L'avertissement de mapping non validé reste signalé (icône ambrée + « Mapping simplifié, non validé »).
- **Statuts uniformes** : À faire, En cours, Anomalie détectée, Validé ; tableaux denses (montants à droite, chiffres tabulaires, survol).

## Raccourcis (non affichés dans le menu)
Alt+1 à Alt+5 : premier écran du panier (rappelé au survol du panier) · Alt+A : assistant · Échap : fermer un tiroir.

## Adresses d'audit
`/audit` (accueil), `/audit/connaissance`, `/audit/planification`, `/audit/controle-interne`, `/audit/cycles`, `/audit/rapprochement`, `/audit/demandes`, `/audit/ecarts`, `/audit/points`, `/audit/synthese`, `/audit/suivi`. La mission active est mémorisée par dossier client (stockage du navigateur) ; sans choix, la mission ouverte la plus récente est retenue.

## Vocabulaire
- « **Anomalies** » : signaux statistiques et contrôles qualité sur les données importées. « **Écarts d'audit** » : anomalies au sens des normes (*misstatements*) relevées par l'auditeur.
- « **Dossier client** » : l'entité suivie ; « **mission** » : une mission d'audit sur ce dossier.

## Limites connues
- Le serveur suit toujours 7 phases méthodologiques (dossier PDF, numérotation interne). L'interface les regroupe en 5 étapes sans rien recalculer : une étape est « faite » quand toutes ses phases le sont ; **Mission & Cadrage** n'a pas de phase propre et compte comme faite dès que la mission existe (période, devise et seuil provisoire saisis) : elle ne prouve pas que les imports ou documents sont complets.
- Le grand livre ne couvre que les dossiers ayant un journal importé ; pour une balance seule, il indique qu'il est indisponible.
- Le dossier de synthèse PDF emploie encore « Anomalies » pour les écarts d'audit.
- Dans Dossiers & Paramètres, la création d'un dossier existe à deux endroits (liste des dossiers et paramètres) ; leur fusion fonctionnelle n'a pas été faite.
- Mise en page vérifiée sur écran de bureau ; l'affichage téléphone n'a pas fait l'objet d'une revue détaillée.
