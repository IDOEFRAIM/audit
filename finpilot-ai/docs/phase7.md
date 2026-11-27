# Phase 7 — état d'avancement (Lots 0, 1, 2, 3 partiel et 4 minimal)

**Phase 7 non terminée.** Réalisé : inspection (Lot 0), fiabilisation (Lot 1), dossiers et versionnement des données (Lot 2), moteur d'investigation déterministe (Lot 3, périmètre « variation d'un agrégat entre deux périodes») et analyste branché dessus avec mémoire minimale (Lot 4 minimal). Lot 5 (rapport éditable) réalisé ; Lot 6 : protocole d'évaluation rédigé ([evaluation-comptable.md](evaluation-comptable.md)), **aucune évaluation humaine réalisée**.

## Lot 2 — dossiers, versions de données, fraîcheur des analyses

### Modèle (migration `0003`, ajouts non destructifs ; sauvegardes `finpilot.db.bak-before-0002/0003`)
- **Dossier = `Organization` enrichie** (pas de doublon) : `company_name`, `status` (actif/archivé), `updated_at`. Un dossier archivé conserve tout, reste consultable, n'accepte plus d'import ni de suppression.
- **`ImportBatch`** : `mode` (add / complete / replace / correct), `replaces_batch_id`, `superseded_by_batch_id`, `change_note`, `periods`, `row_count`, `import_options` (mapping, devise/période par défaut), `deleted_at`. Statuts : `committed` (actif), `superseded`, `deleted` (suppression **logique**). **Aucune ligne n'est jamais supprimée.**
- **`DataVersion`** : numéro séquentiel par dossier, **empreinte**, version des règles, référentiel, version parente, action, instantané des imports actifs (fichier, SHA-256, mapping de colonnes, périodes, devises, nombre de lignes), changement (note, import remplacé, règles).
- **`AnalysisRun`** : analyse enregistrée (type, titre, paramètres, **résultat déterministe figé**, version des données, version du moteur, analyse précédente). `AnalysisReport.data_version_id` : version utilisée par chaque rapport PDF.

### Identité d'une version
`empreinte = SHA-256( triés[ type + SHA-256 du fichier + options de normalisation ] + règles{ référentiel, hash du mapping, version du moteur} )` : dépend des **contenus et des règles**, jamais d'un horodatage, d'un nom de fichier ou d'un identifiant de dossier. Un état identique ne crée **pas** de nouvelle version (même fichier sous un autre nom = même empreinte ; changer le référentiel puis le remettre redonne l'empreinte d'origine).

### Sémantique des imports (jamais d'écrasement implicite)
| Mode | Règle |
|---|---|
| `add` (défaut) | nouvelles périodes ; **refusé (409)** si une période + devise est déjà couverte par un import du même type |
| `complete` | ajoute des écritures à une période existante (journal uniquement) |
| `replace` | remplace entièrement l'import ciblé (`replaces_batch_id` obligatoire) ; l'ancien devient `superseded`, ses lignes restent |
| `correct` | comme `replace`, **note de correction obligatoire** |
| suppression | `DELETE /imports/{id}` : suppression logique, nouvelle version |
Fichier déjà importé (même SHA-256) refusé ; remplacement par un fichier **et** des options identiques refusé (« même empreinte »). Import + version sont créés dans **une seule transaction** : un échec ne laisse ni ligne ni version partielle (testé).

### Statuts d'une analyse (comparée à la version courante)
`current` (même empreinte), `partially_impacted` (données modifiées, mais pas sur les périodes analysées), `obsolete` (imports couvrant les périodes analysées modifiés, **ou règles/référentiel/moteur changés**), `non_reproducible` (lignes historiques absentes : résultat consultable, non recalculable). **Invalidation conservatrice** : une analyse sans périodes précises (ex. synthèse générale) est obsolète dès qu'une donnée change. Une analyse n'est jamais réécrite ; « Relancer » crée une nouvelle analyse (`previous_run_id`) sur la version courante.

### Mémoire et cache IA rattachés aux versions
- Clé de cache = dossier + **empreinte des données et règles** + modèle + **version des instructions** (`PROMPT_VERSION`) + source/devise + prompt exact (question + faits). Une rédaction produite sur V2 n'est jamais servie pour V3 (testé), ni après changement de modèle ou d'instructions.
- Chaque réponse porte `data_version` ; la conversation conserve la version de chaque réponse ; la mémoire (`state.fingerprint`) est écartée si l'empreinte change.
- Les enquêtes acceptent `version_id` : reproduction d'une analyse sur une **version historique** tant que ses lignes sont conservées.

