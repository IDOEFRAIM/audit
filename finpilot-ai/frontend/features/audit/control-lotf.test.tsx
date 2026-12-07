import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LotFTab } from "./control-lotf";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));

const B = "/organizations/o1/audits/a1";
const ITEMS = [
  { source_kind: "exception", source_id: "x1", category: "exception", category_label: "Exception", label: "Exception F-004 (open)", detail: "Aucun bon de réception", state: "new", findings: [], decision: null },
  { source_kind: "population", source_id: "p1", category: "limitation", category_label: "Limitation des travaux", label: "Complétude de la population non établie", detail: null, state: "new", findings: [], decision: null },
];
const FINDING = { id: "f1", ref: "F-001", title: "Paiement sans bon de réception", qualification_label: "Faiblesse potentielle", review_label: "Brouillon", communication_label: "Non communiqué", severity_label: "Non appréciée", cause_label: "Cause inconnue",
  freshness: { label: "À jour", reasons: [] }, criterion: {}, condition: {}, links: [{ source_kind_label: "Exception", label: "Exception F-004", freshness: "ok" }], recommendations: [], communications: [] };
const REPORTS = [{ id: "r1", title: "Rapport des faiblesses", version: 1, state_label: "Brouillon", mention: "DOCUMENT NON REVU — BROUILLON" }];

function route(path: string, opts?: { method?: string; json?: unknown }): unknown {
  if (path.includes("consolidation/items")) return ITEMS;
  if (path.includes("consolidation/proposals")) return [{ proposal_id: "pp1", items: [{ label: "Exception F-004" }, { label: "Appréciation fonctionnement" }], basis: [{ basis: "contrôle" }] }];
  if (path.includes("findings/f1")) return FINDING;
  if (path.includes("findings")) return opts?.method === "POST" ? FINDING : [FINDING];
  if (path.includes("lotf/matrix")) return { by_control: [{ control_id: "c1", title: "Triple rapprochement", lotc: { design: { label: "Non évaluée" }, implementation: { label: "Non vérifiée" }, functioning: { label: "Non évalué" } }, findings: [{ ref: "F-001", qualification_label: "Faiblesse potentielle" }] }], cycle_synthesis: [{ cycle_key: "purchases", controls: 1, controls_evaluated: 0, tests: 1, exceptions: 2, potential_findings: 1, confirmed_weaknesses: 0, limitations: 1, conclusion: { label: "Non conclu" } }] };
  if (path.includes("reports/preview")) return { preview: true, state_label: "Prévisualisation (non enregistrée)", weaknesses: [], limitations: [{ label: "x" }], summary: { note: "Aucun score global." } };
  if (path.includes("lotf/reports")) return opts?.method === "POST" ? {} : REPORTS;
  return opts?.method ? { ok: true } : [];
}

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}
beforeEach(() => {
  api.mockReset();
  api.mockImplementation((path: string, _s: unknown, opts?: { method?: string; json?: unknown }) => Promise.resolve(route(path, opts)));
});

describe("LOT F — consolidation et constats", () => {
  it("présente les catégories réelles sans générer de faiblesse confirmée", async () => {
    wrap(<LotFTab base={B} canWrite={false} who="A" />);
    await userEvent.click(await screen.findByText(/À savoir/));
    expect(await screen.findByText(/ne génère aucune faiblesse confirmée/)).toBeTruthy();
    expect(screen.getAllByText("Exception").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Limitation des travaux").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/jamais appliqués automatiquement/).length).toBeGreaterThan(0);
  });

  it("crée un constat potentiel depuis un résultat avec un motif saisi par l'auditeur", async () => {
    wrap(<LotFTab base={B} canWrite who="Auditeur" />);
    await userEvent.click((await screen.findAllByRole("button", { name: "Créer un constat potentiel" }))[0]);
    await userEvent.type(await screen.findByLabelText("Motif"), "Exception retenue comme point de départ du constat.");
    await userEvent.click(screen.getByRole("button", { name: "Valider cette décision" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotf/findings`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ from_sources: [expect.objectContaining({ source_kind: "exception", source_id: "x1" })] }) })));
  });

  it("classe un élément comme limitation avec une décision conservée", async () => {
    wrap(<LotFTab base={B} canWrite who="Auditeur" />);
    await userEvent.click((await screen.findAllByRole("button", { name: /Autres décisions/ }))[1]);
    await userEvent.click(await screen.findByRole("menuitem", { name: /Classer en limitation/ }));
    await userEvent.type(await screen.findByLabelText("Motif"), "Population non vérifiée : limitation des travaux.");
    await userEvent.click(screen.getByRole("button", { name: "Valider cette décision" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotf/consolidation/decide`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ decision: "limitation", source_id: "p1" }) })));
  });

  it("affiche des états indépendants dans le registre et la fiche, sans sévérité calculée", async () => {
    wrap(<LotFTab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Constats" }));
    expect(await screen.findByTestId("findings-workspace")).toBeTruthy(); // liste, fiche et contexte ensemble
    expect(await screen.findByTestId("finding-panel")).toBeTruthy();
    expect(screen.getByTestId("finding-context")).toHaveTextContent("Faiblesse potentielle");
    expect(screen.getAllByText("Faiblesse potentielle").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Non communiqué").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Non appréciée/).length).toBeGreaterThan(0);
    await userEvent.type(screen.getByLabelText("Justification de la sévérité"), "Fréquence et montants documentés sur l'exercice.");
    await userEvent.click(screen.getByRole("button", { name: "Apprécier la sévérité" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotf/findings/f1/severity`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ level: "moderate" }) })));
  });

  it("confirme une faiblesse seulement par action explicite de l'auditeur avec sa justification", async () => {
    wrap(<LotFTab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Constats" }));
    await screen.findByTestId("finding-panel");
    await userEvent.click(await screen.findByRole("button", { name: "Confirmer la faiblesse" }));
    await userEvent.type(await screen.findByLabelText("Justification professionnelle"), "Exceptions établies et reliées à des preuves ; critère issu de la procédure.");
    await userEvent.click(screen.getByRole("button", { name: "Valider cette décision" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotf/findings/f1/qualify`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ qualification: "confirmed" }) })));
  });
});

describe("LOT F — matrice et rapports", () => {
  it("projette la matrice avec les constats et une synthèse par cycle sans score", async () => {
    wrap(<LotFTab base={B} canWrite={false} who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Matrice et synthèses" }));
    expect(await screen.findByText(/aucune copie de conclusions/)).toBeTruthy();
    expect(screen.getByText(/F-001 \(Faiblesse potentielle\)/)).toBeTruthy();
    expect(screen.getByText(/appréciation : Non conclu/)).toBeTruthy();
  });

  it("prévisualise sans enregistrer et signale un rapport non revu", async () => {
    wrap(<LotFTab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Rapports et exports" }));
    expect(await screen.findByText(/DOCUMENT NON REVU/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Prévisualiser" }));
    expect(await screen.findByText(/non enregistrée/)).toBeTruthy();
    expect(screen.getByTestId("lotf-exports").querySelectorAll("a").length).toBe(22);
  });
});
