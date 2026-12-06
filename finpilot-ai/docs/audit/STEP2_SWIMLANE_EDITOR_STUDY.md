# Étape II — Étude de l'éditeur de cartographie par couloirs (LOT 6.5)

## Existant évalué
- Aucune bibliothèque de graphes dans `frontend/package.json` (dépendances : React 19, Next 16, TanStack Query, recharts, zod…). `recharts` sert aux graphiques de données, pas aux diagrammes de processus.
- Le modèle de données est déjà prévu pour un éditeur : couloirs `{id,label,actor_id}`, nœuds (`activity|decision|start|end`, `x`,`y`, responsabilité, documents, contrôles, sources, risques), liens étiquetés (condition). Il est partagé par la vue graphique et la vue tabulaire (`KnProcess`).

## Options
| Option | Pour | Contre |
|---|---|---|
| A. `@xyflow/react` (React Flow) | glisser-déposer, zoom/pan, connexion à la souris, mini-carte, accessibilité clavier | nouvelle dépendance (licence MIT, maintenance externe) ; couloirs à construire (nœuds « groupe ») ; surcoût de bundle ; **installation soumise à votre accord** |
| B. SVG maison (retenu pour l'instant) | aucune dépendance ; rendu déterministe à partir du modèle ; exportable ; testable | pas de glisser-déposer ni de zoom natif ; mise en page automatique simple (colonnes par profondeur) |
| C. BPMN complet (bpmn-js) | norme | disproportionné (le brief demande un modèle simple, pas un moteur BPMN) |

## Décision et état
- **Livré (option B)** : `process-editor.tsx` — vue SVG à couloirs (début/fin, activité, décision, liens étiquetés, boucles en arc, couleur par statut Prévu/Déclaré/Observé/Validé) et édition par formulaires (ajouter/retirer des couloirs, activités, liens ; condition d'une décision). Les modifications passent par `PUT …/processes/{id}` (modèle complet, archivage de version si validé).
- **Non livré** : glisser-déposer des nœuds, zoom, déplacement libre (x/y sont stockés mais non édités à la souris), export image de la carte. Ils exigeraient l'option A.
- **Recommandation** : si le glisser-déposer est jugé nécessaire à l'usage, adopter React Flow derrière le même contrat de données (aucune migration) — **sur votre autorisation d'installer la dépendance**.
