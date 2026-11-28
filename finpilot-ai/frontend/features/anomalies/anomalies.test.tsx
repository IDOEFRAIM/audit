import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnomaliesView } from "./anomalies-view";

vi.mock("@/lib/org-context", () => ({
  useOrg: () => ({ active: { id: "o1", name: "Dossier" }, orgs: [], isLoading: false, error: null }),
  isDemo: () => false,
}));

const A = (id: string, severity: string, kind: string, account: string, description: string) => ({
  id, batch_id: "b1", kind, severity, description, rule: "r", observed: { account }, source_rows: [1, 2], status: "open",
});
const LIST = [
  A("a1", "low", "weekend_entry", "601000", "Écriture datée un dimanche."),
  A("a2", "high", "unbalanced_entry", "625000", "L'écriture ERR1 n'est pas équilibrée (écart 20 000)."),
];

function stub(calls: { key: string; body: unknown }[]) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url);
    const key = `${init?.method ?? "GET"} ${u.pathname.replace(/^\/api/, "")}`;
    calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (key === "GET /organizations/o1/anomalies") return new Response(JSON.stringify(LIST), { status: 200 });
    if (key.startsWith("PATCH /organizations/o1/anomalies/")) return new Response(JSON.stringify({ ...LIST[1], status: "reviewed" }), { status: 200 });
    if (key.endsWith("/lines")) return new Response(JSON.stringify([{ source_row: 30, debit: "1200000.0000", credit: "0.0000" }]), { status: 200 });
    return new Response(JSON.stringify({ error: { message: `non simulé : ${key}` } }), { status: 500 });
  }));
}
const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AnomaliesView /></QueryClientProvider>);
afterEach(() => vi.unstubAllGlobals());

describe("Anomalies", () => {
  it("tableau compact : gravité, type, compte et détail, actions ; les plus graves en premier", async () => {
    stub([]);
    show();
    const table = await screen.findByRole("table");
    const heads = within(table).getAllByRole("columnheader").map((h) => h.textContent);
    expect(heads).toEqual(["Gravité", "Type d'anomalie", "Compte & détail", "Actions"]);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Élevée"); // tri par gravité décroissante malgré l'ordre du serveur
    expect(rows[0]).toHaveTextContent("625000");
    expect(screen.getByRole("alert")).toHaveTextContent("1 anomalie(s) de gravité élevée");
    // la mention « pas une fraude » est dans l'icône (i), plus dans un bandeau
    expect(screen.getByRole("tooltip")).toHaveTextContent("n'est pas une irrégularité ni une fraude");
  });

  it("actions rapides sur la ligne et détail dans un tiroir", async () => {
    const calls: { key: string; body: unknown }[] = [];
    stub(calls);
    show();
    const table = await screen.findByRole("table");
    const first = within(table).getAllByRole("row")[1];
    await userEvent.click(within(first).getByRole("button", { name: "Examiner" }));
    await waitFor(() => expect(calls.some((c) => c.key === "PATCH /organizations/o1/anomalies/a2")).toBe(true));
    expect(calls.find((c) => c.key.startsWith("PATCH"))!.body).toEqual({ status: "reviewed" });
    await userEvent.click(within(first).getByRole("button", { name: /Détail et lignes sources/ }));
    const dlg = await screen.findByRole("dialog");
    expect(await within(dlg).findByText("1 200 000")).toBeInTheDocument(); // montant formaté, pas 4 décimales
  });
});
