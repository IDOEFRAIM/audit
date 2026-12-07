# Étape III — rapport de qualification et de clôture technique (LOT G, état après les derniers correctifs)

Données **entièrement fictives** (Sahel Négoce Distribution, Atelier Industriel du Fleuve). Aucune validation professionnelle n'est revendiquée. Types de parcours : **navigateur** (clics et saisies pilotés par l'outil de navigation ; la sélection d'une liste ou d'un nom d'intervenant se fait par saisie directe de champ), **script API**, **test automatisé**. Un parcours par script n'est jamais présenté comme un parcours humain.

## 1. Résultats des suites (exécutions réelles sur le code final)
| Contrôle | Résultat |
|---|---|
| Backend complet (`pytest`) | **766 réussis, 1 ignoré, 0 échec** (dont 46 tests LOT G : `test_control_lot_g.py` et `test_control_lot_g_hardening.py`) |
| Frontend complet (`vitest`) | **18 fichiers, 152 tests réussis** |
| `mypy` (strict) | aucun problème (181 fichiers) |
| `ruff check .` | propre |
| `tsc --noEmit` / `eslint features components lib app` | propres |
| Migrations | 0026 : 0025 → head → 0025 → head ; **0027** : 0026 → head → 0026 → head (tests sur base réelle) ; la base de démonstration a reçu 0027 au redémarrage du serveur |
Aucune assertion ni aucun seuil n'a été modifié pour améliorer un résultat : les seuls tests changés l'ont été parce que le comportement a été **volontairement durci** (clôture exigeant matrice et rapport revus ; empreintes de 64 caractères).
État Git : voir §8.

