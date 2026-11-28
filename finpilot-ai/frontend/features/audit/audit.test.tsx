import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MissionProvider } from "@/lib/mission-context";
import { AuditView, type AuditTab } from "./audit-view";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => "/audit" }));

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

const PROC = {
  id: "p1", cycle: "purchases", title: "Rapprocher les achats des factures", status: "in_progress", assertions: "E C", test_code: null,
  workpaper_ids: ["w1"], conclusion: null, na_reason: null, prepared_by: null, reviewed_by: null,
};
const LEAD_OK = {
  status: "completed", period_n: "2024-12", period_n1: "2023-12", threshold: "140000", checks: {}, notes: [], limits: "l", cycles_note: "c",
  cycles: [{ key: "purchases", label: "Achats – fournisseurs", significant_accounts: 1, total_n: "100", total_delta: "10",
    accounts: [{ account: "601000", label: "Achats de marchandises", n: "100", n1: "90", delta: "10", delta_pct: "11.11", of_threshold_pct: "1", journal_movement: "10", significant: true, flags: ["Variation ≥ seuil"] }] }],
};
const LEDGER = {
  status: "completed", account: "601000", count: 1, truncated: false, total_debit: "1000000.0000", total_credit: "0.0000", balance: "1000000.0000", limits: "Mouvements du journal, hors ouverture.",
  lines: [{ source_row: 2, entry_id: "P001", entry_date: "2024-01-10", journal_code: "AC", description: "Achat", debit: "1000000.0000", credit: "0.0000", balance: "1000000.0000" }],
};
const LEAD_NONE = { status: "unavailable", reason: "Aucune balance N retenue (planification).", available_periods: [] };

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
const show = (tab?: AuditTab) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MissionProvider><AuditView tab={tab} /></MissionProvider></QueryClientProvider>);
afterEach(() => { vi.unstubAllGlobals(); push.mockClear(); });

