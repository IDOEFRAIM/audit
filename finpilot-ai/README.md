# FinPilot AI

Analyse comptable et financière locale (SYSCOHADA en cible prudente). **Le moteur comptable calcule ; le LLM interprète.**

> Phase 8 (diagnostic de performance, investigation du résultat, notes, rapport, dimensions de bilan avec classification explicite) : voir [docs/phase8.md](docs/phase8.md) ; migrations `0005` et `0006` à appliquer (`alembic upgrade head`).
> Module d'audit (missions, tests de dépistage sur le journal, échantillons reproductibles, feuilles de travail relues par l'auditeur) : voir [docs/audit.md](docs/audit.md) ; migrations `0007`, `0008` et `0010` (démarche en 7 étapes : connaissance, contrôle interne, suivi). Rapprochement bancaire : [docs/rapprochement-bancaire.md](docs/rapprochement-bancaire.md) (migrations `0011` et `0013`, pointage en lot). Versions de balance et feuilles périmées : [docs/versions-balance.md](docs/versions-balance.md). Pièces demandées et circularisation : [docs/pieces-circularisation.md](docs/pieces-circularisation.md) (migration `0012`).
> Planification de mission (périmètre, objectifs, risques majeurs, calendrier, équipe, assistant de planification, versions validées, dossier PDF) : voir [docs/audit/PLANNING_MODULE_ARCHITECTURE.md](docs/audit/PLANNING_MODULE_ARCHITECTURE.md) ; migration `0014`.
> Gestion documentaire (pièces justificatives, extraction, rattachements, justification des écritures) : voir [docs/documents.md](docs/documents.md) ; migration `0009`.
>
> Pilote comptable : voir [docs/pilote.md](docs/pilote.md) (lancement, jeux fictifs, attendus, limites) et [docs/pilote-session.md](docs/pilote-session.md).
> Navigation par paniers et ergonomie : voir [docs/navigation.md](docs/navigation.md).
> Déploiement serveur (une commande) : voir [docs/deploiement.md](docs/deploiement.md).
>
> Phase 7 en cours (fiabilisation, investigation des variations, dossiers et versions de données, rapport éditable ; protocole d'évaluation restant) ; après `git pull`, appliquer les migrations (non destructives, sauvegardez `backend/data/finpilot.db`) : `alembic upgrade head`. Tests frontend : `npm test` (Vitest). : voir [docs/phase7.md](docs/phase7.md).
>
> État : **MVP complet (Phases 1 à 6)** : imports + validation, moteur financier + anomalies, interface web, analyste IA local avec repli déterministe, rapport PDF (fonctionne sans LLM). Voir [docs/rapport-final.md](docs/rapport-final.md) (bilan, limites, travail restant avant production), [docs/architecture.md](docs/architecture.md) et [docs/llm.md](docs/llm.md).

Mode actuel : **mono-utilisateur local**, sans sécurité multi-tenant de production.

## Prérequis
- Backend : Python ≥ 3.12 (testé avec 3.14.6 sous WSL Ubuntu via miniforge).
- Frontend : Node ≥ 20 (testé avec Node 24).
- Sous Windows natif, une stratégie de contrôle d'application peut bloquer des extensions Python
  compilées (constaté avec `pydantic_core`) : utiliser WSL.

## Lancement (WSL)
```bash
cd backend
bash setup_wsl.sh                              # venv dans ~/.venvs/finpilot
~/.venvs/finpilot/bin/alembic upgrade head     # crée backend/data/finpilot.db
~/.venvs/finpilot/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```
```powershell
cd frontend; npm install; npm run dev          # http://localhost:3000
```
Premier lancement : ouvrir **Paramètres**, créer une organisation (choisir le référentiel SYSCOHADA explicitement) ou
cliquer sur « Charger les données de démonstration » (données **fictives**, organisation marquée « [DÉMO] »).
Configuration : copier `.env.example` (variables `FINPILOT_*`). Le LLM est optionnel
(`FINPILOT_LLM_BASE_URL`, `FINPILOT_LLM_MODEL`) ; aucun modèle n'est téléchargé automatiquement.

## Vérifications
```bash
cd backend && ~/.venvs/finpilot/bin/pytest && ~/.venvs/finpilot/bin/ruff check . && ~/.venvs/finpilot/bin/mypy
```
```powershell
cd frontend; npm run lint; npm run typecheck; npm run build
```

## LLM local (optionnel)
L'application fonctionne sans LLM. Pour activer l'analyste IA, lancer `llama-server` sur 127.0.0.1 (voir [docs/llm.md](docs/llm.md)).
Sur du CPU seul, comptez plusieurs minutes par réponse : ajustez `FINPILOT_LLM_TIMEOUT_S` ou utilisez la réponse déterministe.
