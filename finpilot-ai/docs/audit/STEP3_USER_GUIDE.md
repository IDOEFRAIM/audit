# Étape III — guide utilisateur (évaluation du contrôle interne)

Espace : **Planification & Risques › Évaluation du contrôle interne**. Le logiciel structure, rapproche, vérifie la cohérence et assemble ; **l'auditeur apprécie, conclut et valide**. Aucun LLM, aucune efficacité calculée, aucun score, aucune opinion d'audit. Les référentiels sont « proposés » (non validés professionnellement). L'identité des intervenants est **déclarative** (zone « Intervenant » en haut de l'écran) : pour une approbation « par une autre personne », changez le nom saisi.

## Parcours recommandé
1. **Objectifs et contrôles** (lot A) : objectifs de contrôle par risque, contrôles candidats de l'étape II (rattacher, fusionner, écarter), registre des contrôles, matrice risques / contrôles.
2. **Questionnaire QCI** (lot B) : réponses (« Oui » sans preuve signalé), contradictions, suivis.
3. **Tests de conformité** (lot C) : populations, échantillons reproductibles, attributs, résultats, exceptions, appréciations de conception / mise en œuvre / fonctionnement (états indépendants).
4. **Séparation des tâches et autorisations** (lot D) ; **contrôles informatiques** (lot E).
5. **Constats et rapport** (lot F) : centre de consolidation, constats (potentiel → confirmé par l'auditeur), recommandations, revue, communication explicite, matrice, rapports, exports.
6. **Validation et clôture** (lot G) — décrit ci-dessous.

## Validation et clôture (lot G)
**Tableau de bord** : cycles inclus, exclus (avec justification, jamais comptés comme évalués), état de chaque cycle, travaux non terminés (en suspens, sources modifiées, blocages d'intégrité, limitations). Les indicateurs sont descriptifs et distincts ; il n'y a aucun score global.

**Validation des cycles** (choisir le cycle) :
- *Soumettre à revue* : exige l'appréciation motivée du cycle (conclue, limitée ou impossible — onglet « Constats et rapport › Matrice et synthèses »). Un cycle sans travaux ne se présente pas comme terminé : excluez-le en planification ou documentez une appréciation « impossible ».
- *Valider le dossier (autre personne)* : le validateur est différent du préparateur ; saisir une note (15 caractères au moins) ; chaque **travail en suspens** listé doit être traité ou conservé comme **réserve** — la zone « Justification des réserves » s'applique aux réserves conservées. Les **blocages d'intégrité** (référence invalide ou d'une autre mission…) doivent être corrigés : aucune justification ne les contourne.
- *Renvoyer à corriger* ; *Rouvrir* (motif obligatoire).
- Après validation, toute modification d'une preuve **citée par le cycle**, d'un test, d'un constat ou d'une appréciation affiche « À revoir après modification ». Une modification de **métadonnées seules** d'une preuve ne déclenche rien.

**Clôture de l'étape III** : liste des conditions (✔ / ✘). Enregistrer l'appréciation globale (zone documentée par l'auditeur, sans opinion), saisir une note, puis *Clôturer techniquement*. L'instantané et son empreinte apparaissent dans l'historique (« ok » = intact). *Rouvrir (ciblé)* : cochez les cycles concernés et saisissez le motif ; l'ancien instantané reste consultable ; une nouvelle clôture produit un nouvel instantané.
La clôture technique n'est **pas** la clôture définitive de la mission, et la communication du rapport n'est pas exigée.

**Historique des preuves** : pour chaque pièce, versions détectées (initiale, contenu modifié, document remplacé, métadonnées seules, suppression, inaccessibilité, rétablissement).

## Ce qu'il faut savoir
- « Validé » = revu dans son état documenté, pas « efficace ».
- Les identités ne sont pas authentifiées.
- Les exports de l'instantané de clôture ne sont pas encore disponibles (lecture à l'écran et via l'API `/control/lotg/closure`).
- Contrat étape IV : `GET …/control/lotg/step4-contract` (lecture seule).
