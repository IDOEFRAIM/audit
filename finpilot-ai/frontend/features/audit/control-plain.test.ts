import { describe, expect, it } from "vitest";
import { plain } from "./control-common";

describe("textes du serveur : aucune référence interne visible", () => {
  it("retire « LOT x », y compris avec une espace insécable", () => {
    expect(plain("Les statuts restent « non évalué » en LOT A.")).toBe("Les statuts restent « non évalué » à ce stade.");
    expect(plain("Reporté au LOT C")).toBe("Reporté à ce stade");
    expect(plain("Le lot de factures est complet")).toBe("Le lot de factures est complet"); // le mot métier « lot » reste
  });
});
