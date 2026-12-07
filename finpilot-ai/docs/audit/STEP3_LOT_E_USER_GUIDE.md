# Contrôles informatiques (LOT E) — guide utilisateur

Espace : **Évaluation du contrôle interne › Contrôles informatiques**. Le logiciel structure, rapproche, vérifie et calcule ; **l'auditeur apprécie et conclut**. Aucun score de maturité informatique, aucune conclusion automatique.

## ITGC et contrôles applicatifs
Quatre domaines ITGC (configurables) : accès, changements, exploitation et sauvegardes, interfaces. Les contrôles applicatifs (blocage, cohérence, doublons, seuils, équilibre…) sont distincts ; leur efficacité peut dépendre de certains domaines **que l'auditeur confirme**. Une déficience informatique n'invalide pas automatiquement les contrôles applicatifs.

## 1. Systèmes et périmètre
Inventaire = référentiel de l'étape II. Pour chaque système : décision de **significativité motivée** (jamais calculée), période, version applicative, domaines retenus, domaines exclus **avec justification** (ils restent « non évalués », jamais « satisfaisants »), limites d'accès, **changements pendant l'exercice** (version, migration, paramétrage, droits, prestataire, interface, incident, règles). Une modification du système à l'étape II ou du périmètre signale les travaux concernés.

## 2. Accès
Comptes (individuel, partagé, technique, privilégié) avec personne, profil, droits déclarés / constatés, dates, vérification (déclaré, documenté, constaté, vérifié). Le **type** d'un compte n'est jamais une irrégularité. Candidats à examiner : propriétaire inconnu, compte actif après départ, droits déclarés non constatés (ou l'inverse), privilégié sans responsable, droit dont la nature n'apparaît pas dans les responsabilités. La **signification métier** d'un droit (nature de responsabilité) se confirme par l'auditeur : seule elle alimente le moteur de séparation des tâches (voie « Droit informatique »). Aucun délai universel de désactivation ou de revue n'est fixé.

## 3. Changements, exploitation, rapports
Registre d'éléments **examinés** (pas un outil de tickets) : changements (un changement urgent n'est pas automatiquement une exception), sauvegardes (déclarée / documentée / constatée / restauration testée : une sauvegarde réussie ne prouve pas la restauration), traitements, incidents, rapports informatiques (un rapport automatique n'est pas une preuve suffisante : complétude, exactitude, modifications manuelles, tests et populations qui l'utilisent), paramétrages (attendu / constaté ; un paramétrage inaccessible reste **indéterminé**, jamais présenté comme inspecté).

## 4. Interfaces et rapprochement entre systèmes
Cartographie simple (déclarée à l'étape II / documentée). Rapprochement de deux populations du LOT C : clés, champs, tolérance explicite (Decimal, borne incluse), unités et devises (non comparables sans facteur explicite), période, exclusions motivées. Résultats : correspondances certaines, écarts, ambiguës, absentes de la source ou de la destination, doublons, non comparables, exclusions ; paramètres, versions et empreintes figés ; décisions ajoutées sans effacer le résultat brut ; les écarts peuvent devenir une population de test du LOT C.

## 5. Contrôles applicatifs et dépendances
Matrice contrôle × système × domaine : dépendance **confirmée** ou **rejetée** par l'auditeur (motivée) ; sinon « non évaluée ». Tests : moteur du LOT C (programme de travail, résultats, exceptions).

## 6. Appréciations, alertes, exports
Appréciation par système et domaine (adéquat, partiellement adéquat, inadéquat, non concluant, hors périmètre motivé) et confiance dans un contrôle automatique ; « adéquat » exige un test concluant revu ou un enregistrement constaté/vérifié, un domaine retenu, des limites ; la confiance dans un contrôle automatique exige en outre la reconnaissance explicite des dépendances non évaluées. Alertes de réexamen (lecture seule). 13 exports PDF/Excel.
