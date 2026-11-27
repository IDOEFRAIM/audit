import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuditView } from "./audit-view";

vi.mock("@/lib/org-context", () => ({
  useOrg: () => ({ active: { id: "o1", name: "Dossier" }, orgs: [], isLoading: false, error: null }),
  isDemo: () => false,
}));

const B = "/organizations/o1/audits/a1";
const ENG = {
  id: "a1", title: "Mission test", date_from: "2024-01-01", date_to: "2024-01-31", currency: "XOF", materiality: "1000000.0000",
  materiality_basis: "Fixé par l'auditeur", created_by: "A. Auditeur", status: "open", closed_by: null, closed_at: null,
  created_at: "2026-02-01T10:00:00Z", disclaimer: "x", performance_materiality: null, trivial_threshold: null, conclusion: null, planned: false,
};
const WP = {
  id: "w1", kind: "test", code: "above_materiality", title: "Éléments clés au-dessus du seuil", created_by: "A", created_at: "2026-02-01T10:00:00Z",
  data_version_id: "v1", stale: false, conclusion: null, reviews: [],
  result: { status: "completed", exceptions_count: 1, population: 14, limits: "Test de dépistage : une exception est un point à examiner, pas une irrégularité.",
    exceptions: [{ source_row: 2, entry_id: "P001", entry_date: "2024-01-10", account_code: "601000", debit: "1000000.0000", credit: "0.0000", detail: "Montant ≥ seuil" }] },
};
const DASH = (blockers: string[]) => ({
  procedures: { total: 2, done: 1, not_applicable: 0, reviewed: 0 }, workpapers: { total: 1, concluded: 0 },
  misstatements: { net_effect_result: "-1200.0000", gross_effect_result: "1200.0000", exceeds_materiality: false, reading: "Sous le seuil." },
  findings: { total: 1, high: 1 }, blockers, thresholds: { overall: "1000000.0000", performance: null, trivial: null, working: "1000000.0000" },
});
const PLANNING = {
  benchmarks: {
    revenue: { label: "Produits (classe 7 du mapping) de la période", value: "250000.0000", source: "journal", practice: "0,5 % à 1 %" },
    total_assets: { label: "Total de l'actif", value: null, reason: "Classification du bilan non déclarée.", practice: "1 % à 2 %" },
    manual: { label: "Montant saisi par l'auditeur", value: null, reason: null, practice: "—" },
  },
  plan: null, cycles: [{ key: "sales", label: "Ventes – clients", prefixes: ["41", "70"] }], cycles_note: "Regroupement de travail.",
  balance_periods: [], balance_period_n: null, balance_period_n1: null, practice_note: "Repères non normatifs.", assertions: {},
};

const PHASES = [
  ["Planification", "not_started", "Seuils non planifiés"], ["Prise de connaissance", "in_progress", "1/7 sections rédigées"],
  ["Évaluation du contrôle interne", "not_started", "0 contrôle(s), 0 apprécié(s) en conception"], ["Tests d'audit", "in_progress", "1/2 procédures terminées"],
  ["Analyse des constats", "in_progress", "0 anomalie(s), 1 point(s) d'audit"], ["Rapport d'audit", "not_started", "Mission ouverte"],
  ["Suivi des recommandations", "not_started", "0/1 point(s) suivi(s)"],
].map(([label, state, detail], i) => ({ number: i + 1, label, hint: "", state, detail }));
const KNOWLEDGE = {
  sections: [{ key: "activity", label: "Activité de l'entité", hint: "h", text: "Négoce.", by: "A. Auditeur", at: "2026-02-01T10:00:00Z" },
    { key: "systems", label: "Systèmes et processus comptables", hint: "h", text: "", by: null, at: null }],
  note: "Rédigé par l'auditeur.",
};
const FOLLOWUP = {
  items: [{ finding_id: "f1", title: "Séparation des tâches", risk: "high", recommendation: "Séparer les rôles.", management_response: null,
    status: "planned", owner: "DAF", due_date: "2020-01-31", overdue: true,
    history: [{ id: "u1", status: "planned", owner: "DAF", note: null, due_date: "2020-01-31", by: "A", at: "2026-02-01T10:00:00Z" }] }],
  labels: { planned: "Action planifiée", implemented: "Mise en œuvre" },
  summary: { findings: 1, followed: 1, implemented: 0, overdue: 1 }, note: "Journal en ajout seul.",
};