### API et interface
`GET /organizations/{id}/dossier` (synthèse), `/versions`, `/versions/{vid}`, `/versions/{vid}/diff?against=`, `/runs`, `/runs/{rid}`, `POST /runs/{rid}/recompute`, `PATCH /organizations/{id}` (nom, entreprise, statut, référentiel), `DELETE /imports/{id}`. Pages **Dossiers** (liste, création, ouverture) et **Dossier actif** (entreprise, périodes, version actuelle, imports, historique, analyses récentes avec statut, « Voir les changements », « Relancer l'analyse »). Le wizard d'import propose les 4 modes. Les investigations et réponses de l'analyste affichent « Données V*n* ».

### Vérifié (exécuté)
- Backend : **224 tests** passés (186 avant le Lot 2 : aucune régression des indicateurs ni des investigations), ruff et mypy sans erreur. 28 tests de dossiers/versions (`test_dossiers_versions.py`) dont **migration Alembic 0002 → head sur une base existante avec données** ; 10 tests de verrou/SQLite (`test_llm_safety.py`).
- Frontend : **11 tests Vitest** (dossier vide, dossier actif, archivé, analyse à jour, obsolète, partiellement impactée/non reproductible, recalcul en cours, liste vide, erreur de chargement, recalcul de bout en bout avec API simulée), ESLint, typecheck, build.
- Bout en bout dans le navigateur sur la base de développement migrée : dossier ancien → V1 créée à la volée avec ses SHA-256 ; enquête (« Données V1 ») ; correction d'un import (V2) ; l'enquête passe « Obsolète » avec le message « produite avec les données V1… V2 disponible » ; « Voir les changements » affiche l'import ajouté/retiré ; « Relancer » crée une analyse V2 « À jour » et conserve l'ancienne.

### Risques du Lot 4 traités
- **Verrou LLM** : libéré dans tous les cas testés (échec du commit juste après l'acquisition — test qui échoue si l'ancien ordre est rétabli, vérifié —, échec du fournisseur, rejet de validation, incident de cache sans perte de la réponse, interruption de type `BaseException`).
- **SQLite** : aucune transaction ouverte pendant la génération ; un renommage et une suppression logique d'import réussissent pendant une rédaction lente (la réponse reste étiquetée V2 et est signalée obsolète).
- **Limites du verrou** : verrou **en mémoire d'un seul processus**. Redémarrage = verrou et cache remis à zéro. Avec plusieurs processus uvicorn, chacun a son verrou et son cache : **aucune garantie multi-processus** (le serveur llama.cpp n'a qu'un emplacement de calcul, les requêtes concurrentes s'y mettent en file). Un appel LLM bloqué est borné par le délai de lecture HTTP, pas par un chien de garde.
- **Annulation** : l'interface annonce désormais que « Annuler l'attente » n'interrompt que l'attente du navigateur. **Une annulation réelle n'est pas implémentée ni démontrée.** Piste étudiée : appel llama.cpp en `stream: true`, endpoint asynchrone surveillant `request.is_disconnected()`, fermeture de la connexion amont (qui interrompt la génération côté llama-server) ; non réalisé car il change le client LLM, la validation (réponse complète nécessaire) et les tests.

## Lot 0 — état réel constaté
- Git : dépôt `accounter` sur `master`, **aucun commit**, `finpilot-ai/` non suivi. Rien n'a été commité ni poussé. Le dépôt Warimara n'est pas dans cet espace : aucun contact.
- Existant : phases 1 à 6 conformes à leur description (imports, moteur, anomalies, UI, IA, PDF). Le modèle de données a déjà `Organization`, `ImportBatch`/`SourceFile` (SHA-256), `AccountingAnomaly`, `AnalysisReport`, `AIConversation` : base suffisante pour un « dossier » minimal (Lot 2, à faire).
- Point de départ des tests : 146 passés ; fin d'itération : **172 passés**, ruff et mypy sans erreur, ESLint/typecheck/build frontend sans erreur.

