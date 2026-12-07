import { STAGES } from "@/lib/nav";
import { type Row, s } from "./common";

/**
 * Les 7 étapes de la démarche = les 7 phases suivies par le serveur (1 Planification … 7 Suivi). Rien n'est recalculé :
 * l'état et le détail viennent du serveur.
 */
export type StepState = "done" | "in_progress" | "not_started";
export type Step = { n: number; label: string; href: string; state: StepState; detail: string; partial: boolean; basis?: string };

export function missionSteps(phases: Row[]): Step[] {
  const byNumber = new Map(phases.map((p) => [Number(p.number), p]));
  return STAGES.map((stage) => {
    const p = byNumber.get(stage.n);
    const raw = s(p?.state, "not_started");
    const state: StepState = raw === "done" ? "done" : raw === "in_progress" ? "in_progress" : "not_started";
    return { n: stage.n, label: stage.label, href: stage.items[0].href, state, detail: s(p?.detail, "Pas encore commencée"), partial: !!stage.partial };
  });
}

/** Première étape à reprendre : la première qui n'est pas faite (null si tout est fait). */
export function nextStep(steps: Step[]): Step | null {
  return steps.find((x) => x.state !== "done") ?? null;
}

/** Données réelles des étapes II et III (contrats existants, lecture seule) : elles remplacent l'indicateur du serveur fondé sur les notes libres historiques. */
export type RealWork = {
  knowledge?: { counts?: Row; review?: Row } | null;
  control?: { controls?: number; candidates?: number; qciFilled?: number; qciTotal?: number; closed?: boolean } | null;
};
const num = (v: unknown) => Number(v ?? 0);

export function withRealWork(steps: Step[], w: RealWork): Step[] {
  return steps.map((st) => {
    if (st.n === 2 && w.knowledge?.counts) {
      const c = w.knowledge.counts;
      const rv = w.knowledge.review ?? {};
      const total = num(c.interviews) + num(c.observations) + num(c.procedures) + num(c.processes) + num(c.evidence);
      const validated = rv.status === "validated" && rv.needs_review !== true;
      const detail = `${num(c.interviews)} entretien(s), ${num(c.observations)} observation(s), ${num(c.procedures)} procédure(s), ${num(c.processes)} processus, ${num(c.evidence)} preuve(s) · dossier ${validated ? "validé" : rv.needs_review === true ? "à revoir" : "non validé"}`;
      return { ...st, state: validated ? "done" : total > 0 ? "in_progress" : st.state, detail, basis: "Compté sur le dossier de prise de connaissance (entretiens, observations, procédures, processus, preuves) et son état de revue. Ce n'est pas une mesure de qualité." };
    }
    if (st.n === 3 && w.control) {
      const c = w.control;
      const started = num(c.controls) + num(c.qciFilled) + num(c.candidates) > 0;
      const detail = `${num(c.controls)} contrôle(s) consolidé(s) · questionnaire ${num(c.qciFilled)}/${num(c.qciTotal)} · ${num(c.candidates)} contrôle(s) candidat(s) à traiter`;
      return { ...st, state: c.closed ? "done" : started ? "in_progress" : st.state, detail, basis: "Compté sur les contrôles consolidés et le questionnaire. L'avancement mesure la documentation, jamais l'efficacité des contrôles." };
    }
    return st;
  });
}
