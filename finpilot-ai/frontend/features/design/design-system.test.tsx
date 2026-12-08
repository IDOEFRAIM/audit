import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { DesignSystemView } from "./design-system-view";

describe("galerie du design system", () => {
  it("annonce des données d'illustration et présente les six modèles de pages", async () => {
    render(<DesignSystemView />);
    expect(screen.getByText(/aucune fonctionnalité, rien n'est enregistré/)).toBeInTheDocument();
    for (const name of ["Grand tableau / feuille", "Rapprochement", "Analyse", "Rédaction", "Rapport", "Suivi"]) {
      await userEvent.click(screen.getByRole("tab", { name }));
      expect(screen.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true");
    }
    expect(screen.getByRole("table")).toHaveTextContent("Formaliser le rapprochement");
  });
});
