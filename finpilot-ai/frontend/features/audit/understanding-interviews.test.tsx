import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Interviews } from "./understanding-interviews";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));
const B = "/organizations/o1/audits/a1";
const IV = (id: string, title: string, status: string, answers: Array<string | null>) => ({
  id, title, status, cycle_keys: ["purchases"], documents_requested: [],
  questions: answers.map((a, i) => ({ id: `q${i + 1}`, text: `Question ${i + 1} de ${title} ?`, theme_keys: ["B1"], answer: a, answered_by: a ? "Resp." : null })),
});
const DATA = [IV("iv1", "Entretien achats", "planned", [null, "Déjà répondu"]), IV("iv2", "Entretien trésorerie", "held", ["Oui", "Oui"])];
function route(path: string): unknown {
  if (path.endsWith("/interviews")) return DATA;
  if (path.endsWith("/guides") || path.endsWith("/evidence") || path.endsWith("/calendar")) return [];
  if (path.endsWith("/actors")) return { actors: [], auditors: [] };
  return {};
}
const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Interviews base={B} canWrite who="A. Auditeur" /></QueryClientProvider>);

beforeEach(() => { api.mockReset(); api.mockImplementation((p: string) => Promise.resolve(route(p))); });

describe("entretiens : espace de travail", () => {
  it("liste, questions et éditeur sont visibles ensemble ; la première question sans réponse est ouverte", async () => {
    show();
    const table = await screen.findByRole("table", { name: "Entretiens" });
    expect(within(table).getByText("1 / 2")).toBeInTheDocument();
    expect(within(table).getByText("Prévu")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Questions de l'entretien" })).toBeInTheDocument();
    expect(within(screen.getByTestId("question-editor")).getByRole("heading", { name: "Question 1 de Entretien achats ?" })).toBeInTheDocument();
  });

  it("un brouillon survit au changement de question et signale « Non enregistré » ; rien n'est envoyé avant le clic", async () => {
    show();
    const box = await screen.findByLabelText(/^Réponse de l'interlocuteur/);
    await userEvent.type(box, "Le besoin naît au magasin.");
    await userEvent.click(screen.getByRole("button", { name: /Question 2 de Entretien achats/ }));
    expect(screen.getByText("Non enregistré")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Question 1 de Entretien achats/ }));
    expect(screen.getByLabelText(/^Réponse de l'interlocuteur/)).toHaveValue("Le besoin naît au magasin.");
    expect(api.mock.calls.some((c) => c[2]?.method === "PUT")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la réponse" }));
    await waitFor(() => expect(api.mock.calls.find((c) => c[2]?.method === "PUT")?.[2]).toMatchObject({ json: { author: "A. Auditeur", answer: "Le besoin naît au magasin." } }));
  });

  it("la personne qui répond est reprise de la question précédente (pas de ressaisie)", async () => {
    show();
    await screen.findByTestId("question-editor");
    await userEvent.click(screen.getByRole("button", { name: "Entretien trésorerie" }));
    await userEvent.click(screen.getByRole("button", { name: /Question 2 de Entretien trésorerie/ }));
    expect(within(screen.getByTestId("question-editor")).getByLabelText(/^Personne ayant répondu/)).toHaveValue("Resp.");
  });

  it("« Marquer comme tenu » apparaît pour un entretien prévu seulement ; la création s'ouvre dans un panneau", async () => {
    show();
    expect(await screen.findByRole("button", { name: "Marquer comme tenu" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Entretien trésorerie" }));
    expect(screen.queryByRole("button", { name: "Marquer comme tenu" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Marquer comme revu" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Préparer un entretien" }));
    const dlg = screen.getByRole("dialog", { name: "Préparer un entretien" });
    expect(within(dlg).getByRole("button", { name: "Créer l'entretien" })).toBeDisabled(); // intitulé requis
  });
});
