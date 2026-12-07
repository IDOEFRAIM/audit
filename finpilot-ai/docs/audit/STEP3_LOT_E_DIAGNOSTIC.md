# Étape III, LOT E — diagnostic de l'existant et architecture

## 1. Données déjà disponibles (étape II et LOT A–D)
| Besoin | Source existante | Constat |
|---|---|---|
| Systèmes, fonction, responsables, processus, cycles | `kn_system` | **seul référentiel des systèmes** (aucune duplication) |
| Profils utilisateurs | `kn_system.user_profiles` = `[{profile, users}]` | profil + effectif **sans lien profil ↔ personne** : droits par personne inconnus (à documenter par le LOT E) |
| Interfaces | `kn_system.interfaces` = `[{system_id \| name, direction, description}]` | déclaratives ; aucun détail (complétude, exactitude, rejets) |
| Contrôles informatiques identifiés | `kn_system.controls`, `ic_control` (`system_ids`, `execution_mode`) | identifiés, jamais évalués |
| Acteurs, responsabilités, activités | `kn_actor`, `kn_responsibility`, `kn_process.nodes` | exploités par le moteur de responsabilités du LOT D (`control/org.py`) |
| Tests, résultats, exceptions, populations, échantillons | LOT C | moteur unique réutilisé |
| Contrat `lot-e-contract` (LOT C/D) | `lotc.lot_e_contract`, `lotd.lot_e_contract` | contrats de données ; conservés |

## 2. Services réutilisés
`ctest` / `pop` (populations, échantillons, attributs), `assess`/`lotd` (patrons d'appréciation), `org` (responsabilités effectives, chevauchements temporels), `sod` (moteur de cumuls), `lotc_exports` (moteurs PDF/Excel), `lotc.control_summary`, `matrix`.

## 3. Extensions nécessaires (migration 0024, additive)
`ic_it_scope` (périmètre et significativité décidés par l'auditeur, changements pendant l'exercice), `ic_it_account` (comptes et droits), `ic_it_record` (changements, sauvegardes, restaurations, traitements, incidents, rapports informatiques, paramétrages), `ic_it_interface` (documentation d'interface), `ic_it_recon` (rapprochements : paramètres, versions, résultats bruts, décisions), `ic_it_dependency` (dépendances confirmées). Appréciations : `ic_assessment` (kind `it`, `it_auto`) — **aucune colonne ajoutée**.

## 4. Informations encore manquantes (limites assumées)
Lien profil ↔ personne à l'étape II (saisi ici par compte) ; délais de désactivation et fréquences de revue : jamais fixés par le logiciel (règles de l'entité ou critères choisis par l'auditeur) ; absence d'extraction automatique des journaux ou des habilitations (saisie ou population CSV).

## 5. Risques de duplication écartés
Pas de second référentiel des systèmes ; pas de second moteur de tests ni de séparation des tâches (les droits informatiques **confirmés** alimentent `org.effective`, voie « Droit informatique ») ; pas de logiciel de tickets (registre d'éléments examinés) ; pas d'éditeur de cartographie (liste/graphe simple dérivé de l'étape II).

## 6. Risques de régression et parades
Modification de `org.py` (nouvelle voie) : suites LOT D relancées ; `matrix.py` (clé `lote`) : suites LOT A/C/D ; `models.py` : import additif. Aucune migration existante modifiée.

## 7. Décisions de conception
- Domaines ITGC configurables (4 par défaut + `custom:`) ; un domaine exclu exige une justification et reste « non évalué ».
- Significativité : décision motivée (20 caractères), jamais calculée ; appréciations et enregistrements restent associés à la version de périmètre et à l'empreinte du système.
- Rapprochement : clés, champs, tolérances (Decimal, bornes incluses), unités, devises, exclusions et période **choisis** ; correspondance ambiguë jamais créée ; unité/devise différentes sans facteur explicite = « non comparable » ; résultat brut figé, décisions ajoutées ; population d'écarts (LOT C) en option.
- Dépendances : confirmées ou rejetées par l'auditeur ; « non évaluée » n'est pas « sans dépendance ».
- Alertes : lecture seule ; aucun effet sur conclusions, risques ou résultats.
