# FinPilot AI — dossier technique pour la conception d'un système agentique

Document destiné à un expert chargé de définir la meilleure stratégie pour ajouter une couche **agentique** (agents orchestrant des outils) à FinPilot AI. Il décrit ce qui existe réellement, ce qui est déterministe, ce qui est interdit, et où un agent apporterait de la valeur. Rédigé d'après le code et les documents du dépôt ; les chiffres de tests sont ceux relevés à la dernière vérification complète (backend : suite complète, ruff et mypy sans erreur ; frontend : 64 tests).

> **Statut du produit** : implémenté et vérifié techniquement sur des **données fictives**. Aucun comptable ni auditeur ne l'a validé (bibliothèque de procédures, seuils, mapping SYSCOHADA). Plusieurs lots sont **non commités** (voir §14).

---

## 1. Vision et règles non négociables

FinPilot AI est une plateforme **locale** d'analyse comptable et d'audit. Principe directeur : **« le moteur comptable calcule, le LLM interprète »**.

Règles qui doivent survivre à toute couche agentique :
1. **Aucun calcul financier par le LLM.** Tout chiffre vient du moteur (`Decimal`, 4 décimales, arrondi bancaire, stockage texte). Le frontend ne calcule rien non plus.
2. **Données insuffisantes ≠ zéro.** Une valeur non calculable est « non calculable » avec son motif. Une période sans mouvement n'est pas un zéro confirmé.
3. **Aucune causalité inventée.** Les hypothèses sont toujours « non démontrées » avec la vérification à faire.
4. **Aucune conformité affirmée** (SYSCOHADA, ISA, normes locales) sans validation professionnelle. Jamais « validé par un comptable ».
5. **L'humain décide** : seuils, conclusions, visas, pointages, clôture. Le moteur dépiste et propose.
6. **Le LLM est optionnel** : l'application fonctionne entièrement sans lui (repli déterministe).
7. **Pas de suppression de données réelles** ; migrations versionnées et non destructives ; jamais de remise à zéro de la base.
8. **Aucun téléchargement de modèle ou de LLM** sans permission explicite du propriétaire.
9. **Aucun secret dans Git** ; données de vrais clients jamais versionnées.
10. **Pas de couplage avec le produit Warimara** (autre produit, hors périmètre).
11. Mode **mono-utilisateur** ; les noms d'intervenants sont déclaratifs, sans authentification applicative.

---

## 2. Pile technique

| Couche | Technologie |
|---|---|
| Backend | Python ≥ 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic, reportlab (PDF), pypdf (texte PDF) |
| Base | SQLite (montants en TEXT exact) ; une seule instance du backend |
| Frontend | Next.js 16 (App Router), React 19, TypeScript strict, Tailwind, TanStack Query, RHF + Zod, Recharts, Vitest |
| LLM (facultatif) | `llama-server` (llama.cpp) en boucle locale, client HTTP compatible OpenAI ; modèle de travail Qwen3-8B Q4_K_M |
| OCR (facultatif) | `tesseract` + `pdftoppm` (poppler), seulement s'ils sont installés |
| Word / Excel | générateur `.docx` interne minimal (sans dépendance) ; `.xlsx` pour les pièces demandées |
| Déploiement | `deploy/install.sh` : nginx (HTTPS + authentification HTTP obligatoire), systemd, sauvegardes nocturnes ; Ubuntu/Debian et Amazon Linux 2023 |
| Qualité | pytest, ruff (ligne 110), mypy strict ; dev sous WSL Ubuntu |

Dépôt : `finpilot-ai/` (backend, frontend, docs, fixtures, pilot, deploy). Branche `main`.

---

## 3. Architecture des modules backend (`backend/app`)

