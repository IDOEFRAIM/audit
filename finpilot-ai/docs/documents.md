# Gestion documentaire (pièces justificatives)

**Statut : implémenté et vérifié techniquement sur des données fictives. Non validé par un comptable. Rien n'est commité.**

## Comparaison avec la liste de fonctionnalités de référence
| Fonctionnalité | Avant | Maintenant |
|---|---|---|
| IA et OCR de factures | — | **Extraction déterministe** : texte des PDF, totaux HT/TVA/TTC, dates, n° de facture, identifiants fiscaux, contrôle HT + TVA = TTC. OCR des images **seulement si `tesseract` est installé** (absent sur cette machine, non installé sans votre accord). Aucune proposition d'écriture n'est créée ni passée automatiquement. |
| Écritures comptables | Import CSV/XLSX, validation, versions, traçabilité | Inchangé. Pas de saisie manuelle d'écritures. |
| États financiers | Indicateurs, diagnostic, bilan par catégories, emplois-ressources | Inchangé. Le **grand livre**, le compte de résultat et le bilan aux formats normalisés, ainsi que le tableau de flux, restent à faire. |
| **Gestion documentaire** | — | **Nouveau** : dépôt, coffre, métadonnées confirmées, rattachement aux écritures et aux travaux d'audit, rapprochement proposé, taux de justification. |
| Analyses et tableaux de bord | Oui | Plus le taux de justification. |
| Collaboration sécurisée | Mono-utilisateur local, noms déclaratifs | Inchangé : l'application reste locale et mono-utilisateur. Un vrai contrôle d'accès serait une évolution d'architecture. |

## Fonctionnement (page **Documents**)
- **Dépôt** :
  - formats PDF, PNG, JPEG et TIFF, contrôlés par la **signature réelle du fichier**, pas par l'extension ;
  - taille limitée (20 Mo par défaut) ;
  - nom de stockage généré ;
  - empreinte SHA-256 : un même fichier n'est jamais stocké deux fois, la pièce existante est renvoyée ;
  - dépôt refusé sur un dossier archivé ;
  - le nom de la personne qui dépose est obligatoire.
- **Extraction (propositions)** :
  - PDF avec couche texte : lu par `pypdf` ;
  - PDF scanné ou image sans OCR : statut explicite « OCR indisponible », jamais de valeur inventée ;
  - champs proposés, chacun avec la ligne d'origine pour la vérification ;
  - en cas d'incohérence, HT + TVA ≠ TTC est signalé.
- **Métadonnées** :
  - type, date, montants HT/TVA/TTC, devise, tiers, référence, notes ;
  - elles **ne font foi qu'une fois confirmées**, avec le nom de la personne ;
  - la confirmation est refusée si HT + TVA ≠ TTC.
- **Rattachements** :
  - une pièce se rattache à une écriture (numéro de pièce des données actives) ou à un objet d'audit : feuille de travail, procédure, anomalie relevée, point d'audit ;
  - le rattachement est nominatif ;
  - le détachement est logique, l'historique reste visible ;
  - les rattachements d'une mission clôturée sont figés ;
  - les cibles sont contrôlées dans le même dossier (isolation).
- **Rapprochement proposé** :
  - écritures candidates à montant exact, à référence retrouvée dans l'écriture ou à date proche (fenêtre réglable, 31 jours par défaut) ;
  - classement : montant, puis référence, puis écart de date ;
  - **aucun rattachement automatique**.
- **Justification des écritures** :
  - part des pièces comptables justifiées, en nombre et en montant ;
  - liste des pièces non justifiées au-dessus d'un seuil ;
  - détail par journal ;
  - une pièce rattachée n'est pas pour autant **probante** : c'est l'examen de l'auditeur.
- **Archivage** : logique, refusé tant que la pièce est rattachée. Le fichier n'est jamais supprimé.
- **Consultation** :
  - aperçu dans la page ;
  - le fichier est servi avec `X-Content-Type-Options: nosniff` et `Content-Security-Policy: sandbox`.

## Intégration à l'audit
- **Nouveau test** « Écritures sans pièce justificative » : 14ᵉ test, et 32ᵉ procédure de la bibliothèque. Il liste les pièces au-dessus du seuil de travail sans document rattaché.
- **Échantillons** : chaque élément indique « pièce justifiée » ou « sans justificatif ».
- **Dossier de synthèse PDF** : nouvelle section « Pièces justificatives », avec le taux de justification de la période et les documents rattachés aux feuilles, procédures, anomalies et points d'audit.

## Vérifications
- **Backend** : 325 tests ; ruff et mypy sans erreur. `tests/test_documents.py` contient 8 tests, avec un vrai PDF généré dans le test. Ils couvrent notamment :
  - extraction : totaux 1 000 000, 180 000 et 1 180 000, date, référence FA-2024-017, contrôle de cohérence ;
  - dédoublonnage, refus d'un faux PDF, fichier vide, type inconnu, auteur absent ;
  - rapprochement : seul P1 dans la fenêtre de 31 jours, P1 et P2 à 100 jours ;
  - justification : 1 pièce sur 3, 48,96 % du montant, P2 non justifiée au-dessus de 100 000 ;
  - historique du détachement, archivage, isolation entre dossiers, dossier archivé ;
  - test d'audit et PDF de la mission ;
  - migration `0009` (montée et retour arrière).
- **Frontend** : 40 tests, dont 2 pour la page Documents.
- **Serveur pilote** : la facture fictive `fixtures/pilot/facture_fictive_D02.pdf`, générée par `pilot/make_invoice.py`, a été déposée sur Atelier Lumière. L'extraction est exacte :
  - date 20/02/2024 ;
  - HT 296 610, TVA 53 390, TTC 350 000, cohérence vérifiée ;
  - référence TR-2024-0220.

## Limites
1. **OCR** : actif seulement si `tesseract` (+ pack français) est installé ; les PDF scannés demandent aussi `pdftoppm` (poppler-utils) et sont lus sur 10 pages au plus. `deploy/install.sh` installe ces paquets sur Ubuntu/Debian ; sur Amazon Linux 2023 tesseract est absent des dépôts (préférer Ubuntu). Le texte issu d'OCR reste une proposition à confirmer ; la qualité de lecture sur de vraies factures n'est pas mesurée.
2. **Fiabilité de l'extraction** : elle repose sur des motifs de mise en page courants (« Total TTC », « TVA », « Facture N° ») ; une facture atypique donne peu ou pas de propositions.
3. **Proposition d'écriture** : aucune n'est générée à partir d'une facture (pas d'agent qui écrit en comptabilité). L'outil importe les écritures, il ne les saisit pas.
4. **Rattachement** : il se fait par numéro de pièce. Si la numérotation change entre deux imports, le rattachement ne suit pas.
5. **Volumétrie** : non mesurée ; recherche plein texte simple (`LIKE`).
6. **Intervenants** : mono-utilisateur, noms déclaratifs.

## Suites possibles (non faites)
- Grand livre et balance consultables par compte, avec les pièces rattachées.
- États financiers aux formats normalisés, une fois le mapping validé.
- Qualité de l'OCR mesurée sur de vraies factures (scans, photos).
- Proposition d'écriture à partir d'une facture confirmée, exportée vers le logiciel comptable, jamais passée automatiquement.
