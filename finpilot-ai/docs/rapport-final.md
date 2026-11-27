# FinPilot AI — bilan final du MVP

Principe directeur : **le moteur comptable calcule, le LLM interprète et explique.** Aucun chiffre n'est produit par le modèle.

## Architecture finale
- `backend/` — FastAPI + SQLAlchemy/Alembic + SQLite. Montants en `Decimal` (4 décimales, arrondi bancaire), stockés en texte, exposés en chaînes.
  - `app/imports` (lecture CSV/XLSX, mapping, validation, commit explicite), `app/accounting` (qualité, référentiel SYSCOHADA configurable), `app/analytics` (moteur d'indicateurs pur), `app/anomalies` (règles expliquables), `app/ai` (planificateur par règles → outils fermés → faits → LLM → validation → repli), `app/reports` (PDF reportlab), `app/api` (routes).
- `frontend/` — Next.js 16 (App Router), TypeScript strict, Tailwind, TanStack Query, RHF + Zod, Recharts. Le frontend n'effectue aucun calcul financier.
- LLM optionnel : `llama-server` (Qwen3-8B Q4_K_M) en boucle locale, client compatible OpenAI.

## Fonctionnalités réellement livrées
| Module | État |
|---|---|
| Imports journal/balance CSV et XLSX, mapping suggéré, aperçu, rapport de validation, fichier original conservé (SHA-256), import seulement après validation | Livré |
| Contrôles qualité (équilibre, doublons, montants négatifs, devises mixtes, périodes…) | Livré |
| Indicateurs (produits, charges, résultat, marges, FRNG, BFR simplifié, trésorerie…) avec formule, sources, hypothèses, statut ; « Données insuffisantes » jamais remplacé par 0 | Livré |
| Anomalies (règles configurables, lignes sources, jamais « fraude ») | Livré |
| Tableau de bord, filtres, comparaison de périodes, données démo étiquetées | Livré |
| Analyste IA (faits sourcés, validation des chiffres, repli déterministe) | Livré |
| Rapport PDF (synthèse, tableau par période, indicateurs, graphique, comparaison, anomalies, sources/hypothèses/limites, résumé IA seulement s'il est validé) | Livré |

## Fichiers importants
`backend/app/analytics/engine.py` (calculs), `backend/app/accounting/chart.py` (mapping), `backend/app/imports/service.py` (pipeline d'import), `backend/app/ai/validate.py` + `service.py` (garde-fous IA), `backend/app/reports/pdf.py` + `service.py` (PDF), `frontend/features/*` (écrans), `fixtures/` (jeux de référence).

## Démarrage
Voir le README (backend sous WSL, frontend sous Node). Rapport : page **Rapports** ou `POST /api/organizations/{id}/reports`, téléchargement `GET /api/organizations/{id}/reports/{rid}/pdf`.

## Résultats de vérification (exécutés)
- Backend : **146 tests pytest passés** (1 test d'intégration LLM réel désélectionné), ruff sans erreur, mypy strict sans erreur.
- Frontend : ESLint, `tsc --noEmit` et `next build` sans erreur.
- Vérifié à la main dans un navigateur : tableau de bord, imports, analyses, anomalies, page IA (mode déterministe), page Rapports (génération + liste), mobile 375 px.
- Vérifié avec le vrai Qwen3-8B : une réponse validée en 184 s sur CPU ; une question plus lourde a dépassé le délai par défaut de 120 s et le repli déterministe a pris le relais.
- **Non exécuté** : test `llm_integration` automatisé, tests frontend automatisés (aucun écrit), tests de charge. Le PDF n'a pas été relu visuellement dans un lecteur (contenu contrôlé par extraction de texte).

## Limites connues
- Mono-utilisateur local ; pas d'authentification ni d'isolation multi-tenant de production (l'isolation par organisation est logique seulement).
- LLM sur CPU : plusieurs minutes par réponse ; recommandé `FINPILOT_LLM_TIMEOUT_S=600`.
- Validation IA : nombres en lettres non contrôlés ; chiffre vérifié contre l'ensemble des faits, pas contre le fait précis cité.
- SYSCOHADA : mapping de préfixes prudent, non présenté comme conformité complète ; passif circulant vide par défaut (ratio de liquidité « insuffisant ») ; BFR simplifié ; pas de contrôle des comptes inconnus (aucun plan de comptes chargé).
- Le tableau de bord/PDF montrent la dernière période : elle peut valoir 0 « justifié » si le compte existe sans mouvement (le tableau par période du PDF le rend visible).
- PDF : police standard Helvetica (accents français OK, caractères hors Latin-1 remplacés), graphique simple.
- Un échec réseau ponctuel a été observé côté navigateur lors d'une première génération (le rapport avait bien été créé côté serveur) ; non reproduit.

## Travail recommandé avant production
Authentification et autorisation, vrai multi-tenant, base PostgreSQL + sauvegardes, chiffrement des fichiers au repos, journalisation d'audit, plan de comptes chargeable et revue du mapping par un expert-comptable, tests frontend et E2E automatisés (Playwright), CI, matériel/GPU ou modèle plus léger pour le LLM, file de tâches pour les rapports IA longs, analyse de dépendances et revue de sécurité externe.