## Lot 1 — défauts corrigés (un test de régression chacun : `tests/test_regressions.py`)
| Défaut | Cause réelle | Correction |
|---|---|---|
| A. « Produits (2024-01) (2024-01) » | le libellé du fait contenait déjà la période, l'interface l'ajoutait de nouveau | période = champ distinct, jamais dans le libellé (`ai/tools.py`, `fallback.py`) |
| B. « comptes cités » sans compte | les observations étaient tronquées à 8 faits ; les faits de comptes (après les totaux) disparaissaient alors que l'interprétation les citait | faits de comptes garantis dans les observations ; interprétation conditionnée à leur présence |
| C. « −100 % » trompeur | une période sans mouvement valait 0 « justifié » et produisait −100 % | statut `period_without_movement` : pas de pourcentage, avertissement « ≠ zéro confirmé » (moteur, comparaison, IA) |
| D. nombres en lettres | non détectés | « trois », « cent », « mille »… rejetés par le validateur. Reste vrai : une affirmation implicite non chiffrée n'est pas détectable ; piste = réponse à gabarits |
| E. mapping SYSCOHADA | présenté sans réserve | `mapping_disclaimer` exposé (analyse, enquête, informations manquantes) |
Effet de bord assumé : les indicateurs « évolution » d'une période sans mouvement passent en « données insuffisantes » (anciens tests mis à jour, voulu).

## Lot 3 — investigation (`app/investigation/`, `POST /api/organizations/{id}/investigations`, page « Investigations »)
Pour (agrégat : charges / produits / résultat, période A, période B) : diagnostic de chaque période (`ok`, `confirmed_zero`, `no_movement`, `incomplete`, `absent`), totaux, variation et statut, **décomposition par compte réconciliée exactement** avec l'écart (Decimal), écritures sources (journal : pièce, date, ligne ; balance : ligne), anomalies ouvertes rattachées, constats numérotés, hypothèses explicitement « non démontrées » avec vérification, informations manquantes, vérifications proposées, fichiers sources (SHA-256). Aucun LLM. Cas impossibles (période absente, périodes identiques, granularités différentes, aucune donnée, agrégat absent) = résultat explicite `impossible` + motif.

### Scénarios (`tests/test_investigation.py`, tous exécutés et passés)
| # | Scénario | Vérifié |
|---|---|---|
| 1 | exercice bénéficiaire | résultat 600 → 700, contributions +200 / −100 |
| 2 | déficitaire | −200 → −500, % calculé sur |A| |
| 3 | forte hausse des charges | 500 → 1 300 (+160 %), compte 601000 = 62,5 %, compte nouveau signalé, preuves |
| 4 | hausse du CA | +1 500 (+150 %) |
| 5 / 10 | baisse de marge, contributions opposées | résultat 500 → 200, constat de compensation |
| 6 | période absente | `impossible`, « absente ≠ zéro » |
| 7 / 13 | période incomplète, écritures déséquilibrées | état `incomplete` + note |
| 8 | zéro confirmé | −100 % légitime, distinct de « sans mouvement » |
| 9 | comparaison impossible | 3 cas (absente, identiques, granularité) + aucune donnée |
| 11 | montants atypiques | anomalie rattachée aux écritures du compte |
| 12 | période sans mouvement | pas de %, avertissement |
| 14 | devises | 422 sans choix ; EUR et XOF jamais mélangés |
| — | source balance, isolation entre organisations, validation d'entrée | passés |
**Non couverts (hors Lots réalisés) :** 15 import remplacé, 16 analyse obsolète (Lot 2) ; 17 question de suivi, 18 changement de période côté chat (Lot 4) ; 19 et 20 (LLM indisponible, affirmation inventée) sont couverts par les tests de la Phase 5 mais pas rejoués comme scénarios Phase 7.
Invariants contrôlés à chaque scénario : réconciliation exacte, totaux identiques à ceux du tableau de bord, somme des écritures preuves = contribution.

