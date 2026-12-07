# Étape III — backlog résiduel (clôture du LOT G)

Trois catégories, distinctes : **A** = limite connue sans correction nécessaire avant l'étape IV ; **B** = condition à lever avant un usage professionnel ; **C** = évolution possible. Rien ci-dessous n'est présenté comme réglé.

## A. Limites connues, acceptées pour l'étape IV (techniques)
| # | Point | Effet | Lot |
|---|---|---|---|
| A1 | Détection des changements de preuves à la **granularité des synchronisations** (citation, lecture, validation) | une modification annulée entre deux synchronisations n'est pas vue | G |
| A2 | Base de comparaison d'un objet = sa date de dernière édition | une re-sauvegarde acquitte le signalement | E/G |
| A3 | Empreinte de cycle : calcul à la lecture, ~0,3 à 1,8 s sur les missions de démonstration (`step4-contract` ~1–2 s) | acceptable au volume actuel ; non optimisé pour plusieurs centaines de contrôles | G |
| A4 | Fiche de constat compacte (pas de panneau de provenance ni de comparaison côte à côte) | la comparaison passe par propositions et regroupement | F |
| A5 | Impacts financiers non agrégés (volontaire) ; pas de conversion de devises | aucun total | F |
| A6 | Pas de génération Word ; PDF et Excel seulement | — | F |
| A7 | Pas de liaison `AuditFollowup` (étape VII) ; `ic_recommendation.followup_id` préparé | — | F |
| A8 | Rafraîchissement des écrans par invalidation globale de requêtes ; le tableau de bord se recalcule à chaque ouverture | latence perceptible (« Chargement… ») | G |
| A9 | Sélection de cycle et de mission par listes déroulantes, sans clavier raccourci | ergonomie correcte, pas optimale | G |

## B. Conditions avant tout usage professionnel
| # | Condition | Précision |
|---|---|---|
| B1 | **Authentification, identités et rôles** (D16) | toutes les revues « par une autre personne » reposent sur un **nom déclaré** dans la zone « Intervenant » ; l'utilisateur peut se faire passer pour un autre. Proposition ci-dessous |
| B2 | **Validation professionnelle** des référentiels (objectifs, règles SoD, domaines ITGC, trames de rapport, échelles de sévérité) | étiquetés « proposés » (D17) ; aucune conformité normative revendiquée |
| B3 | **Qualification par des auditeurs réels** sur des missions réelles | l'étape III n'a été qualifiée que sur des données fictives, sur les jeux de démonstration (Sahel, Atelier), sans utilisateur professionnel |
| B4 | **Politique de conservation et de sauvegarde** des pièces et des instantanés | non définie |
| B5 | Journal d'audit des **identités** une fois l'authentification en place | l'actuel journal enregistre l'auteur déclaré |

### Proposition (D16), sans implémentation
Utilisateurs nominatifs authentifiés (SSO ou comptes locaux), rôles minimaux (préparateur, réviseur, responsable de mission, lecture seule), droits par mission, **séparation imposée par le système** (le réviseur ne peut pas être un rédacteur), signature des visas (identifiant authentifié, horodatage serveur), verrouillage de l'instantané de clôture par rôle, journal inaltérable (hachage chaîné). L'effort est transversal (étapes I à VII) et doit être arbitré séparément.

## C. Évolutions possibles
- Panneau de provenance et comparaison de preuves côte à côte ; calcul d'empreinte de cycle incrémental (cache invalidé par événements) ; alerte proactive (notification) en cas de modification de preuve ; export Word ; sélection multi-cycles pour la validation en masse (avec garde-fous) ; import de populations volumineuses par flux ; relation formelle avec l'étape IV (programme) via le contrat versionné.

## Défauts constatés pendant la qualification LOT G et corrigés
Libellés bruts de cycles (`debt`, `other_third`) dans l'interface ; état de chargement faussement « Aucun cycle » ; saisie de clés de cycle à la main pour la réouverture (remplacée par cases à cocher) ; condition de clôture affichant un dictionnaire brut ; **relecture de l'historique des preuves quadratique** (15 s pour 300 preuves, ramenée à ~0,02 s) ; périmètre d'invalidation d'un cycle trop large (toute preuve de la mission) corrigé en preuves effectivement citées par le cycle.
