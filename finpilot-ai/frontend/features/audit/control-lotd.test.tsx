import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthTab, LotDRisk, SodTab } from "./control-lotd";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));

const B = "/organizations/o1/audits/a1";
const LIB = { version: "sod-0.1", note: "Règles PROPOSÉES par FinPilot", rules: [{ key: "SOD-02", title: "Exécution et autorisation", nature_a_label: "Exécution", nature_b_label: "Autorisation", description: "d", adopted: false }, { key: "SOD-01", title: "Initiation et autorisation", nature_a_label: "Initiation", nature_b_label: "Autorisation", description: "d", adopted: true, adopted_state: "inactive", adopted_id: "r1" }] };
const CANDS = [{ id: "c1", subject: "Alice Diallo", rule_key: "SOD-02", rule_version: 1, scope_label: "Même processus", overlap: { state: "unknown" }, state_label: "À examiner", stale: {} }];
const DETAIL = { id: "c1", subject: "Alice Diallo", rule_key: "SOD-02", explanation: "Alice cumule exécution et autorisation.", missing: ["Dates de début / de fin"], limits: "Un cumul calculé n'est pas nécessairement un cumul exercé.", compensating: [] };
const RES = { state: "multi_required", state_label: "Autorisation multiple requise", rule: { key: "AUT-03", version: 1 }, mode_label: "Validation conjointe", expected: [{ authority: "Directeur général", persons: [{ name: "Gaëlle Ba" }], delegates: [] }], missing: [], ambiguities: [], flags: [], steps: ["Règle retenue : AUT-03 v1"] };

function route(path: string, opts?: { method?: string; json?: unknown }): unknown {
  if (path.includes("sod/library")) return LIB;
  if (path.includes("sod/candidates/c1")) return DETAIL;
  if (path.includes("sod/candidates")) return CANDS;
  if (path.includes("sod/dashboard") || path.includes("auth/dashboard")) return { rules: { active: 1 }, reading_note: "Avancement documentaire : aucun score global." };
  if (path.includes("sod/matrix")) return { rows: [{ key: "p1", label: "Alice Diallo", cells: { execution: [{ activities: ["Saisie"], bases: ["declared"] }] }, candidates: [] }], note: "Une cellule vide est « non renseignée »" };
  if (path.includes("auth/resolve")) return RES;
  if (path.includes("knowledge/actors")) return { actors: [{ id: "ac1", name: "Responsable achats" }, { id: "ac2", name: "Directeur général" }] };
  if (path.includes("auth/rules") && opts?.method !== "POST") return [{ id: "a1", key: "AUT-01", operation: "Commande", status_label: "Structurée", authorities: [{ name: "Responsable achats" }], mode_label: "Validation simple", interval: "sans limite inférieure ; ≤ 2000000 XOF", errors: [], ambiguities: [], stale: [] }];
  if (path.includes("auth/source-rules")) return [{ procedure_id: "pr1", rule_index: 0, procedure: "Procédure d'achats", text: "jusqu'à deux millions", to_structure: true }];
  if (path.includes("auth/rule-checks")) return { contradictions: [], gaps: [{ note: "x" }], overlaps: [] };
  if (path.includes("risk-proposals")) return [{ id: "p1", risk_title: "Règlement non réceptionné", prior_level: "not_assessed", proposed_level: "moderate", status: "proposed" }];
  return opts?.method === "POST" ? { ok: true } : [];
}

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  api.mockReset();
  api.mockImplementation((path: string, _schema: unknown, opts?: { method?: string; json?: unknown }) => Promise.resolve(route(path, opts)));
});