| Module | Rôle |
|---|---|
| `core` | configuration (`FINPILOT_*`), erreurs typées, `money.py` (Decimal), formatage |
| `imports` | lecture CSV/XLSX, mapping de colonnes, normalisation, validation, commit explicite, conservation du fichier (SHA-256) |
| `accounting` | qualité des données, référentiel (`chart.py` : mapping SYSCOHADA prudent et surchargeable), classification de bilan déclarée |
| `analytics` | moteur d'indicateurs pur (fonctions sur `Decimal`, sans DB ni LLM) |
| `anomalies` | règles expliquables, signaux statistiques, lignes sources, jamais « fraude » |
| `investigation` | décomposition réconciliée d'une variation (par compte, rubrique, composante), écritures-preuves |
| `diagnostic` | diagnostic de performance multi-périodes et dimensions de bilan (liquidité, BFR, trésorerie), emplois-ressources |
| `versioning` | `DataVersion` (empreinte), fraîcheur des analyses, diff entre versions |
| `ai` | analyste : planificateur par règles → outils fermés → faits → LLM facultatif → validation → repli |
| `reports` | PDF (synthèse, brouillons éditables, sections de diagnostic) |
| `audit` | missions d'audit : seuils, feuilles maîtresses, tests d'écritures, MUS, programme, anomalies d'audit, points, rapprochement bancaire, pièces demandées, circularisation, versions de balance |
| `documents` | dépôt de pièces, extraction déterministe, rapprochement proposé, justification des écritures |
| `api` | routes FastAPI (un fichier par domaine) |
| `persistence` | modèles SQLAlchemy, session ; migrations dans `backend/migrations` |

Sources de vérité : `docs/architecture.md`, `docs/rapport-final.md`, `docs/phase7.md`, `docs/phase8.md`, `docs/audit.md`, `docs/documents.md`, `docs/rapprochement-bancaire.md`, `docs/pieces-circularisation.md`, `docs/versions-balance.md`, `docs/navigation.md`, `docs/llm.md`, `docs/deploiement.md`, `docs/pilote.md`.

---

## 4. Modèle de données (tables)

Migrations `0001` à `0013`, toutes additives, avec `downgrade` testé pour les plus récentes.

- **Dossier et imports** : `Organization` (dossier client : référentiel choisi explicitement, statut actif/archivé), `FiscalPeriod`, `ImportBatch` (modes add/complete/replace/correct, statuts committed/superseded/deleted logique), `SourceFile` (SHA-256), `Account`, `AccountingEntry` (journal, `source_row` sur chaque ligne), `TrialBalance`.
- **Analyses** : `FinancialMetric`, `AccountingAnomaly` (identifiant stable, statut de traitement), `AnalysisReport`, `AnalysisNote` (ajout seul), `ReportDraft` (brouillon éditable, révision optimiste), `AIConversation` (mémoire minimale), `DataVersion` (empreinte de contenu + règles, instantané des imports), `AnalysisRun` (résultat figé et version des données).
- **Audit** : `AuditEngagement` (mission), `AuditWorkpaper` (feuille de travail figée, rattachée à une version), `AuditReview`, `AuditProcedure` (programme, visas), `AuditSampleItem`, `AuditMisstatement` (écart d'audit et effets), `AuditFinding` (point d'audit), `AuditControl` (contrôle interne), `AuditFollowup` (suivi, ajout seul).
- **Documents** : `Document`, `DocumentLink` (rattachement nominatif, détachement logique).
- **Rapprochement bancaire** : `AuditBankStatement`, `AuditBankLine`, `AuditBankMatch` (ajout seul, révocation logique ; kinds `match|explain|group`), `AuditBankGroupItem` (lots 1↔n).
- **Pièces demandées** : `AuditRequest`, `AuditRequestEvent` (événements horodatés, ajout seul).

Conventions : montants `Decimal` en TEXT ; chaque table métier porte `organization_id` (isolation **logique**, pas de sécurité multi-tenant) ; suppression toujours logique ; empreinte SHA-256 des fichiers.

---

## 5. Fonctionnalités par domaine

### 5.1 Imports et qualité
CSV/XLSX, mapping de colonnes suggéré, aperçu, rapport de validation (équilibre, doublons, montants négatifs, devises mixtes, périodes), import seulement après validation explicite. Un fichier déjà importé (même SHA-256) est refusé. Import + version créés dans **une seule transaction**. Les devises ne sont jamais mélangées (paramètre obligatoire si plusieurs).

