# Étape III, LOT E — rapport (appréciation des contrôles informatiques)

## 1. Clôture du LOT D
Commit `3aaa0b4` (« feat(audit): implement segregation of duties and authorization testing »), non poussé : seuls les commits des LOT A à C ont été poussés, sur demande, avant le commit du LOT D. Vérifications effectuées avant ce commit : suite backend complète 632 réussis / 1 ignoré / 0 échec ; frontend 128 réussis ; `mypy`, `ruff`, `tsc`, `eslint` propres ; **contenu** des 12 exports examiné (texte PDF extrait, cellules Excel) : deux défauts trouvés et corrigés (symbole « ≤ » imprimé « ? » ; période « None → en cours ») ; navigateur : structuration d'un seuil, création d'une délégation, persistance (voir rapport LOT D §10). `control_provisional`, R10 (workflow de proposition de risque) et R12 (risque partagé entre processus) : réellement implémentés et testés (formulaires avec sélecteurs de risque et de processus). Limites restantes du LOT D : grille de tests d'autorisation et revue non parcourues à la main dans le navigateur.

## 2. Livré (LOT E)
- **Migration 0024 (additive, montée/descente testées sur base réelle)** : 6 tables ; aucune table existante modifiée.
- **Périmètre informatique** (`control/itg.py`) : significativité motivée (jamais calculée), période, version, domaines retenus/exclus (exclusion justifiée = « non évalué »), limites d'accès, changements pendant l'exercice, détection de modification du système (empreinte).
- **Accès** : comptes et droits (types non jugés), candidats à examiner (propriétaire inconnu, actif après départ, droits déclarés ≠ constatés, privilégié sans responsable, droit hors responsabilités), **intégration au moteur de séparation des tâches** par la voie « Droit informatique » (signification métier confirmée seulement ; dates respectées ; périodes successives sans candidat).
- **Changements, exploitation, rapports, paramétrages** : registre d'éléments examinés, validations par type, sauvegarde déclarée/documentée/constatée/restauration testée, comparaison de paramétrage Decimal (inaccessible = indéterminé), rapports informatiques et tests/populations qui les utilisent.
- **Interfaces et rapprochement** (`control/recon.py`) : cartographie simple, rapprochement déterministe et reproductible (clés, champs, tolérance explicite Decimal à borne incluse, unités/devises, période, exclusions), ambiguïtés jamais résolues automatiquement, résultat brut figé, décisions, population d'écarts du LOT C.
- **Dépendances, appréciations, alertes** (`control/lote.py`) : dépendances confirmées/rejetées par l'auditeur ; appréciations `it` et `it_auto` (réutilisation de `ic_assessment`) ; alertes de réexamen en lecture seule ; matrice enrichie (`lote`) ; **contrat de consolidation du LOT F** (`GET /control/lote/lot-f-contract`).
- **API** `/control/lote/…` ; **13 exports** PDF/Excel ; **interface** (onglet « Contrôles informatiques », 7 sous-onglets) ; guide et diagnostic.

## 3. Garde-fous vérifiés par tests
Aucune significativité calculée ; domaine exclu jamais « satisfaisant » ; type de compte jamais une irrégularité ; droit non confirmé n'alimente pas la séparation des tâches ; sauvegarde constatée ≠ restauration testée ; rapport automatique non suffisant ; changement urgent non exception ; paramétrage inaccessible = indéterminé ; correspondance ambiguë jamais créée ; unité/devise sans facteur explicite = non comparable ; écart exactement égal à la tolérance = conforme ; résultat brut conservé ; « adéquat » refusé sans travail effectif, sans domaine retenu ou avec exceptions ouvertes ; dépendances non évaluées à reconnaître pour la confiance dans un contrôle automatique ; alertes sans effet automatique (niveau de risque inchangé) ; isolation entre missions ; un seul référentiel de systèmes, un seul moteur de tests.

## 4. Résultats des tests (réels)
Suite backend complète (exécution réelle) : **680 réussis, 1 ignoré, 0 échec** (dont 48 tests LOT E) ; `mypy` strict : aucun problème sur 171 fichiers ; `ruff check .` propre. Frontend complet : **16 fichiers, 139 tests réussis** (dont 10 tests LOT E) ; `tsc` et `eslint` (sources) propres.

