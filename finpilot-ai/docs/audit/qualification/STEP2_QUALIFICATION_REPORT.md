# Étape II — Rapport de qualification fonctionnelle

Date : 06/12/2026 · Dossier : « [DÉMO] Sahel Négoce Distribution » (données **fictives**, environnement de démonstration, port 8021 / 3021 ; **le pilote n'a pas été touché**) · Rien n'est commité ni déployé.
Ce rapport est une qualification **logicielle** : il n'est ni une validation professionnelle ni une certification normative.

## 1. Méthode et ce qui a réellement été exécuté
- **Jeu de données** : `demo/seed_step2_qualification.py` (API) : 21 acteurs, 6 entretiens, 5 observations, 4 procédures, 3 cartographies, 8 preuves.
- **Parcours dans le navigateur intégré** (puis contrôle de la persistance côté serveur par l'API) :
  - réalisés avec **clics et glissements réels** : glisser-déposer d'une activité entre couloirs, zoom à la molette, création de deux liens (aller et boucle de retour) entre activités, création des couloirs, validation de la cartographie ;
  - réalisés avec saisies pilotées par script (événements React sur les vrais champs de l'interface, faute de pouvoir saisir au clavier des dizaines de champs) : création et tenue d'un entretien DAF, réponse structurée et demande documentaire, contradiction à deux déclarations, observation divergente, preuve liée, ajout de règle et nouvelle version de procédure, rapprochement de deux risques, appréciation et décision sur un risque, révision de planification, résolution de points, revue, validation, modification post-validation, réouverture.
- **Rechargement** : après redémarrage des serveurs, le bandeau « Dossier validé… » et les données sont revenus à l'identique (persistance confirmée).
- **Exports** : fichiers réels générés par l'API (`step2/export_*.pdf|xlsx`), lus en texte (`pdftotext`), rendus en images (`pdftoppm`) et ouverts avec openpyxl.
- **Captures** : `step2/screens/` (éditeur : déplacement, liens et boucle, table synchronisée ; contradiction ; risque retenu et rapproché ; tableau de bord ; pages du PDF).

## 2. Résultats des contrôles automatiques (dernière exécution)
| Contrôle | Résultat |
|---|---|
| pytest complet (WSL) | **476 passed, 1 deselected** (dernière exécution, après tous les correctifs) ; non-régression de l'étape I incluse (aucune assertion de l'étape I modifiée ; seul le test de migration a été étendu) |
| mypy (134 fichiers) | Success: no issues |
| ruff (app, tests) | All checks passed |
| tsc, eslint (app, components, features, lib), vitest | 0 erreur ; **90** tests passés (11 fichiers) |
| `npm run build` (démo) | compilé |
| Migrations 0017–0019 | additives, couvertes par `test_migration_0017…` (toutes les tables `kn_*` + retour arrière sans toucher la planification) |

**Test désélectionné** : le marqueur `llm_integration` (`pyproject.toml`, `addopts = "-m 'not llm_integration'"`) exclut le seul test qui exige un vrai serveur llama.cpp ; aucune fonction de l'étape II n'utilise de LLM.

## 3. Défauts trouvés en qualification et corrigés
| # | Défaut | Preuve / correctif |
|---|---|---|
| 1 | Toute date ISO reçue en JSON → erreur 500 | 500 constatée au chargement ; `service.coerce` + test |
| 2 | Modèles de processus abrégés (10/8/6/7/5/5/4/5) vs LOT 6.7 (16/10/7/10/9/9/7/9) | `reference.py` ; test des tailles |
| 3 | Exports : codes techniques anglais, contradictions/réserves absentes, conditions de liens et sources non citées, dates ISO | refonte `exports.py` ; test dédié |
| 4 | Promotion d'un signal : sources d'origine perdues | UI corrigée ; la donnée de démo antérieure garde le signal comme source |
| 5 | Rapprochement limité aux risques « similaires » | rapprochement manuel de toute paire ; « source commune » ajouté |
| 6 | Justification de validation de cartographie pré-écrite | saisie par l'auditeur |
| 7 | Lien invalide non supprimable depuis l'éditeur | alerte + bouton ; l'erreur bloquante du seed (lien vers une activité inexistante) a été détectée par le contrôle structurel puis corrigée dans l'interface |
| 8 | Conversion d'une réponse en risque : pas de cycle, intitulé = question | cycle hérité, intitulé modifiable |
| 9 | Observation renseignée comptée « 0 / 5 » dans l'avancement | statut `done` par défaut si pratique observée ; test |
| 10 | `ruff format app` avait reformaté ~45 fichiers existants (deux fois) | restaurés depuis Git ; seuls 3 fichiers existants portent des modifications (4 lignes) |
| 11 | Glissement d'une activité dans son propre couloir : réaffectait l'acteur, archivait la version et invalidait le dossier (campagne 2, glissement réel) | `dropInLane` ne change rien dans le même couloir ; début/fin sans acteur ; 2 tests ; revérifié en réel |
| 12 | Liens système–processus affichés « manquants » alors que les cartographies les établissent | liens dérivés (`used_in_activities`) ; test |
| 13 | Titre d'un risque non corrigeable | `title` admis dans l'appréciation (historisé) ; test |
| 14 | Données de démonstration créées avant les correctifs (sources perdues, titre = question) | corrigées par API, caractère fictif conservé |

## 4. Matrice des exigences (LOT 0 à 12)
PASS = démontré par test et/ou parcours ; PARTIAL = présent mais incomplet ; FAIL = absent ou incorrect ; BLOCKED = impossible faute d'information ou de mécanisme.

| Lot | Exigence | État | Preuve / commentaire |
|---|---|---|---|
| 0 | Diagnostic, baseline, migrations, état Git | PASS | `STEP2_DIAGNOSTIC.md` ; suite verte avant les modifications ; §6 |
| 1 | 63 thèmes (6/10/8/8/8/7/6/5/5), provenance, non exhaustif/non validé | PASS | `test_reference_is_the_63_themes…` |
| 1 | Libellés **exacts** des 63 questions et 5 questions générales | **BLOCKED** | le brief ne fournit que les informations à recueillir (une seule question verbatim) ; adaptations ouvertes de FinPilot |
| 1 | Contrat de colonnes QCI + 5 états distincts, absence ≠ « non », déclaré ≠ efficace | PASS | `qci-contract` ; tests de garde-fous ; `qci_answer:null` |
| 1 | Référentiel comptable contextualisé (G6) | PASS | test |
| 2 | Rattachement à la mission, reprise sans ressaisie, impact sur la planification | PASS | fiche fusionnée ; `planning-impact` |
| 2 | Référentiel organisationnel (entité ≠ auditeurs, cumuls, délégations) | PASS | test acteurs ; démo (cumul de fonctions) |
| 2 | Preuves : champs, 6 statuts, multi-liens sans duplication | PASS | test ; parcours navigateur (preuve liée) |
| 2 | Document et version associés à une preuve | PASS | `document_id/version` ; sélecteur de la bibliothèque ; lien vérifié (preuve → PDF téléversé, `document_name`) |
| 3 | 11 guides contextualisés, personnalisables | PASS | `guides` ; démo |
| 3 | Préparation d'entretien (champs du 3.3) | PARTIAL | UI : intitulé, guide, interlocuteur, cycle, date, documents ; participants, auditeur, durée, service via API seulement |
| 3 | Saisie structurée, conversions (acteur, procédure, demande, observation, point, risque) | PARTIAL | UI : réponse, répondant, contrôles déclarés, preuve, point, demande, signal, risque ; acteur/procédure/observation à réaliser via API |
| 3 | Contradictions conservées, sources associées, sans arbitrage | PASS | test + parcours navigateur ; décision documentée obligatoire |
| 3 | Interface : filtres, calendrier, export du compte rendu | PASS | filtres UI (texte, cycle, statut) ; calendrier de la mission réutilisé ; `minutes.pdf` par entretien ; test `useFilter` |
| 4 | 16 modèles, fiche, description structurée, comparaison, divergence documentée | PASS | tests ; observation divergente en navigateur |
| 4 | Fiche d'observation complète dans l'UI | PARTIAL | UI : cycle, processus, activité, pratiques, contrôles, documents, exceptions, limites, preuve ; heure, lieu, personnes via API |
| 5 | Registre, statuts, étapes, règles sourcées, matrice, versions archivées | PASS | tests ; règle et version en navigateur |
| 5 | Consultation des manuels, sections/pages, comparaison visuelle de versions | PARTIAL | versions archivées et impact ; pas de vue de comparaison |
| 5 | Impact d'une nouvelle version sur cartographies et risques | PASS | navigateur : « 1 cartographie citée dont 1 validée à revoir » |
| 6 | Modèle unique graphe/table, activités, responsabilités structurées | PASS | tests ; table synchronisée en navigateur |
| 6 | Éditeur graphique (glisser, zoom, navigation, créer/supprimer, relier, branches, boucles, couloirs, responsabilités, persistance, associations) | PASS | React Flow ; 11 tests de logique + 5 tests de composant (mini-carte, zoom, table) ; glissements réels dans le navigateur |
| 6 | 8 modèles complets, activités « prévues » non confirmées | PASS | corrigé (défaut 2) ; test |
| 6 | Prévu / déclaré / observé / validé | PARTIAL | statut par activité, pas quatre cartes distinctes |
| 6 | Contrôles structurels 6.9 (erreurs vs avertissements) | PASS | tests ; erreur réelle détectée sur la démo |
| 6 | Livrables graphiques exportés | PASS | diagramme dans le PDF (segments, couloirs, conditions, boucles) ; Excel : tableaux |
| 7 | Registre unique, signal → proposition → retenu, aucune valeur inventée, pas de risque résiduel | PASS | tests + navigateur |
| 7 | Rapprochement documenté, jamais de fusion | PASS | navigateur : 2 risques conservés, historique des deux côtés |
| 7 | Fiche de risque complète (probabilité/impact motivés, causes/conséquences) | PARTIAL | notes présentes dans le modèle ; UI : niveau inhérent + justification, causes |
| 7 | Révision de la planification sans modification silencieuse | PASS | navigateur : plan « validé » inchangé après proposition, « à réviser » seulement après acceptation justifiée |
| 8 | Contrats de données, correspondance QCI, inventaire des contrôles, passage entre étapes | PASS | `step3/contract`, `reference-check` ; `STEP3_READINESS.md` |
| 9 | Tableau de bord par module/cycle aux règles explicites | PASS | navigateur ; test |
| 9 | Synthèse, revue, validation, réouverture, historique | PASS | navigateur + test ; décision obligatoire si réserves |
| 9 | Exports PDF/Excel : version identifiable, filtre, non validés signalés, références aux preuves | PASS | §5 |
| 9 | « Respecter les droits existants » | **BLOCKED** | l'application n'a pas d'authentification ni de droits |
| 10 | Navigation, liens contextuels, états vides, erreurs, avertissement avant perte | PARTIAL | oui dans l'éditeur ; recherche et filtres globaux absents |
| 11 | Migrations 0017/0018 additives et réversibles | PASS | test de migration |
| 11 | Reprise des anciennes rubriques et risques libres | PARTIAL | conservés tels quels, **aucune correspondance inventée**, pas de conversion |
| 11 | Tests demandés (règles, API, isolation, liens, contradictions, versions, révision, exports, sans LLM) | PASS | 467 tests |
| 11 | Synchronisation graphe/table testée automatiquement | PASS | test de composant : ajout de nœud → table, ligne → propriétés |
| 11.4 | 1 cycle achats de l'entretien à la synthèse | PASS | démo |
| 11.4 | 2 contradiction sans arbitrage / 3 divergence → proposition de risque | PASS | navigateur |
| 11.4 | 4 cycle non applicable motivé | PARTIAL | thème non applicable motivé testé ; non-applicabilité d'un cycle = décision de planification |
| 11.4 | 5 absence de documents sans « non » / 6 branche invalide + boucle légitime | PASS | tests |
| 11.4 | 7 nouvelle version de procédure vs cartographie validée / 8 risque → révision / 9 validé puis rouvert | PASS | navigateur |
| 11.4 | 10 ancienne mission migrée sans perte | PARTIAL | migration avec données ; pas de scénario d'ancienne mission de l'étape II (inexistante) |
| 1.1 | Responsabilités structurées indépendantes du diagramme (multi-fonctions, partagées, temporaires, prévues/déclarées/observées) | PASS | `test_responsibility_matrix_…` ; dossier 2 en navigateur |
| 1.2 | Règles internes complètes (autorité, périmètre, seuil+devise, validité, exceptions, justificatifs, version source ; formalisée/déclarée/observée) ; délégations temporaires | PASS | `test_rules_delegations_…` ; dossier 2 |
| 1.3 | Référentiel des systèmes d'information (champs demandés ; manquant ≠ inconnu ≠ aucun ; plusieurs systèmes par activité) | PASS | `test_system_register_…`, `test_activity_can_use_several_systems…` ; dossier 2 |
| 2 | Un déplacement graphique ne modifie ni données, ni version, ni validation, ni empreinte | PASS | `test_layout_only_change_…` + glissement réel sur carte validée (empreinte `be17c56b…` inchangée) |
| 5 | Couverture structurelle des 5 sous-étapes + détection de modification | PASS | `step3/coverage`, `STEP3_READINESS.md`, mesurée sur 2 dossiers |
| 12 | Livrables documentaires | PASS | notes, règles et contrats, guide, étude de l'éditeur, préparation étape III, ce rapport |

**Totaux** (51 exigences) : PASS 39 · PARTIAL 10 · FAIL 0 · BLOCKED 2.

## 4 bis. Seconde campagne indépendante — « [DÉMO] Atelier Industriel du Fleuve » (industrie, fictive)
Chargée par `demo/seed_step2_industrial.py` (aucune conclusion du dossier 1 réutilisée). **Modes** : **N** = navigateur (clics/glissements réels) ; **S** = navigateur piloté par script (événements sur les vrais champs) ; **A** = API directe.
| # | Parcours | Mode | Constat (relu après rechargement/API) |
|---|---|---|---|
| 1 | Personne exerçant plusieurs fonctions | S + A | Moussa Kane = responsable stocks + magasinier ; matrice « natures héritées » sans duplication |
| 2 | Délégation temporaire | S | DAF → contrôleur de gestion (mars) ; directeur industriel → chef d'atelier (mai) ; « source non renseignée » signalée |
| 3 | Activité à plusieurs systèmes | A (données) | « Entrée du produit fini » : GPAO + comptabilité ; `used_in_activities` |
| 4 | Contradiction procédure/observation et entre déclarations | S | écart P-07 vs 2 sorties sans OF ; contradiction responsable stocks / chef d'atelier avec les deux textes |
| 5 | Procédure modifiée après validation | S | v2 → v3 : impact « 1 cartographie validée à revoir », bandeau « modifié depuis », règle devenue `stale_version` |
| 6 | Risque partagé par plusieurs processus | S (risque) + **A** (lien) | un risque relié à 2 processus et 2 activités ; **le lien multi-processus n'a pas d'écran** |
| 7 | Cartographie avec exception et boucle | A (données) + N | « panne » et « retouche » ; 0 erreur structurelle ; diagramme présent dans le PDF |
| 8 | Information manquante sur un système | S | GPAO : journalisation manquante, sauvegardes « inconnues déclarées » ; interface bancaire : 5 manques ; aucune conclusion |
| 9 | Révision de la planification | S | proposition acceptée avec justification ; plan non validé → aucune révision ouverte (attendu) |
| 10 | Validation avec réserves puis réouverture motivée | S | refus sans décision, validation v1, réouverture avec motif ; historique `validated` / `reopened` |
| + | Glissement d'une activité sur carte validée | **N** | après correction : position modifiée, validation v2, version et empreinte inchangées |
Limites de cette campagne : saisies massives par script ; entretiens, observations, preuves et base de départ chargés par l'API ; un seul dossier supplémentaire ; aucun humain n'a saisi au clavier.

## 5. Qualification des exports
| Contrôle | Résultat |
|---|---|
| Lisibilité, pagination | 7 pages A4, en-têtes de tableau répétés, pied de page « état · empreinte · Page n » ; colonnes ajustées après relecture visuelle |
| Cohérence des données | contrôlée contre l'API (acteurs, entretiens, 5 observations, 4 procédures, 3 cartographies, 2 risques, 8 preuves) |
| Provenance | risques → sources et contrôles identifiés ; activités → sources/preuves (Excel « Provenance des activités ») ; règles → source |
| Risques | tableau + détail (provenance, rapprochements) |
| Preuves | type, statut, source, référence, limites |
| Filtre par cycle | export trésorerie : 0 mention d'achats ou de ventes |
| Réserves et statuts | section « Réserves, limites… » (compteurs) + décision de l'auditeur ; « BROUILLON » / « VALIDÉ v1 » / « MODIFIÉ DEPUIS : nouvelle revue requise » (fichiers validé, modifié, rouvert) |
| Mentions obligatoires | avertissement (aucune conclusion de contrôle interne, aucune conformité normative, modèles non validés, validations déclaratives) |
| Absence de données complétées | champs inconnus exportés « Non renseigné (inconnu) » ; risque non apprécié « Non évalué » |
| Excel | 17 feuilles ; textes neutralisés contre l'injection de formules (test) |
| Réserve | aucune image du diagramme ; le risque « Quels documents sont produits… » conserve l'intitulé de la question (donnée de démo créée avant la correction 8) |

## 6. État Git
- **Suivi, modifié (existant)** : `main.py` (+2 lignes), `persistence/models.py` (+1), `planning/risks.py` (±1), `pyproject.toml` (ignores par fichier), `tests/test_planning_migration.py`, `components/app-shell.test.tsx`, `features/audit/audit-view.tsx`, `lib/nav.ts`, `package.json` + `package-lock.json` (React Flow), `.gitignore` (+2 lignes).
- **Nouveau, à conserver** : `app/knowledge/`, `app/api/knowledge.py`, `knowledge_models.py`, migrations 0017/0018/0019, `tests/test_knowledge*.py`, `demo/seed_step2_qualification.py`, `demo/seed_step2_industrial.py`, `frontend/features/audit/{understanding-*,process-flow,process-model}.tsx` et leurs tests, `frontend/app/audit/prise-de-connaissance/`, documents `docs/audit/STEP2_*`, `STEP3_READINESS.md`, `qualification/STEP2_QUALIFICATION_REPORT.md`, `qualification/step2/` (exports et captures de preuve).
- **À ne pas commiter** : `frontend/.next-demo/` (95 Mo) et `backend/data-demo/` (désormais ignorés) ; `.claude/` ; `docs/audit/qualification/qualification_{commercial,industrial,services}.json` (régénérés par les tests : à restaurer par `git checkout`) ; `docs/audit/exports_qa/` et `qualification_runs.jsonl` (antérieurs à cette session).

## 7. Limites restantes (identifiées et justifiées)
- **BLOCKED** : libellés exacts des questions du questionnaire et 5 questions générales **jamais fournis** (restent explicitement manquants, aucune formulation inventée) ; **pas d'authentification** (limite du produit, documentée ; aucun système de gestion des utilisateurs n'est ajouté).
- **PARTIAL (10)**, tous secondaires pour l'étape III : préparation et saisie structurée d'entretien (participants, durée, service : API), fiche d'observation complète (heure, lieu, personnes : API), comparaison visuelle de versions de procédure, quatre cartes prévu/déclaré/observé/validé (statut par activité à la place), fiche de risque (notes probabilité/impact : modèle seulement), avertissement avant perte de modifications limité à l'éditeur, reprise des anciennes rubriques libres (non migrées, aucune correspondance inventée), non-applicabilité d'un cycle (décision de planification), scénario « ancienne mission migrée ».
- **Qualification** : les deux campagnes reposent sur des saisies pilotées par script et des chargements par API ; aucun humain n'a saisi au clavier ; seuls les glissements, connexions et validations de cartographie ont été faits à la souris. Le lien « risque partagé par plusieurs processus » n'a pas d'écran.
- Contrôles informatiques : structure prête, données fictives peu nombreuses.

## 8. État de préparation de l'étape III
QCI : **prête** · Tests de conformité : **prête** · Séparation des tâches : **prête (structure)** · Autorisations et validations : **prête (structure)** · Contrôles informatiques : **prête (structure)**. Détails, mesures sur les deux dossiers et mécanismes de détection : `../STEP3_READINESS.md`.

## 9. Critères de sortie
| Critère | État | Preuve |
|---|---|---|
| Aucun défaut bloquant | OK | 14 défauts corrigés ; aucun FAIL |
| Deux dossiers fictifs qualifiés | OK | §1–§4 bis |
| Contrat couvrant structurellement les 5 sous-étapes | OK | `step3/coverage` ; `test_step3_coverage_…` |
| Tests de non-régression des cartographies | OK | 11 + 5 tests frontend ; `test_layout_only_…`, `test_structural_checks_…`, `test_pdf_contains_the_process_diagram_…` |
| Risques et preuves conservent leur provenance | OK | `kn_risk_link.sources`, `kn_evidence` ; exports §5 |
| Validations et réouvertures cohérentes | OK | deux dossiers, historique `validated`/`reopened` |
| Tests backend et frontend verts | OK | 476 / 90 |
| Démonstration = dernier code | OK | backend et frontend reconstruits après le dernier correctif |
| Limites identifiées et justifiées | OK | §7 |

## 10. Décision : **GO CONDITIONNEL — l'étape III peut démarrer**
**Preuves** : tous les critères de sortie sont satisfaits ; 0 FAIL ; 39 PASS sur 51 ; les garde-fous (absence ≠ « non » ≠ inefficacité, déclaré ≠ évalué, aucun seuil/délégation/règle inventé, registre unique, plan jamais modifié en silence, mise en page sans effet sur les données) sont testés et rejoués sur deux dossiers.
**Pourquoi conditionnel** (aucune de ces conditions n'empêche de commencer l'étape III) : (1) fournir les libellés exacts du questionnaire (sinon l'étape III travaille avec les adaptations ouvertes, marquées comme telles) ; (2) validation métier humaine des modèles de processus, guides et référentiels (aucune validation professionnelle n'est affirmée) ; (3) une passe de saisie humaine sur un dossier réel de test avant usage en mission ; (4) l'absence d'authentification reste une limite du produit.
