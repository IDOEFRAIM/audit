# Étape III — backlog résiduel (clôture du LOT G)

Trois catégories, distinctes : **A** = limite connue sans correction nécessaire avant l'étape IV ; **B** = condition à lever avant un usage professionnel ; **C** = évolution possible. Rien ci-dessous n'est présenté comme réglé.

## A. Limites connues, acceptées pour l'étape IV (techniques)
| # | Point | Effet | Lot |
|---|---|---|---|
| A1 | Journal des versions de preuves : chaque enregistrement par l'application est journalisé ; une modification **hors application** (base) n'est vue qu'à la prochaine synchronisation ; un état antérieur à la première observation est inconnu (références antérieures **inférées**) | limite de reprise des données anciennes | G |
| A2 | ~~Base de comparaison = date de dernière édition (une re-sauvegarde acquittait)~~ **Corrigé au dernier correctif du LOT G** : version de preuve fixée par le travail + réexamen explicite | — | E/G |
| A10 | Les objectifs de contrôle, propositions de risque, candidats SoD et objets `kn_*` ne fixent pas de version de preuve (ce ne sont pas des travaux de conclusion) | alerte de preuve non portée par ces objets | G |
| A11 | Reconfirmations motivées existantes (appréciations, règles, QCI) assimilées à un réexamen « maintenue » ; les reconfirmations SoD ne portent pas d'alerte de preuve | cohérence partielle des mécanismes | G |
| A12 | Le contenu binaire d'un ancien document remplacé n'est pas conservé (seul son SHA-256 l'est) | pas de restitution de l'ancien fichier | G |
| A3 | Empreinte de cycle : calcul à la lecture, ~0,3 à 1,8 s sur les missions de démonstration (`step4-contract` ~1–2 s) | acceptable au volume actuel ; non optimisé pour plusieurs centaines de contrôles | G |
| A4 | Fiche de constat compacte (pas de panneau de provenance ni de comparaison côte à côte) | la comparaison passe par propositions et regroupement | F |
| A5 | Impacts financiers non agrégés (volontaire) ; pas de conversion de devises | aucun total | F |
| A6 | Pas de génération Word ; PDF et Excel seulement | — | F |
| A7 | Pas de liaison `AuditFollowup` (étape VII) ; `ic_recommendation.followup_id` préparé | — | F |
| A8 | Rafraîchissement des écrans par invalidation globale de requêtes ; le tableau de bord se recalcule à chaque ouverture | latence perceptible (« Chargement… ») | G |
| A9 | Sélection de cycle et de mission par listes déroulantes, sans clavier raccourci | ergonomie correcte, pas optimale | G |

## B. Conditions avant tout usage professionnel (détail des points B1 à B5)
| # | Condition | État actuel | Risque tant que non levée | Proposition | Bloque… |
|---|---|---|---|---|---|
| **B1** | **Authentification, identités, rôles** (D16) | « Intervenant » = nom saisi dans l'écran, copié dans `created_by` / `author` ; aucune vérification ; « autre personne » = autre texte | un utilisateur peut se faire passer pour un réviseur (auto-approbation contournable) ; aucune imputabilité | voir « Proposition (D16) » ci-dessous | **C** (usage professionnel) ; pas **B** (développement étape IV) |
| **B2** | **Validation professionnelle des référentiels** (D17) | objectifs `lot-a-0.1`, QCI, règles SoD, domaines ITGC, trames de rapport, échelle de sévérité : « proposés » | un libellé de travail pourrait être pris pour une norme ; aucune revue indépendante | revue par au moins deux auditeurs expérimentés avec grille (voir `PLANNING_EVALUATION_GRID.xlsx`), versions validées, mention « proposé » levée par référentiel | **C** |
| **B3** | **Qualification par des auditeurs réels sur missions réelles** | seulement des jeux fictifs (Sahel, Atelier), parcours conduits par l'équipe de développement et par l'outil de navigation | défauts d'ergonomie et de méthode non découverts ; charges de travail non mesurées | pilote sur ≥ 3 missions (données anonymisées ou accord client), protocole d'observation, critères d'acceptation, registre des retours | **C** |
| **B4** | **Conservation, sauvegarde, restauration** | pièces stockées sur disque (`stored_path`), base SQLite ; aucune politique de rétention ni de sauvegarde ; l'ancien contenu d'un document remplacé n'est pas conservé | perte de pièces ou d'instantanés ; impossibilité de restituer l'ancienne version d'un document | politique de rétention, sauvegardes chiffrées et **restauration testée**, décision de versionner les fichiers (ancien contenu conservé) | **C** |
| **B5** | **Inaltérabilité et imputabilité du journal** | journal d'écritures (`cm.record`) avec auteur déclaré ; empreintes SHA-256 des instantanés **sans signature** | une altération volontaire cohérente (données + empreinte) n'est pas détectable | dépend de B1 : horodatage serveur, journal chaîné (hachage du précédent), signature des visas et de l'instantané de clôture par l'identité authentifiée | **C** |
Aucun des points B1 à B5 n'empêche de **commencer le développement de l'étape IV** sur données fictives ; **tous** conditionnent un usage professionnel en mission réelle.

### Proposition (D16), sans implémentation
Utilisateurs nominatifs authentifiés (SSO ou comptes locaux), rôles minimaux (préparateur, réviseur, responsable de mission, lecture seule), droits par mission, **séparation imposée par le système** (le réviseur ne peut pas être un rédacteur), signature des visas (identifiant authentifié, horodatage serveur), verrouillage de l'instantané de clôture par rôle, journal inaltérable (hachage chaîné). L'effort est transversal (étapes I à VII) et doit être arbitré séparément.

## C. Évolutions possibles
- Panneau de provenance et comparaison de preuves côte à côte ; calcul d'empreinte de cycle incrémental (cache invalidé par événements) ; alerte proactive (notification) en cas de modification de preuve ; export Word ; sélection multi-cycles pour la validation en masse (avec garde-fous) ; import de populations volumineuses par flux ; relation formelle avec l'étape IV (programme) via le contrat versionné.

## Défauts constatés pendant la qualification LOT G et corrigés
Libellés bruts de cycles (`debt`, `other_third`) dans l'interface ; état de chargement faussement « Aucun cycle » ; saisie de clés de cycle à la main pour la réouverture (remplacée par cases à cocher) ; condition de clôture affichant un dictionnaire brut ; **relecture de l'historique des preuves quadratique** (15 s pour 300 preuves, ramenée à ~0,02 s) ; périmètre d'invalidation d'un cycle trop large (toute preuve de la mission) corrigé en preuves effectivement citées par le cycle.
