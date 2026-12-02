# Rapprochement bancaire

Écran **Rapprochement bancaire** (panier 3, `/audit/rapprochement`). Le relevé de la banque (CSV ou Excel) est croisé avec le compte de banque du journal (ex. 521000) sur la période du relevé. Calcul déterministe en `Decimal`, aucun LLM.

## Parcours
1. **Importer le relevé** : compte du journal, période du relevé, **soldes d'ouverture et de clôture saisis d'après le relevé**, fichier. Colonnes reconnues : `Date`, `Libellé`, et `Débit` + `Crédit` (ou `Montant` signé). Formats francophones acceptés (`1 234,56`, `31/01/2024`). Un relevé contenant une ligne invalide (date hors période, ni débit ni crédit, montant illisible) est **refusé en entier** : rien n'est enregistré.
2. **Contrôle d'intégrité** : ouverture + mouvements du fichier doit égaler la clôture saisie. Sinon (lignes manquantes, soldes mal saisis, colonne Crédit/Débit inversée), l'écart est affiché et le verdict ne peut pas être « complet ».
3. **Propositions de pointage** : pour chaque ligne du relevé, une écriture du journal de **même montant exact** et d'au plus *N* jours d'écart (5 par défaut, réglable jusqu'à 60). Appariement un pour un ; départage par l'écart de date puis l'ordre du relevé ; « plusieurs candidats » est signalé. **Rien n'est pointé tant qu'une personne nommée n'a pas cliqué sur Confirmer.**
4. **Éléments isolés** (ligne du relevé sans écriture, écriture sans ligne) : à expliquer par une nature :
   - côté journal : chèque ou paiement en circulation, remise en transit, erreur de comptabilisation, autre ;
   - côté relevé : frais bancaires non comptabilisés, encaissement ou paiement non comptabilisé, lié à une période hors mission, erreur de la banque, autre.
   Un commentaire est obligatoire pour les natures qui appellent une justification. Le libellé « frais / commission / agios… » ne fait que **présélectionner** « frais bancaires » : c'est à la personne de valider.
5. **Pointage en lot (1 ↔ n)** : un virement de salaires, une remise de chèques ou un paiement groupé correspondent à plusieurs écritures (ou l'inverse : plusieurs lignes de relevé pour une écriture). Deux voies, toutes deux confirmées par une personne nommée :
   - **Proposition automatique** (« Propositions de lots »), recherche de sous-ensemble de somme **exacte**, volontairement **bornée** pour ne jamais bloquer l'écran : éléments de même sens, à ±7 jours de l'élément cherché, partageant le même premier mot de libellé (3 caractères au moins, hors nombre) ; au plus 20 candidats (les plus proches en date) et 8 éléments par lot ; budget de 50 000 nœuds par cible et de 1,5 s pour l'ensemble. Un lot qui admet plusieurs combinaisons est marqué « plusieurs combinaisons possibles ». Si la recherche est tronquée ou interrompue, l'écran le dit : **l'absence de proposition ne prouve pas qu'il n'existe pas de lot**.
   - **Sélection manuelle** : cocher une ligne du relevé et au moins deux écritures (ou l'inverse) parmi les éléments non expliqués ; « Confirmer le lot » n'est activé que si les sommes sont **exactement** égales (calcul en entiers, jamais en flottants) ; le serveur refuse de nouveau toute somme inégale, tout doublon, tout élément déjà pointé, et les lots plusieurs-à-plusieurs. Le lot manuel peut sortir de la règle du préfixe de libellé : c'est le jugement de l'auditeur.
6. **Révocation** : une décision (pointage, lot, explication) se révoque (avec le nom du relecteur) ; elle reste en base, rien n'est effacé, et l'élément redevient non expliqué.

Verdict : *Des éléments restent à confirmer ou à expliquer* (tant qu'il reste une proposition, un élément isolé non expliqué) · *Tout est pointé ou expliqué, mais des points restent à vérifier* (écart d'intégrité du relevé, ou données réimportées depuis une décision) · *Tous les éléments sont pointés ou expliqués (sous réserve de la revue)*. Les écarts non expliqués restent visibles avec leur montant net, jamais ramenés à zéro.

## API (lecture/écriture, mission ouverte)
`GET|POST /organizations/{org}/audits/{id}/bank-statements` · `GET …/{sid}?tolerance_days=` · `POST …/{sid}/matches` · `POST …/{sid}/groups` (`bank_line_ids`, `source_rows`) · `POST …/{sid}/explanations` · `POST …/{sid}/decisions/{mid}/revoke`. Migration `0011` (trois tables, additive ; `downgrade` testé) et `0013` (table de liaison des lots, additive ; `downgrade` testé).

## Limites
- Les opérations ouvertes à l'ouverture (chèque émis avant la période, encaissement non encore crédité…) n'ont pas leur écriture dans la fenêtre : elles ressortent comme lignes du relevé à expliquer (« lié à une période hors mission »). Le rapprochement ne remonte pas aux périodes antérieures.
- Un pointage simple exige le **même montant**. Les lots sont limités à 1 ↔ n ou n ↔ 1 (pas de n ↔ n), de somme exacte ; un paiement **partiel** (écart non nul) s'explique élément par élément. Les lots proposés ne portent que sur les éléments qui n'ont pas déjà une proposition 1-pour-1 : une proposition 1-pour-1 erronée ne peut pas être rejetée, il faut alors confirmer ou expliquer autrement.
- La recherche de lots est bornée (voir plus haut) : un lot de plus de 8 éléments, ou noyé parmi plus de 20 candidats voisins, se pointe à la main.
- Le calcul des lots est refait à chaque affichage ; le plafond de temps le garde sous quelques secondes même sur un gros journal.
- Les dates proposées reposent sur la date d'opération du relevé ; une écriture qui passe à la banque au-delà de la tolérance se traite en élargissant la tolérance.
- Relevés **PDF** non pris en charge pour l'instant (la lecture de colonnes est trop incertaine) : exporter en CSV ou Excel depuis la banque, ou saisir le relevé dans un tableur.
- Ce n'est pas une confirmation bancaire (circularisation) ni une conclusion d'audit : seules les décisions saisies par l'auditeur comptent.
- Le fichier du relevé n'est pas conservé : on garde son nom, son empreinte SHA-256 et les lignes importées.
- Jeu d'essai fictif : `fixtures/pilot/releve_bancaire_atelier_lumiere_fictif.csv` (Atelier Lumière, compte 521000, du 01/01/2024 au 31/03/2024 ; ouverture 30000000, clôture 35852500 ; deux opérations non passées en banque et des frais de 12 500).