### 5.2 Versions de données
Chaque état distinct des données crée une `DataVersion` : empreinte = SHA-256(contenus triés + options de normalisation + règles). Un état identique ne crée pas de version. Les analyses sont classées `current`, `partially_impacted`, `obsolete`, `non_reproducible` ; une analyse n'est jamais réécrite (« relancer » en crée une nouvelle).

### 5.3 Indicateurs, anomalies, comparaison
Produits, charges, résultat, marges, croissance, créances, dettes, trésorerie, FRNG, BFR simplifié, liquidité (si classification déclarée). Chaque indicateur porte formule, sources, hypothèses, statut. Comparaison de périodes. Anomalies configurables, idempotentes, avec lignes sources.

### 5.4 Investigation et diagnostic
Investigation d'une variation d'agrégat (charges/produits/résultat) entre deux périodes : diagnostic de chaque période (`ok`, `confirmed_zero`, `no_movement`, `incomplete`, `absent`), décomposition **réconciliée exactement** (Decimal), écritures sources, constats numérotés, hypothèses « non démontrées », informations manquantes, vérifications proposées. Diagnostic multi-périodes (dimensions performance, structure des charges, qualité des données ; bilan si classification déclarée). Aucun score global ni verdict.

### 5.5 Analyste IA existant (le seul « agent » actuel, déjà encadré)
Pipeline `backend/app/ai/` :
1. `planner.py` : comprend la question **par règles** (mots-clés français) et choisit les outils — le modèle ne choisit aucun outil.
2. `tools.py` : registre **fermé** d'outils (`metric_snapshot`, `period_series`, `compare_periods`, `top_accounts`, `expense_breakdown`, `open_anomalies`, `data_quality`, `investigate_variation`), arguments validés (Pydantic `extra=forbid`), aucun SQL ni code généré.
3. `facts.py` : chaque résultat devient un fait identifié (`F1`…) avec valeur exacte, unité, période, origine ; libellés issus des fichiers nettoyés et marqués non fiables.
4. `prompt.py` : faits dans un bloc JSON du message utilisateur, jamais dans le rôle système.
5. `client.py` : hôte local par défaut (`FINPILOT_LLM_ALLOW_REMOTE=true` requis sinon), timeouts, `max_tokens` borné.
6. `validate.py` : rejette si structure invalide, fait cité inexistant, **chiffre non justifié par un fait**, montant abrégé, nombres en lettres, référence réglementaire.
7. `fallback.py` : synthèse déterministe (mêmes sections), utilisée si le LLM est absent, lent, occupé, invalide ou rejeté.

Également : cache des rédactions validées (clé = dossier + empreinte données/règles + modèle + `PROMPT_VERSION` + prompt exact), **une seule rédaction LLM à la fois** (verrou mémoire, un processus), mémoire de conversation minimale invalidée si les données changent, mesures de temps par réponse. Réponse déterministe immédiate par défaut ; la rédaction LLM est une option.

### 5.6 Rapports
Rapport PDF et **brouillon éditable** : chiffres figés depuis le moteur, commentaires utilisateur étiquetés « non calculés par le moteur », sections libres, révision optimiste (`expected_revision`), finalisation immuable, refus ou consentement explicite si les données ont changé.

### 5.7 Module d'audit (mission)
Démarche en 7 étapes, regroupée en 5 paniers dans l'interface (Mission & Cadrage · Planification & Risques · Contrôle des Cycles · Synthèse & Supervision · Rapports & Clôture).
- **Planification** : repères chiffrés avec provenance ; l'auditeur choisit repère et %, le moteur calcule seuil global, seuil de travail, seuil d'insignifiance (fourchettes de pratique, non normatives).
- **Prise de connaissance** (7 sections) et **contrôle interne** (matrice risque/contrôle) : saisis par l'auditeur, l'outil ne conclut rien.
- **Feuilles maîtresses** par cycle et compte (N, N-1, variation, % du seuil, mouvement du journal, contrôles balance/journal, ouverture N = clôture N-1) ; un contrôle impossible est « non vérifiable », jamais « OK ».
- **Programme** : 32 procédures par cycle et assertion (12 reliées à un test automatique), visas préparateur puis réviseur (deux personnes distinctes), effacés à toute modification.
- **Tests d'écritures (14)** : déséquilibre, doublons (dont ligne répétée dans une pièce), trous de numérotation, montants ronds, fin de période, lignes ≥ seuil, libellé absent, Benford (≥ 300 montants), paires de comptes rares, libellés sensibles, montants juste sous un seuil, écritures du week-end, contre-passations après clôture, écritures sans pièce justificative.
- **MUS** : facteurs de fiabilité de Poisson, taille d'échantillon, intervalle, tirage reproductible (graine), évaluation « cell » (UML), surévaluations et sous-évaluations séparées, élément non audité bloquant.
- **Écarts d'audit** : écriture de correction, effets calculés sur résultat et capitaux propres, nature, décision de l'entité, cumul net/brut vs seuil.
- **Points d'audit**, **suivi des recommandations** (journal en ajout seul), **synthèse** avec points bloquants, clôture (conclusion rédigée par l'auditeur, ≥ 10 caractères, mission clôturée immuable), dossier PDF « PROVISOIRE » tant que la mission est ouverte, export CSV.

