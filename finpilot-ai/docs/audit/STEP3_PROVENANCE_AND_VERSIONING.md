# Étape III — provenance, versions et détection des changements de preuves

## 1. Identité, version, empreinte
| Objet | Identité | Version | Empreinte / fixation |
|---|---|---|---|
| Contrôle `ic_control` | id stable | `version` incrémentée à chaque modification, fusion, rattachement | historique + `affected_cycles` |
| Test `ic_test` | id | `control_version` testée conservée | un test n'est réutilisable que si périmètre, période et version le permettent (D20) |
| Résultat / exception | id | rattachés à un test et à la version du contrôle | décisions horodatées |
| Constat `ic_finding` | id + référence F-nnn | `version` | associations avec type, version, empreinte, motif, auteur |
| Communication `ic_communication` | id | version du constat communiquée | **instantané immuable** |
| Rapport `ic_report` | id | versions successives | **contenu figé** ; différences avec l'état courant |
| Preuve `kn_evidence` + `document` | id stable | **`ic_evidence_version`** (journal) | empreinte métier + empreinte administrative + SHA du document |
| Cycle `ic_cycle_validation` | clé de cycle | `version` | empreinte du dossier au moment de la validation |
| Étape III `ic_closure` | séquence | clôture / réouverture | empreinte SHA-1 de l'instantané |

## 2. Preuves : ce qui est détecté (LOT G)
Le journal `ic_evidence_version` enregistre, de façon idempotente, pour chaque preuve de la mission :
| Nature | Déclencheur | Alerte sur les travaux qui citent la preuve ? |
|---|---|---|
| Version initiale | première observation | non |
| **Contenu modifié** | empreinte métier différente (titre, description, date, source, document, version du document, page, limites, statut, type) | **oui** |
| **Document remplacé** | SHA du document différent | **oui** |
| **Métadonnées seules** | empreinte administrative différente (collecteur, liens, thèmes) | **non** (journalisé, sans effet sur le contenu probant) |
| **Suppression logique** | preuve retirée | **oui** (référence historique conservée) |
| **Inaccessible** | document archivé ou introuvable | **oui** |
| Rétablie | retour à l'état disponible | information |

Un objet (appréciation, résultat, exception, règle, compte, constat…) est signalé « preuve modifiée » lorsqu'une version de contenu ou de document est détectée **après sa dernière édition**. Une pièce non citée par un objet ne le signale pas ; une pièce non citée par un cycle ne l'invalide pas (empreinte de cycle = versions des seules preuves du cycle).

## 3. Limites documentées de la détection
- La détection a la **granularité des synchronisations** : lors de la citation d'une preuve (fixation de la version citée), à la lecture des alertes, de l'historique, du tableau de bord ou d'une validation. Une modification suivie d'un retour à l'identique entre deux synchronisations n'est pas vue.
- Une preuve **jamais observée** avant sa modification ne présente qu'une version initiale (pas de comparaison possible avec un état antérieur inconnu).
- La base de comparaison d'un objet est sa date de dernière édition ; une re-sauvegarde de l'objet « acquitte » le signalement (comportement voulu : l'auditeur a revu).
- Le contenu **binaire** d'un document n'est comparé que par SHA ; une conversion de format donne « document remplacé ».
- Les identités de visa sont déclaratives.

## 4. Propagation ciblée
Modification de preuve → objets qui la citent → travaux concernés (tests, contrôles, dépendances informatiques, constats) → **cycles dont le dossier cite la preuve** → tableau de bord et conditions de clôture. Aucune conclusion historique n'est modifiée ni supprimée ; aucun niveau de risque, aucune appréciation ni communication n'est modifié automatiquement ; une demande de réexamen est affichée.