describe("LOT D — séparation des tâches", () => {
  it("présente la bibliothèque comme proposée et n'applique rien sans décision", async () => {
    wrap(<SodTab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Règles d'incompatibilité" }));
    expect(await screen.findByText(/Règles PROPOSÉES/)).toBeTruthy();
    expect(screen.getByText("proposée, non appliquée")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Adopter" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotd/sod/rules/adopt`, expect.anything(), expect.objectContaining({ method: "POST" })));
  });

  it("affiche la matrice avec « non renseigné » et sans absence certaine", async () => {
    wrap(<SodTab base={B} canWrite={false} who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Matrice des responsabilités" }));
    expect((await screen.findAllByText("non renseigné")).length).toBeGreaterThan(0);
    expect(screen.getByText(/non renseignée/)).toBeTruthy();
  });

  it("ouvre la fiche d'un candidat et envoie une décision motivée", async () => {
    wrap(<SodTab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Candidats détectés" }));
    await userEvent.click(await screen.findByText("Alice Diallo"));
    expect(await screen.findByText(/n'est pas nécessairement un cumul exercé/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Décision motivée"), "Décision motivée de l'auditeur pour ce test.");
    await userEvent.click(screen.getByRole("button", { name: "Cumul écarté" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotd/sod/candidates/c1/decide`, expect.anything(), expect.objectContaining({ method: "POST", json: expect.objectContaining({ state: "dismissed" }) })));
  });
});

describe("LOT D — autorisations", () => {
  it("liste les règles et propose la structuration assistée sans seuil inventé", async () => {
    wrap(<AuthTab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Règles structurées" }));
    expect(await screen.findByText(/Aucun seuil générique/)).toBeTruthy();
    expect(await screen.findByText(/jusqu'à deux millions/)).toBeTruthy();
    expect(screen.getByText(/n'impliquent pas l'absence d'autorisation requise/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Structurer (brouillon)" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotd/auth/rules`, expect.anything(), expect.objectContaining({ method: "POST" })));
  });

  it("structure les seuils par saisie de l'auditeur (Decimal, devise, bornes) sans rien déduire du texte", async () => {
    wrap(<AuthTab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Règles structurées" }));
    await userEvent.click(await screen.findByRole("button", { name: "Modifier / structurer" }));
    await userEvent.type(screen.getByLabelText("Montant maximal"), "2000000");
    await userEvent.type(screen.getByLabelText("Devise"), "xof");
    await userEvent.selectOptions(screen.getByLabelText("Autorité 1"), "ac1");
    await userEvent.type(screen.getByLabelText("Justification de la modification"), "Seuil saisi après lecture du manuel");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotd/auth/rules/a1`, expect.anything(), expect.objectContaining({ method: "PATCH", json: expect.objectContaining({ max_amount: "2000000", currency: "XOF", authorities: [{ actor_id: "ac1", order: 1 }] }) })));
  });

  it("résout une autorité et explique le chemin", async () => {
    wrap(<AuthTab base={B} canWrite={false} who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Résolution des autorités" }));
    await userEvent.type(screen.getByLabelText("operation"), "Commande d'achat");
    await userEvent.type(screen.getByLabelText("amount"), "5000001");
    await userEvent.click(screen.getByRole("button", { name: "Résoudre" }));
    expect(await screen.findByText("Autorisation multiple requise")).toBeTruthy();
    expect(screen.getByText(/Règle retenue : AUT-03 v1/)).toBeTruthy();
  });
});

describe("LOT D — risque", () => {
  it("n'applique jamais une proposition silencieusement : décision puis application explicites", async () => {
    wrap(<LotDRisk base={B} canWrite who="Auditeur" />);
    expect(await screen.findByText(/ne modifie silencieusement/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Accepter" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotd/risk-proposals/p1/decide`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ decision: "accept", retained_level: "moderate" }) })));
    await userEvent.click(screen.getByRole("button", { name: "Appliquer via la planification" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotd/risk-proposals/p1/apply`, expect.anything(), expect.anything()));
  });

  it("expose le formulaire de décision sur le caractère provisoire et les 11 exports", async () => {
    wrap(<LotDRisk base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Caractère provisoire et risque partagé" }));
    expect(await screen.findByText(/Jamais déduit de l'existence d'un contrôle/)).toBeTruthy();
    expect(screen.getByTestId("lotd-exports").querySelectorAll("a").length).toBe(22);
  });
});
