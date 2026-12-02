# Outil d'audit — mission complète

**Statut : implémenté et vérifié techniquement (tests automatisés, serveur pilote, navigateur) sur des données fictives. Aucun auditeur ni comptable n'a validé l'outil, sa bibliothèque de procédures ou ses seuils.** Rien n'est commité.

## Ce que fait l'outil
Le moteur **calcule et dépiste** de façon déterministe et reproductible (Decimal, aucun LLM). **L'auditeur décide** : choix des seuils, conclusions, visas, décisions sur les anomalies, conclusion de mission. L'outil ne rédige aucune opinion et n'affirme aucune conformité (ISA, normes locales, SYSCOHADA).

Il couvre aussi la demande « médecin des entreprises » côté analyse financière, avec deux outils existants : le diagnostic de performance (contributions au résultat compte par compte) et le tableau emplois-ressources (utilisation du capital et des emprunts). Voir la dernière section.

## Démarche en 7 étapes
> **Navigation (mise à jour)** : les « onglets » ci-dessous sont maintenant des écrans distincts regroupés en paniers ; l'onglet « Anomalies » de l'audit s'appelle **« Écarts d'audit »**, et les feuilles maîtresses, le programme et les travaux se consultent en écran partagé (« Révision par cycle »).
Les écrans d'audit (voir [navigation.md](navigation.md) : paniers, adresses `/audit/...`) suivent la méthodologie d'une mission, avec un bandeau d'avancement factuel (comptage de ce qui est saisi, sans jugement de qualité) :

| Étape | Où dans l'outil |
|---|---|
| 1. Planification | Onglet Planification (seuils, cycles, périodes) |
| 2. Prise de connaissance | Onglet **Prise de connaissance** : 7 sections rédigées par l'auditeur (activité, organisation, environnement, systèmes, parties liées, travaux antérieurs, risques identifiés) |
| 3. Évaluation du contrôle interne | Onglet **Contrôle interne** : matrice risque / contrôle par cycle, niveau de risque, conception et fonctionnement appréciés par l'auditeur, lien optionnel vers une procédure |
| 4. Tests d'audit | Feuilles maîtresses, Programme, Travaux et échantillons |
| 5. Analyse des constats | Anomalies, Points d'audit |
| 6. Rapport d'audit | Synthèse (points bloquants, conclusion, clôture, dossier PDF) |
| 7. Suivi des recommandations | Onglet **Suivi des recommandations** : journal en ajout seul (statut, responsable, échéance, note), **possible après la clôture** puisque le suivi suit le rapport |

Règles : les étapes 2, 3 et 7 sont saisies par l'auditeur, l'outil ne conclut rien sur le contrôle interne. Un point d'audit doit être « communiqué » pour être suivi. « En retard » veut dire seulement échéance dépassée sans mise en œuvre ni abandon. Ces étapes ne bloquent pas la clôture. Le dossier PDF reprend la prise de connaissance (section 2), le contrôle interne (section 3) et le suivi des recommandations (avant la conclusion), dans l'ordre de la démarche ; le suivi y est daté du jour de génération puisqu'il évolue après la clôture. Migration `0010` (colonne `knowledge`, tables `audit_control` et `audit_followup`, non destructive ; sauvegardes `finpilot.db.bak-before-0010`).

Page **Audit** : une mission s'ouvre en 10 onglets (les trois nouveaux sont décrits ci-dessus ; les sept autres ci-dessous).

| Onglet | Contenu |
|---|---|
| **Synthèse** | Tableau de bord : seuils, avancement du programme et des revues, feuilles conclues, cumul des anomalies non corrigées par rapport au seuil, points d'audit, **liste des points bloquants**, clôture avec conclusion de l'auditeur, dossier PDF, export CSV |
| **Planification** | Repères chiffrés du dossier avec leur provenance : produits, charges, résultat (journal ou balance), total de l'actif, capitaux propres (balance et classification déclarée). L'auditeur choisit le repère et les % ; le moteur calcule le seuil global, le seuil de travail et le seuil d'insignifiance. Choix des balances N et N-1. Cycles d'audit |
| **Feuilles maîtresses** | Par cycle et par compte : N-1, N, variation, % du seuil de travail, mouvement du journal ; contrôles balance/journal, continuité ouverture N = clôture N-1, équilibre des balances, comptes non affectés ; filtre « comptes signalés » ; peut être figée en feuille de travail |
| **Programme** | Bibliothèque de 32 procédures par cycle et par assertion (12 reliées à un test automatique), procédures libres, statut, conclusion, justification « non applicable », **visas préparateur puis réviseur (deux personnes distinctes)** |
| **Travaux et échantillons** | 14 tests d'écritures (dont « Écritures sans pièce justificative », voir [documents.md](documents.md)) ; taille d'échantillon par unités monétaires (MUS) ; tirage reproductible ; saisie des valeurs auditées ; **évaluation statistique** ; feuilles de travail avec revue nominative |
| **Anomalies** | Écriture de correction proposée (lignes au débit et au crédit, équilibrée) ; **effets sur le résultat et les capitaux propres calculés** ; nature (factuelle, de jugement, extrapolée) ; décision de l'entité (corrigée / non corrigée) ; cumul net et brut par rapport au seuil global |
| **Points d'audit** | Constat, risque, recommandation, réponse de la direction, statut (lettre de recommandations) |

