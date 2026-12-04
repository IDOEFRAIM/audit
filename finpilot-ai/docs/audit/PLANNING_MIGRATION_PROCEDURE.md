# Procédure de sauvegarde, migration, vérification et restauration — planification (migrations 0014 → 0016)

**Aucune action sur le serveur pilote n'a été réalisée.** Cette procédure s'applique d'abord à une **copie** de la base pilote, sur une machine de test, puis seulement après autorisation explicite au pilote.

## État vérifié
Chaîne `0013 → 0014 → 0015 → 0016` testée sur base isolée avec données (`tests/test_planning_migration.py`) : montée vers `head`, retour à `0015` (tables/colonnes antérieures et données conservées), remontée. Les données propres à 0016 (corrections de mapping, checklist, grilles RND, compétences vérifiées, filiation des risques) sont **perdues au retour arrière** : la sauvegarde est donc obligatoire.
Contenu de 0016 : tables `plan_account_override`, `plan_checklist_item`, `plan_risk_grid` ; colonnes `plan_risk.lineage`, `plan_risk.grid_version`, `plan_task.desirable_skills`, `plan_task.min_experience`, `plan_auditor.verified_skills`.

## 1. Sauvegarde (avant toute migration)
Arrêter le backend. Copier le fichier SQLite et le dossier `uploads` (pilote : `backend/data-pilot`). Utiliser `pilot/backup.py` / `pilot/backup.ps1` s'ils sont en place. Contrôler la taille et l'empreinte SHA-256 de la copie.

## 2. Migration sur une COPIE
```
FINPILOT_DATA_DIR=<copie> alembic upgrade head
```
Vérifier : `alembic current` = `0016` ; `sqlite3 <db> ".tables"` contient les 3 nouvelles tables ; `select count(*)` des tables `plan_*` identiques à avant (sauf nouvelles tables à 0).

## 3. Vérification fonctionnelle (copie)
Démarrer le backend sur la copie ; ouvrir une mission existante : synthèse, risques (suggestion RND version 0), exports PDF/Excel ; créer une correction de mapping et une checklist ; relancer la suite `pytest tests/test_planning_migration.py`.

## 4. Restauration
Arrêter le backend ; restaurer le fichier SQLite et `uploads` sauvegardés ; `alembic current` doit redonner l'ancienne révision ; relancer les vérifications. En cas de retour arrière volontaire : `alembic downgrade 0015` (perte des données 0016, voir ci-dessus).

## 5. Pilote (SEULEMENT après autorisation écrite)
Mêmes étapes, fenêtre d'arrêt annoncée, sauvegarde horodatée conservée, vérification §3, journal de l'opération.
