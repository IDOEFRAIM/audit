import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ClassificationCard } from "./classification-card";

const CATS = {
  equity: { label: "Capitaux propres", side: "liability", help: "Capital, réserves…" },
  stocks: { label: "Stocks", side: "asset", help: "Stocks nets" },
  treasury_assets: { label: "Trésorerie-actif", side: "asset", help: "Banques, caisses" },
};
const state = (classification: Record<string, unknown> | null, missing = ["equity", "stocks", "treasury_assets"]) => ({
  classification, declared_at: classification ? "2026-02-01T10:00:00Z" : null, missing, categories: CATS,
  fingerprint: classification ? "abc" : null, disclaimer: "Classification déclarée par l'utilisateur.",
});

type Call = { key: string; body: unknown };
function mockApi(handlers: Record<string, (b: unknown) => { status?: number; body: unknown }>) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${new URL(url).pathname.replace(/^\/api/, "")}`;
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ key, body });
    const h = handlers[key];
    if (!h) return new Response(JSON.stringify({ error: { message: `non simulé : ${key}` } }), { status: 500 });
    const { status = 200, body: out } = h(body);
    return new Response(JSON.stringify(out), { status, headers: { "Content-Type": "application/json" } });
  }));
  return calls;
}
const show = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={qc}><ClassificationCard orgId="o1" /></QueryClientProvider>);
};
const GET = "GET /organizations/o1/classification";
const PUT = "PUT /organizations/o1/classification";
afterEach(() => vi.unstubAllGlobals());

describe("ClassificationCard", () => {
  it("aucune classification : rien n'est pré-rempli, déclaration impossible sans auteur", async () => {
    mockApi({ [GET]: () => ({ body: state(null) }) });
    show();
    expect(await screen.findByText("Aucune classification déclarée")).toBeInTheDocument();
    expect(screen.getByLabelText(/Capitaux propres/)).toHaveValue("");
    const btn = screen.getByRole("button", { name: "Déclarer cette classification" });
    expect(btn).toBeDisabled();
    await userEvent.type(screen.getByLabelText(/Déclarée par/), "A. Comptable");
    expect(btn).toBeEnabled();
  });

  it("enregistrement : catégorie vide = non envoyée ; « Aucun compte » = liste vide ; préfixes séparés", async () => {
    const calls = mockApi({ [GET]: () => ({ body: state(null) }), [PUT]: () => ({ body: state({ equity: ["10", "11"], stocks: [], confirmed_by: "A. Comptable" }, ["treasury_assets"]) }) });
    show();
    await userEvent.type(await screen.findByLabelText(/Capitaux propres/), "10, 11");
    await userEvent.click(screen.getAllByLabelText("Aucun compte")[1]);          // stocks
    await userEvent.type(screen.getByLabelText(/Déclarée par/), "A. Comptable");
    await userEvent.click(screen.getByRole("button", { name: "Déclarer cette classification" }));
    await waitFor(() => expect(calls.some((c) => c.key === PUT)).toBe(true));
    const sent = calls.find((c) => c.key === PUT)!.body as Record<string, unknown>;
    expect(sent).toEqual({ confirmed_by: "A. Comptable", equity: ["10", "11"], stocks: [] });   // treasury_assets absente
    expect("treasury_assets" in sent).toBe(false);
  });

  it("proposition de travail : remplit seulement les champs vides, n'enregistre rien", async () => {
    const calls = mockApi({
      [GET]: () => ({ body: state(null) }),
      "GET /organizations/o1/classification/suggestion": () => ({ body: { note: "n", categories: { stocks: ["3"], treasury_assets: ["52", "53"] } } }),
    });
    show();
    await userEvent.type(await screen.findByLabelText(/Trésorerie-actif/), "52");
    await userEvent.click(screen.getByRole("button", { name: "Reprendre la proposition de travail" }));
    await waitFor(() => expect(screen.getByLabelText(/Stocks/)).toHaveValue("3"));
    expect(screen.getByLabelText(/Trésorerie-actif/)).toHaveValue("52");           // saisie de l'utilisateur conservée
    expect(calls.some((c) => c.key === PUT)).toBe(false);
  });

  it("chevauchement refusé par le serveur : message explicite affiché", async () => {
    mockApi({
      [GET]: () => ({ body: state(null) }),
      [PUT]: () => ({ status: 422, body: { error: { message: "Un compte ne peut appartenir qu'à une catégorie : 105 (Stocks) / 10 (Capitaux propres)" } } }),
    });
    show();
    await userEvent.type(await screen.findByLabelText(/Déclarée par/), "A");
    await userEvent.click(screen.getByRole("button", { name: "Déclarer cette classification" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Un compte ne peut appartenir qu'à une catégorie");
  });

  it("classification existante : catégories déclarées affichées, retrait possible", async () => {
    const calls = mockApi({
      [GET]: () => ({ body: state({ equity: ["10"], stocks: [], confirmed_by: "A" }, ["treasury_assets"]) }),
      "DELETE /organizations/o1/classification": () => ({ body: state(null) }),
    });
    show();
    expect(await screen.findByText("2/3 catégories déclarées")).toBeInTheDocument();
    expect(screen.getByLabelText(/Capitaux propres/)).toHaveValue("10");
    expect(screen.getAllByLabelText("Aucun compte")[1]).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Retirer la classification" }));
    await waitFor(() => expect(calls.some((c) => c.key === "DELETE /organizations/o1/classification")).toBe(true));
  });
});