type Call = { key: string; body: unknown };
function mock(calls: Call[], extra: Record<string, unknown> = {}) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${new URL(url).pathname.replace(/^\/api/, "")}${new URL(url).search}`;
    calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const out: Record<string, unknown> = {
      "GET /organizations/o1/audits": [ENG], "GET /audit/tests": [], [`GET ${B}/workpapers`]: [WP],
      [`GET ${B}/dashboard`]: DASH(["Procédure « X » : en cours"]), [`GET ${B}/planning`]: PLANNING,
      [`POST ${B}/workpapers/w1/reviews`]: { id: "r1", item_ref: null, status: "explained", text: "t", reviewer: "R", data_version_id: "v1", created_at: "2026-02-01T10:00:00Z" },
      [`PUT ${B}/planning`]: PLANNING,
      [`GET ${B}/misstatements`]: { items: [], summary: { net_effect_result: "0", gross_effect_result: "0", exceeds_materiality: false, reading: "r", undecided: 0, below_trivial: 0 } },
      [`POST ${B}/misstatements`]: { id: "m1" },
      [`GET ${B}/phases`]: PHASES, [`GET ${B}/knowledge`]: KNOWLEDGE, [`GET ${B}/followup`]: FOLLOWUP,
      ...extra,
    };
    if (!(key in out)) return new Response(JSON.stringify({ error: { message: `non simulé : ${key}` } }), { status: 500 });
    return new Response(JSON.stringify(out[key]), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
}
const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><AuditView /></QueryClientProvider>);
const openMission = async () => userEvent.click(await screen.findByRole("button", { name: "Mission test" }));
const openTab = async (name: string) => userEvent.click(await screen.findByRole("tab", { name }));
afterEach(() => vi.unstubAllGlobals());

describe("AuditView", () => {
  it("avertissement, liste des missions, création impossible sans seuil ni justification", async () => {
    mock([]);
    show();
    expect(await screen.findByText(/Aucune assurance ni conformité réglementaire/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Créer la mission" })).toBeDisabled();
    expect(await screen.findByText("Mission test")).toBeInTheDocument();
  });

  it("synthèse : points bloquants affichés et clôture impossible tant qu'il en reste", async () => {
    mock([]);
    show();
    await openMission();
    const list = await screen.findByRole("list", { name: "Points bloquants" });
    expect(within(list).getByText(/Procédure « X »/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Conclusion de l'auditeur/), "Conclusion rédigée par l'auditeur.");
    await userEvent.type(screen.getByLabelText("Clôturée par"), "B. Associé");
    expect(screen.getByRole("button", { name: "Clôturer la mission" })).toBeDisabled();
    expect(screen.getByText("Sous le seuil de signification")).toBeInTheDocument();
  });

  it("travaux : exceptions visibles, limite affichée, conclusion nominative requise", async () => {
    const calls: Call[] = [];
    mock(calls);
    show();
    await openMission();
    await openTab("Travaux et échantillons");
    expect(await screen.findByText("Sans conclusion")).toBeInTheDocument();
    expect(screen.getByText(/pas une irrégularité/)).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Enregistrer la conclusion" });
    expect(save).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Commentaire"), "Pièces vues");
    expect(save).toBeDisabled(); // relecteur obligatoire
    await userEvent.type(screen.getByLabelText("Relecteur"), "R. Relecteur");
    await userEvent.click(save);
    await waitFor(() => expect(calls.some((c) => c.key.endsWith("/reviews"))).toBe(true));
    expect(calls.find((c) => c.key.endsWith("/reviews"))!.body).toMatchObject({ status: "explained", reviewer: "R. Relecteur", item_ref: null });
  });

  it("planification : repère indisponible signalé (jamais zéro), seuils envoyés avec justification", async () => {
    const calls: Call[] = [];
    mock(calls);
    show();
    await openMission();
    await openTab("Planification");
    const ta = await screen.findByTestId("bm-total_assets");
    expect(ta).toHaveTextContent("Indisponible");
    expect(ta).toHaveTextContent("Classification du bilan non déclarée");
    const btn = screen.getByRole("button", { name: "Calculer et enregistrer les seuils" });
    expect(btn).toBeDisabled(); // justification et décideur obligatoires
    await userEvent.type(screen.getByLabelText(/Justification du choix/), "Repère produits retenu (fictif).");
    await userEvent.type(screen.getByLabelText("Décidé par"), "A. Auditeur");
    await userEvent.click(btn);
    await waitFor(() => expect(calls.some((c) => c.key === `PUT ${B}/planning`)).toBe(true));
    expect(calls.find((c) => c.key === `PUT ${B}/planning`)!.body).toMatchObject({
      materiality: { benchmark: "revenue", pct: "1", performance_pct: "75", trivial_pct: "5", decided_by: "A. Auditeur" },
    });
  });

  it("anomalies : l'écriture de correction est envoyée ligne à ligne (les effets sont calculés par le serveur)", async () => {
    const calls: Call[] = [];
    mock(calls);
    show();
    await openMission();
    await openTab("Anomalies");
    await userEvent.type(await screen.findByLabelText("Description"), "Facture non provisionnée");
    await userEvent.type(screen.getByLabelText("Compte 1"), "601000");
    await userEvent.type(screen.getByLabelText("Montant 1"), "1200");
    await userEvent.type(screen.getByLabelText("Compte 2"), "401000");
    await userEvent.type(screen.getByLabelText("Montant 2"), "1200");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer l'anomalie" }));
    await waitFor(() => expect(calls.some((c) => c.key === `POST ${B}/misstatements`)).toBe(true));
    expect(calls.find((c) => c.key === `POST ${B}/misstatements`)!.body).toMatchObject({
      kind: "factual", created_by: "A. Auditeur",
      lines: [{ account: "601000", debit: "1200" }, { account: "401000", credit: "1200" }],
    });
  });

  it("démarche en 7 étapes : l'avancement est affiché et chaque étape ouvre son onglet", async () => {
    mock([]);
    show();
    await openMission();
    const strip = await screen.findByRole("list", { name: "Démarche d'audit" });
    expect(within(strip).getAllByRole("listitem")).toHaveLength(7);
    expect(within(strip).getByText("1/7 sections rédigées")).toBeInTheDocument();
    await userEvent.click(within(strip).getByRole("button", { name: /Prise de connaissance/ }));
    expect(await screen.findByLabelText("Activité de l'entité")).toHaveValue("Négoce.");
    expect(screen.getByText(/Rédigé par A. Auditeur/)).toBeInTheDocument();
  });

  it("suivi : point en retard signalé, entrée envoyée avec le nom de l'intervenant", async () => {
    const calls: Call[] = [];
    mock(calls);
    show();
    await openMission();
    await openTab("Suivi des recommandations");
    expect(await screen.findByText("En retard")).toBeInTheDocument();
    expect(screen.getByTestId("followup-summary")).toHaveTextContent("en retard : 1");
    await userEvent.selectOptions(screen.getByLabelText("Statut du suivi"), "implemented");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter au suivi" }));
    await waitFor(() => expect(calls.some((c) => c.key === `POST ${B}/findings/f1/followup`)).toBe(true));
    expect(calls.find((c) => c.key === `POST ${B}/findings/f1/followup`)!.body).toMatchObject({ status: "implemented", by: "A. Auditeur" });
  });
});
