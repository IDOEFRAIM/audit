# FinPilot — design system (fondations visuelles)

Référence vivante : l'adresse **`/design-system`** de l'application (hors menu, données d'illustration) montre couleurs, typographie, composants, états et modèles de pages. Planche d'ensemble : `screens/planche_coherence.png`.

Code : `frontend/app/globals.css` (jetons et styles de base), `components/ds.tsx` (composants), `components/templates.tsx` (modèles de pages), `components/ui/*` (bouton, champs, badge, carte, tiroir, états), `components/provenance.tsx` (panneau transversal).

## 1. Identité
Sobre, rigoureuse, dense. **Un seul accent (bleu marine)**, des neutres, trois couleurs de sens. Pas de dégradé, pas d'ombre décorative (sauf tiroir, menu déroulant et fenêtre de confirmation), pas d'emoji, pas de mosaïque de cartes, pas d'animation.

## 2. Couleurs
| Jeton | Valeur | Usage |
|---|---|---|
| `navy-950` / `900` / `800` / `700` / `600` | `#081a36` `#0c2142` `#132d54` `#1b3a68` `#264a7c` | menu · titres · **action principale et sélection** · survol · focus |
| `navy-200` / `100` / `50` | `#c7d4e8` `#e3eaf4` `#f2f5fa` | bordure d'information · sélection légère · ligne active |
| `slate-*` | Tailwind | texte (900 principal, 600 secondaire, 500 aide), bordures (200), séparateurs (100) |
| Fond / texte | `#f6f7f9` / `#0f1b2d` | application |
| **Positif** `emerald` | | terminé, concordant, enregistré |
| **Attention** `amber` | | à revoir, décision attendue, non enregistré |
| **Erreur** `red` | | blocage, exception, contradiction, échec |

Règles : les trois couleurs de sens ne servent **jamais** à décorer ; une couleur ne porte jamais seule l'information (libellé ou symbole obligatoire) ; sur fond sélectionné, l'aide passe en `slate-600` (contraste).

## 3. Typographie (Geist)
| Rôle | Taille / graisse |
|---|---|
| Titre d'accueil (cockpit) | 20 / 600, `navy-900` |
| Titre de page | 16 / 600, `navy-900` |
| Titre de section ou de panneau | 14 / 600 (12 / 600 dans une surface) |
| Texte courant | 14 / 400 |
| Tableaux, formulaires, boutons | 13 |
| Aide, métadonnées | 12 |
| Chiffres | `tabular` ; montants alignés à droite |

## 4. Dimensions et espacements
- Échelle : 4 · 8 · 12 · 16 · 24 px. Entre blocs d'une page : 8 à 12 px.
- Contrôles : **32 px** (champ, bouton), **28 px** (petit bouton), 24 px (segment interne).
- Rayons : **4 px** (contrôles, pastilles), **6 px** (panneaux). Cercles réservés aux numéros d'étape et indicateurs d'état.
- Barre supérieure ≈ 44 px (plus bandeau de démonstration) ; menu 256 px ; panneau de détail 336 à 480 px.

## 5. Icônes
Bibliothèque unique : **lucide-react**, 14–16 px, trait par défaut, toujours accompagnées d'un libellé ou d'un nom accessible. Symboles de grille (✓ ! ⊘ NA ·) réservés à la feuille de test, toujours avec libellé accessible et légende.

## 6. Navigation : quatre niveaux, quatre styles
| Niveau | Rôle | Style |
|---|---|---|
| 1 | Espace mission et 7 étapes | menu latéral marine |
| 2 | Moments d'une étape (Préparer, Évaluer…) | contrôle **segmenté** plein (`segClass`) |
| 3 | Outils / sections | **onglets soulignés** (`tabClass`) |
| 4 | Vues internes à un outil | segmenté **léger** (`SubTabs`) |
Au-delà de 7 destinations : rail vertical groupé (`Rail`). Jamais deux rangées du même style.

## 7. Tableaux
En-tête fond clair, texte 12 px semi-gras, bordure basse ; lignes séparées par un filet ; densité 6 px ; survol discret ; ligne active `navy-50` ; montants à droite ; en-tête et colonne de référence fixes quand le tableau défile (`TableShell`). Les styles de base s'appliquent à **tout** tableau de l'application (couche `base`, donc précisables par écran).

## 8. Formulaires
Libellé visible au-dessus (`FormRow`), obligatoire marqué `*`, aide dessous, erreur près du champ, valeur absente dite (« Inconnu »). Essentiel d'abord, compléments repliés. Création en tiroir ; modification simple en panneau ancré ; travail complexe en page.

## 9. Panneaux
- `DockedPanel` : détail à côté d'une liste (en-tête marine clair, « Fermer (Échap) »).
- `Drawer` : création, modal.
- `ProvenancePanel` : provenance transversale, redimensionnable, lecture seule.
- `Surface` / `Panel` : la seule « boîte » (filet, en-tête de 32 px).

## 10. États
`Pill` / `Badge` / `StatusChip` (même forme), `Notice` (information, attention, erreur), `ErrorBox` / `ErrorState`, `Loading`, `EmptyState` (pourquoi c'est vide + geste suivant), `SaveIndicator`. Interaction : survol discret, focus visible marine 2 px, désactivé à 45 %.

## 11. Modèles de pages (étapes IV à VII)
Mises en page à emplacements, **sans donnée ni règle métier**. Ordre commun : barre d'outils → chiffres descriptifs → surface de travail.
| Modèle | Usage futur |
|---|---|
| `GridTemplate` | tableaux comptables volumineux, feuilles de travail, registres de suivi |
| `ReconciliationTemplate` | rapprochements : deux sources côte à côte, écarts dessous |
| `AnalysisTemplate` | analyses et visualisations : graphique **toujours** accompagné du tableau des valeurs |
| `EditorTemplate` | rédaction : plan · texte (≈ 68 caractères) · sources et preuves |
| `ReportTemplate` | rapports : états explicites, aperçu fidèle, versions |
| `WorkspaceLayout` (`ds`) | liste · fiche · contexte (constats) |
| `KeyFigures` | bande de chiffres (remplace les mosaïques de cartes) |

## 12. Limites connues de l'harmonisation
Les écrans non refondus (planification détaillée, documents, imports, revue analytique, SoD/autorisations/IT hors tableau de bord) **héritent** des fondations (couleurs, contrôles, tableaux, cartes) mais gardent leur composition d'origine. Voir `FINPILOT_UX_BACKLOG_APRES_ETAPE_VII.md`.