## Lot 4 (minimal) — analyste branché sur l'investigation
- Questions de variation (charges / produits / résultat, détail d'un compte, questions de suivi « Et pour les produits ? », « Détaille le compte 601000 ») → outil `investigate_variation` : totaux, écart, contributions par compte avec part de l'écart, nombre d'écritures et **lignes sources**, anomalies liées. Réponse déterministe immédiate avec hypothèses « non démontrées » et vérifications.
- Mémoire minimale persistée (migration `0002`, colonne `ai_conversation.state`, ajout non destructif ; sauvegarde `backend/data/finpilot.db.bak-before-0002` faite avant) : agrégat, périodes, comptes, dernière enquête, origines des faits, questions ouvertes. **Invalidée** si les fichiers importés changent (empreinte SHA-256).
- Interface : réponse déterministe par défaut, rédaction IA facultative (case ou bouton), contexte affiché, questions ouvertes, temps détaillés, annulation de l'attente.
- Tests ajoutés (`tests/test_assistant_investigation.py`, 13) : outil et faits, suite de question, détail de compte, invalidation des données, période absente, période sans mouvement, cache et invalidation par les données, réponse rejetée non mise en cache, refus de file d'attente LLM, mesures serveur, affirmation inventée rejetée, mémoire minimale, **régression « database is locked »** (le test échoue sans le correctif, vérifié).
- Défaut découvert et corrigé : pendant une rédaction IA de plusieurs minutes, la transaction SQLite restait ouverte et toute autre écriture échouait (le navigateur affichait « Serveur d'analyse injoignable »).

### Mesures réelles du chemin LLM (Qwen3-8B Q4_K_M, CPU seul, même dossier fictif)
| Cas | Préparation | Lecture du prompt | Génération | Validation | Total |
|---|---|---|---|---|---|
| Réponse déterministe | 134–304 ms | — | — | — | 0,2–0,3 s |
| Charges (enquête, 1ᵉʳ appel) | 42 ms | 461 tokens, 118,4 s | 241 tokens, 151,8 s | 23 ms | **276,7 s** |
| Même question répétée (cache) | 516 ms | — | — | — | **0,7 s** |
| Anomalies (autre question, prompt système déjà en cache llama.cpp) | 154 ms | 194 tokens traités, 28,9 s | 108 tokens, 61,0 s | <1 ms | **91,1 s** |
| Produits (enquête, prompt système en cache) | 95 ms | 157 tokens, 29,1 s | 266 tokens, 200,0 s | 2 ms | **229,3 s** |
Ici la génération (1,3 token/s) domine : le cache de préfixe réduit la lecture du prompt mais pas la longueur de la réponse.
La lecture du prompt est le premier poste (~4 tokens/s) ; le cache de préfixe de llama-server réduit nettement le second appel (194 tokens traités au lieu de 461). Ce n'est pas une garantie : un prompt système modifié ou un redémarrage du serveur annule ce gain. **La rédaction IA reste de l'ordre de 1,5 à 5 minutes sur ce matériel** ; l'expérience interactive repose donc sur la réponse déterministe, pas sur le LLM.
Réponse du modèle observée : chiffres bruts non mis en forme (« 2350000.0000 XOF », « 73.4375 % ») mais validés ; qualité rédactionnelle non évaluée sur un échantillon.

## Lot 5 — rapport éditable (`app/reports/draft.py`, migration `0004`, page « Rapports »)
**Principe :** les chiffres viennent uniquement du moteur et sont figés dans les sections du brouillon (aucun LLM). L'utilisateur peut : commenter chaque section, l'exclure (sauf « Sources, hypothèses et limites »), ajouter des sections libres, renommer le brouillon. Un commentaire n'est jamais un chiffre calculé : le PDF l'étiquette « Commentaire rédigé par l'utilisateur (non calculé par le moteur) ». Aucun champ de chiffre n'est modifiable (l'API refuse les champs inconnus).
- **Modèle** `report_draft` (ajout non destructif, sauvegarde `finpilot.db.bak-before-0004` avant migration de la base de dev) : version de données, paramètres, sections, `revision`, statut `draft|finalized`, `previous_draft_id`, `report_id`.
- **Sections** : synthèse + graphique, indicateurs, principaux comptes, comparaison, anomalies, **investigations** (totaux, état des périodes, contributions réconciliées, écritures sources, constats, hypothèses « non démontrées », informations manquantes, vérifications), sources avec SHA-256.
- **Version des données** : chaque brouillon est rattaché à UNE version ; elle figure dans l'en-tête et le pied du PDF avec l'empreinte et la version des règles. Une investigation calculée sur une autre version est refusée (409, « relancez-la depuis le dossier »).
- **Concurrence** : `expected_revision` obligatoire (409 si périmée). **Finalisation** : PDF définitif + `AnalysisReport`, brouillon immuable. Si les données ont changé : refus sauf consentement explicite (`accept_stale`), et le PDF porte la mention « ATTENTION… version actuelle Vn ».
- **Révision** (`POST …/revise`) : nouveau brouillon sur les données actuelles, chiffres recalculés, investigations relancées, commentaires et sections libres reportés ; l'original et son PDF restent intacts. Investigation devenue impossible : non reprise, comptée dans `params.dropped_investigations`.
- **UI** : création (choix des investigations à jour), éditeur par section, aperçu PDF « BROUILLON », bandeau d'obsolescence, finalisation conditionnée, liste des rapports avec version et badge « Obsolète ».
- **Tests** : 18 backend (`tests/test_report_drafts.py` : création, édition, chiffres non modifiables, concurrence, sections protégées/libres, investigation et provenance, aperçu et échappement du balisage, finalisation immuable, obsolescence et consentement, révision, isolation entre dossiers, dossier archivé, migration 0004 et retour arrière) et 8 frontend (`report-editor.test.tsx`). Backend 242 passés, frontend 19 passés, ruff/mypy/lint/typecheck/build OK. Vérifié aussi dans le navigateur sur la base migrée (création, commentaire, enregistrement, finalisation, lecture du PDF).
- **Limites** : pas de réordonnancement des sections ; commentaires libres non vérifiés (un chiffre saisi à la main n'est pas contrôlé contre le moteur) ; pas de résumé IA dans le rapport éditable ; pas d'export Word ; PDF jamais relu par un comptable (aucune mise en page validée) ; pas de verrou d'édition multi-onglets autre que la révision optimiste ; investigations « partiellement impactées » refusées au même titre qu'obsolètes.

## Performance (mesurée)
Investigation sur un jeu de 18 lignes : 51–65 ms en régime établi (421 ms au premier appel), calcul + preuves + anomalies, sans LLM. **Non mesuré** : gros volumes (dizaines de milliers de lignes) ; la lecture des écritures d'un compte se fait en mémoire. Le chemin LLM n'a pas été re-mesuré dans cette itération ; le constat de 184 s reste valable. Aucune amélioration LLM n'a été faite (Lot 4).

## Limites connues
- Routage des questions toujours par mots-clés français ; question inhabituelle = synthèse générale. Pas de streaming ; l'annulation n'interrompt que l'attente côté navigateur (le calcul llama-server en cours se termine).
- Réponse IA mise en cache : clé liée au prompt exact ; non partagée entre redémarrages du serveur (cache en mémoire).
- « Période incomplète » = pièces déséquilibrées (journal) ou lignes de balance inexploitables ; l'exhaustivité réelle d'un mois n'est pas vérifiable sans référence externe.
- Comparaison limitée à deux périodes de même granularité ; pas de N/N-1 automatique, pas d'agrégats détaillés (marge, FRNG…).
- Hypothèses génériques (volume/prix, décalage, reclassement) : pas des règles comptables ; à faire relire par un professionnel.
- Aucun test frontend automatisé ; vérification manuelle de la page dans le navigateur uniquement.
- Le rapport éditable intègre les investigations (Lot 5) ; le rapport PDF « rapide » (sans brouillon) ne les intègre pas.

## Questions à soumettre au comptable (aucune réponse reçue)
1. Quels agrégats et comparaisons sont indispensables (N/N-1, mois, trimestre, budget) ?
2. Quels exports vos clients fournissent-ils (logiciel, format, journal ou balance) ?
3. Quels seuils jugez-vous pertinents pour « variation significative » et « montant atypique » ?
4. Le mapping par préfixes SYSCOHADA correspond-il à vos regroupements ? Lesquels manquent ?
5. Quel niveau de détail attendez-vous dans un rapport remis à un client ?

## Limites du Lot 2 et prochain lot
- Détection d'impact **conservatrice** : « périodes concernées » = périodes des imports ajoutés/retirés ; pas d'analyse fine par compte. Le statut « partiellement impacté » est un signal, pas une garantie.
- Pas de purge ni d'export des données historiques : `non_reproducible` n'apparaît que si des lignes disparaissent hors de l'application (simulé en test).
- Corrigé au Lot 5 : le rapport éditable affiche la version des données dans le PDF, et la liste des rapports signale un PDF obsolète. Le PDF « rapide » ancien n'affiche toujours pas sa version dans le document (seulement dans la liste).
- Les analyses « impossibles » (période absente…) ne sont pas enregistrées. Le dossier de démonstration et les dossiers de test restent à nettoyer à la main.
- Mono-utilisateur local : aucun contrôle d'accès ; l'archivage est un statut, pas une protection.
- Prochaine étape : conduire la session d'évaluation avec un comptable (protocole prêt), puis traiter ses retours.

*Protocole d'évaluation avec le comptable (Lot 6) : rédigé, non exécuté. Aucun résultat d'évaluation humaine n'existe ; ne pas écrire « validé par un comptable ».*