## 2. Matrice finale de qualification (PASS / PARTIAL / FAIL / BLOCKED / N/A)
| # | Exigence | Type | Résultat | Preuve / limite |
|---|---|---|---|---|
| 1 | Clôture du LOT F : suites, migration 0025, Git | tests, API | **PASS** | commit `da1a61a` |
| 2 | Continuité Sahel : constat relié au contrôle, au risque, à l'objectif, avec **pièce fictive réelle** (PDF) | script API | **PASS** | F-001 visible dans la matrice du contrôle |
| 3 | Chaîne de communication F (revue, auto-approbation refusée, second intervenant, communication, `AuditFinding`, modification signalée, rapport révisé) | **navigateur** | **PASS** | `STEP3_LOT_F_REPORT.md` §10 |
| 4 | **Modification d'une preuve après approbation** : le travail est signalé, la conclusion historique reste inchangée | test auto | **PASS** | `test_evidence_modified_after_approval…` |
| 5 | **Une sauvegarde ordinaire, une correction orthographique du travail, une consultation n'acquittent jamais l'alerte** | test auto | **PASS** | `test_ordinary_save_spelling_fix_and_reading…` |
| 6 | **Réexamen explicite motivé** (versions, différences, travaux concernés, impact, décision, justification, auteur, date, nouvelle revue) | test auto + **navigateur** (Sahel) | **PASS** | l'alerte du constat F-001 (preuve modifiée) a été levée par un réexamen saisi à l'écran ; ligne de réexamen conservée |
| 7 | Autres décisions (modifier, travaux complémentaires, inutilisable, reporté) : l'alerte reste ouverte avec la dernière décision visible ; clôture refusée | test auto | **PASS** | |
| 8 | Suppression d'une preuve : jamais reconfirmable comme disponible ; référence et conclusion historiques conservées | test auto | **PASS** | |
| 9 | Document inaccessible (archivé) : signalé, non reconfirmable, alerte levée au rétablissement | test auto | **PASS** | |
| 10 | Modification **administrative** sans effet probant : aucune alerte, cycle validé inchangé | test auto | **PASS** | |
| 11 | Preuve **partagée** entre plusieurs cycles : tous les cycles qui la citent, et seulement eux, changent d'empreinte | test auto | **PASS** | |
| 12 | Propagation ciblée (preuve non citée par un cycle ne l'invalide pas) | test auto | **PASS** | |
| 13 | Conservation des versions historiques (journal, champs, réexamens, instantanés) | test auto | **PASS** | |
| 14 | **Version de preuve fixée** par : appréciations, résultats, constats, réponses QCI (testés) ; communications, rapports, instantanés de clôture (références figées, testées) ; cycles (empreinte des preuves citées) | tests auto | **PASS** (liste testée) / **PARTIAL** pour exceptions, règles/délégations, comptes/enregistrements/interfaces IT, associations de constats, contrôles (mécanisme commun, **non testé type par type**) | `STEP3_PROVENANCE_AND_VERSIONING.md` §3 |
| 15 | Rapport obsolète après modification significative ; clôture refusée avec rapport ou matrice non revus | tests auto | **PASS** | |
| 16 | Blocage d'intégrité apparu après validation : non contournable par une réserve | test auto | **PASS** | |
| 17 | **SHA-256** pour les nouvelles fixations (clôture, contrat étape IV, preuves, cycles, adoption), sérialisation déterministe | tests auto | **PASS** | |
| 18 | **Anciennes empreintes SHA-1** vérifiables (journal de preuves, clôture, cycle) ; altération détectée ; aucun instantané réécrit | tests auto | **PASS** | |
| 19 | AuditControl : mission **adoptée** → écritures refusées, consultation et décisions historiques conservées ; mission **ancienne** → fonctionnement inchangé | tests auto | **PASS** | endpoints : `POST/PATCH …/controls` (pas de suppression dans l'API) |
| 20 | Non-régression des blocages du programme de travail après clôture de l'étape III | test auto | **PASS** | liste de blocages identique avant/après ; mission non fermée |
| 21 | Validation d'un cycle (soumission, auto-validation refusée, second intervenant) | **navigateur** (Sahel) | **PASS** | |
| 22 | Clôture technique, réouverture ciblée, seconde clôture (nouvel instantané, ancien conservé) | **navigateur** (clôture, réouverture) + script API et test auto (seconde clôture) | **PASS** | |
| 23 | Campagne Atelier (périmètre limité, appréciation limitée, validation) | script API (`seed_step3_lot_g_closure.py`) | **PASS** (scripté) | non présenté comme humain ; **après durcissement**, l'Atelier ne satisfait plus « matrice revue » et « rapport revu » : la clôture #3 enregistrée auparavant reste historique et vérifiable |
| 24 | Revue de la matrice et du rapport par l'interface | — | **PARTIAL** | endpoints et boutons testés (composant) ; parcours navigateur de la revue de matrice non réalisé |
| 25 | Performance | mesures | **PARTIAL** | §4 ; non qualifié sur gros volumes de fichiers ou plus de quelques centaines de contrôles |
| 26 | Documents réels de qualification pour Atelier | — | **PARTIAL** | seule la pièce Sahel a été générée au LOT G |
| 27 | Blocages documentaires (format refusé, archive, fichier illisible) | test auto | **PARTIAL** | archivage et inaccessibilité testés ; pas de parcours navigateur dédié |
| 28 | Revue ergonomique | navigateur | **PARTIAL** | défauts corrigés (§5) ; pas de test d'utilisabilité par des auditeurs |
| 29 | Exports du dossier de clôture et de la matrice (ouverture des fichiers) | — | **PARTIAL** | exports LOT F vérifiés au LOT F ; **aucun export** de l'instantané de clôture |
| 30 | Authentification, rôles | — | **BLOCKED / hors périmètre** | B1 |
| 31 | Qualification par des auditeurs professionnels | — | **BLOCKED** | B3 |
| 32 | Conformité normative | — | **N/A** | non revendiquée |
| 33 | Aucune modification de Warimara, des étapes I–II, des migrations appliquées | revue Git | **PASS** | |

Aucun **FAIL** ouvert. Les échecs rencontrés en cours de développement (§5) ont été corrigés avant la mesure finale.

## 3. Résultats des deux campagnes transversales
**Sahel (navigateur, clics et saisies pilotés)** : cycle Achats soumis → auto-validation **refusée** (message affiché) → validation par un second intervenant → modification réelle de la pièce « Fiche de rapprochement F-2024-007 » (script API) → le cycle passe « À revoir après modification » → après le durcissement : le constat F-001 est signalé « preuve modifiée » avec une version fixée **inférée** (travail antérieur au suivi) → **réexamen saisi à l'écran** (décision « conclusion maintenue », justification, impact, nouvelle revue nécessaire) → alerte levée, ligne de réexamen conservée. La clôture de Sahel reste **refusée** (cycles non validés, 4 cycles « à revoir » en planification, appréciation globale absente, matrice et rapport non revus).
**Atelier** : périmètre limité au cycle des stocks (script API), validation par un second intervenant, clôture et réouverture ciblée **dans le navigateur**, seconde clôture (script) : historique 1 clôture → 2 réouverture → 3 clôture, hachés. Depuis le durcissement, une nouvelle clôture exigerait la revue de la matrice et du rapport.

## 4. Performance (mesures réelles)
| Mesure | Résultat |
|---|---|
| 300 preuves : première synchronisation / relecture / tableau de bord (test auto) | 0,05 s / 0,02 s / 0,5 s (avant correction par requêtes groupées : 15,6 s) |
| Sahel (système au repos, meilleur de 3, avant ajout des fixations) | tableau de bord 515 ms ; détail d'un cycle 1,1 s ; contrat étape IV 1,1 s |
| Atelier | tableau de bord 131 ms ; détail de cycle 327 ms ; contrat étape IV 1,8 s |
Les alertes de preuve sont désormais **mémorisées par session** (invalidées à chaque écriture). Les mesures de Sahel et d'Atelier n'ont **pas** été refaites après l'ajout des fixations : ordre de grandeur de démonstration uniquement.

## 5. Défauts trouvés et corrigés pendant la qualification
1. Historique des preuves en temps quadratique → requêtes groupées.
2. Invalidation de cycle trop large → limitée aux preuves citées par le cycle.
3. Constats non reconnus comme porteurs de preuves → ajoutés (avec réponses QCI, associations de constats, contrôles).
4. **Acquittement d'une alerte par simple sauvegarde du travail (date de dernière édition)** → version fixée + réexamen explicite.
5. **Appréciations LOT C, résultats et exceptions de test** ne tenaient pas compte des alertes de preuve (seuls LOT D/E et constats le faisaient) → ajoutés à leur actualité.
6. **Journal de preuves à granularité de synchronisation** (modifications successives fusionnées) → journalisation à chaque enregistrement.
7. **SHA-1** pour les nouvelles fixations → SHA-256 (anciennes empreintes conservées et vérifiées).
8. **AuditControl modifiable** après adoption du registre → écritures bloquées par adoption explicite.
9. **Clôture permise avec un simple rapport existant** → matrice et rapport revus et à jour exigés.
10. Interface : libellés de cycles bruts, faux « Aucun cycle », clés de cycle saisies à la main, dictionnaire brut dans une condition, texte de différence peu lisible → corrigés.
11. Les reconfirmations motivées existantes (appréciations, règles, QCI) **n'étaient plus reconnues** comme acquittement après le changement de comparaison → pont explicite créant une ligne de réexamen « maintenue » (le test LOT C existant a été conservé, non affaibli).

## 6. Notes d'intégrité et de sécurité
- Isolation par mission (`engagement_id`) ; références inter-missions détectées comme blocages ; clés étrangères ; corps d'API validés par liste blanche.
- Empreintes SHA-256 : détection d'une altération non déclarée ; **pas une signature** ; un administrateur de base peut recalculer une empreinte (B5).
- Identités déclaratives (B1). Aucune donnée réelle, aucun appel externe, aucun LLM.

## 7. Vérifications complémentaires demandées
### 7.1 Les « trois anomalies non détectées » du dossier commercial
- Il existe **deux jeux de résultats** : (a) `qualification_runs.jsonl` (non suivi par Git, daté du 04/12 à 01:31) : 15 signaux, **3 non détectées** (`sequence_gaps`, `unusual_balance:521000`, `weekend_entries`) ; (b) l'exécution actuelle du test déterministe (`test_planning_qualification.py`, rejouée à chaque suite) : 18 signaux, **1 seule non détectée** (`weekend_entries`), identique au `qualification_commercial.json` du commit `12d745f`.
- Le fichier (a) **n'est écrit par aucun code actuel** (le test n'écrit que `qualification_<dossier>.json`) et **précède** le commit `12d745f` (04/12 14:49) qui a introduit les données et le test de qualification : résidu d'une ébauche antérieure. **Je ne peux pas démontrer la cause précise** de ces trois absences à l'époque (le code de cette ébauche n'est pas conservé) ; `sequence_gaps` et `unusual_balance:521000` sont détectés par le code actuel (vérifié par rejeu).
- **Cause de l'unique absence actuelle (`weekend_entries`)** : le signal « écritures du week-end » ne retient que les montants **≥ au seuil de signification de la mission** (`engine.py` : `jet.weekend_entries(lines, materiality)`) ; l'écriture plantée du samedi 17/08 (4 650 000) est **inférieure** au seuil de 5 000 000 posé par le test. Ce n'est pas un défaut de détection mais une exclusion par le seuil ; l'écriture est néanmoins signalée par un autre test (« montants juste sous un seuil » : `WE-2024-0001`). **Aucun seuil n'a été modifié.**
### 7.2 Les neuf signaux du dossier services (dossier volontairement « propre »)
Exécution réelle : (1) variation de 521000 (+107 %, +51,5 M), (2) 284400 (+50 %), (3) 661000 (+31 %), (4) 441000 (+56 %), (5) 121000 (changement de sens : réaffectation du résultat N-1 du jeu de données) — **cinq variations analytiques**, normales pour un jeu à forte croissance ; (6) **14 écarts balance / journal** : le générateur du jeu de données écrit des colonnes d'ouverture et de mouvement à zéro (`qual_data.py`) et le journal contient des écritures sur **14 comptes distincts** ; `audit/lead.py` compare un mouvement présent (même nul) au journal. Le nombre d'écarts est exactement égal au nombre de comptes mouvementés dans les trois jeux (14, 15, 16 comptes ; 14 et 15 écarts observés pour services et commercial). **Explication la plus probable (lecture du code, non confirmée par une exécution ciblée)** : artefact du jeu de données, pas une anomalie métier ; (7) montants ronds (4 exceptions, loyers : faux positif attendu) ; (8) écritures de fin de période (2 : dotation et variation de stock au 31/12) ; (9) « 32 anomalies de gravité élevée ouvertes » issues de la détection à l'import (**cause non examinée ligne à ligne**). Aucun signal n'est un fait d'audit ; aucun seuil modifié.
### 7.3 Les 75 objectifs en « couverture partagée »
75 = **27 (commercial) + 27 (industriel) + 21 (services)**, soit 75 sur 92 objectifs générés (33 + 33 + 26), **82 %**. « Partagé » (`planning/coverage.py`) signifie qu'au moins un travail du programme couvrant l'objectif **est lié à plusieurs objectifs** (travail non dédié). Les 17 autres (6 + 6 + 5) sont « couverts » par des travaux dédiés. **Aucun objectif n'est non couvert, partiel ou sans programme.** Justification : d'après la définition du statut, le programme généré contient des travaux rattachés à plusieurs objectifs (non analysé travail par travail dans cette vérification). Réserve assumée : un taux de partage élevé peut diluer l'attention ; le dimensionnement des travaux est à décider à l'étape IV ; ce n'est pas un défaut de couverture.
### 7.4 Détail de B1 à B5
Voir `STEP3_RESIDUAL_BACKLOG.md` (état actuel, risque, proposition, ce que chaque point bloque).

## 8. État Git et migrations
Dernier commit du LOT G : `ed33ead` (poussé). Les **derniers correctifs** (migration 0027, empreintes, réexamen, adoption, conditions de clôture, tests, interface, documents) sont dans l'arbre de travail, **non commités**. Migrations : tête = **0027** (0026 inchangée, déjà poussée). Fichiers non suivis sans rapport : `.claude/`, `docs/audit/exports_qa/*.png`, `docs/audit/qualification/qualification_runs.jsonl`, `step3_lot_b/`, `step3_lot_c/`.

## 9. Décisions
Voir le rapport final (réponse de clôture) : A (clôture technique), B (développement de l'étape IV), C (usage professionnel).
