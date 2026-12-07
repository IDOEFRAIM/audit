# FinPilot — design system

Implémentation : `frontend/app/globals.css` (tokens), `frontend/components/ds.tsx` (composants du design system), `frontend/components/ui/*` (composants existants conservés : Button, Badge, Card, Drawer, états). Technologies inchangées : Tailwind 4, React, `class-variance-authority`. Aucune dépendance ajoutée.

## 1. Couleurs (tokens)
| Rôle | Token | Valeur | Usage |
|---|---|---|---|
| Identité, action principale | `navy-800` / `navy-900` / `navy-950` | `#132d54` / `#0c2142` / `#081a36` | bouton principal, titres, menu de gauche |
| Survol / secondaire | `navy-700`, `navy-600` | `#1b3a68`, `#264a7c` | survol, focus |
| Fonds de sélection | `navy-50`, `navy-100`, `navy-200` | `#f2f5fa`, `#e3eaf4`, `#c7d4e8` | ligne active, panneau ancré, bordure d'info |
| Neutres | `slate-*` | existants | texte, bordures, fonds |
| **Positif** | `emerald-*` | existants | état terminé, réponse enregistrée — *uniquement* |
| **Attention** | `amber-*` | existants | à revoir, alerte, décision attendue — *uniquement* |
| **Erreur / blocage** | `red-*` | existants | blocage, contradiction ouverte, exception — *uniquement* |

Règle : la couleur ne porte jamais seule l'information ; chaque état a un libellé texte (« Blocage », « Attention », « Terminée »).

## 2. Typographie et espacement
- Police : Geist (déjà chargée), repli système. Titre de page 20 px/600 ; titre de panneau 14 px/600 ; texte 14 px ; aide et métadonnées 12 px ; chiffres en `tabular-nums` (classe `tabular`).
- Échelle d'espacement : 4 · 8 · 12 · 16 · 24 px (classes Tailwind 1, 2, 3, 4, 6). Densité des tableaux : 6 px vertical.
- Rayons : 4 à 6 px (`rounded`, `rounded-md`). Plus de cartes à grand rayon ni d'ombre portée, sauf le tiroir modal.
- Pas de dégradé, pas d'animation décorative.

## 3. Composants

| Composant | Fichier | Rôle | Écrans qui l'utilisent |
|---|---|---|---|
| `PageTitle` | `ds.tsx` | Fil d'Ariane, titre, phrase d'aide, actions | cockpit |
| `PageHeader` (existant, restylé) | `ui/card.tsx` | idem pour les écrans non migrés (fil d'Ariane ajouté) | tous les écrans d'étape |
| `Panel` | `ds.tsx` | bloc titré (remplace la carte générique) | cockpit, entretiens |
| `Pill` | `ds.tsx` | état métier, 5 tons (neutre, info, ok, attention, erreur) | cockpit, entretiens, observations, QCI |
| `Notice` | `ds.tsx` | alerte en ligne (info, attention, erreur, ok) | cockpit, formulaires |
| `TableShell` | `ds.tsx` | tableau de travail : en-tête fixe, défilement interne, densité | QCI, observations |
| `EmptyState` | `ds.tsx` | état vide : dit pourquoi et propose le geste suivant | disponible |
| `Rail` | `ds.tsx` | navigation contextuelle verticale groupée, avec compteurs | prise de connaissance |
| `FormRow` | `ds.tsx` | libellé visible au-dessus du champ, aide, message d'erreur, astérisque requis | entretiens, observations |
| `DockedPanel` | `ds.tsx` | détail à côté de la liste (Échap pour fermer) ; la liste garde sa position | QCI |
| `Drawer` (existant) | `ui/drawer.tsx` | formulaire de création en tiroir modal | nouvel entretien, nouvelle observation |
| `useUnsavedGuard` | `ds.tsx` | prévient avant de quitter avec des saisies non enregistrées | entretiens |
| `Button` (existant, couleur marine) | `ui/button.tsx` | primaire / contour / fantôme / danger | partout |
| `Stat`, `Know`, `DecisionBox`, `Section`, `SubTabs` | `ds.tsx` (fusionnés depuis l'ancien `control-ui.tsx`, supprimé) | décision avec motif en ligne, sections repliables, onglets sobres | étape 3 |
| `WorkspaceLayout`, `SaveIndicator`, `HistoryPanel`, `ErrorState`, `ConfirmationDialog` | `ds.tsx` | espace à trois zones, enregistrement, historique, erreur, confirmation | constats, feuille de test, provenance |
| `ProvenancePanel`, `ProvLink`, `useProvenance` | `components/provenance.tsx` | panneau transversal de provenance (lecture seule ; réexamen par le formulaire existant) | QCI, feuille de test, constats, cartographie |

### Un seul kit
L'ancien kit de l'étape 3 est fusionné dans `ds.tsx`. Voir `FINPILOT_UX_PILOTS_REPORT.md` §5 pour la correspondance avec la nomenclature demandée et ce qui reste à construire.

## 4. Règles d'interaction
1. **Une action principale par bloc** (bouton marine) ; les autres sont en contour ou repliées (« Autres actions »).
2. **Formulaires** : libellé visible, jamais un texte indicatif seul ; champs essentiels d'abord, le reste dans « Compléments » (`<details>`) ; valeur inconnue dite (« Inconnue pour l'instant », « Non précisé »), jamais un champ vide silencieux ; message d'erreur sous le champ.
3. **Création = tiroir ; modification simple = panneau ancré ; travail complexe = page dédiée.** La liste n'est jamais remplacée par le formulaire.
4. **Aucun identifiant technique ni JSON** à l'écran.
5. **Feedback** : une sauvegarde affiche un statut (« Réponse enregistrée ») ; une modification non enregistrée est signalée et protégée à la fermeture de l'onglet.
6. **Clavier** : tout élément interactif est un `button` ou un lien ; focus visible marine ; Échap ferme tiroirs et panneaux ; Alt + 1–7 pour les étapes.
7. **Limites professionnelles toujours visibles** : mention « Une réponse Oui ne démontre pas… », « Ce que ces chiffres ne disent pas ». Aucun garde-fou n'est masqué pour simplifier.

## 5. À construire (non réalisé)
Composants de revue (visas, historique des états), composant d'historique (journal des versions), panneau de provenance (voir plan), tableau à colonnes configurables et tri, sélection multiple, filtres persistants, fenêtre modale de confirmation, état de chargement squelette. Les états de chargement existants (`Loading`, `ErrorBox`, `EmptyBox`) restent en place.
