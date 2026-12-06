# Étape II — Diagnostic de l'existant (LOT 0)

Base : `planning-v1.0-rc1` (commit `12d745f`). Baseline réelle exécutée avant toute modification : suite backend complète verte, `ruff` vert, `mypy` vert (122 fichiers). Migrations : chaîne 0014 → 0016 ; la prochaine révision est 0017. Arbre Git propre (seuls des fichiers de démonstration non suivis).

## Ce qui existe
| Domaine | Existant |
|---|---|
| Mission | `AuditEngagement` + `plan_header` (profil d'entité à 11 champs `ENTITY_FIELDS`, paramètres, version, statut) |
| Cycles / objectifs / assertions | `plan_cycle`, `plan_objective`, `library.CYCLES` (achats, ventes, trésorerie, stocks, immobilisations, paie, fiscalité…) |
| Risques | **un seul registre** `plan_risk` (origine, signal, preuves, lignage, décisions, évaluation) |
| Documents | `Document` + `DocumentLink` (cibles `audit_*`, `journal_entry`), `plan_document` (checklist documentaire) |
| Équipe / calendrier | `plan_auditor`, `plan_member`, `plan_task` |
| Traçabilité / versions | `plan_event` (ajout seul, via `cm.record`), `plan_version`, impacts (`impact.py`) |
| Exports | moteurs PDF (reportlab) et Excel (openpyxl) de la planification |
| Prise de connaissance partielle | `AuditEngagement.knowledge` : 7 sections en texte libre (`audit/method.py`) |
| Contrôle interne partiel | `AuditControl` : tableau libre risque/contrôle/conception/fonctionnement |

## Réutilisable tel quel
Mission, cycles, objectifs, assertions, registre de risques (réception des propositions de l'étape II avec `origin="knowledge"`), `Document`/`DocumentLink` (pièce jointe des preuves, sans seconde bibliothèque), auditeurs et tâches, `plan_event`, conventions d'auteur déclaratif, `lc`/`impact`.

## À étendre (pas à dupliquer)
- Fiche d'entité : les 11 champs de la planification restent la source ; la fiche de connaissance **ajoute** les champs manquants (produits, clients, fournisseurs importants, financement, gouvernance, changements de l'exercice, systèmes) et expose une vue fusionnée.
- Registre de risques : nouvelle origine `knowledge` (proposition à examiner, jamais décision automatique).
- Cibles de liens documentaires : l'étape II rattache les preuves aux documents existants par `document_id`.

## À corriger / vigilance
- `AuditEngagement.knowledge` (texte libre) et `AuditControl` (contrôle libre) **restent en place** : l'étape II ne les supprime pas (non-régression) ; la fiche structurée les remplace progressivement dans l'interface sans migrer silencieusement de texte libre. `AuditControl` relève de l'étape III et n'est pas modifié.
- La planification validée est verrouillée : l'étape II n'écrit jamais dans les tables du plan ; elle produit une **analyse d'impact** que l'auditeur décide de traiter.

## Ce qui manque (créé par l'étape II)
Référentiel QCI (thèmes d'information et contrat de données), référentiel organisationnel, preuves, entretiens, observations, procédures, cartographie des processus (modèle partagé graphique/tableau), points à approfondir / contradictions / demandes documentaires, vérifications structurelles, synthèse du dossier de prise de connaissance.

## Risques de duplication et de régression
| Risque | Parade |
|---|---|
| Second registre de risques | Aucun : propositions injectées dans `plan_risk` |
| Seconde bibliothèque documentaire | Aucune : `Document` référencé par `document_id` |
| Double saisie auditeurs/acteurs | Auditeurs = `plan_auditor` (non copiés) ; acteurs de l'entité = référentiel séparé |
| Régression étape I | Aucune table ni colonne du plan modifiée ; schéma additif (0017) ; suite complète rejouée |
| Confusion étape III | Aucun formulaire ni moteur QCI ; seulement des contrats de données et des liens thème → information |
| Réponse « absente » lue comme « Non » | État `not_filled` distinct ; jamais converti en réponse négative |

## Limite du cahier des charges reçu
Le brief a été reçu **tronqué** au LOT 6.9 (« Contrôles structurels… Branche sans »). Les lots suivants (identification des risques, dossier final, exports, validation, critères de recette) n'ont pas été spécifiés ; ce qui en est implémenté repose sur les principes généraux du brief et est signalé comme tel.
