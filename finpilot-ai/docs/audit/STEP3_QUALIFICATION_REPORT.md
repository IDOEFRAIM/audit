# Étape III — rapport de qualification et de clôture technique (LOT G)

Données **entièrement fictives** (Sahel Négoce Distribution, Atelier Industriel du Fleuve). Aucune validation professionnelle n'est revendiquée. Les types de parcours sont indiqués sans ambiguïté : **navigateur (clics et saisies pilotés par l'outil de navigation)**, **script API**, **test automatisé**. Un parcours par script n'est jamais présenté comme un parcours humain.

## 1. Résultats des suites (exécutions réelles sur le code final)
| Contrôle | Résultat |
|---|---|
| Backend complet (`pytest`) | **743 réussis, 1 ignoré, 0 échec** (dont 23 tests du LOT G) |
| Frontend complet (`vitest`) | **18 fichiers, 151 tests réussis** (dont 5 tests LOT G) |
| `mypy` (strict) | aucun problème, 180 fichiers |
| `ruff check .` | propre |
| `tsc --noEmit` | propre |
| `eslint features components lib app` | propre |
| Migration 0026 | testée sur base réelle : 0025 → head → 0025 → head (test automatisé) ; appliquée à la base de démonstration par le démarrage du serveur |
La suite backend complète a été relancée une dernière fois après le dernier changement de code et de tests.

## 2. Matrice de qualification (PASS / PARTIAL / FAIL / BLOCKED / N/A)
| # | Exigence | Type | Résultat | Preuve / limite |
|---|---|---|---|---|
| 1 | Clôture du LOT F : suites, migration 0025, Git | tests, API | **PASS** | commit `da1a61a` (720 / 146 à ce moment) |
| 2 | Continuité Sahel : constat relié au contrôle, au risque, à l'objectif, avec **pièce fictive réelle** (PDF) | script API (`seed_step3_lot_g.py`) | **PASS** | constat F-001 visible dans la matrice du contrôle ; PDF contenant la fiche de rapprochement |
| 3 | Chaîne de communication F (revue, auto-approbation refusée, second intervenant, communication, `AuditFinding`, modification signalée, rapport révisé) | **navigateur** | **PASS** | rapporté dans `STEP3_LOT_F_REPORT.md` §10 |
| 4 | Détection de modification de preuve : contenu, document, métadonnées seules, suppression, inaccessibilité | tests auto + script API | **PASS** | contenu, métadonnées seules, suppression, remplacement de document, archivage (inaccessible) et rétablissement testés ; métadonnées seules sans alerte ; une modification réelle de la pièce Sahel a fait passer le cycle des achats à « À revoir après modification » |
| 5 | Propagation ciblée : une pièce non citée par un cycle ne l'invalide pas | test auto | **PASS** | `test_change_of_an_unrelated_evidence…` |
| 6 | Validation d'un cycle : soumission, auto-validation refusée (message affiché), validation par un second intervenant | **navigateur** (Sahel, Achats) | **PASS** | « Préparé par Auditeur A · Validé par Réviseur B » ; sélection du cycle et de l'intervenant par saisie directe de champ (`form_input`), clics et frappes pilotés par l'outil |
| 7 | Cycle exclu / inconnu non validable, justification conservée | test auto | **PASS** | |
| 8 | Travaux en suspens : traités ou conservés comme réserves motivées ; blocages d'intégrité non contournables | tests auto | **PASS** | |
| 9 | Indicateurs descriptifs, aucun score | test auto | **PASS** | |
| 10 | Appréciation globale (liste blanche, versions, aucune opinion) | test auto | **PASS** | saisie navigateur non réalisée : **PARTIAL** pour l'interface |
| 11 | Clôture technique : refus tant que conditions non réunies ; instantané haché ; altération détectée | tests auto | **PASS** | |
| 12 | Clôture technique de l'étape III | **navigateur** (Atelier) | **PASS** | note saisie, clic « Clôturer techniquement », historique « #1 Clôture … (ok) » |
| 13 | Réouverture ciblée (cycle désigné, ancien instantané conservé) | **navigateur** (Atelier) | **PASS** | historique « #2 Réouverture » ; état « Étape III rouverte » ; seconde clôture (#3) par script API puis test auto : nouvel instantané, ancien conservé |
| 14 | Préparation du périmètre Atelier (cycles hors périmètre, appréciation limitée, validation) | script API (`seed_step3_lot_g_closure.py`) | **PASS** (scripté) | non présenté comme parcours humain |
| 15 | Contrat étape IV enrichi | test auto + API | **PASS** | identification, états de cycles, sémantique courant/obsolète, empreinte ; aucun développement étape IV |
| 16 | Reprise D2 (`legacy-status`) | test auto + API | **PASS** (lecture) | mission en mode « nouveau registre » ; aucune conversion |
| 17 | Mission fermée : écritures refusées | test auto | **PASS** | |
| 18 | Isolation par mission (références inter-missions) | test auto | **PASS** | |
| 19 | Performance | mesures | **PARTIAL** | voir §3 ; seuil de volume testé : 300 preuves ; pas de test sur 1 000+ contrôles ni sur de gros fichiers |
| 20 | Documents réels de qualification pour **Atelier** | — | **PARTIAL** | seule la pièce Sahel (PDF) a été générée au LOT G ; les pièces d'Atelier relèvent des lots précédents |
| 21 | Blocages documentaires (fichier illisible, format refusé, document archivé) | test auto / constat | **PARTIAL** | refus d'un fichier texte à l'envoi constaté ; archivage d'un document couvert par le test « inaccessible » ; pas de parcours navigateur dédié |
| 22 | Parcours navigateur : appréciation globale, validation d'un cycle avec réserves **saisies** puis refus puis correction, modification d'une preuve depuis l'interface | — | **PARTIAL / non réalisé** | couverts par tests automatisés et script API |
| 23 | Revue ergonomique | navigateur | **PARTIAL** | 6 défauts constatés et corrigés (§4) ; pas de test d'utilisabilité avec des auditeurs |
| 24 | Vérification des fichiers de matrice et de rapport (ouverture) | — | **PARTIAL** | exports LOT F vérifiés au LOT F (PDF/Excel) ; **aucun export nouveau au LOT G** ; l'instantané de clôture n'a pas d'export |
| 25 | Authentification, rôles | — | **BLOCKED / hors périmètre** | D16 : proposition au backlog |
| 26 | Qualification par des auditeurs professionnels | — | **BLOCKED** | non disponible |
| 27 | Conformité normative | — | **N/A** | aucune revendication |
| 28 | Aucune modification de Warimara, de l'étape I–II, de migrations appliquées | revue Git | **PASS** | seuls fichiers modifiés listés dans le rapport final |

