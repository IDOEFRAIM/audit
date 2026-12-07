import { describe, expect, it } from "vitest";
import { type Step, withRealWork } from "./steps";

const base = (n: number, state: Step["state"] = "not_started"): Step => ({ n, label: `Étape ${n}`, href: `/e${n}`, state, detail: "0/7 sections rédigées", partial: false });

describe("indicateurs réels des étapes II et III", () => {
  it("l'étape II ne repose plus sur les notes libres historiques", () => {
    const [, s2] = withRealWork([base(1), base(2)], { knowledge: { counts: { interviews: 6, observations: 5, procedures: 4, processes: 3, evidence: 11 }, review: { status: "draft", needs_review: false } } });
    expect(s2.state).toBe("in_progress");
    expect(s2.detail).toContain("6 entretien(s)");
    expect(s2.detail).toContain("dossier non validé");
    expect(s2.detail).not.toContain("sections rédigées");
    expect(s2.basis).toMatch(/Ce n'est pas une mesure de qualité/);
  });
  it("« terminée » seulement si le dossier est validé et à jour", () => {
    const counts = { interviews: 1 };
    expect(withRealWork([base(2)], { knowledge: { counts, review: { status: "validated", needs_review: false } } })[0].state).toBe("done");
    const changed = withRealWork([base(2)], { knowledge: { counts, review: { status: "validated", needs_review: true } } })[0];
    expect(changed.state).toBe("in_progress");
    expect(changed.detail).toContain("à revoir");
  });
  it("sans travail réel, l'état du serveur est conservé ; aucun score d'efficacité", () => {
    const s = withRealWork([base(2), base(3)], { knowledge: { counts: {}, review: {} }, control: { controls: 0, candidates: 0, qciFilled: 0, qciTotal: 63 } });
    expect(s.map((x) => x.state)).toEqual(["not_started", "not_started"]);
    const s3 = withRealWork([base(3)], { control: { controls: 1, candidates: 30, qciFilled: 4, qciTotal: 63 } })[0];
    expect(s3.detail).toBe("1 contrôle(s) consolidé(s) · questionnaire 4/63 · 30 contrôle(s) candidat(s) à traiter");
    expect(s3.basis).toMatch(/jamais l'efficacité/);
  });
});
