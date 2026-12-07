import { describe, expect, it } from "vitest";
import { buildTodos } from "./mission-cockpit";
import type { Step } from "./steps";

const step = (n: number, state: Step["state"], detail = "à faire"): Step => ({ n, label: `Étape ${n}`, href: `/e${n}`, state, detail, partial: false });
const base = { blockers: [] as string[], kn: {}, qci: null, ic: null, steps: null as Step[] | null, findingsHigh: 0 };

describe("cockpit de mission : actions à faire déterministes", () => {
  it("l'ordre suit la gravité : blocages, contradictions, alertes de preuve, décisions, puis reprise", () => {
    const todos = buildTodos({
      blockers: ["Triple rapprochement : sans conclusion"],
      kn: { counts: { contradictions_open: 2, open_items: 3 } },
      qci: { counts: { source_changed: 1, needs_review: 2 } },
      ic: { candidates: { by_state: { candidate: 8 } } },
      steps: [step(1, "done"), step(2, "in_progress", "0/7 sections"), step(3, "not_started")],
      findingsHigh: 1,
    });
    expect(todos.map((t) => t.key)).toEqual(["b0", "contra", "qalert", "cand", "items", "high", "next"]);
    expect(todos[0]).toMatchObject({ tone: "error", href: "/audit/synthese" });
    expect(todos[2].label).toContain("3 réponse(s)"); // 1 source modifiée + 2 à revoir, additionnées
    expect(todos.at(-1)?.label).toBe("Reprendre : 2. Étape 2");
  });

  it("même état du dossier, même liste (aucune estimation, aucun score)", () => {
    const a = { ...base, kn: { counts: { open_items: 2 } }, steps: [step(1, "done"), step(2, "not_started")] };
    expect(buildTodos(a)).toEqual(buildTodos({ ...a }));
    expect(JSON.stringify(buildTodos(a)).toLowerCase()).not.toContain("score");
  });

  it("dossier à jour : rien n'est inventé", () => {
    expect(buildTodos({ ...base, steps: [step(1, "done"), step(2, "done")] })).toEqual([]);
  });

  it("plus de trois blocages : seuls les trois premiers sont listés, sans masquer les autres alertes", () => {
    const todos = buildTodos({ ...base, blockers: ["a", "b", "c", "d"], kn: { counts: { contradictions_open: 1 } } });
    expect(todos.filter((t) => t.tone === "error")).toHaveLength(4); // 3 blocages + 1 contradiction
  });
});
