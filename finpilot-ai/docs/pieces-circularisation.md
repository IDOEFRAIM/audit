# Pièces demandées (PBC) et circularisation

Écran **Pièces & circularisation** (panier 3, `/audit/demandes`). Déterministe, sans LLM ; migration `0012` (deux tables, additive, `downgrade` testé).

## Circularisation (confirmations directes de tiers)
1. **Ajouter une confirmation** : tiers, compte (ex. 411000), **solde comptable saisi** d'après la balance auxiliaire (débit +, crédit −), échéance. L'outil n'importe pas les comptes de tiers détaillés : ce solde n'est jamais déduit.
2. **Lettres** : « Lettres de confirmation (Word) » produit un `.docx` modifiable, une lettre par tiers (objet, solde selon les livres, bloc de réponse « exact / inexact », signature et cachet, adresse de réponse de l'auditeur). Ce sont des **modèles à relire et adapter** (en-tête, lieu, adresse sont des champs à compléter). L'envoi et la réception se font hors de l'outil.
3. **Suivi** : Demandée → Envoyée → Relancée → Réponse reçue → Écart expliqué ; ou Sans réponse (procédures alternatives, commentaire obligatoire) ou Sans objet (commentaire obligatoire). Chaque changement est un événement horodaté et nommé (journal en ajout seul, historique conservé).
4. **Réponse reçue** : le solde indiqué par le tiers est obligatoire ; l'**écart = solde confirmé − solde comptable** est calculé en `Decimal`. Un écart non nul reste « à expliquer » tant qu'une personne n'a pas saisi « Écart expliqué » avec un commentaire ; expliquer un écart inexistant est refusé.
5. **Taux de couverture** par groupe de comptes (Clients 41x, Fournisseurs 40x, Banques 52x) : soldes saisis des confirmations ÷ somme des soldes absolus de ces comptes dans la **balance N retenue** (planification). Sans balance, ou sans solde sur ces comptes, le taux est déclaré **non calculable** avec sa raison, jamais 0 %. Deux taux : circularisé, et réponses reçues.

## Pièces demandées au client (PBC)
- **Ajouter la liste type** : modèle générique de pièces par cycle (relevés bancaires, balance auxiliaire, registre des immobilisations, déclarations fiscales et sociales, etc.), à adapter. Idempotent : ne crée que les lignes absentes, ne modifie ni ne supprime rien.
- Ajout libre d'une pièce (cycle, échéance), marquage **Reçue** ou autre statut, indicateur **en retard** quand l'échéance est dépassée et que la pièce n'est ni reçue ni sans objet.
- **Exports** : liste en Word (`.docx`) et en Excel (`.xlsx`, avec colonne « Reçue le » à compléter).

## Format Word
Les `.docx` sont écrits par un petit générateur interne (WordprocessingML minimal, **sans nouvelle dépendance**) : titres, paragraphes, tableaux, sauts de page, styles directs modifiables. Les tests vérifient la structure du paquet, le XML bien formé et l'échappement des caractères spéciaux ; l'ouverture dans Word lui-même n'a pas été vérifiée sur cette machine.

## Limites
- Le solde comptable de chaque tiers et le total de référence de la couverture reposent sur des soldes saisis ou sur la balance au niveau compte, pas sur un auxiliaire détaillé.
- Aucun envoi d'e-mail ni suivi automatique des relances : le statut est tenu par la personne.
- Cet outil n'atteste pas la validité d'une confirmation ; seules les conclusions de l'auditeur comptent.
- La liste type n'est pas un référentiel normatif.