## Calculs (tous reproductibles)
- **Seuils** :
  - seuil global = repère × % ;
  - seuil de travail = seuil global × % ;
  - seuil d'insignifiance = seuil global × %.

  Les fourchettes affichées (0,5 à 1 % des produits, 5 à 10 % du résultat, 1 à 2 % de l'actif…) sont des repères de pratique couramment cités, **non normatifs**. Un repère indisponible l'est avec son motif, jamais à zéro. Les tests utilisent le seuil de travail dès qu'il est planifié.
- **Feuilles maîtresses** :
  - l'écart balance/journal est le mouvement de la balance N (ou, à défaut, la variation des soldes pour les comptes de bilan et le solde N pour les comptes de gestion) moins le mouvement net du journal ;
  - l'écart d'ouverture est l'ouverture N moins la clôture N-1. Si l'export met des zéros partout dans l'ouverture alors que N-1 a des soldes, l'ouverture est jugée **non renseignée** : le contrôle est non vérifiable plutôt qu'une alerte par compte ;
  - un contrôle impossible est affiché « non vérifiable », jamais « OK ».
- **Tests d'écritures (13)** :
  - écritures déséquilibrées ;
  - doublons, y compris une **ligne répétée dans une même pièce** ;
  - trous de numérotation ;
  - montants ronds ;
  - fin de période ;
  - lignes ≥ seuil ;
  - libellé absent ;
  - Benford (≥ 300 montants) ;
  - **paires de comptes rares** (racine débit vers racine crédit, part des pièces ≤ seuil %) ;
  - **libellés sensibles** (liste modifiable, sans accents ni casse) ;
  - **montants juste sous un seuil** ;
  - **écritures du week-end** ;
  - **contre-passations après clôture** : une pièce des N jours avant la clôture, dont l'inverse exact est passé dans les N jours après.
- **MUS** :
  - facteurs de fiabilité de Poisson calculés par dichotomie (2,9957 / 4,7439 / 6,2958 à 95 %) ;
  - taille n = ⌈ valeur comptable × UL(0) / erreur tolérable ⌉, et intervalle = erreur tolérable / UL(0) ;
  - évaluation selon la méthode « cell » : précision de base, anomalies extrapolées (taux × intervalle), éléments clés au montant réel, limite supérieure d'anomalies (UML) = précision de base + Σ anomalie extrapolée × (UL(k) − UL(k−1)) + éléments clés ;
  - surévaluations et sous-évaluations évaluées séparément, puis comparées à l'erreur tolérable ;
  - un élément non audité bloque l'évaluation.
- **Anomalies** :
  - effet sur le résultat = Σ (crédit − débit) des lignes de gestion ;
  - effet sur les capitaux propres = cet effet + Σ (crédit − débit) des lignes de capitaux propres ;
  - le cumul compte les anomalies non corrigées et non tranchées, hors insignifiantes, en net et en brut.

## Règles de contrôle interne de l'outil
- **Feuilles de travail** : le résultat est figé et rattaché à la version des données. La feuille est marquée « version antérieure » si les données changent ; rejouer le test crée une nouvelle feuille. Une feuille d'une version antérieure est classée **impactée** (à revoir ou à refaire), **non impactée** (les données qu'elle utilise sont identiques) ou **remplacée** (une feuille identique existe sur la version courante) : voir [versions-balance.md](versions-balance.md).
- **Visas** : le préparateur vise une procédure terminée avec conclusion, ou non applicable avec justification. Le réviseur doit être une autre personne, et vise après le préparateur. Toute modification d'une procédure efface ses visas.
- **Clôture** : refusée tant qu'il reste :
  - une feuille sans conclusion, ou conclue sur des données antérieures **impactées** par les changements (une feuille non impactée ou remplacée ne bloque plus) ;
  - une procédure non terminée ou non visée deux fois ;
  - une anomalie sans décision.

  Elle exige la conclusion rédigée par l'auditeur (au moins 10 caractères). Une mission clôturée est immuable.
- **Données manquantes** : jamais remplacées par zéro.

## Dossier de synthèse (PDF)
Il comprend :
1. Mission et seuils, avec la provenance du repère et la justification.
2. Programme de travail et visas.
3. Feuilles maîtresses : totaux par cycle et contrôles.
4. Feuilles de travail et conclusions.
5. Anomalies et cumul.
6. Points d'audit.
7. Conclusion saisie par l'auditeur.