describe("AuditView", () => {
  it("avertissement, liste des missions, création impossible sans seuil ni justification", async () => {
    mock([]);
    show();
    expect(await screen.findByText(/Aucune assurance ni conformité réglementaire/)).toBeInTheDocument();
    expect(await screen.findByText("Mission test")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Nouvelle mission…" }));
    expect(screen.getByRole("button", { name: "Créer la mission" })).toBeDisabled();
  });

  it("synthèse : points bloquants affichés et clôture impossible tant qu'il en reste", async () => {
    mock([]);
    show("summary");
    const list = await screen.findByRole("list", { name: "Points bloquants" });
    expect(within(list).getByText(/Procédure « X »/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Conclusion de l'auditeur/), "Conclusion rédigée par l'auditeur.");
    await userEvent.type(screen.getByLabelText("Clôturée par"), "B. Associé");
    expect(screen.getByRole("button", { name: "Clôturer la mission" })).toBeDisabled();
    expect(screen.getByText("Sous le seuil de signification")).toBeInTheDocument();
  });

  it("travaux d'un cycle : exceptions visibles, limite affichée, conclusion nominative requise", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${B}/program`]: [PROC], [`GET ${B}/lead-schedule`]: LEAD_NONE });
    show("cycles");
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
    show("planning");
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

  it("écarts d'audit : l'écriture de correction est envoyée ligne à ligne (les effets sont calculés par le serveur)", async () => {
    const calls: Call[] = [];
    mock(calls);
    show("misstatements");
    await userEvent.type(await screen.findByLabelText("Description"), "Facture non provisionnée");
    await userEvent.type(screen.getByLabelText("Compte 1"), "601000");
    await userEvent.type(screen.getByLabelText("Montant 1"), "1200");
    await userEvent.type(screen.getByLabelText("Compte 2"), "401000");
    await userEvent.type(screen.getByLabelText("Montant 2"), "1200");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer l'écart" }));
    await waitFor(() => expect(calls.some((c) => c.key === `POST ${B}/misstatements`)).toBe(true));
    expect(calls.find((c) => c.key === `POST ${B}/misstatements`)!.body).toMatchObject({
      kind: "factual", created_by: "A. Auditeur",
      lines: [{ account: "601000", debit: "1200" }, { account: "401000", credit: "1200" }],
    });
  });

  it("accueil de la mission : 5 étapes, les mêmes que les 5 paniers, et par où commencer", async () => {
    mock([]);
    show();
    const strip = await screen.findByRole("list", { name: "Étapes de la mission" });
    const items = within(strip).getAllByRole("listitem");
    expect(items).toHaveLength(5);
    expect(items.map((i) => within(i).getByRole("button").textContent)).toEqual([
      expect.stringContaining("1. Mission & Cadrage"), expect.stringContaining("2. Planification & Risques"),
      expect.stringContaining("3. Contrôle des Cycles"), expect.stringContaining("4. Synthèse & Supervision"), expect.stringContaining("5. Rapports & Clôture"),
    ]);
    expect(items[0]).toHaveTextContent("Faite"); // le cadrage : mission créée
    expect(items[1]).toHaveTextContent("0/3 volets faits"); // planification + connaissance + contrôle interne
    expect(screen.getByText(/Par où commencer/)).toHaveTextContent("2. Planification & Risques");
    expect(await screen.findByTestId("mission-tiles")).toHaveTextContent("Procédures");
    await userEvent.click(within(strip).getByRole("button", { name: /Contrôle des Cycles/ }));
    expect(push).toHaveBeenCalledWith("/audit/cycles");
  });

  it("prise de connaissance : sections rédigées affichées avec leur auteur", async () => {
    mock([]);
    show("knowledge");
    expect(await screen.findByLabelText("Activité de l'entité")).toHaveValue("Négoce.");
    expect(screen.getByText(/Rédigé par A. Auditeur/)).toBeInTheDocument();
  });

  it("contrôle des cycles : 3 colonnes (cycles, feuille maîtresse, diligences), sans changer de page", async () => {
    mock([], { [`GET ${B}/program`]: [PROC], [`GET ${B}/lead-schedule`]: LEAD_OK });
    show("cycles");
    const cycles = await screen.findByRole("navigation", { name: "Cycles" });
    expect(within(cycles).getByRole("button", { name: /Achats – fournisseurs/, pressed: true })).toHaveTextContent("1 ≥ seuil");
    const lead = screen.getByRole("region", { name: "Feuille maîtresse" });
    const heads = within(await within(lead).findByRole("table")).getAllByRole("columnheader").map((h) => h.textContent);
    expect(heads).toEqual(["Compte", "Libellé", "N", "N-1", "Var %"]);
    const side = screen.getByRole("region", { name: "Diligences et visas" });
    expect(within(side).getByText("Rapprocher les achats des factures")).toBeInTheDocument();
    expect(within(side).getByText(/Feuilles de travail — Achats – fournisseurs/)).toBeInTheDocument();
    expect(within(side).getByText("Éléments clés au-dessus du seuil")).toBeInTheDocument(); // feuille liée à la procédure
    expect(within(side).getByRole("button", { name: "Viser (préparateur)" })).toBeInTheDocument(); // visas à côté des chiffres
    expect(push).not.toHaveBeenCalled();
  });

  it("grand livre : un compte de la feuille maîtresse s'ouvre dans un tiroir", async () => {
    mock([], { [`GET ${B}/program`]: [PROC], [`GET ${B}/lead-schedule`]: LEAD_OK, [`GET ${B}/ledger?account=601000`]: LEDGER });
    show("cycles");
    await userEvent.click(await screen.findByRole("button", { name: "Grand livre du compte 601000" }));
    const dlg = await screen.findByRole("dialog", { name: /Grand livre — 601000/ });
    expect(await within(dlg).findByTestId("ledger-totals")).toHaveTextContent("1 écriture(s)");
    expect(within(dlg).getByText("P001")).toBeInTheDocument();
    expect(within(dlg).getByText(/hors ouverture/)).toBeInTheDocument();
  });

  it("ajustement proposé depuis le cycle : l'écart est envoyé avec le cycle sélectionné", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${B}/program`]: [PROC], [`GET ${B}/lead-schedule`]: LEAD_OK });
    show("cycles");
    await userEvent.click(await screen.findByRole("button", { name: "+ Proposer un ajustement" }));
    const dlg = await screen.findByRole("dialog", { name: /Proposer un ajustement/ });
    await userEvent.type(within(dlg).getByLabelText("Description"), "Facture non provisionnée");
    await userEvent.type(within(dlg).getByLabelText("Compte 1"), "601000");
    await userEvent.type(within(dlg).getByLabelText("Montant 1"), "1200");
    await userEvent.type(within(dlg).getByLabelText("Compte 2"), "401000");
    await userEvent.type(within(dlg).getByLabelText("Montant 2"), "1200");
    await userEvent.click(within(dlg).getByRole("button", { name: "Enregistrer l'écart" }));
    await waitFor(() => expect(calls.some((c) => c.key === `POST ${B}/misstatements`)).toBe(true));
    expect(calls.find((c) => c.key === `POST ${B}/misstatements`)!.body).toMatchObject({ cycle: "purchases", created_by: "A. Auditeur", kind: "factual" });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument()); // fermé après l'enregistrement
  });

  it("suivi : point en retard signalé, entrée envoyée avec le nom de l'intervenant", async () => {
    const calls: Call[] = [];
    mock(calls);
    show("followup");
    expect(await screen.findByText("En retard")).toBeInTheDocument();
    expect(screen.getByTestId("followup-summary")).toHaveTextContent("en retard : 1");
    await userEvent.selectOptions(screen.getByLabelText("Statut du suivi"), "implemented");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter au suivi" }));
    await waitFor(() => expect(calls.some((c) => c.key === `POST ${B}/findings/f1/followup`)).toBe(true));
    expect(calls.find((c) => c.key === `POST ${B}/findings/f1/followup`)!.body).toMatchObject({ status: "implemented", by: "A. Auditeur" });
  });
});
