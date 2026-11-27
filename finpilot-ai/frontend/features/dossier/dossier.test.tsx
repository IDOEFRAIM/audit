import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { OrgProvider } from "@/lib/org-context";
import { dossierSchema, type Dossier, type Run } from "@/lib/schemas";
import { AnalysisList } from "./analysis-list";
import { DossierOverview } from "./dossier-overview";
import { DossierView } from "./dossier-view";

const ORG = {
  id: "o1",
  name: "Dossier ACME 2024",
  company_name: "ACME SARL",
  status: "active",
  chart_of_accounts: "SYSCOHADA",
  default_currency: "XOF",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: null,
};

const version = (n: number, current: boolean, periods: string[]) => ({
  id: `v${n}`.padEnd(32, "0"),
  number: n,
  fingerprint: `f${n}`.padEnd(64, "a"),
  rules_version: "2026.1",
  chart_of_accounts: "SYSCOHADA",
  parent_version_id: n > 1 ? `v${n - 1}`.padEnd(32, "0") : null,
  action: n === 1 ? "initial" : "import",
  change: {},
  batches: [],
  periods,
  currencies: ["XOF"],
  created_at: "2026-02-01T10:00:00Z",
  is_current: current,
  reproducible: true,
  missing_data: [],
});

const run = (over: Partial<Run> = {}): Run => ({
  id: "r1".padEnd(32, "0"),
  kind: "investigation",
  title: "Charges 2024-01 → 2024-02",
  params: {},
  created_at: "2026-02-02T10:00:00Z",
  engine_version: "2026.1",
  previous_run_id: null,
  conversation_id: null,
  data_version: { id: "v1".padEnd(32, "0"), number: 1, fingerprint: "f1" },
  status: "current",
  reason: "Calculée sur la version actuelle des données.",
  current_version: { id: "v2".padEnd(32, "0"), number: 2, fingerprint: "f2" },
  changed_imports: [],
  ...over,
});

const dossier = (over: Partial<Dossier> = {}): Dossier => ({
  organization: ORG,
  current_version: version(2, true, ["2024-01", "2024-02"]),
  periods: ["2024-01", "2024-02"],
  currencies: ["XOF"],
  imports: [
    {
      id: "b1", kind: "journal", status: "committed", original_name: "janvier.csv", created_at: "2026-02-01T10:00:00Z",
      committed_at: "2026-02-01T10:00:00Z", mode: "add", periods: ["2024-01"], row_count: 10, replaces_batch_id: null,
      superseded_by_batch_id: null, change_note: null, sha256: "abcdef0123456789",
    },
  ],
  versions: [version(2, true, ["2024-01", "2024-02"]), version(1, false, ["2024-01"])],
  runs: [],
  status_counts: {},
  needs_refresh: false,
  ...over,
});

describe("DossierOverview", () => {
  it("état dossier vide : invite à importer, aucune version affichée", () => {
    render(<DossierOverview dossier={dossier({ current_version: null, periods: [], imports: [], versions: [] })} onShowVersionDiff={() => {}} />);
    expect(screen.getByText(/Ce dossier est vide/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /premier import/i })).toHaveAttribute("href", "/imports");
    expect(screen.queryByTestId("current-version")).not.toBeInTheDocument();
  });

  it("état dossier actif : entreprise, périodes, version actuelle, imports et historique", async () => {
    const onDiff = vi.fn();
    render(<DossierOverview dossier={dossier()} onShowVersionDiff={onDiff} />);
    expect(screen.getByText("ACME SARL")).toBeInTheDocument();
    expect(screen.getByTestId("periods")).toHaveTextContent("2024-01, 2024-02");
    expect(screen.getByTestId("current-version")).toHaveTextContent("Version actuelle V2");
    expect(screen.getByText("janvier.csv")).toBeInTheDocument();
    const history = screen.getByRole("list", { name: "Historique des versions" });
    expect(within(history).getAllByRole("listitem")).toHaveLength(2);
    await userEvent.click(within(screen.getByTestId("version-1")).getByRole("button", { name: /Comparer/ }));
    expect(onDiff).toHaveBeenCalledWith("v1".padEnd(32, "0"));
    expect(within(screen.getByTestId("version-2")).queryByRole("button")).not.toBeInTheDocument(); // version courante
  });

  it("dossier archivé : signalé en lecture seule", () => {
    render(<DossierOverview dossier={dossier({ organization: { ...ORG, status: "archived" } })} onShowVersionDiff={() => {}} />);
    expect(screen.getByText(/Dossier archivé/)).toBeInTheDocument();
  });
});

