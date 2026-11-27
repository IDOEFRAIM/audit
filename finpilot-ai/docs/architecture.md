# Architecture FinPilot AI

## Principes
1. Le moteur comptable calcule, le LLM explique. Aucun chiffre ne vient du modèle.
2. Séparation stricte : données sources → normalisation → règles comptables → calculs → anomalies → IA → présentation.
3. L'application fonctionne sans LLM.

## Décisions (Phase 1)
- **Montants** : `Decimal`, 4 décimales, arrondi bancaire (`app/core/money.py`). Persistés en TEXT (`MoneyType`) car SQLite n'a pas de DECIMAL exact. Floats refusés.
- **Persistance** : SQLite + SQLAlchemy 2 + Alembic (migration `0001`). DuckDB réservé aux agrégations analytiques (Phase 3).
- **Isolation** : chaque table métier porte `organization_id`. Mode mono-utilisateur : pas d'authentification, donc **pas de garantie multi-tenant**. L'API écoute sur 127.0.0.1.
- **Référentiel** : `Organization.chart_of_accounts` choisi explicitement par l'utilisateur, jamais déduit du pays.
- **Traçabilité** : `SourceFile` (hash SHA-256, chemin généré par l'app), `source_row` sur chaque ligne importée.
- **Anomalies** : identifiant stable (hash de règle + lignes), statut de traitement, jamais qualifiées de fraude.
- **Environnement** : le dev se fait sous WSL (une politique de contrôle d'application Windows bloque certaines DLL Python).

## Modules backend (`backend/app`)
`api` · `core` (config, erreurs, money) · `imports` · `accounting` · `analytics` · `anomalies` · `ai` · `reports` · `persistence` (modèles, migrations) · `schemas`. Seuls `api`, `core`, `persistence` ont du code à ce stade.

## Risques identifiés
- Heuristiques SYSCOHADA : classes 6/7 pour charges/produits ; mapping configurable et prudent.
- Qualité des exports comptables hétérogènes → mapping de colonnes obligatoire avant import.
- LLM lent (~2,6 tok/s) → réponses courtes, fallback déterministe obligatoire.
- Contenu importé = non fiable (injection de prompt) → jamais dans le rôle système.

## Plan restant
Phase 2 imports/validation · 3 moteur financier & anomalies · 4 UI · 5 IA locale · 6 PDF, E2E, sécurité.

## Décisions (Phases 2-3)
- **Imports** : fichier original conservé (nom généré, SHA-256) ; stage → validate → commit explicite ; lignes invalides exclues seulement avec `accept_invalid_rows`. Cellule vide ≠ 0 (sauf côté manquant d'un couple débit/crédit, documenté).
- **Moteur** (`app/analytics/engine.py`) : fonctions pures sur `Decimal`, sans DB ni LLM. Agrégation en Python (pas de DuckDB à ce stade : les montants sont en TEXT exact, et 200 000 lignes max tiennent en mémoire). DuckDB reste une option si les volumes l'exigent.
- **Zéro justifié** : un compte/classe absent de tout le jeu de données → « Données insuffisantes » ; présent mais sans mouvement sur une période → 0 avec hypothèse écrite.
- **Mapping SYSCOHADA** (`app/accounting/chart.py`) : prudent et surchargeable ; classe 8 exclue du résultat ; dettes à court terme non configurées par défaut (ratio de liquidité alors insuffisant) ; BFR limité à stocks + clients − fournisseurs. Le référentiel doit être choisi explicitement sur l'organisation.
- **Devises** : jamais mélangées ; si plusieurs, le paramètre `currency` est obligatoire.
- **Anomalies** : contrôles d'import (déséquilibre, doublons…) + règles statistiques configurables (`app/anomalies/rules.py`) lancées à la demande par lot ; idempotent, statut de traitement conservé ; chaque alerte renvoie à ses lignes sources (`/anomalies/{id}/lines`).

## Décisions (Phase 4 - interface)
- **Frontend** : Next.js 16 (App Router), pages en composants client ; TanStack Query ; réponses validées par Zod (`lib/schemas.ts`). Les montants arrivent en chaînes décimales : le frontend ne calcule rien (conversion `Number` uniquement pour l'affichage des graphiques).
- **Organisation active** : contexte React + localStorage (repli mémoire). Bannière permanente si l'organisation est de démonstration (`[DÉMO]`).
- **Composants UI** : primitives maison dans le style shadcn (cva + tailwind-merge), sans exécuter la CLI shadcn.
- **Données de démo** : chargées uniquement sur action explicite (`POST /api/demo`), depuis `fixtures/`.
- **Pages non réalisées** : Analyste IA (Phase 5) et Rapports (Phase 6) affichent « non encore disponible ».