Aucun **FAIL** n'est resté ouvert ; les échecs rencontrés pendant le développement (voir §4) ont été corrigés avant mesure finale.

## 3. Performance (mesures réelles)
| Mesure | Résultat |
|---|---|
| 300 preuves : première synchronisation / relecture / tableau de bord (test auto) | 0,05 s / 0,02 s / 0,5 s (**avant correction : 15,6 s / 15,3 s**) |
| Sahel (démonstration, système au repos, meilleur de 3) | tableau de bord 515 ms ; détail d'un cycle 1,1 s ; contrat étape IV 1,1 s ; historique des preuves 18 ms |
| Atelier | tableau de bord 131 ms ; détail de cycle 327 ms ; contrat étape IV 1,8 s |
Constat : acceptable au volume de démonstration ; le contrat étape IV et le détail de cycle sont les opérations les plus lourdes (calcul d'empreintes à la lecture) — backlog A3. Aucune mesure sur de gros volumes de documents (fichiers de plusieurs Mo, centaines de contrôles) : **non qualifié**.

## 4. Défauts trouvés pendant la qualification et leur traitement
1. Historique des preuves en temps quadratique (15 s pour 300 preuves) → requêtes groupées ; mesure refaite.
2. Détection d'invalidation de cycle trop large (toute preuve de la mission) → limitée aux preuves citées par le cycle ; test ajouté.
3. Constats non reconnus comme porteurs de preuves → ajoutés aux porteurs ; une modification de contenu est détectée pour un constat.
4. Interface : libellés de cycles bruts (`debt`, `other_third`) ; faux message « Aucun cycle » pendant le chargement ; saisie manuelle des clés de cycles pour rouvrir ; dictionnaire brut dans une condition de clôture → corrigés (libellés français, indicateur de chargement, cases à cocher, texte lisible).
5. Zone « Intervenant » : la saisie s'ajoute au texte existant (comportement de champ standard) — noté, non modifié.
6. Perimètre d'un jeu de démonstration complet (10 cycles inclus, 4 « à revoir » en planification) rend la clôture impossible tant que le périmètre n'est pas décidé : **comportement voulu** (la clôture refuse), mais décourageant pour une mission peu avancée ; à surveiller à l'usage.

## 5. Notes d'intégrité et de sécurité
- Isolation par mission (`engagement_id`) ; références inter-missions détectées comme blocages ; clés étrangères en base.
- Corps d'API validés par liste blanche ; champs inconnus refusés.
- Instantané de clôture : empreinte SHA-1 tronquée ; elle détecte une altération **accidentelle** ; elle n'empêche pas un administrateur de base de recalculer l'empreinte (pas de signature ni de chaîne inaltérable) — backlog B1/B5.
- Identités déclaratives : toute « autre personne » est un nom saisi.
- Aucune donnée réelle, aucun appel externe, aucun LLM.

## 6. Décisions (rappel du rapport final)
Voir le rapport final de l'étape III : A (clôture technique), B (démarrage de l'étape IV), C (aptitude à l'usage professionnel).
