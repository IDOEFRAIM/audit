import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { diagnosticSchema, type Diagnostic } from "@/lib/schemas";
import { DiagnosticResult } from "./diagnostic-view";

const dim = (key: string, label: string, status: Diagnostic["dimensions"][number]["status"], basis: string[] = ["Règle appliquée."]) => ({
  key, label, status,
  status_label: { favorable: "Favorable selon les indicateurs disponibles", watch: "À surveiller", degradation: "Dégradation observée", insufficient: "Données insuffisantes", not_evaluated: "Non évalué" }[status],
  status_basis: basis, missing: status === "not_evaluated" ? [`${label} : prérequis manquants.`] : [],
  certainty: { level: status === "not_evaluated" ? ("insufficient" as const) : ("moderate" as const), justification: ["Mapping non validé."] },
});

const diag = (over: Partial<Diagnostic> = {}): Diagnostic => ({
  scope: { periods: ["2024-01", "2024-02"], rupture_threshold_pct: "30" },
  status: "completed", impossible_reason: null, currency: "XOF", mapping_disclaimer: "Mapping simplifié.",
  global_statement: "Diagnostic PARTIEL : dimensions évaluées — Activité, Rentabilité. Aucun diagnostic global n'est établi.",
  comparability: { granularity: "monthly", periods: ["2024-01", "2024-02"], gaps: [], equivalent_periods_available: false, notes: ["Aucune période équivalente de l'année précédente (N/N-1) dans la sélection."] },
  readings: [
    { period: "2024-01", state: "ok", line_count: 8, revenue: "1000.0000", expenses: "600.0000", result: "400.0000", notes: [] },
    { period: "2024-02", state: "no_movement", line_count: 2, revenue: "0.0000", expenses: "0.0000", result: "0.0000", notes: [] },
  ],
  facts: [], steps: [{
    id: "S1", kind: "sequential", period_a: "2024-01", period_b: "2024-02", consecutive: true,
    measures: [
      { name: "revenue", label: "Produits (classe 7)", value_a: "1000.0000", value_b: "1200.0000", delta: "200.0000", pct: "20.0000", status: "defined", adverse: false, notable: false },
      { name: "result", label: "Résultat (classes 6 et 7)", value_a: "400.0000", value_b: "200.0000", delta: "-200.0000", pct: null, status: "period_without_movement", adverse: null, notable: false, reason: "Produits ou charges sans mouvement : non interprétable." },
    ],
    components: [], components_reconciled: null,
    contributions: [{ account_code: "601000", account_label: "Achats", amount_a: "-400.0000", amount_b: "-700.0000", delta: "-300.0000", share_of_change_pct: "150.0000", scope: "both" }],
    reconciliation: { total_change: "-200.0000", sum_of_contributions: "-200.0000", residual: "0.0000", reconciled: true },
    rubriques: [], revenue_up_result_down: true,
  }],
  dimensions: [
    dim("activity", "Activité", "favorable"), dim("profitability", "Rentabilité", "degradation", ["Dernière variation défavorable."]),
    dim("quality", "Qualité des données", "watch"), dim("liquidity", "Liquidité", "not_evaluated"), dim("treasury", "Trésorerie", "not_evaluated"),
  ],
  findings: [{ id: "D1", dimension: "profitability", kind: "vigilance", severity: "attention", text: "Les produits augmentent alors que le résultat diminue. Cause non établie." }],
  hypotheses: [], missing_information: [{ id: "M1", text: "Aucun budget fourni." }], suggested_checks: [],
  not_computable: [{ code: "ebitda", label: "Excédent brut d'exploitation (EBE)", reason: "Rubriques non validées.", prerequisite: "Mapping validé." }],
  thresholds: { rupture_threshold_pct: "30" }, data_basis: [], generated_at: "2026-02-01T10:00:00Z",
  data_version: { id: "v1", number: 3, fingerprint: "f" }, run_id: "r1".padEnd(32, "0"), ...over,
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
const show = (d: Diagnostic) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={qc}><DiagnosticResult d={d} orgId="o1" /></QueryClientProvider>);
};
const NOTES = `/organizations/o1/runs/${"r1".padEnd(32, "0")}/notes`;
afterEach(() => vi.unstubAllGlobals());

