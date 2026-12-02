# Versions de balance et feuilles de travail périmées

Écran **Versions de balance** (panier 1, `/audit/versions`). Déterministe, sans LLM, lecture seule, **aucune migration**.

Le client envoie souvent plusieurs versions corrigées de sa balance (V1, V2, V3) sans dire ce qui a changé. Chaque import qui modifie les données crée une version du dossier ; cet écran répond à deux questions : *qu'est-ce qui a changé*, et *quelles feuilles de travail faut-il refaire*.

## Journal des écarts entre versions
- Par défaut : la version précédente contre la version courante ; deux listes permettent de choisir deux versions quelconques, et une liste de choisir la période de balance (par défaut la période N retenue en planification).
- Liste des comptes **créés**, **supprimés** ou **modifiés** (solde de clôture, ou ouverture/mouvement si le solde de clôture est inchangé), triés par écart absolu décroissant, avec le drapeau « ≥ seuil de travail ». Les comptes inchangés ne sont pas listés mais comptés.
- Un compte créé ou supprimé est comparé à un solde nul (il n'existait pas) ; un solde de clôture incomplet donne un écart non calculable, jamais zéro.
- **Impact indicatif sur le résultat** : produits − charges d'après les comptes de gestion du référentiel, soldes de clôture des deux versions. Non calculable (avec le motif) si le référentiel n'est pas configuré ou si un solde est incomplet. Deux balances équilibrées ont une somme d'écarts nulle : c'est l'impact sur le résultat qui renseigne, pas l'écart net.
- Les fichiers ajoutés et retirés entre les deux versions sont rappelés.

## Feuilles de travail face à la version courante
Chaque feuille calculée sur une version antérieure est classée :

| État | Signification | Bloque la clôture |
|---|---|---|
| **Impactée** | Les données qu'elle utilise ont changé : à revoir ou à refaire. | Oui (si elle était conclue) |
| **Non impactée** | Les données qu'elle utilise sont identiques : son résultat serait le même. | Non |
| **Remplacée** | Une feuille de même nature et de mêmes paramètres existe sur la version courante. | Non (la nouvelle feuille doit, elle, conclure) |

Règles, par type de feuille :
- **Tests d'écritures et échantillons** : impactés si le **contenu** des lignes du journal de la mission (période, devise, avec les jours qui suivent la clôture pour les tests qui les lisent) a changé. Un changement de balance seul ne les touche pas ; un réimport qui ne change que l'ordre des lignes n'est pas une modification.
- **Feuilles maîtresses** : impactées si la balance d'une des périodes N ou N-1 de la feuille a changé (comptes cités), ou si le journal de la mission a changé.
- **Prudence** : règles de calcul ou référentiel modifiés, données historiques absentes ou type de feuille inconnu → impactée. Jamais « non impactée » en cas de doute.

Rien n'est supprimé ni modifié : une feuille remplacée ou non impactée reste consultable avec son résultat figé, son historique de conclusions et sa version d'origine. Une feuille sans conclusion bloque toujours la clôture, sauf si elle est remplacée.

## API
`GET /organizations/{org}/audits/{id}/versions` (versions et fichiers) · `GET …/versions/compare?from_id=&to_id=&period=` · la liste `GET …/workpapers` porte désormais un champ `impact` (`state`, `reasons`, `superseded_by`). Les points bloquants du tableau de bord et de la clôture utilisent ce classement.

## Limites
- Comparaison des **soldes de balance** et du **contenu du journal** de la mission ; les documents, les décisions de rapprochement et les confirmations ne sont pas comparés (leurs propres écrans signalent « données réimportées »).
- Une feuille de test dont le résultat dépend de lignes hors de la période de la mission n'est pas évaluée au-delà de 90 jours après la clôture.
- « Remplacée » compare le type de feuille et ses paramètres (hors graine d'échantillon) : deux tests de paramètres différents ne se remplacent pas.
- L'impact sur le résultat n'est pas une conclusion d'audit ; il n'est pas calculé sur les capitaux propres ni sur les seuils (non demandé à ce stade).
