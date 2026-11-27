# Analyste IA local (Llama.cpp)

Principe : **le moteur comptable calcule, le LLM explique.** Le LLM est optionnel ; sans lui l'application fournit une synthèse déterministe.

## Pipeline (`backend/app/ai/`)
1. `planner.py` — comprend la question par règles (déterministe) et choisit les outils. Le modèle ne choisit aucun outil.
2. `tools.py` — registre fermé d'outils (`metric_snapshot`, `period_series`, `compare_periods`, `top_accounts`, `expense_breakdown`, `open_anomalies`, `data_quality`). Arguments validés (Pydantic, `extra=forbid`) ; tout autre nom est refusé. Aucun SQL ni code généré n'est exécuté ; aucune définition d'outil n'est envoyée au modèle.
3. `facts.py` — chaque résultat devient un *fait* identifié (`F1`…) : valeur exacte, unité, période, origine. Les libellés issus des fichiers sont nettoyés, tronqués à 60 caractères et marqués non fiables.
4. `prompt.py` — les faits sont placés dans un bloc JSON du message utilisateur ; le message système n'en contient jamais.
5. `client.py` — client HTTP compatible OpenAI, timeouts, erreurs typées, `max_tokens` borné, hôte **local par défaut** (`FINPILOT_LLM_ALLOW_REMOTE=true` requis sinon).
6. `validate.py` — rejette la réponse si : JSON/structure invalide, fait cité inexistant, chiffre non justifié par un fait calculé (tolérance d'arrondi), montant abrégé (« millions »), référence réglementaire (article, CGI, OHADA, IFRS…).
7. `fallback.py` — synthèse déterministe (mêmes sections), utilisée si le LLM est absent, lent, invalide ou rejeté, ou si l'utilisateur la demande.

Sections de la réponse : observations factuelles (avec faits sources), interprétations, hypothèses, points à vérifier, sources, limites.

## Configuration (variables `FINPILOT_*`, voir `.env.example`)
| Variable | Défaut |
|---|---|
| `LLM_BASE_URL` | `http://127.0.0.1:8080/v1` |
| `LLM_MODEL` | `qwen3-8b-q4_k_m` |
| `LLM_TIMEOUT_S` | `120` (sur ce CPU, une rédaction de 460 tokens de prompt a pris 277 s : valeur de travail 400 dans `backend/.env`, ce n'est pas une amélioration de performance) |
| `LLM_MAX_TOKENS` | `400` |
| `LLM_ALLOW_REMOTE` | `false` |

## Lancer llama-server (loopback uniquement, jamais 0.0.0.0)
```bash
~/llama.cpp/build/bin/llama-server -m <chemin>/Qwen3-8B-Q4_K_M.gguf \
  --host 127.0.0.1 --port 8080 -c 4096 -t 8 --alias qwen3-8b-q4_k_m
```
Aucun téléchargement n'est déclenché par l'application ni par les tests.

## Performances mesurées (cette machine : Intel Core Ultra 7 165U, WSL2, 15 Go, CPU seul)
- Régime établi : ~5 tokens/s en lecture du prompt, ~1,6 token/s en génération (le premier appel est plus lent : chargement du modèle).
- Question « anomalies » (~10 faits, `max_tokens=300`) : **184 s**, réponse acceptée (`mode: llm`).
- Question de comparaison (~17 faits) avec le délai par défaut de 120 s : **timeout → synthèse déterministe** (comportement attendu).
- Recommandation sur ce matériel : `FINPILOT_LLM_TIMEOUT_S=600`, `FINPILOT_LLM_MAX_TOKENS=300`, ou cocher « Réponse déterministe uniquement » dans l'interface. Un GPU accélérerait fortement (non confirmé dans WSL).

## Réponse immédiate, IA facultative (Phase 7 / Lot 4)
- Par défaut, l'interface demande une réponse **déterministe** (≈0,1–0,5 s) ; la rédaction par le LLM est une option (case à cocher ou bouton « Rédiger aussi avec l'IA locale »).
- Questions de variation (charges, produits, résultat, détail d'un compte) : outil `investigate_variation` (voir `docs/phase7.md`), faits sourcés jusqu'aux lignes d'écritures.
- **Une seule rédaction IA à la fois** : une seconde demande reçoit tout de suite la synthèse déterministe (`llm_busy`) au lieu d'attendre derrière une rédaction de plusieurs minutes.
- **Cache** des rédactions déjà validées (clé = organisation + empreinte des fichiers importés + prompt exact) : question répétée = ~0,5 s ; toute modification des données change la clé. Une réponse rejetée n'est jamais mise en cache.
- **Mémoire de conversation minimale** (`ai_conversation.state`) : agrégat, périodes, comptes, dernière enquête, origines des faits, questions ouvertes. Liée à l'empreinte des fichiers (SHA-256 des imports validés) : si un import est ajouté ou remplacé, le contexte est écarté et l'interface l'indique. Le modèle ne reçoit jamais l'historique, seulement les faits du tour.
- **Mesures par réponse** (`timings_ms` + `llm_server_timings` de llama.cpp) : préparation, appel LLM, validation, total ; tokens/temps de lecture du prompt et de génération.
- **Annulation** : le bouton « Annuler l'attente » interrompt l'attente dans le navigateur ; le serveur termine le calcul LLM en cours (limite connue : pas d'annulation côté llama-server ; l'interface le dit explicitement).
- **Verrou et cache en mémoire, un seul processus** : un redémarrage les remet à zéro ; avec plusieurs processus backend chacun a son verrou et son cache (aucune garantie multi-processus). Le verrou est libéré dans tous les cas testés (voir `docs/phase7.md`).
- **Clé de cache** : dossier + empreinte des données et des règles + modèle + `PROMPT_VERSION` + source/devise + prompt exact.
- Correctif de concurrence : la transaction SQLite est fermée avant l'appel LLM (sinon toute autre écriture échouait avec « database is locked » pendant la rédaction).

## Limites connues
- Les nombres écrits en toutes lettres (« trois », « cent ») sont désormais rejetés ; une affirmation implicite non chiffrée reste non détectable.
- La validation vérifie que chaque chiffre existe parmi les faits fournis, pas qu'il est rattaché au bon fait cité.
- Le routage des questions est basé sur des mots-clés français ; une question inhabituelle retombe sur la synthèse générale.
- Mémoire limitée au contexte minimal décrit plus haut ; pas de streaming.
- La défense contre l'injection de prompt est structurelle (données isolées, sortie validée, outils fermés) ; elle ne garantit pas que le modèle ignore une consigne cachée, seulement qu'une réponse dont les chiffres divergent est rejetée.

## Tests
`pytest` exécute tous les tests IA avec un LLM simulé (aucun modèle). Test facultatif avec le vrai serveur :
`pytest -m llm_integration -o addopts=""` (non exécuté dans la CI ; peut durer plusieurs minutes).