describe("DiagnosticResult", () => {
  it("diagnostic partiel : déclaration globale, dimensions évaluées et non évaluées, aucun score", async () => {
    mockApi({ [`GET ${NOTES}`]: () => ({ body: [] }) });
    show(diag());
    expect(screen.getByTestId("global-statement")).toHaveTextContent("Diagnostic PARTIEL");
    expect(screen.getByText("Données V3")).toBeInTheDocument();
    for (const [key, label] of [["activity", "Favorable selon les indicateurs disponibles"], ["profitability", "Dégradation observée"], ["quality", "À surveiller"]] as const) {
      expect(within(screen.getByTestId(`dim-${key}`)).getByText(label)).toBeInTheDocument();
    }
    const non = screen.getByRole("list", { name: "Dimensions non évaluées" });
    expect(within(non).getAllByText("Non évalué")).toHaveLength(2);
    expect(screen.getByText(/Excédent brut d'exploitation/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/score|saine|insolvable/i);
  });

  it("période sans mouvement : « Données insuffisantes », jamais 0 ; variation non interprétable expliquée", async () => {
    mockApi({ [`GET ${NOTES}`]: () => ({ body: [] }) });
    show(diag());
    const row = screen.getByText("2024-02", { selector: "td" }).closest("tr")!;
    expect(within(row).getAllByText("Données insuffisantes")).toHaveLength(3);
    expect(within(row).getByText("Sans mouvement (≠ zéro)")).toBeInTheDocument();
    expect(screen.getByText(/non interprétable/)).toBeInTheDocument();
  });

  it("pas de comparaison : badges de vigilance, réconciliation, lien vers l'investigation pré-remplie", async () => {
    mockApi({ [`GET ${NOTES}`]: () => ({ body: [] }) });
    show(diag());
    const step = screen.getByTestId("step-S1");
    expect(within(step).getByText("Produits ↑, résultat ↓")).toBeInTheDocument();
    expect(within(step).getByText("Contributions réconciliées")).toBeInTheDocument();
    expect(within(step).getByRole("link", { name: /Investiguer ce pas/ })).toHaveAttribute(
      "href", "/investigations?aggregate=result&a=2024-01&b=2024-02",
    );
  });

  it("diagnostic impossible : message explicite, aucune valeur", () => {
    show(diag({ status: "impossible", impossible_reason: "Période(s) absente(s) : 2024-05. Une période absente n'est pas une période à zéro.", run_id: null }));
    expect(screen.getByRole("alert")).toHaveTextContent("Une période absente n'est pas une période à zéro");
    expect(screen.queryByTestId("global-statement")).not.toBeInTheDocument();
  });

  it("observations : enregistrées avec l'analyse, sans modifier le résultat", async () => {
    const calls = mockApi({
      [`GET ${NOTES}`]: () => ({ body: [] }),
      [`POST ${NOTES}`]: () => ({ status: 201, body: { id: "n1", run_id: "r1", data_version_id: "v", text: "À confirmer", created_at: "2026-02-02T10:00:00Z" } }),
    });
    show(diag());
    const btn = await screen.findByRole("button", { name: "Enregistrer l'observation" });
    expect(btn).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Nouvelle observation"), "À confirmer");
    await userEvent.click(btn);
    await waitFor(() => expect(calls.some((c) => c.key === `POST ${NOTES}`)).toBe(true));
    expect(calls.find((c) => c.key === `POST ${NOTES}`)!.body).toEqual({ text: "À confirmer" });
  });

  it("le contrat API est validé (schéma Zod)", () => {
    expect(() => diagnosticSchema.parse(diag())).not.toThrow();
    expect(() => diagnosticSchema.parse({ ...diag(), dimensions: [{ ...diag().dimensions[0], status: "sain" }] })).toThrow();
  });
});

describe("DiagnosticResult — bilan", () => {
  const balance = {
    status: "declared" as const, classification: { confirmed_by: "A. Comptable" }, classification_fingerprint: "abc123",
    missing_categories: [],
    funds: [] as NonNullable<Diagnostic["balance"]>["funds"],
    periods: [
      {
        period: "2024-12", usable: true, reasons: [], identity_gap: "0.0000", unclassified: [], sign_warnings: [], assumptions: [],
        indicators: [
          { code: "frng", dimension: "structure", label: "Fonds de roulement net global (FRNG)", value: "1500000.0000", unit: "XOF", formula: "CP + DLT − Immo", status: "computed" as const },
          { code: "cash_ratio", dimension: "liquidity", label: "Liquidité immédiate", value: null, unit: "ratio", formula: "TA / PC", status: "insufficient_data" as const, reason: "Catégories non renseignées : Trésorerie-actif" },
          { code: "treasury_identity", dimension: "treasury", label: "Écart", value: "0.0000", unit: "XOF", formula: "", status: "computed" as const },
        ],
      },
      { period: "2023-12", usable: false, reasons: ["Balance de clôture déséquilibrée : calcul de bilan non fiable."], indicators: [], identity_gap: null, unclassified: [], sign_warnings: [], assumptions: [] },
    ],
    notes: [],
  };

  it("indicateurs de bilan : valeur, motif si non calculé, rapprochement, période inutilisable, auteur de la classification", async () => {
    mockApi({ [`GET ${NOTES}`]: () => ({ body: [] }) });
    show(diag({ balance, dimensions: [dim("liquidity", "Liquidité", "watch"), dim("treasury", "Trésorerie", "favorable"), dim("solvency", "Solvabilité", "not_evaluated")] }));
    const sec = screen.getByTestId("balance-section");
    expect(sec).toHaveTextContent("déclarée par A. Comptable");
    expect(sec).toHaveTextContent("non validée par un professionnel");
    const p24 = within(sec).getByTestId("balance-2024-12");
    expect(within(p24).getByText("FRNG − BFR = trésorerie nette vérifié")).toBeInTheDocument();
    expect(within(p24).getByText(/1 500 000/)).toBeInTheDocument();
    expect(within(p24).getByText("Données insuffisantes")).toBeInTheDocument();
    expect(within(p24).getByText(/Catégories non renseignées/)).toBeInTheDocument();
    expect(within(p24).queryByText("Écart")).not.toBeInTheDocument();        // la ligne de contrôle n'est pas listée comme indicateur
    expect(within(sec.querySelector('[data-testid="balance-2023-12"]') as HTMLElement).getByText("Inutilisable")).toBeInTheDocument();
    // la liquidité et la trésorerie sont maintenant des dimensions évaluées ; la solvabilité reste non évaluée
    expect(within(screen.getByTestId("dim-liquidity")).getByText("À surveiller")).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Dimensions non évaluées" })).getAllByText("Non évalué")).toHaveLength(1);
  });

  it("emplois et ressources : lignes, totaux réconciliés, limite d'interprétation ; sans total quand non réconcilié", async () => {
    mockApi({ [`GET ${NOTES}`]: () => ({ body: [] }) });
    const flow = (over: Record<string, unknown>) => ({
      period_a: "2023-12", period_b: "2024-12", consecutive: false,
      lines: [
        { key: "treasury_assets", label: "Trésorerie-actif", group: "g", value_a: "1700000.0000", value_b: "900000.0000", delta: "-800000.0000", kind: "resource" as const, amount: "800000.0000" },
        { key: "equity", label: "Capitaux propres", group: "g", value_a: "5000000.0000", value_b: "4000000.0000", delta: "-1000000.0000", kind: "use" as const, amount: "1000000.0000" },
      ],
      total_uses: "1300000.0000", total_resources: "1300000.0000", reconciled: true, shares_a: null, shares_b: { equity: "40.0000" },
      notes: [], limits: "Lecture descriptive des variations de bilan : elle ne dit pas pourquoi les postes ont varié.", ...over,
    });
    show(diag({ balance: { ...balance, funds: [flow({})] }, dimensions: [dim("solvency", "Solvabilité", "not_evaluated")] }));
    const card = screen.getByTestId("funds-2023-12-2024-12");
    expect(card).toHaveTextContent("Emplois et ressources : 2023-12 → 2024-12");
    expect(within(card).getByText("Emploi")).toBeInTheDocument();
    expect(within(card).getByText("Ressource")).toBeInTheDocument();
    expect(within(card).getByText("Réconcilié")).toBeInTheDocument();
    expect(card).toHaveTextContent("ne dit pas pourquoi");
  });

  it("emplois et ressources non réconciliables : aucun total affiché", async () => {
    mockApi({ [`GET ${NOTES}`]: () => ({ body: [] }) });
    show(diag({
      balance: { ...balance, funds: [{ period_a: "2023-12", period_b: "2024-12", consecutive: false, lines: [], total_uses: null, total_resources: null, reconciled: null, shares_a: null, shares_b: null, notes: ["Catégories non renseignées : Stocks ; totaux non calculés."], limits: "x" }] },
      dimensions: [dim("solvency", "Solvabilité", "not_evaluated")],
    }));
    const card = screen.getByTestId("funds-2023-12-2024-12");
    expect(card).toHaveTextContent("Totaux non calculés");
    expect(within(card).queryByText("Réconcilié")).not.toBeInTheDocument();
  });
});