### 5.8 Rapprochement bancaire
Relevé CSV/XLSX (soldes d'ouverture/clôture saisis ; relevé refusé en entier si une ligne est invalide) ; contrôle d'intégrité ; propositions de pointage 1↔1 (montant exact, tolérance de dates) ; éléments isolés expliqués par une nature (commentaire obligatoire si justification requise) ; **pointage en lot 1↔n** : recherche de sous-ensemble de somme exacte, **bornée** (fenêtre ±7 jours, même premier mot de libellé, ≤ 20 candidats, ≤ 8 éléments, 50 000 nœuds par cible, budget 1,5 s global, signal d'ambiguïté, l'absence de proposition ne prouve rien) ou sélection manuelle (somme exacte en entiers, jamais en flottants) ; révocation nominative. **Rien n'est pointé sans clic d'une personne nommée.** Pas de n↔n, pas de relevé PDF.

### 5.9 Versions de balance et feuilles périmées
Comparaison de deux versions : comptes créés / supprimés / modifiés, écart, drapeau seuil, impact indicatif sur le résultat. Chaque feuille de travail d'une version antérieure est **impactée** (bloque la clôture), **non impactée** (ne bloque pas) ou **remplacée** ; en cas de doute → impactée. Compare balance et contenu du journal uniquement.

### 5.10 Pièces demandées (PBC) et circularisation
Confirmations de tiers (solde comptable **saisi**, jamais déduit), lettres `.docx` modifiables, suivi en journal d'événements, écart = solde confirmé − solde comptable (Decimal), taux de couverture par groupe de comptes (non calculable si pas de balance). Liste type de pièces par cycle, exports Word et Excel. **Aucun envoi de courrier ni relance automatique.**

### 5.11 Gestion documentaire
Dépôt PDF/PNG/JPEG/TIFF (signature réelle contrôlée, 20 Mo, SHA-256, anti-doublon), extraction **déterministe** (texte PDF via pypdf ; HT, TVA, TTC, dates, n° de facture, identifiants fiscaux, contrôle HT+TVA=TTC ; OCR seulement si tesseract installé), métadonnées confirmées nominativement, rattachement à une écriture ou à un objet d'audit, rapprochement proposé (jamais automatique), taux de justification des écritures. **Aucune écriture comptable n'est générée automatiquement.**

---

## 6. Surface API (outils candidats pour des agents)

Préfixe `/api`. Les routes ci-dessous sont la **couche d'outils naturelle** d'un système agentique (le frontend les utilise déjà).

| Domaine | Routes principales |
|---|---|
| Dossiers / imports | `POST/GET /organizations`, `PATCH /organizations/{id}`, `POST /organizations/{id}/imports`, `…/imports/{batch}/validate`, `…/commit`, `DELETE …/imports/{batch}` (suppression logique) |
| Dossier / versions | `GET …/dossier`, `…/versions`, `…/versions/{vid}/diff`, `…/runs`, `POST …/runs/{rid}/recompute` |
| Analyse | `GET|POST …/analysis`, `…/analysis/compare`, `POST …/anomalies/detect`, `GET|PATCH …/anomalies`, `…/anomalies/{id}/lines` |
| Investigation / diagnostic | `POST …/investigations`, `POST …/diagnostics`, `POST|GET …/runs/{rid}/notes`, classification (`GET|PUT|DELETE …/classification`, `…/suggestion`) |
| IA | `GET /ai/status`, `POST …/ai/ask`, `GET …/ai/conversations/{id}` |
| Rapports | `POST|GET …/reports`, `…/reports/{id}/pdf`, `…/report-drafts` (création, PATCH, preview.pdf, finalize, revise) |
| Audit : mission | `POST|GET …/audits`, `GET …/audits/{aid}`, `POST …/audits/{aid}/close`, `…/export.csv`, `GET /audit/tests` |
| Audit : travaux | `POST …/audits/{aid}/tests`, `…/samples`, `GET …/workpapers`, `…/planning` (GET/PUT), `…/lead-schedule` (+ `/freeze`), `…/ledger`, `…/program` (init, run, signoff), `…/sample-size`, `…/workpapers/{wid}/items|evaluation`, `…/misstatements`, `…/findings`, `…/dashboard`, `…/report.pdf` |
| Audit : méthode | `…/phases`, `…/knowledge/{key}`, `…/controls`, `…/followup` |
| Rapprochement | `…/bank-statements` (GET/POST), `…/{sid}` (GET), `…/{sid}/matches|groups|explanations`, `…/{sid}/decisions/{mid}/revoke` |
| Versions de balance | `…/audits/{aid}/versions`, `…/versions/compare?from_id&to_id&period` |
| Pièces / circularisation | `…/requests` (GET/POST), `…/requests/pbc-template`, `…/{rid}/status`, `…/letters.docx`, `…/pbc.docx`, `…/pbc.xlsx` |
| Documents | `…/documents` (dépôt, liste, détail, `/file`, `/extract`, `/archive`, `/links`, `/suggestions`), `…/linked-documents`, `…/pieces`, `…/justification` |

Format d'erreur : `{"error":{"code","message","details"}}`. Conflits de concurrence en 409.

---

## 7. Frontend

Écrans suivant les 5 paniers de `frontend/lib/nav.ts` (source unique de navigation) : Accueil de mission, Dossiers & Paramètres, Imports, Versions de balance, Documents, Prise de connaissance, Vue d'ensemble & Diagnostic, Planification & Seuils, Contrôle interne, Investigations, Contrôle des cycles (poste de travail 3 colonnes : cycles · feuille maîtresse · diligences et visas), Rapprochement bancaire, Pièces & circularisation, Anomalies, Écarts d'audit, Points d'audit, Rapports, Synthèse et clôture, Suivi, Analyste IA. Réponses validées par Zod (`lib/schemas.ts`). Le frontend ne calcule rien (conversion `Number` uniquement pour l'affichage des graphiques ; le pointage en lot compare en entiers `BigInt`).

