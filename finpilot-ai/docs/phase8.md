# Phase 8 — Diagnostic financier et investigation comptable (tranches : performance, puis bilan)

**Statut : tranche 1 (performance, étapes 1 à 5) et étape 6 (bilan : liquidité, structure, BFR, trésorerie, sur balance avec classification explicite) réalisées. Le diagnostic financier n'est PAS un verdict global** : la solvabilité reste « Non évalué », plusieurs indicateurs restent non calculables (voir plus bas), et les dimensions de bilan n'existent que si l'utilisateur a déclaré une classification pour son dossier. Aucune validation par un comptable n'a eu lieu ; aucun scénario ci-dessous n'est validé par un expert.

## Lot A — Audit de l'existant (avant la tranche)
| Capacité | Existante | Fiable | À améliorer | À créer / fait dans cette tranche |
|---|---|---|---|---|
| Analyse du résultat | oui (indicateurs, comparaison, investigation par compte) | oui (tests, réconciliation exacte) | limitée à 2 périodes | **Fait** : diagnostic multi-périodes, décomposition produits/charges |
| Marges | oui (marge commerciale 701−601, taux de marge nette) | oui sous hypothèse de mapping | dépend du mapping 701/601 non validé | Reprises telles quelles comme faits (aucune formule nouvelle) |
| Liquidité | partielle (ratio de liquidité générale) | non : dettes à court terme non définies (`current_liabilities_prefixes` vide) | classification courant / non courant | **À créer (étape 6)** |
| Solvabilité | non | — | — | À créer (étape 6) |
| BFR | partielle (BFR d'exploitation simplifié, balance seule) | limitée | séparation dettes d'exploitation / financières | À améliorer (étape 6) |
| Trésorerie | partielle (soldes 52/53/57, balance seule) | limitée | évolution par période | À créer (étape 6) |
| Évolution pluriannuelle | non (2 périodes) | — | — | **Fait** : suite de pas séquentiels, N/N-1 mensuel, ruptures, lacunes |
| Décomposition des variations | oui (par compte) | oui | niveau intermédiaire absent | **Fait** : rubriques (2 chiffres) et composantes produits/charges |
| Investigation des comptes | oui | oui | — | Étendue (composantes, rubriques, constats croisés) |
| Investigation des écritures | oui (3 principaux comptes, 10 lignes) | oui | extrait seulement | Inchangée |
| Anomalies | oui (règles déterministes + signaux statistiques) | oui | pas de statut unifié « confirmée par un humain » | Inchangé ; rattachement aux enquêtes existant |
| Sources et preuves | oui (SHA-256, lignes source, version) | oui | types de preuves non unifiés | **Partiel** : faits, constats et dimensions typés (voir Lot E) |

## Architecture réalisée
- `backend/app/diagnostic/` : `models.py` (contrats), `engine.py` (fonctions pures : comparabilité, variations, décomposition, statuts, certitude), `service.py` (lecture des données d'UNE version, constats, dimensions, enregistrement). 100 % déterministe, hors ligne, sans LLM.
- Enregistrement dans le système de versions existant : table `analysis_run`, `kind = "diagnostic"`. Statuts de fraîcheur identiques aux autres analyses (à jour / partiellement impactée / obsolète / non reproductible) ; relance = nouvelle analyse, l'ancienne est conservée. Un diagnostic sur périodes choisies n'est « partiellement impacté » que si un import hors de ces périodes change.
- Notes de l'utilisateur : table `analysis_note` (migration `0005`, additive, retour arrière testé), ajout seul, rattachée à la version de l'analyse ; le résultat figé n'est jamais modifié.
- Investigation étendue (`app/investigation/`) : `rubriques` (niveau Indicateur → Rubrique → Compte), `components` (Δrésultat = Δproduits − Δcharges), constats croisés « produits en hausse, résultat en baisse » ; champs ajoutés avec valeurs par défaut (anciennes analyses enregistrées toujours lisibles).
- Rapport éditable : sections « Diagnostic de performance » et investigations, observations de l'utilisateur reprises avec la mention « non calculées par le moteur » ; un diagnostic calculé sur une autre version est refusé (409) ; la révision relance le diagnostic.
- Interface : page **Diagnostic financier** (périodes, seuil, dimensions, lecture des périodes, pas de comparaison, constats, non évalué, observations, lien vers le rapport), page Investigations enrichie (décomposition, rubriques, observations, pré-remplissage depuis le diagnostic), sélection des diagnostics dans « Rapports ».

## Capacités réellement disponibles
- Lecture des produits, charges, résultat par période, avec état (`ok`, `incomplete`, `no_movement`) ; une période sans mouvement n'est jamais lue comme zéro.
- Variations entre périodes consécutives et N/N-1 (mensuel), statuts de variation (définie, référence nulle, période sans mouvement, données insuffisantes), signalement des variations supérieures au seuil de travail (30 % par défaut, configurable, non normatif).
- Décomposition exacte du résultat : comptes contributeurs, rubriques, composantes produits/charges ; réconciliation vérifiée en `Decimal`.
- Structure des charges (rubriques, concentration), qualité des données (périodes incomplètes, sans mouvement, anomalies ouvertes de gravité élevée), certitude justifiée par dimension.
- Pour chaque dimension non évaluée : prérequis manquants. Pour les indicateurs non calculables (marge brute, valeur ajoutée, EBE, résultat d'exploitation, résultat financier, résultat net) : raison et prérequis.

## Formules
| Élément | Formule |
|---|---|
| Produits | −Σ(débit − crédit) des comptes de produits du mapping (classe 7 par défaut) — **ce n'est pas un « chiffre d'affaires »** établi |
| Charges | Σ(débit − crédit) des comptes de charges du mapping (classe 6 par défaut) |
| Résultat | Produits − Charges (activités ordinaires, classe 8 exclue) |
| Variation | valeur(B) − valeur(A) ; % = variation / \|valeur(A)\| × 100, non définie si A = 0 ou période sans mouvement |
| Décomposition | Δrésultat = Δproduits − Δcharges ; Σ contributions des comptes = Δrésultat (exact) |
| Rubrique | regroupement des comptes par 2 premiers chiffres ; libellés indicatifs (mapping non validé) |
| Statut d'une dimension | règles décrites dans `engine.trend_status` : (1) aucune variation interprétable → données insuffisantes ; (2) dernier pas interprétable défavorable → dégradation observée ; (3) variation défavorable antérieure, pas non interprétable ou donnée à confirmer → à surveiller ; (4) sinon favorable selon les indicateurs disponibles |
| Défavorable | produits ou résultat en baisse, charges en hausse |
| Certitude | « insuffisante » (une période ou non réconcilié), « limitée » (données à confirmer), « moyenne » au mieux ; toujours plafonnée par le mapping non validé |
Aucun score global, aucun verdict (« saine », « insolvable »…). Les seuils sont des réglages de travail, non validés.

## Contrats (faits et preuves)
`DiagnosticResult` : portée, version de données et des règles, comparabilité, `readings`, `facts` (`FinancialFact` : identifiant `F:<mesure>:<période>`, formule, valeur ou `null` + motif, comptes), `steps` (variations, composantes, contributions, rubriques, réconciliation, lien d'investigation), `dimensions` (statut, base du statut, certitude, manques), `findings` (identifiants `D1…`, références aux faits, pas et comptes), hypothèses (toujours « non démontrées »), informations manquantes, vérifications proposées, indicateurs non calculables, formules, seuils, imports sources (SHA-256).
Lot E (moteur de preuves commun) : **partiel**. Types créés : fait, constat, dimension, diagnostic ; contributions, hypothèses et manques réutilisent les types de l'investigation. La remontée jusqu'aux écritures passe par le lien d'investigation d'un pas (écritures sources) et jusqu'aux imports par `data_basis` ; il n'y a pas encore d'objet « preuve » unique ni de navigation continue indicateur → écriture dans un seul écran.

## API
`POST /api/organizations/{id}/diagnostics` (portée : périodes, source, devise, version, seuil ; refus 409 si dossier archivé) · `POST|GET /api/organizations/{id}/runs/{run}/notes` · `GET /runs/{id}` et `POST /runs/{id}/recompute` étendus au type `diagnostic` · `POST /report-drafts` accepte `diagnostic_run_ids` · `POST /investigations` renvoie désormais `rubriques`, `components`, `components_reconciled`.

## Tests exécutés (21/11/2026)
- Backend : **285 passés** (245 avant la phase 8, +23 tranche 1, +17 étape 6), ruff et mypy sans erreur ; 1 test d'intégration LLM exclu volontairement.
- Frontend : **31 passés** (19 + 6 + 6), ESLint, typecheck et build sans erreur.
- Parcours pilote : **51 contrôles** (`pilot/journey.py`, trois dossiers fictifs A, B, C) rejoués en test ; le dossier C (bilan) a aussi été ajouté à la base pilote par `pilot/add_dossier_c.py` (11/11 contrôles).
- Navigateur : diagnostic du dossier B exécuté sur la base pilote (tranche 1). Pour l'étape 6, le diagnostic du dossier C (classification déclarée, 2 balances) a été exécuté dans le navigateur : section « Bilan » affichée avec ses valeurs (FRNG 2 500 000, BFR 1 000 000, trésorerie nette 1 500 000, liquidité générale 2 en 2023-12), rapprochement « vérifié », solvabilité seule « Non évalué ». Défaut cosmétique corrigé après constat : l'unité « ratio » était affichée à la suite des valeurs.

## Scénarios (25 demandés) — résultat réel
Référence indépendante : calcul `Decimal` dans le test lui-même (`tests/test_diagnostic.py`), jamais le moteur.
| # | Scénario | État | Où |
|---|---|---|---|
| 1 | Produits et résultat en croissance | **Couvert** (+50 % / +100 %, statuts favorables) | `test_s1` |
| 2 | Produits ↑, résultat ↓ | **Couvert** (décomposition 200 / 400 / −200, contributions, constat sans causalité) | `test_s2`, `test_s2b` |
| 3 | Baisse des marges | **Couvert** (taux de marge commerciale 50 % → 30 %) | `test_s3` |
| 4 | Dégradation de la liquidité | **Couvert** (liquidité générale 2,0 → 1,5, dégradation observée) | `test_balance_diagnostic::test_s4` |
| 5 | Hausse du BFR | **Couvert** (BFR 1,0 M → 1,1 M, défavorable) | `test_balance_diagnostic::test_s5` |
| 6 | Trésorerie insuffisante | **Couvert** (trésorerie nette −500 000 → à surveiller) ; sans classification : « Non évalué » | `test_s6`, `test_without_classification…` |
| 7 | Forte hausse d'un compte | **Couvert** (601000, > 95 % de l'écart) | `test_s7_s8` |
| 8 | Variation répartie | **Couvert** (3 comptes à 33,33 %) | `test_s7_s8` |
| 9 | Période absente | **Couvert** (impossible, rien enregistré) | `test_s9` |
| 10 | Période incomplète | **Couvert** (incomplète, sans mouvement, certitude limitée) | `test_s10` |
| 11 | Mapping incomplet | **Partiel** : avertissement, certitude plafonnée ; classification de bilan partielle testée (indicateurs non calculables listés) mais pas un mapping SYSCOHADA de résultat partiel | `test_partial_classification…` |
| 12 | Compte ambigu | **Non couvert** (aucune détection d'ambiguïté dans cette tranche) | — |
| 13 | Écriture déséquilibrée | **Couvert** | `test_s10`, pilote |
| 14 | Doublon | **Couvert** (règle existante, dossier B) | pilote, tests d'anomalies |
| 15 | Montant atypique légitime | **Partiel** : formulé comme « signal, pas irrégularité » ; pas de statut « légitime confirmé » | tests d'anomalies |
| 16 | Hypothèse causale non démontrée | **Couvert** (aucune causalité ; hypothèses `non_demontree`) | `test_s2`, pilote |
| 17 | Sources contradictoires | **Non couvert** (journal vs balance non rapprochés) | — |
| 18 | Périodes non équivalentes | **Couvert** (mois / année refusés ; format inconnu refusé ; lacunes signalées) | `test_s18`, `test_gaps…` |
| 19 | Changement de version | **Couvert** | `test_s19_s20` |
| 20 | Analyse historique obsolète | **Couvert** (obsolète, recalcul, ancienne inchangée, reproduction sur V1) | `test_s19_s20` |
| 21 | Résultat non réconcilié | **Partiel** : l'identité est vérifiée par le moteur et testée sur le calcul ; un cas réel non réconcilié ne peut pas être fabriqué par import | `test_engine_detects…` |
| 22 | Question financière ambiguë | **Non couvert** (Lot G non réalisé) | — |
| 23 | LLM indisponible | **Couvert** (le diagnostic n'utilise jamais le LLM) | `test_s23` |
| 24 | Rapport avec diagnostic | **Couvert** (PDF relu) | `test_report_includes…` |
| 25 | Rapport avec investigation | **Couvert** | idem |
Bilan : **19 couverts, 3 partiels (11, 15, 21), 3 non couverts** (22 : rédaction IA, hors tranche ; 12 et 17 ne sont pas traités). **Aucun n'est validé par un expert-comptable.**

## Étape 6 — dimensions de bilan sur balance, classification explicite
**Principe.** Le moteur ne classe jamais un compte de lui-même. Pour chaque dossier, l'utilisateur déclare (`PUT /classification`) les préfixes de comptes de 10 catégories : capitaux propres, dettes financières LT, actif immobilisé net, stocks, créances d'exploitation, autres actifs circulants, trésorerie-actif, dettes d'exploitation, autres dettes circulantes, dettes financières CT. Chaque catégorie est **tri-état** : non renseignée (`null`), « aucun compte » (`[]`), ou des préfixes. Le moteur contrôle (préfixes recouvrant deux catégories refusés en 422 ; auteur de la déclaration obligatoire ; préfixes numériques) mais **ne valide pas** le contenu.

**Portes d'évaluation.** Une dimension n'est évaluée que si au moins un de ses indicateurs a toutes ses catégories déclarées ; sinon « Non évalué » avec la liste exacte des catégories à renseigner. Sans classification : « Non évalué : classification non déclarée ». Un journal seul : « Aucune balance importée ». Une période n'est utilisable que si la balance de clôture est complète et équilibrée.

**Versionnement.** La classification fait partie des règles de la version des données (copie complète dans `DataVersion.change.rules`). La modifier crée une nouvelle version ; les analyses antérieures deviennent obsolètes ; un diagnostic rejoué avec `version_id` utilise la classification de CETTE version (reproduction fidèle) ; la classification utilisée est copiée dans le résultat figé. Migration `0006` (colonnes ajoutées, retour arrière testé).

**Formules** (soldes de clôture ; actif = débit − crédit, passif = crédit − débit ; les capitaux propres incluent le résultat des comptes 6/7 si la balance est avant clôture, sinon la balance est supposée après affectation) :
| Indicateur | Formule | Catégories nécessaires |
|---|---|---|
| FRNG | Capitaux propres (+ résultat) + Dettes fin. LT − Actif immobilisé net | CP, DLT, Immo |
| BFR d'exploitation | Stocks + Créances d'exploitation − Dettes d'exploitation | Stocks, Créances, Dettes expl. |
| BFR hors exploitation | Autres actifs circulants − Autres dettes circulantes | AAC, ADC |
| BFR | BFR d'exploitation + BFR hors exploitation | les cinq |
| Trésorerie nette | Trésorerie-actif − Dettes fin. CT | TA, DFCT |
| Rapprochement | FRNG − BFR − Trésorerie nette (doit valoir 0) | les dix |
| Liquidité générale | (Stocks + Créances + AAC + TA) / (Dettes expl. + ADC + DFCT) | sept |
| Liquidité réduite | (Créances + AAC + TA) / passif circulant | six |
| Liquidité immédiate | TA / passif circulant | quatre |
| Autonomie financière | CP / (CP + DLT + passif circulant) × 100 | cinq |
| Endettement | (DLT + DFCT) / CP | trois |
| Couverture des immobilisations | (CP + DLT) / Actif immobilisé net | trois |
Un ratio dont le dénominateur est nul ou négatif est « non défini » (jamais 0 ni infini).

**Contrôle structurel.** FRNG − BFR = trésorerie nette n'est vrai que si toute la balance est classée. Un écart non nul (compte de bilan non classé, balance incohérente) rend les quatre dimensions « Données insuffisantes », certitude insuffisante, avec la liste des comptes non classés. Si des catégories manquent, le rapprochement est « non vérifiable » et la certitude plafonne à « limitée ». Totaux de sens inhabituel (ex. fournisseurs débiteurs) : signalés, jamais corrigés.

**Statuts** (descriptifs, mêmes principes que la tranche 1) : indicateur-clé par dimension (liquidité générale, autonomie, BFR, trésorerie nette) ; dernière variation défavorable → dégradation observée ; signaux de niveau (liquidité générale sous la valeur de lecture 1, non normative et configurable ; trésorerie nette négative ; FRNG ou capitaux propres négatifs) → à surveiller ; une seule période → pas de tendance (« données insuffisantes » sauf signal de niveau). « Défavorable » : liquidité, autonomie, couverture, FRNG, trésorerie en baisse ; BFR, endettement en hausse. Certitude « moyenne » au mieux, seulement si le rapprochement est vérifié et qu'aucun compte n'est non classé ; toujours plafonnée par le caractère déclaratif.

**API** : `GET|PUT|DELETE /organizations/{id}/classification`, `GET .../classification/suggestion` (ne propose que des préfixes déjà présents dans le mapping simplifié ; n'applique rien). `POST /diagnostics` accepte `liquidity_reference_ratio` et renvoie une section `balance` (classification utilisée, lectures par période, indicateurs, écarts de rapprochement, comptes non classés, variations).

**Interface** : carte « Classification du bilan » dans la page Diagnostic (champ vide = non renseignée, case « Aucun compte », auteur obligatoire, proposition de travail qui ne s'applique pas toute seule), section « Bilan » du résultat, section de rapport « Dimensions de bilan ».

**Indicateurs toujours non calculés** : BFR en jours de chiffre d'affaires (CA non défini), capacité d'autofinancement, tableau de flux de trésorerie ; solvabilité (capacité de remboursement).

**Limites de l'étape 6** : classification déclarative par dossier (pas par période) ; aucune ventilation des dettes selon l'échéance à l'intérieur d'un même préfixe (16/17 par exemple) : c'est à l'utilisateur de choisir ses préfixes ; l'actif immobilisé net suppose que les comptes d'amortissements sont déclarés dans la même catégorie ; balances de clôture uniquement ; les périodes de balance (ex. AAAA-12) peuvent différer de celles du journal et sont lues indépendamment ; seuils de lecture non validés ; aucune entreprise réelle testée, uniquement des balances fictives construites par catégories.

**Questions pour un professionnel** : (1) les 10 catégories reflètent-elles votre lecture d'un bilan SYSCOHADA ? (2) comment répartir 16/17/18 entre LT et CT ? (3) où classer les comptes 42 à 47 entre exploitation et hors exploitation ? (4) la valeur de lecture 1 pour la liquidité générale a-t-elle un sens pour vos clients, par secteur ? (5) autonomie financière : le dénominateur (CP + DLT + passif circulant) vous convient-il ?

### Limites de vérification
Incident pendant la vérification : arrêter depuis Windows les processus qui tenaient les ports 8001/3001 a coupé le relais localhost de WSL (backend de développement, pilote et llama-server devenus injoignables depuis Windows). Rétabli avec votre accord par `wsl --shutdown`, puis relance des backends de développement et pilote ; **llama-server n'est pas relancé** (il est facultatif ; commande dans `docs/llm.md`). La base de développement a été migrée jusqu'à `0006` (sauvegarde `backend/data/finpilot.db.bak-before-0005-0006`). Leçon : pour arrêter un serveur WSL, utiliser `pkill` dans WSL ou arrêter la tâche, jamais le processus Windows du port.
Non vérifié dans le navigateur : l'éditeur de classification (carte « Classification du bilan ») ; il est couvert par 5 tests Vitest et l'API par tests backend.

## Performance (mesurée le 21/11/2026, cette machine, WSL2, SQLite, `pilot/perf.py`)
24 mois, ~30 comptes, base temporaire. Temps en ms.
| Lignes | Lecture des données | Diagnostic (calcul, 24 périodes) | Diagnostic enregistré | Investigation du résultat | Brouillon de rapport | PDF final |
|---|---|---|---|---|---|---|
| 1 000 | 15 | 54 | 125 | 20 | 41 | 515 |
| 10 000 | 51 | 197 | 139 | 56 | 110 | 449 |
| 100 000 | 648 | 1 906 | 1 949 | 827 | 1 261 | 532 |
Le LLM n'intervient dans aucune de ces mesures. Résultat d'un diagnostic de 24 périodes : ~340 Ko de JSON stocké. Objectif de travail proposé : diagnostic ≤ 5 s à 100 000 lignes sur cette machine (atteint, non garanti ailleurs). Non mesuré : base déjà volumineuse avec de nombreux imports et plusieurs dossiers ; coût détaillé par période d'`_incomplete_notes` (une requête par période) ; accès concurrents.

**Diagnostic de bilan** (`pilot/perf.py balance`, 10 catégories déclarées) :
| Comptes × périodes | Lignes de balance | Diagnostic (calcul) | Diagnostic enregistré |
|---|---|---|---|
| 500 × 12 | 6 000 | 174 ms | 177 ms |
| 5 000 × 24 | 120 000 | 4 216 ms | 4 194 ms |
| 20 000 × 24 | 480 000 | 18 332 ms | 16 971 ms |
Premier profil : lecture du jeu de données répétée (corrigée : les ratios du moteur existant sont calculés sur le jeu déjà lu) et une requête par période pour les notes de complétude des balances (corrigée : une seule requête). Avant correction : 7,7 s (120 000 lignes) et 55 s (480 000). L'objectif de travail (≤ 5 s à 120 000 lignes) est tenu ; il ne l'est pas à 480 000 lignes (18 s). Une balance annuelle réelle compte plutôt quelques centaines à quelques milliers de comptes.

## Indicateurs non calculables (et prérequis)
Marge brute (définition dépendant de l'activité), valeur ajoutée, EBE, résultat d'exploitation, résultat financier, résultat net : **mapping SYSCOHADA des rubriques validé par un professionnel** requis. Liquidité, solvabilité, structure, BFR, trésorerie : balance générale par période, classification courant / non courant, séparation dettes d'exploitation / financières, `current_liabilities_prefixes` choisi explicitement.

## Limites comptables
- « Produits » = classe 7 du mapping ; le chiffre d'affaires n'est pas isolé. Les « charges » incluent la classe 6 entière (dont financières et dotations) : pas de distinction exploitation / financier.
- Les libellés de rubriques par 2 chiffres sont indicatifs ; les comptes absents de la table sont étiquetés « Comptes NN* ».
- La granularité annuelle est gérée par le moteur de comparabilité mais n'a été exercée qu'en test unitaire ; les données de test sont mensuelles.
- Les seuils (30 % de variation notable, 50 % de concentration) sont arbitraires, configurables pour le premier.
- Les statuts sont descriptifs et simples ; ils ne mesurent ni risque, ni solvabilité, ni continuité d'exploitation.
- L'exhaustivité d'une période ne peut pas être vérifiée sans référence externe.

## Questions à valider avec un professionnel
1. Quels comptes constituent le chiffre d'affaires pour vos dossiers (70 seul, 70 à 72, hors 707…) ?
2. Faut-il isoler exploitation / financier / HAO dès maintenant, et selon quelles rubriques ?
3. Le seuil de 30 % pour une variation « notable » est-il pertinent, par mesure et par taille d'entreprise ?
4. Les règles de statut (dégradation = dernier pas défavorable) correspondent-elles à votre lecture ?
5. Quelles rubriques et quels libellés utiliser pour les regroupements de comptes ?
6. Un comptable veut-il pouvoir marquer une anomalie « atypique mais légitime » et la voir exclue du diagnostic ?

## Prochain lot recommandé
1. Valider le mapping et les définitions ci-dessus avec le comptable (session pilote), puis réaliser l'**étape 6** : liquidité, structure, BFR, trésorerie, uniquement sur balance avec classification explicite.
2. Lot G (rédaction IA des faits validés du diagnostic) seulement après usage réel du diagnostic déterministe.
3. Unifier les preuves (objet unique, navigation indicateur → rubrique → compte → écriture → import) et ajouter le statut d'anomalie « légitime confirmée ».