describe("AnalysisList", () => {
  it("analyse à jour : badge « À jour », aucune action de recalcul", () => {
    render(<AnalysisList runs={[run({ data_version: { id: "x", number: 2, fingerprint: "f2" } })]} recomputingId={null} onRecompute={() => {}} onShowDiff={() => {}} />);
    expect(screen.getByText("À jour")).toBeInTheDocument();
    expect(screen.getByText("Données V2")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Relancer/ })).not.toBeInTheDocument();
  });

  it("analyse obsolète : version d'origine, version disponible, motif et actions", async () => {
    const onRecompute = vi.fn();
    const onDiff = vi.fn();
    const r = run({ status: "obsolete", reason: "Des imports couvrant les périodes analysées (2024-01) ont changé." });
    render(<AnalysisList runs={[r]} recomputingId={null} onRecompute={onRecompute} onShowDiff={onDiff} />);
    expect(screen.getByText("Obsolète")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent(
      "Cette analyse a été produite avec les données V1. Une version V2 est maintenant disponible.",
    );
    expect(screen.getByRole("note")).toHaveTextContent("Des imports couvrant les périodes analysées");
    await userEvent.click(screen.getByRole("button", { name: "Voir les changements" }));
    await userEvent.click(screen.getByRole("button", { name: "Relancer l'analyse" }));
    expect(onDiff).toHaveBeenCalledWith(r);
    expect(onRecompute).toHaveBeenCalledWith(r);
  });

  it("partiellement impactée et non reproductible sont distinguées", () => {
    render(
      <AnalysisList
        runs={[run({ id: "a".padEnd(32, "0"), status: "partially_impacted" }), run({ id: "b".padEnd(32, "0"), status: "non_reproducible" })]}
        recomputingId={null}
        onRecompute={() => {}}
        onShowDiff={() => {}}
      />,
    );
    expect(screen.getByText("Partiellement impactée")).toBeInTheDocument();
    expect(screen.getByText("Non reproductible")).toBeInTheDocument();
  });

  it("recalcul en cours : bouton désactivé avec libellé explicite", () => {
    const r = run({ status: "obsolete" });
    render(<AnalysisList runs={[r]} recomputingId={r.id} onRecompute={() => {}} onShowDiff={() => {}} />);
    const btn = screen.getByRole("button", { name: "Recalcul en cours…" });
    expect(btn).toBeDisabled();
  });

  it("aucune analyse : état vide", () => {
    render(<AnalysisList runs={[]} recomputingId={null} onRecompute={() => {}} onShowDiff={() => {}} />);
    expect(screen.getByText(/Aucune analyse enregistrée/)).toBeInTheDocument();
  });
});

// ---------- conteneur avec API simulée (aucun serveur, aucun LLM) ----------

function wrap(ui: ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <OrgProvider>{ui}</OrgProvider>
    </QueryClientProvider>,
  );
}

function mockApi(handlers: Record<string, () => { status?: number; body: unknown }>) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = new URL(url).pathname.replace(/^\/api/, "");
      const key = `${init?.method ?? "GET"} ${path}`;
      calls.push(key);
      const h = handlers[key];
      if (!h) return new Response(JSON.stringify({ error: { message: `non simulé : ${key}` } }), { status: 500 });
      const { status = 200, body } = h();
      return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    }),
  );
  return calls;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("DossierView (conteneur)", () => {
  it("erreur de chargement : message compréhensible, pas de crash", async () => {
    mockApi({
      "GET /organizations": () => ({ body: [ORG] }),
      "GET /organizations/o1/dossier": () => ({ status: 500, body: { error: { message: "Base de données indisponible" } } }),
    });
    wrap(<DossierView />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Base de données indisponible");
  });

  it("analyse obsolète : bandeau, puis recalcul qui met le dossier à jour", async () => {
    let recomputed = false;
    const stale = run({ status: "obsolete", reason: "Des imports couvrant les périodes analysées (2024-01) ont changé." });
    const fresh = run({
      id: "r2".padEnd(32, "0"), data_version: { id: "x", number: 2, fingerprint: "f2" }, previous_run_id: stale.id,
    });
    const calls = mockApi({
      "GET /organizations": () => ({ body: [ORG] }),
      "GET /organizations/o1/dossier": () =>
        recomputed
          ? { body: dossier({ runs: [fresh, { ...stale, status: "obsolete" }], status_counts: { current: 1, obsolete: 1 }, needs_refresh: true }) }
          : { body: dossier({ runs: [stale], status_counts: { obsolete: 1 }, needs_refresh: true }) },
      [`POST /organizations/o1/runs/${stale.id}/recompute`]: () => {
        recomputed = true;
        return { body: fresh };
      },
    });
    wrap(<DossierView />);
    expect(await screen.findByText(/1 analyse ne reflète plus la version actuelle/)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Relancer l'analyse" }));
    await waitFor(() => expect(calls.filter((c) => c.includes("/recompute"))).toHaveLength(1));
    // après recalcul : la nouvelle analyse est « À jour », l'ancienne reste visible et obsolète (historique conservé)
    expect(await screen.findByText("À jour")).toBeInTheDocument();
    expect(screen.getAllByText("Obsolète")).toHaveLength(1);
  });

  it("les données du contrat API sont validées (schéma Zod)", () => {
    expect(() => dossierSchema.parse(dossier())).not.toThrow();
    expect(() => dossierSchema.parse({ ...dossier(), runs: [{ ...run(), status: "inconnu" }] })).toThrow();
  });
});