## 5. Qualification
| Parcours | Type | Résultat |
|---|---|---|
| Sahel : comptabilité + facturation + interface déclarée/documentée, compte d'ancien salarié actif, compte privilégié sans propriétaire, droits « créer + valider » (signification confirmée), modification de paramétrage (attendu 5 000 000 / constaté 9 000 000), sauvegarde déclarée, restauration non documentée, rapport informatique, rapprochement 20 factures / 19 écritures (16 conformes, 1 écart de montant, 1 ambiguë, 2 absentes, 1 doublon) | **script (API)** | résultats conformes aux attendus ; **candidat de séparation des tâches produit avec voie « Droit informatique »** (état « informations insuffisantes » car processus non précisé) |
| Atelier : GPAO, interface GPAO → gestion des stocks, changement de version et de paramétrage pendant l'exercice, paramétrage inaccessible, incident, journal indisponible, domaine « exploitation » exclu avec justification, dépendance non évaluée | **script (API)** | alerte de réexamen sans effet ; 4 dépendances « non évaluée » |
| Atelier : décision motivée de significativité (GPAO) ; confirmation motivée d'une dépendance (changements) | **navigateur (automatisé par script JavaScript dans la page)** | enregistrées et persistantes (vérifiées par l'API) |
| 13 exports PDF/Excel sur Sahel et Atelier | **API + examen du contenu** | contenu non vide ; défauts corrigés : symbole « ≠ » imprimé « ? » (3 documents), période du rapprochement « None » |
Limites de la qualification : pas de parcours manuel clavier-souris (volet trop étroit) ; non parcourus dans le navigateur : saisie d'un compte, documentation d'un changement/sauvegarde (formulaires couverts par tests de composants), exécution d'un rapprochement par formulaire, appréciation, revue. Aucune qualification ergonomique complète n'est revendiquée.

## 6. Défauts constatés et corrigés
- Interface déclarée (étape II, nom seul) non reliée à son interface documentée → rapprochement par nom normalisé.
- Symbole « ≠ » et période `None` dans les exports (corrigés).
- Tests : titres de populations trop courts, test de périodes successives (la responsabilité de la cartographie crée un chevauchement incertain légitime) ajusté ; aucune assertion existante affaiblie.

## 7. Limites et points ouverts
- Aucune validation professionnelle des listes de contrôles ni des champs types : ils ne sont pas normatifs.
- Les droits par personne ne viennent pas de l'étape II (profil ↔ personne non modélisé) : saisie par compte ; import de fichiers d'habilitations non développé (population CSV du LOT C utilisable en attendant).
- Formulaires d'enregistrement : champs propres au type saisis en JSON dans l'interface (interim) ; pas de formulaire dédié par type.
- Pas d'import automatique de journaux ; pas de moteur ITGC ni de test technique de sécurité (hors périmètre).
- Auteurs et visas déclaratifs ; revue par « une autre personne » reposant sur le nom déclaré.
- Les alertes ne couvrent pas la suppression d'une preuve (alerte propre à la suppression de source du LOT A/B conservée ; contrôle spécifique aux preuves informatiques non ajouté).

## 8. Contrat de préparation du LOT F
`GET /control/lote/lot-f-contract` : faiblesses potentielles, exceptions confirmées, cumuls constatés, contrôles insuffisamment évalués, informations manquantes, limitations des travaux, alertes ; références `issue_key` pour rapprocher une même problématique **sans fusion automatique** ; aucun constat définitif ni rapport créé.

## 9. Recommandation
**GO CONDITIONNEL pour le LOT F** : validation professionnelle des critères ; décision sur l'authentification des visas ; formulaires dédiés pour les enregistrements informatiques si l'usage le justifie. Le LOT F n'est pas engagé ; le LOT E n'est pas commité.

## 10. Correctifs de clôture (avant commit)
- **Preuves** (`control/evid.py`) : une preuve supprimée, devenue inaccessible (document archivé ou introuvable) ou modifiée après la dernière édition de l'objet qui la cite est signalée ; l'alerte liste appréciations, résultats, exceptions, règles, délégations, comptes, enregistrements, interfaces, dépendances et conclusions potentiellement à revoir ; **aucune conclusion ni référence historique n'est supprimée ou modifiée** ; la reconfirmation d'une appréciation est refusée si une preuve est supprimée. Limite : la détection d'une modification est déterministe mais approximative (date de modification de la preuve postérieure à la dernière édition de l'objet).
- **Formulaires métier** : plus aucun JSON visible ; champs par type d'enregistrement (changement, sauvegarde, restauration, traitement, incident, rapport, paramétrage) ; formulaire d'appréciation informatique ; boutons de revue.
- **Navigateur (script JS dans la page, pas de parcours manuel)** sur Atelier : saisie d'un compte, d'un changement urgent, d'une sauvegarde déclarée, appréciation non concluante soumise à revue ; sur Sahel : exécution d'un rapprochement par formulaire ; **persistance vérifiée après rechargement**.
- Non parcouru : marquer revu par un second intervenant (nom déclaratif distinct) ; fonctionnalités secondaires → backlog résiduel (import de fichiers d'habilitations, formulaires dédiés pour les accès détaillés).
- État Git : le commit du LOT D (`3aaa0b4`) n'est pas poussé ; `origin/main` est à `0876c33`.
