import { describe, expect, it } from "vitest";
import { buildQueue } from "./review-queue";

const empty = { dash: {}, alerts: {}, reserves: {}, tests: [], findings: [], reports: [], g3: {}, kn: {}, review: {}, qci: {}, ic: {} };

describe("travaux à revoir : lecture des états existants", () => {
  it("dossier sans alerte : liste vide, rien d'inventé", () => {
    expect(buildQueue(empty)).toEqual([]);
  });
  it("chaque nature vient d'un état réel et pointe vers le travail ; l'ordre place les blocages en premier", () => {
    const q = buildQueue({
      ...empty,
      dash: { blockers: ["Triple rapprochement : sans conclusion"] },
      alerts: { problems: [{ holder_id: "h1", evidence_id: "e1", evidence: "Rapprochement", state_label: "Preuve modifiée", holder_label: "Appréciation" }] },
      tests: [{ id: "t1", title: "Test A", work_state: "submitted", stale: {} }, { id: "t2", title: "Test B", work_state: "to_fix", stale: { stale: true, reasons: ["Contrôle modifié"] } }],
      findings: [{ id: "f1", ref: "F-001", title: "Paiement sans bon", review_state: "in_review", freshness: { state: "ok" } }],
      g3: { cycles: { states: { purchases: "to_fix", sales: "draft" }, to_review_in_plan: ["closing"] } },
      review: { needs_review: true }, kn: { counts: { contradictions_open: 1 } }, qci: { counts: { source_changed: 2 } }, ic: { candidates: { by_state: { candidate: 3 } } },
    });
    expect(q[0]).toMatchObject({ cat: "blocking", route: "/audit/synthese" });
    const cats = q.map((i) => i.cat);
    expect(cats).toEqual([...cats].sort((a, b) => ["blocking", "evidence", "fix", "submitted", "stale", "contradiction", "decision", "cycle"].indexOf(a) - ["blocking", "evidence", "fix", "submitted", "stale", "contradiction", "decision", "cycle"].indexOf(b)));
    expect(q.find((i) => i.key === "tst1")).toBeTruthy();
    expect(q.some((i) => i.cat === "fix" && i.label.includes("Cycle Achats"))).toBe(true);
    expect(q.some((i) => i.cat === "cycle" && i.route === "/audit/planification")).toBe(true); // cycle ni inclus ni exclu : décision en planification
    expect(q.find((i) => i.key === "kr")?.tab).toEqual({ scope: "knowledge-tab", value: "review" });
    expect(q.every((i) => !!i.route)).toBe(true);
  });
  it("même état, même liste", () => {
    const d = { ...empty, tests: [{ id: "t1", title: "A", work_state: "submitted", stale: {} }] };
    expect(buildQueue(d)).toEqual(buildQueue({ ...d }));
  });
});