Le PDF porte la mention « PROVISOIRE » tant que la mission est ouverte, et un avertissement : ce n'est ni un rapport d'audit ni une opinion.

## Vérifications réelles
- **Backend** : 317 tests ; ruff et mypy sans erreur. Les modules d'audit totalisent 24 tests ; les valeurs attendues sont calculées à la main, notamment :
  - facteurs de Poisson ;
  - taille MUS de 60 pour 1 000 000 / 50 000 à 95 % ;
  - UML de 36 879,40 dans un cas à quatre éléments ;
  - seuils 25 222 / 18 916,50 / 1 261,10 ;
  - écarts balance/journal et d'ouverture ;
  - chacun des 5 nouveaux tests d'écritures ;
  - visas et séparation des intervenants ;
  - effets des anomalies ;
  - clôture complète et contenu du PDF ;
  - migrations `0007` et `0008` (montée et retour arrière, données conservées).
- **Frontend** : 38 tests (5 pour l'audit : bloquants, conclusion nominative, planification, écriture de correction) ; lint et typecheck sans erreur.
- **Serveur pilote, dossier Groupe Horizon** (balances 2023-12 et 2024-12) :
  - repère total de l'actif 10 000 000 ;
  - seuils 200 000 / 140 000 / 10 000 ;
  - 4 variations au-dessus du seuil de travail ;
  - balance/journal et ouverture « non vérifiable » avec motif ;
  - programme chargé (31 procédures) ;
  - PDF généré (3 pages) et relu en texte.
- **Navigateur** (pilote) : onglets Synthèse, Feuilles maîtresses, Programme, Travaux et Anomalies.
  - Travaux : taille MUS de 89 éléments et intervalle de 333 811,80, pour 29 490 000 au seuil de travail de 1 000 000.
  - Anomalies : écriture de correction saisie à l'écran, effet de +20 000 sur le résultat calculé.
- **Défaut trouvé en vérifiant, puis corrigé** : l'évaluation d'un échantillon tiré avant cette version échouait (erreur serveur, champ « amount » absent). La valeur comptable est désormais débit + crédit dans ce cas ; un test de non-régression couvre le correctif.

## Limites
1. **Normes et validation** : aucun référentiel normatif ; bibliothèque et cycles génériques (préfixes inspirés du SYSCOHADA, simplifiés), à valider et adapter par un professionnel.
2. **Pièces justificatives** : pas de pièces jointes aux feuilles de travail ; circularisation et pièces demandées : [pieces-circularisation.md](pieces-circularisation.md) ; le rapprochement bancaire (relevé CSV/XLSX) est décrit dans [rapprochement-bancaire.md](rapprochement-bancaire.md).
3. **Échantillonnage** :
   - MUS sans erreur attendue pour le calcul de la taille ;
   - l'échantillon aléatoire simple est évalué sans extrapolation ;
   - pas d'échantillonnage par attributs (tests de contrôles).
4. **Évaluation des risques** : pas d'évaluation formalisée des risques inhérents et liés au contrôle, ni de matrice risques/assertions.
5. **Intervenants** : outil mono-utilisateur local. Les noms (préparateur, réviseur, décideur) sont déclaratifs, sans authentification ; ce n'est pas une piste d'audit infalsifiable. Les modifications d'une procédure ne sont pas historisées (seul l'effacement des visas est garanti).
6. **Données** : feuilles maîtresses limitées à une devise, à la balance N et N-1 choisies et au journal de la période de la mission.
7. **Navigateur** : l'onglet Points d'audit est couvert par les tests mais n'a pas été parcouru à la main ; volumétrie non mesurée pour l'audit.

## Questions à poser au comptable
1. Quel type d'audit : légal, contractuel, révision, audit interne ? Quel référentiel de programme de travail ?
2. La bibliothèque de 32 procédures et les 14 tests couvrent-ils vos contrôles habituels ? Lesquels manquent ?
3. Comment fixez-vous le seuil de signification (repère, %) ? Les fourchettes affichées vous conviennent-elles ?
4. Quels intervenants faut-il gérer (assistant, chef de mission, associé) ? Faut-il un contrôle d'accès réel ? Cela sortirait du mode mono-utilisateur.
5. Quel format de livrable : dossier de synthèse, lettre de recommandations, Word ?

## Analyse financière (« médecin des entreprises »)
Le diagnostic financier complète l'audit :
- variations et contributions au résultat compte par compte ;
- dimensions de bilan ;
- tableau **emplois-ressources** : chaque poste du bilan est emploi ou ressource ; il est réconcilié (Σ emplois = Σ ressources) seulement si la classification est complète et le rapprochement FRNG − BFR = trésorerie nul ; il montre la structure des ressources et isole le résultat quand les deux balances le contiennent.

L'origine interne ou externe d'une variation et le « financé par » ne sont jamais déduits : c'est le jugement de l'auditeur.
