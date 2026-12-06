import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useFilter } from "./understanding-common";

describe("filtres de listes (entretiens, observations, procédures, risques, systèmes)", () => {
  it("combine texte, cycle et statut sans perdre d'élément quand aucun filtre n'est actif", () => {
    const { result } = renderHook(() => useFilter());
    expect(result.current.active).toBe(false);
    expect(result.current.match("Réception des matières", "inventory", "held")).toBe(true);
    act(() => result.current.setText("réception"));
    expect(result.current.match("Réception des matières", "inventory", "held")).toBe(true);
    expect(result.current.match("Inventaire", "inventory", "held")).toBe(false);
    act(() => result.current.setCycle("purchases"));
    expect(result.current.match("Réception des matières", "inventory", "held")).toBe(false);
    act(() => { result.current.setCycle("inventory"); result.current.setStatus("planned"); });
    expect(result.current.match("Réception des matières", "inventory", "held")).toBe(false);
    expect(result.current.match("Réception des matières", "inventory", "planned")).toBe(true);
    expect(result.current.active).toBe(true);
  });
});
