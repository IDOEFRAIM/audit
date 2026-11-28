import { PANIERS } from "@/lib/nav";
import { type Row, s } from "./common";

/**
 * Les 5 étapes de la mission = les 5 paniers du menu. Le serveur suit 7 phases méthodologiques ; elles sont
 * regroupées ici sans rien recalculer : une étape est « faite » quand toutes ses phases le sont.
 */
export type StepState = "done" | "in_progress" | "not_started";
export type Step = { n: number; label: string; href: string; state: StepState; detail: string; parts: string[] };

// Phases du serveur couvertes par chaque panier : 1 Planification, 2 Prise de connaissance, 3 Contrôle interne,
// 4 Tests d'audit, 5 Analyse des constats, 6 Rapport, 7 Suivi. Le cadrage (panier 1) n'a pas de phase propre.
const GROUPS: number[][] = [[], [1, 2, 3], [4], [5], [6, 7]];

export function missionSteps(phases: Row[]): Step[] {
  const byNumber = new Map(phases.map((p) => [Number(p.number), p]));
  return PANIERS.map((panier, i) => {
    const group = GROUPS[i];
    const href = panier.items[0].href;
    if (group.length === 0) {
      return {
        n: panier.n, label: panier.label, href, state: "done" as const,
        detail: "Mission créée : période, devise et seuil provisoire saisis.", parts: [],
      };
    }
    const found = group.map((n) => byNumber.get(n)).filter((p): p is Row => p != null);
    const states = found.map((p) => s(p.state));
    const state: StepState =
      found.length > 0 && states.every((x) => x === "done") ? "done"
        : states.every((x) => x === "not_started") ? "not_started" : "in_progress";
    const parts = found.map((p) => `${s(p.label)} : ${s(p.detail)}`);
    const detail = found.length === 1 ? s(found[0].detail) : `${states.filter((x) => x === "done").length}/${found.length} volets faits`;
    return { n: panier.n, label: panier.label, href, state, detail, parts };
  });
}

/** Première étape à reprendre : la première qui n'est pas faite (null si tout est fait). */
export function nextStep(steps: Step[]): Step | null {
  return steps.find((x) => x.state !== "done") ?? null;
}
