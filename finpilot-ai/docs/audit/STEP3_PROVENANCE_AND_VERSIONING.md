# Étape III — provenance, versions et détection des changements de preuves (état final du LOT G)

## 1. Identité, version, empreinte
| Objet | Identité | Version | Empreinte / fixation |
|---|---|---|---|
| Contrôle `ic_control` | id stable | `version` incrémentée à chaque modification, fusion, rattachement | historique + `affected_cycles` |
| Test `ic_test` | id | `control_version` testée conservée | un test n'est réutilisable que si périmètre, période et version le permettent (D20) |
| Résultat / exception | id | rattachés à un test et à la version du contrôle | **version de preuve fixée** (§3) |
| Constat `ic_finding` | id + référence F-nnn | `version` | associations avec type, version, empreinte, motif, auteur ; **version de preuve fixée** |
| Communication `ic_communication` | id | version du constat communiquée | **instantané immuable** + `evidence_refs` (id, titre, empreinte, SHA du document, rang) |
| Rapport `ic_report` | id | versions successives | **contenu figé** + `evidence_refs` par faiblesse ; différences avec l'état courant (dont `evidence_changed`) |
| Preuve `kn_evidence` + `document` | id stable | journal `ic_evidence_version` (à **chaque** enregistrement) | empreinte métier + empreinte administrative + SHA du document + **champs métier conservés** |
| Travail citant une preuve | id du travail | — | **`ic_evidence_pin`** : id de preuve + empreinte + SHA + champs + rang de version (§3) |
| Cycle `ic_cycle_validation` | clé de cycle | `version` | empreinte SHA-256 du dossier (versions des seules preuves citées par le cycle) |
| Étape III `ic_closure` | séquence | clôture / réouverture | empreinte **SHA-256** de l'instantané (SHA-1 historique vérifié tel quel) |

## 2. Empreintes (SHA-256 et héritage SHA-1)
- **Nouveaux mécanismes** (preuves, fixations, instantanés de clôture, empreinte de cycle, contrat de transmission vers l'étape IV, adoption du registre) : **SHA-256** sur une **sérialisation canonique** (`app/control/hashing.py` : clés triées, séparateurs compacts, UTF-8 sans échappement ASCII, valeurs non JSON converties en texte).
- **Anciennes empreintes** SHA-1 (40 caractères) : **conservées, jamais recalculées ni réécrites**. L'algorithme de vérification est déduit de la **longueur** de l'empreinte enregistrée (`hashing.matches`). Les colonnes ont été élargies (migration 0027) ; une ancienne ligne de journal de preuve est comparée avec l'algorithme d'origine : **aucune fausse modification** due au changement d'algorithme (testé).
- **Limite assumée** : une empreinte détecte une modification **accidentelle ou non déclarée** ; elle **n'est pas une signature électronique** et ne protège pas contre une altération malveillante par quelqu'un qui peut aussi recalculer l'empreinte (administrateur de la base). Pas de chaînage inaltérable ni de signature au LOT G (backlog B5).

## 3. Version de preuve fixée par chaque travail
**Principe** : un travail ne compare plus la preuve à *sa date de dernière édition* ; il compare **(a)** la version effectivement utilisée par le travail, **(b)** la version courante de la preuve, **(c)** la dernière décision explicite de réexamen.
- **Fixation** (`ic_evidence_pin`) : créée **à la citation** (travail nouveau, ou preuve ajoutée à sa liste) par un branchement sur l'enregistrement (`after_flush`), pour les types de travaux suivants : appréciations (conception, mise en œuvre, fonctionnement, SoD, autorisation, IT), réponses QCI, résultats, exceptions, constats, associations de constats, règles et délégations d'autorisation, comptes, enregistrements et interfaces informatiques, contrôles. **Non couverts** (portent `evidence_ids` mais ne sont pas des travaux de conclusion de l'étape III) : objectifs de contrôle, propositions de risque (LOT C), candidats de séparation des tâches, objets de l'étape II (`kn_*`) — limite assumée, voir backlog.
- **Une sauvegarde ordinaire, une correction orthographique du travail, une consultation, une relecture, un enregistrement répété de la liste de preuves ne modifient JAMAIS la version fixée.** Une fixation existante n'est jamais remplacée par une nouvelle citation.
- **Conservé** : identifiant, empreinte SHA-256 du contenu métier, SHA-256 du document (fichier), rang de version dans le journal, champs métier (pour lister les différences). **Non conservé** : le contenu binaire d'un ancien document : on ne prétend jamais le restituer ; seul son SHA l'est.
- **Références antérieures** (travaux créés avant ce correctif) : version fixée **inférée** (`basis = inferred`) = version connue la plus proche de la **création** du travail (jamais de sa dernière sauvegarde : une sauvegarde ne peut donc pas acquitter). Limite : un état antérieur à la première observation de la preuve est inconnu ; l'inférence est conservatrice (elle peut signaler à tort, jamais acquitter à tort).
- **Instantanés** : communication, rapport et instantané de clôture figent les références (`evidence_refs`) des preuves sur lesquelles ils reposent.

## 4. Journal des versions de preuves
Chaque enregistrement d'une preuve (création, modification, suppression logique) ajoute une version **immédiatement** (plusieurs modifications successives donnent plusieurs versions) ; une synchronisation rattrape l'archivage d'un document et les anciennes données.
| Nature | Alerte sur les travaux qui citent la preuve ? |
|---|---|
| Version initiale | non |
| **Contenu modifié** / **Document remplacé** | **oui** |
| **Métadonnées seules** (collecteur, liens, thèmes) | **non** (journalisée) |
| **Suppression logique** / **Inaccessible** | **oui** (référence historique conservée ; jamais reconfirmable comme disponible) |
| Rétablie | retour à l'état utilisé : l'alerte disparaît d'elle-même |

## 5. Réexamen explicite (`POST /control/lotg/evidence-reexamine`)
Documente : version utilisée, version courante, **différences** (champ par champ lorsque l'ancienne valeur est conservée), **travaux concernés**, **impact apprécié**, **décision**, **justification** (15 caractères au moins), auteur déclaré, date, **nécessité d'une nouvelle revue**.
| Décision | Effet sur l'alerte | Effet sur le travail |
|---|---|---|
| Conclusion maintenue (justification) | levée (la version fixée devient la version courante, `basis = reexamined`) ; **refusée** si la preuve est supprimée ou inaccessible | si « nouvelle revue nécessaire » : travail approuvé → à revoir |
| Conclusion à modifier | maintenue (le travail doit être modifié, puis réexaminé « maintenue ») | aucun changement automatique |
| Travaux complémentaires nécessaires | maintenue | aucun |
| Preuve devenue inutilisable | maintenue | aucun |
| Réexamen reporté | maintenue | aucun |
Une conclusion historique n'est **jamais** modifiée ni effacée ; l'historique des réexamens est conservé (lecture : `GET …/evidence-reviews`). Les **reconfirmations motivées déjà existantes** (appréciations, règles, réponses QCI) valent réexamen « maintenue » pour les preuves modifiées qu'elles citent (ligne de réexamen créée, nouvelle revue exigée) ; elles ne reconfirment jamais une preuve supprimée.

## 6. Limites documentées
- Un travail dont la preuve a changé **avant** la première observation du journal ne peut pas être comparé (état antérieur inconnu).
- La détection porte sur la preuve telle qu'enregistrée par l'application ; une modification directe en base hors application n'est vue qu'à la prochaine synchronisation.
- Les anciennes références sont **inférées** (§3) et signalées comme telles.
- Les identités des visas sont déclaratives (backlog B1).
