import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { ProcessWorkbench } from "./process-flow";

const calls: { path: string; method?: string; body?: unknown }[] = [];
vi.mock("@/lib/api", () => ({
  API_BASE: "",
  api: vi.fn(async (path: string, _schema: unknown, init?: { method?: string; json?: unknown }) => {
    calls.push({ path, method: init?.method, body: init?.json });
    if (path.endsWith("/actors")) return { actors: [{ id: "A1", name: "Magasinier" }, { id: "A2", name: "DAF" }] };
    if (path.endsWith("/risks/register")) return { risks: [{ id: "R1", title: "Risque 1" }] };
    if (path.endsWith("/systems")) return { systems: [{ id: "S1", name: "ERP" }] };
    if (path.endsWith("/procedures")) return { procedures: [] };
    return init?.method === "PUT" ? { ok: true } : [];
  }),
}));

const p = {
  id: "P1", title: "Cycle achats", version: 1, status: "draft",
  lanes: [{ id: "l1", label: "Magasin", actor_id: "A1" }],
  nodes: [
    { id: "a", label: "Réception", kind: "activity", status: "observed", lane_id: "l1", actor_id: "A1", category: "custody", controls: ["Contrôle quantitatif"], evidence_ids: ["E1"], source_refs: [], system_ids: [], x: 30, y: 40 },
    { id: "b", label: "Facture", kind: "activity", status: "declared", lane_id: null, actor_id: null, category: "recording", controls: [], evidence_ids: [], source_refs: [], system_ids: [], x: 240, y: 40 },
  ],
  edges: [{ id: "e1", source: "a", target: "b", label: null }, { id: "bad", source: "b", target: "gone", label: "oui" }],
  checks: [{ severity: "warning", code: "no_known_owner", message: "Activité « Facture » sans responsable connu" }],
};

function renderIt(status = "draft") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ProcessWorkbench base="/org/1/audits/2" p={{ ...p, status }} canWrite who="Auditeur" />
    </QueryClientProvider>,
  );
}

beforeAll(() => {
  // jsdom ne mesure pas les éléments : l'éditeur React Flow requiert ces API
  class RO { observe() {} unobserve() {} disconnect() {} }
  vi.stubGlobal("ResizeObserver", RO);
  vi.stubGlobal("DOMMatrixReadOnly", class { m22 = 1; constructor() {} });
  Object.defineProperty(HTMLElement.prototype, "offsetHeight", { configurable: true, value: 400 });
  Object.defineProperty(HTMLElement.prototype, "offsetWidth", { configurable: true, value: 800 });
  (globalThis as unknown as { crypto: { randomUUID: () => string } }).crypto ??= { randomUUID: () => "00000000-0000-4000-8000-000000000000" };
});
beforeEach(() => { calls.length = 0; });

describe("éditeur de cartographie (composant)", () => {
  it("affiche le diagramme, les commandes de navigation, la mini-carte et la table synchronisée", async () => {
    const { container } = renderIt();
    expect(container.querySelector(".react-flow")).toBeInTheDocument();
    expect(container.querySelector(".react-flow__minimap")).toBeInTheDocument(); // mini-carte
    expect(screen.getByRole("button", { name: /zoom in/i })).toBeInTheDocument(); // navigation : zoom
    expect(screen.getByRole("button", { name: /zoom out/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /fit view/i })).toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Vue tabulaire synchronisée" });
    expect(table).toHaveTextContent("Réception");
    await waitFor(() => expect(table).toHaveTextContent("Magasinier")); // acteurs chargés de façon asynchrone
    expect(table).toHaveTextContent("Contrôle quantitatif");
  });
  it("ajoute un nœud : la table est synchronisée, l'enregistrement devient possible, aucune écriture avant", async () => {
    renderIt();
    const save = screen.getByRole("button", { name: "Enregistrer la cartographie" });
    expect(save).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "+ Décision" }));
    expect(screen.getAllByRole("row").length).toBe(4); // en-tête + 2 activités + la décision
    expect(screen.getByText("Modifications non enregistrées")).toBeInTheDocument();
    expect(save).toBeEnabled();
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });
  it("signale un lien invalide, le supprime, puis envoie un modèle complet conservant sources et responsabilités", async () => {
    renderIt();
    expect(screen.getByRole("alert")).toHaveTextContent("Lien invalide");
    await userEvent.click(screen.getByRole("button", { name: "Supprimer le lien invalide" }));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la cartographie" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.method === "PUT")!;
    const body = put.body as { nodes: { id: string; evidence_ids: string[]; actor_id: string | null }[]; edges: { id: string }[]; author: string };
    expect(body.author).toBe("Auditeur");
    expect(body.edges.map((e) => e.id)).toEqual(["e1"]);
    expect(body.nodes.find((n) => n.id === "a")).toMatchObject({ evidence_ids: ["E1"], actor_id: "A1" });
  });
  it("sélectionner une ligne de la table ouvre les propriétés de l'activité (synchronisation table → diagramme)", async () => {
    renderIt();
    fireEvent.click(screen.getAllByRole("row")[1]);
    expect(await screen.findByLabelText("Propriétés de l'activité")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Réception")).toBeInTheDocument();
  });
  it("cartographie validée : rappel qu'un déplacement ne change rien et qu'un contenu modifié archive la version", () => {
    renderIt("validated");
    expect(screen.getByRole("note")).toHaveTextContent("archive cette version");
  });
});