---

## 8. Déploiement et exploitation

Une commande (`deploy/install.sh`, idempotent) : nginx + HTTPS Let's Encrypt, authentification HTTP **obligatoire** (identifiant partagé, pas de comptes), services systemd backend/frontend sur 127.0.0.1, données dans `/var/lib/finpilot`, sauvegardes nocturnes et avant migration, purge à 90 jours. Aucun modèle LLM n'est téléchargé par le serveur. Instance conseillée 2 Go. Une seule instance backend (SQLite).

---

## 9. Contraintes de performance et de LLM (décisives pour une stratégie agentique)

Mesures sur Intel Core Ultra 7 165U, WSL2, 15 Go, **CPU seul**, Qwen3-8B Q4_K_M :
- lecture du prompt ≈ 4–5 tokens/s ; génération ≈ 1,3–1,6 token/s ;
- une réponse LLM validée : de **91 s à 277 s** (cas mesurés), jusqu'à 400–600 s de délai de travail ;
- réponse déterministe : 0,1–0,5 s ; réponse en cache : ~0,7 s ;
- un seul slot de calcul côté llama-server ; verrou applicatif « une rédaction à la fois ».

**Conséquence** : une conversation multi-agents (plusieurs appels LLM en série) est irréaliste sur ce matériel. Une stratégie agentique viable suppose soit un LLM plus rapide (GPU, modèle plus petit, ou service distant — ce qui exige de lever explicitement `LLM_ALLOW_REMOTE` et de traiter la confidentialité), soit une conception où le LLM n'intervient qu'à la **fin** (rédaction) et où l'orchestration est déterministe.

