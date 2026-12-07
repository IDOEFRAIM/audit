import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProvLink, ProvenanceProvider } from "./provenance";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));
vi.mock("@/lib/org-context", () => ({ useOrg: () => ({ active: { id: "o1", name: "Dossier" } }) }));
vi.mock("@/lib/mission-context", () => ({ useMission: () => ({ base: "/organizations/o1/audits/a1", author: "A. Auditeur", current: { id: "a1", status: "open" } }) }));

const EV = { id: "e1", title: "Rapprochement bancaire", source_type: "bank", evidence_date: null, source_person: "DAF", collector: "Auditeur", document_id: null, document_name: null, document_version: null, page_ref: null, limits: null, description: null, status: "documented", links: [{ kind: "observation", id: "ob1" }] };
const DATA: Record<string, unknown> = {
  "knowledge/evidence": [EV],
  "control/controls": [{ id: "c1", title: "Triple rapprochement", version: 2, review_state: "draft", review_state_label: "Brouillon", risk_ids: ["r1"], objective_ids: [], evidence_ids: ["e1"], history: [] }],
  "control/objectives": [], "plan/risks": { risks: [{ id: "r1", title: "Paiement non réceptionné", inherent_level: "high", objective_ids: [] }] },
  "knowledge/procedures": { procedures: [] }, "knowledge/observations": [{ id: "ob1", title: "Facture sans bon", comparison: "divergence", evidence_ids: ["e1"] }], "knowledge/interviews": [], "control/lotf/findings": [], "control/lotc/tests": [],
  "control/lotg/evidence-history": [{ evidence_id: "e1", title: "Rapprochement bancaire", versions: [{ seq: 1, label: "Version initiale", detected_at: "2026-12-01T10:00:00" }, { seq: 2, label: "Contenu modifié", detected_at: "2026-12-05T09:00:00" }] }],
  "control/lotg/evidence-alerts": { problems: [{ holder_kind: "assessment", holder_id: "as1", holder_label: "Appréciation de conception", evidence_id: "e1", evidence: "Rapprochement bancaire", state: "modified", state_label: "Preuve modifiée", pinned_seq: 1, pin_basis: "cited" }] },
  "control/lotg/evidence-reviews": [],
};
function Harness() {
  return <ProvenanceProvider><ProvLink kind="evidence" id="e1">Voir la preuve</ProvLink><ProvLink kind="evidence" id="gone">Preuve disparue</ProvLink><input aria-label="Saisie en cours" /></ProvenanceProvider>;
}
const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Harness /></QueryClientProvider>);

beforeEach(() => {
  api.mockReset();
  api.mockImplementation((p: string) => {
    const key = Object.keys(DATA).find((k) => p.includes(k.split("?")[0]) && p.endsWith(k.split("?")[0]) );
    if (p.includes("evidence-differences")) return Promise.resolve({ alert: true, differences: [], impacted: {} });
    return Promise.resolve(key ? DATA[key] : {});
  });
});

describe("panneau de provenance", () => {
  it("s'ouvre sans interrompre la saisie, affiche l'alerte et les informations inconnues, sans rien écrire", async () => {
    show();
    await userEvent.type(screen.getByLabelText("Saisie en cours"), "brouillon");
    await userEvent.click(await screen.findByRole("button", { name: "Rapprochement bancaire" }));
    const panel = await screen.findByTestId("provenance-panel");
    expect(await within(panel).findByRole("heading", { name: "Rapprochement bancaire" })).toBeInTheDocument();
    expect(screen.getByLabelText("Saisie en cours")).toHaveValue("brouillon");
    expect(within(panel).getByText("Alerte : preuve modifiée ou indisponible")).toBeInTheDocument();
    const alerts = await within(panel).findByTestId("prov-alerts");
    expect(alerts).toHaveTextContent(/n'acquitte jamais une alerte/);
    expect(within(panel).getAllByText("Inconnu").length).toBeGreaterThan(0); // date, limites… : jamais inventés
    expect(within(panel).getByText(/v2 — Contenu modifié/)).toBeInTheDocument();
    await waitFor(() => expect(within(alerts).getByRole("button", { name: "Enregistrer le réexamen" })).toBeInTheDocument());
    // consulter ne modifie rien : aucune requête d'écriture
    expect(api.mock.calls.some((c) => c[2] && (c[2] as { method?: string; json?: unknown }).json !== undefined)).toBe(false);
  });

  it("navigation entre objets liés, retour au contexte précédent, Échap ferme", async () => {
    show();
    await userEvent.click(await screen.findByRole("button", { name: "Rapprochement bancaire" }));
    const panel = await screen.findByTestId("provenance-panel");
    await userEvent.click(await within(panel).findByRole("button", { name: "Triple rapprochement" }));
    expect(await within(panel).findByRole("heading", { name: "Triple rapprochement" })).toBeInTheDocument();
    await userEvent.click(within(panel).getByRole("button", { name: "Paiement non réceptionné" }));
    expect(await within(panel).findByRole("heading", { name: "Paiement non réceptionné" })).toBeInTheDocument();
    await userEvent.click(within(panel).getByRole("button", { name: "← Retour" }));
    expect(await within(panel).findByRole("heading", { name: "Triple rapprochement" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByTestId("provenance-panel")).not.toBeInTheDocument();
  });

  it("une preuve disparue est dite introuvable, sans rien inventer", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: "Preuve disparue" }));
    const panel = await screen.findByTestId("provenance-panel");
    expect(await within(panel).findByText(/n'est plus dans le dossier/)).toBeInTheDocument();
  });
});