---

## 10. Garde-fous existants à réutiliser

- Outils fermés et arguments validés : un agent doit appeler les routes ci-dessus, jamais du SQL ou du code.
- Faits identifiés + **validation numérique** : toute sortie rédigée est rejetée si un chiffre n'est pas justifié.
- Contenu importé = **non fiable** (injection de prompt) : jamais en rôle système ; libellés nettoyés et tronqués.
- Repli déterministe sur toute défaillance.
- Versions et empreintes : une sortie d'agent doit porter la version des données qu'elle a lue.
- Journaux en ajout seul et révocation logique : modèle à suivre pour tracer les actions d'agents.
- Limites reconnues : la validation vérifie qu'un chiffre existe parmi les faits, pas qu'il est rattaché au bon fait cité ; une affirmation implicite non chiffrée n'est pas détectable ; la défense contre l'injection est structurelle, pas absolue.

---

## 11. Où un système agentique apporterait de la valeur

Cartographie proposée (à arbitrer par l'expert). « Humain » = décision obligatoire d'une personne nommée.

| # | Agent / flux | Outils appelés | Sortie | Décision humaine |
|---|---|---|---|---|
| A | **Ouverture de mission** | imports, validation, qualité, planification, lead-schedule | état des données, anomalies d'import, tests recommandés | choix des seuils, lancement |
| B | **Revue de versions** | `…/versions/compare`, `…/workpapers` (champ `impact`) | note « ce qui a changé » + feuilles à refaire | re-conclure les feuilles |
| C | **Rapprochement** | `bank-statements`, propositions de lots | dossier d'éléments à confirmer, brouillon d'explications | confirmer, expliquer, révoquer |
| D | **Pièces et relances** | `requests`, `documents`, `pieces`, `justification` | brouillons de demandes/relances, lettres de confirmation | envoi (hors outil) |
| E | **Pré-clôture** | `dashboard`, points bloquants | liste d'actions ordonnée avec motifs | clôturer |
| F | **Rédaction** | résultats déjà calculés, faits `F1…` | commentaires de feuilles, brouillon de rapport | validation du texte |
| G | **Assistant en langage naturel** | planificateur + outils fermés existants | réponses sourcées | — |
| H | **Extraction de pièces** | `documents/extract` (déterministe) ; VLM seulement après accord | propositions de métadonnées | confirmation nominative |

Matrice de pièces obligatoires par nature de dépense, règles de dates (facture antérieure à la commande) et cumul glissant 30/90 jours par tiers (fractionnement sous seuil) : **demandée par le propriétaire (proposition 1, déterministe), non commencée**. Bon candidat pour un agent de dépistage une fois les règles écrites.

---

## 12. Questions ouvertes pour l'expert

1. **Framework** : AutoGen est, à ma connaissance, passé en maintenance au profit de Microsoft Agent Framework (à vérifier). Un seul agent à outils, ou un enchaînement fixe avec le LLM en dernier, suffit-il avant tout multi-agent ?
2. **Modèle d'exécution** : où tournent les agents (processus backend, worker séparé, file de tâches) ? Un agent long doit être asynchrone et annulable (l'annulation LLM réelle n'est pas implémentée).
3. **LLM** : quel modèle/matériel cible ? Local seulement (confidentialité) ou service distant avec politique de données ? Toute activation distante est une décision du propriétaire.
4. **Contrat d'outil** : transformer les routes (§6) en définitions typées en lecture seule ; quels outils « écrivent » (pointage, visa, statut de demande) et lesquels doivent rester humains ?
5. **Traçabilité** : journal d'appels d'outils des agents (paramètres, version des données lue, durée, résultat), en ajout seul, relié à la version `DataVersion`.
6. **Évaluation** : protocole existant à étendre (`docs/evaluation-comptable.md` ; 25 scénarios de diagnostic, 51 contrôles de parcours pilote) ; tests d'agents avec LLM simulé comme aujourd'hui (aucun modèle en CI).
7. **Sécurité** : authentification réelle et séparation des rôles préparateur/réviseur (aujourd'hui déclaratif) ; injection de prompt via libellés et pièces ; secrets.
8. **Concurrence** : SQLite mono-instance, verrou LLM mémoire d'un seul processus ; que devient-il avec des agents parallèles ?

---

## 13. Limites actuelles du produit (à connaître avant d'y brancher des agents)

- Mono-utilisateur, pas d'authentification applicative, isolation par organisation **logique** seulement ; noms d'intervenants déclaratifs ; modifications de procédures non historisées (seul l'effacement des visas est garanti).
- Mapping SYSCOHADA prudent et non validé ; passif circulant vide par défaut ; BFR simplifié ; classification de bilan à déclarer par l'utilisateur ; pas d'états financiers aux formats normalisés ni de tableau de flux.
- Pas d'échantillonnage par attributs ; pas d'évaluation formalisée des risques inhérents/contrôle ni de matrice risques/assertions ; MUS sans erreur attendue pour la taille.
- OCR conditionnel et qualité non mesurée sur de vraies factures ; extraction par motifs courants ; aucune écriture générée depuis une facture ; rattachement par numéro de pièce (fragile si la numérotation change).
- Relevés bancaires PDF non pris en charge ; lots n↔n impossibles ; une proposition 1-1 erronée ne peut pas être rejetée (seulement confirmée ou expliquée autrement).
- Comparaison de versions : soldes de balance et contenu du journal seulement ; impact sur capitaux propres et seuils non calculé.
- Routage des questions de l'analyste par mots-clés français ; pas de streaming ; annulation LLM non réelle ; cache et verrou en mémoire d'un seul processus.
- Volumétrie : 200 000 lignes d'écritures tiennent en mémoire (hypothèse de conception) ; gros volumes non mesurés ; recherche documentaire en `LIKE`.
- Le script de déploiement n'a pas été éprouvé avant la première installation réelle.

---

## 14. État du dépôt et vérification

- **Non commités** (au moment de la rédaction) : refonte UX des paniers, rapprochement bancaire (migration `0011`), pièces demandées et circularisation (`0012`), pointage en lot (`0013`), comparateur de versions de balance et correction du blocage de clôture. Commits récents : redesign, OCR des PDF scannés, déploiement Amazon Linux 2023, kit de déploiement. Le propriétaire demande **aucun commit ni push sans son autorisation**.
- **Vérifications exécutées** à la dernière itération : suite backend complète (pytest + ruff + mypy : « All checks passed », 99 fichiers sources sans erreur de typage) ; frontend `tsc`, lint et 64 tests Vitest. Commande backend (WSL) : `wsl -d Ubuntu -- bash /mnt/c/Users/IDEM/numix/accounter/finpilot-ai/backend/check.sh -q`. Frontend, depuis `frontend/` : `npx tsc --noEmit`, `npm run lint`, `npx vitest run`.
- **Non vus dans un navigateur** : écrans « rapprochement par lots » et « versions de balance ». Le serveur pilote (ports 8001 / 3001) tourne avec une ancienne base non migrée (0011–0013 à appliquer).
- **Jeux d'essai** : `fixtures/` et `pilot/` (dossiers fictifs, dont `releve_bancaire_atelier_lumiere_fictif.csv`). Aucune donnée réelle.

---

## 15. Pour démarrer rapidement (expert)

1. Lire `docs/architecture.md`, `docs/llm.md` puis `docs/audit.md`.
2. Lancer le backend (WSL) : `bash setup_wsl.sh`, `alembic upgrade head`, `uvicorn app.main:app --port 8000` ; frontend : `npm install && npm run dev`. Charger la démo (`POST /api/demo`, organisation marquée « [DÉMO] », données fictives).
3. Lire `backend/app/ai/` (planificateur, outils, validation) : c'est le patron à généraliser pour les agents.
4. Parcourir `backend/app/api/` pour la liste des outils candidats, `backend/app/audit/` pour la logique d'audit.
5. Tout nouveau comportement agentique doit conserver les règles du §1 et le repli déterministe.
