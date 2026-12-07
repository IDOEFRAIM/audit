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
const CATS = [
  { key: "outstanding_payment", side: "book", label: "Paiement non encore débité (chèque en circulation)", note_required: false },
  { key: "bank_fees", side: "bank", label: "Frais bancaires non comptabilisés", note_required: false },
  { key: "unrecorded_payment", side: "bank", label: "Paiement non comptabilisé", note_required: true },
];
const STMT = { id: "s1", account: "521000", bank_label: "Banque fictive", period_from: "2024-01-01", period_to: "2024-01-31", opening_balance: "5000000.0000",
  closing_balance: "4232500.0000", source_name: "releve.csv", created_by: "A", created_at: "2026-02-01T10:00:00Z", line_count: 5, movement: "-767500.0000",
  integrity: { ok: true, computed_closing: "4232500.0000", declared_closing: "4232500.0000", difference: "0.0000", note: "ok" } };
const BANK_LIST = { statements: [STMT], categories: CATS, limits: "Ceci n'est pas une confirmation bancaire." };
const REC = {
  status: "completed", statement: STMT, categories: CATS, limits: "Ceci n'est pas une confirmation bancaire.", tolerance_days: 5, matched: [], explained_bank: [], explained_book: [],
  proposals: [{ bank_line: { id: "b1", line_no: 2, date: "2024-01-11", label: "VIR ACHAT", amount: "-1000000.0000" },
    entry: { source_row: 3, entry_id: "P001", date: "2024-01-10", journal_code: "BQ", description: "Achat", amount: "-1000000.0000" }, gap_days: 1, ambiguous: true }],
  unexplained_bank: [{ id: "b2", line_no: 6, date: "2024-01-25", label: "FRAIS TENUE DE COMPTE", amount: "-3500.0000", hint: "bank_fees" }],
  unexplained_book: [{ source_row: 9, entry_id: "P005", date: "2024-01-31", journal_code: null, description: "Loyer", amount: "-1500000.0000" }],
  summary: { bank_lines: 5, book_entries: 5, matched: 0, explained: 0, to_confirm: 1, unexplained: 2, unexplained_bank_net: "-3500.0000", unexplained_book_net: "-1500000.0000",
    explained_bank_net: "0", explained_book_net: "0", stale_matches: 0, verdict: "unexplained", verdict_label: "Des éléments restent à confirmer ou à expliquer" },
};
const REC_G = {
  ...REC, proposals: [],
  group_proposals: [{ shape: "1-n", label_prefix: "salaire", ambiguous: false, bank_total: "-1000000.0000", book_total: "-1000000.0000",
    bank_lines: [{ id: "g1", line_no: 2, date: "2024-01-27", label: "VIR SALAIRES", amount: "-1000000.0000" }],
    entries: [{ source_row: 11, entry_id: "S01", date: "2024-01-25", journal_code: "BQ", description: "SALAIRE DUPONT", amount: "-300000.0000" },
      { source_row: 12, entry_id: "S02", date: "2024-01-25", journal_code: "BQ", description: "SALAIRE DIOP", amount: "-700000.0000" }] }],
  matched_groups: [], group_search: { window_days: 7, max_size: 8, max_pool: 20, complete: false, timed_out: true },
  unexplained_bank: [{ id: "b5", line_no: 5, date: "2024-01-20", label: "REMISE", amount: "600000.0000", hint: null }],
  unexplained_book: [
    { source_row: 21, entry_id: "R1", date: "2024-01-19", journal_code: null, description: "Remise A", amount: "350000.0000" },
    { source_row: 22, entry_id: "R2", date: "2024-01-19", journal_code: null, description: "Remise B", amount: "250000.0000" },
    { source_row: 23, entry_id: "R3", date: "2024-01-19", journal_code: null, description: "Remise C", amount: "100000.0000" }],
  summary: { ...REC.summary, to_confirm: 0, grouped: 0, to_confirm_groups: 1 },
};
const REQS = {
  statuses: { requested: "Demandée", sent: "Envoyée", reminded: "Relancée", received: "Réponse reçue", explained: "Écart expliqué", no_reply: "Sans réponse", not_applicable: "Sans objet" },
  items: [
    { id: "r1", kind: "confirmation", cycle: null, title: "Confirmation de solde — Client Alpha SA", counterparty: "Client Alpha SA", account: "411000", book_balance: "50.0000",
      due_date: null, overdue: false, note: null, created_by: "A", status: "received", declared_balance: "80.0000", difference: "30.0000", needs_explanation: true, history: [] },
    { id: "r2", kind: "pbc", cycle: "treasury", title: "Relevés bancaires de clôture", counterparty: null, account: null, book_balance: null,
      due_date: "2020-01-01", overdue: true, note: null, created_by: "A", status: "requested", declared_balance: null, difference: null, needs_explanation: false, history: [] },
  ],
  pbc_summary: { total: 1, received: 0, overdue: 1 }, confirmation_summary: { total: 1, replied: 1, no_reply: 0, to_explain: 1 },
  coverage: [
    { prefix: "41", label: "Clients", requests: 1, selected: "50.0000", replied: "50.0000", population: "50.0000", selected_pct: "100.0", replied_pct: "100.0", reason: null },
    { prefix: "40", label: "Fournisseurs", requests: 0, selected: "0", replied: "0", population: "0", selected_pct: null, replied_pct: null, reason: "Aucun solde sur ces comptes dans la balance retenue." },
    { prefix: "52", label: "Banques", requests: 1, selected: "10", replied: "0", population: null, selected_pct: null, replied_pct: null, reason: "Aucune balance N retenue (planification)." },
  ],
  limits: "Le solde comptable de chaque tiers est saisi.",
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

  it("accueil de la mission : cockpit avec les 7 étapes, des actions à faire déterministes et le chemin vers les preuves", async () => {
    mock([]);
    show();
    const table = await screen.findByTestId("stage-table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(7);
    expect(rows.map((r) => within(r).getAllByRole("cell")[1].textContent)).toEqual([
      expect.stringContaining("Planification"), expect.stringContaining("Prise de connaissance"), expect.stringContaining("Évaluation du contrôle interne"),
      expect.stringContaining("Tests d'audit"), expect.stringContaining("Analyse des constats"), expect.stringContaining("Rapport d'audit"), expect.stringContaining("Suivi des recommandations"),
    ]);
    expect(rows[3]).toHaveTextContent("étape IV non développée");
    const todo = await screen.findByTestId("todo-list");
    expect(within(todo).getByText(/Reprendre : 1\. Planification/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Documents de la mission" })).toHaveAttribute("href", "/documents");
    expect(screen.getByText(/ne mesurent ni l'efficacité/)).toBeInTheDocument();
    expect(within(rows[3]).getByRole("link", { name: "Ouvrir" })).toHaveAttribute("href", "/audit/cycles");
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

  it("rapprochement bancaire : propositions à confirmer, jamais pointées d'office ; un écart reste non expliqué", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${B}/bank-statements`]: BANK_LIST, [`GET ${B}/bank-statements/s1?tolerance_days=5`]: REC, [`POST ${B}/bank-statements/s1/matches`]: REC, [`POST ${B}/bank-statements/s1/explanations`]: REC });
    show("bank");
    const sum = await screen.findByTestId("bank-summary");
    expect(sum).toHaveTextContent("Des éléments restent à confirmer ou à expliquer");
    expect(sum).toHaveTextContent("1 à confirmer");
    expect(sum).toHaveTextContent("2 non expliqué(s)");
    expect(screen.getByTestId("bank-integrity")).toHaveTextContent("cohérent");
    expect(screen.getByText("plusieurs candidats")).toBeInTheDocument();
    expect(calls.some((c) => c.key.startsWith("POST"))).toBe(false); // aucun pointage sans confirmation
    await userEvent.click(screen.getByRole("button", { name: /Confirmer le pointage VIR ACHAT/ }));
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${B}/bank-statements/s1/matches`)?.body).toEqual({ bank_line_id: "b1", source_row: 3, created_by: "A. Auditeur" }));
  });

  it("rapprochement bancaire : l'explication exige une nature, et un commentaire pour les cas à justifier", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${B}/bank-statements`]: BANK_LIST, [`GET ${B}/bank-statements/s1?tolerance_days=5`]: REC, [`POST ${B}/bank-statements/s1/explanations`]: REC });
    show("bank");
    await screen.findByTestId("bank-summary");
    expect(screen.getByText(/évoque des frais bancaires/)).toBeInTheDocument(); // indice, pas une décision
    const [feeSel, chequeSel] = screen.getAllByRole("combobox", { name: "Nature de l'écart" });
    const [feeBtn, chequeBtn] = screen.getAllByRole("button", { name: "Expliquer" });
    expect(feeSel).toHaveValue("bank_fees"); // présélectionné par l'indice, mais à valider par la personne
    expect(chequeBtn).toBeDisabled(); // aucune nature choisie
    await userEvent.selectOptions(chequeSel, "outstanding_payment");
    expect(chequeBtn).toBeEnabled();
    await userEvent.selectOptions(feeSel, "unrecorded_payment");
    expect(feeBtn).toBeDisabled(); // commentaire obligatoire pour cette nature
    await userEvent.click(chequeBtn);
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${B}/bank-statements/s1/explanations`)?.body).toEqual({ source_row: 9, category: "outstanding_payment", note: "", created_by: "A. Auditeur" }));
  });

  it("rapprochement bancaire : lot proposé jamais pointé d'office ; recherche interrompue signalée", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${B}/bank-statements`]: BANK_LIST, [`GET ${B}/bank-statements/s1?tolerance_days=5`]: REC_G, [`POST ${B}/bank-statements/s1/groups`]: REC_G });
    show("bank");
    const sum = await screen.findByTestId("bank-summary");
    expect(sum).toHaveTextContent("1 lot(s) à confirmer");
    expect(screen.getByTestId("group-search-incomplete")).toHaveTextContent("ne prouve rien");
    expect(screen.getByText(/1 ligne ↔ plusieurs écritures/)).toBeInTheDocument();
    expect(calls.some((c) => c.key.startsWith("POST"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: /Confirmer le lot VIR SALAIRES/ }));
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${B}/bank-statements/s1/groups`)?.body).toEqual({ bank_line_ids: ["g1"], source_rows: [11, 12], created_by: "A. Auditeur" }));
  });

  it("rapprochement bancaire : sélection manuelle d'un lot, confirmation seulement si la somme est exacte", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${B}/bank-statements`]: BANK_LIST, [`GET ${B}/bank-statements/s1?tolerance_days=5`]: REC_G, [`POST ${B}/bank-statements/s1/groups`]: REC_G });
    show("bank");
    await screen.findByTestId("bank-summary");
    await userEvent.click(screen.getByRole("checkbox", { name: /REMISE/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Remise A/ }));
    const sel = screen.getByTestId("group-selection");
    expect(sel).toHaveTextContent("Choisissez une ligne du relevé et au moins deux écritures");
    await userEvent.click(screen.getByRole("checkbox", { name: /Remise B/ }));
    expect(sel).toHaveTextContent(/écart 0(?!\d)/); // 350 000 + 250 000 = 600 000
    const confirm = within(sel).getByRole("button", { name: "Confirmer le lot" });
    expect(confirm).toBeEnabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /Remise C/ })); // 700 000 ≠ 600 000
    expect(confirm).toBeDisabled();
    expect(sel).toHaveTextContent("Les sommes ne sont pas égales");
    await userEvent.click(screen.getByRole("checkbox", { name: /Remise C/ }));
    await userEvent.click(confirm);
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${B}/bank-statements/s1/groups`)?.body).toEqual({ bank_line_ids: ["b5"], source_rows: [21, 22], created_by: "A. Auditeur" }));
  });

  it("versions de balance : comptes créés, supprimés ou modifiés, impact sur le résultat, feuilles à revoir seulement si impactées", async () => {
    const calls: Call[] = [];
    const vers = { current_id: "v2", versions: [
      { id: "v1", number: 1, fingerprint: "a", created_at: "2026-02-01T10:00:00Z", action: "initial", imports: [] },
      { id: "v2", number: 2, fingerprint: "b", created_at: "2026-02-02T10:00:00Z", action: "replace", imports: [] }] };
    const cmp = {
      status: "completed", period: "2024-12", available_periods: ["2023-12", "2024-12"], working_threshold: "100.0000", limits: "Comparaison des soldes de clôture.",
      from_version: { id: "v1", number: 1 }, to_version: { id: "v2", number: 2 }, imports: { added_imports: [{ original_name: "n_v2.csv" }], removed_imports: [{ original_name: "n.csv" }] },
      summary: { created: 1, removed: 1, changed: 2, unchanged: 2, modified_total: 4, over_threshold: 1, net_delta: "0.0000", absolute_delta: "260.0000",
        result_impact: { value: "-100.0000", old_result: "350.0000", new_result: "250.0000", reason: null } },
      accounts: [
        { account: "622000", label: "Services", status: "created", old_closing: null, new_closing: "130.0000", delta: "130.0000", over_threshold: true, other_fields_changed: false },
        { account: "411000", label: "Clients", status: "removed", old_closing: "50.0000", new_closing: null, delta: "-50.0000", over_threshold: false, other_fields_changed: false }],
      accounts_truncated: false,
    };
    const wps = [
      { ...WP, id: "wa", title: "Feuilles maîtresses", stale: true, impact: { state: "impacted", reasons: ["balance 2024-12 modifiée (comptes 411000)"], superseded_by: null } },
      { ...WP, id: "wb", title: "Doublons", stale: true, impact: { state: "unaffected", reasons: ["les données utilisées par cette feuille sont identiques dans la version courante"], superseded_by: null } },
      { ...WP, id: "wc", title: "Benford", stale: true, impact: { state: "superseded", reasons: ["remplacée"], superseded_by: "wd" } },
      { ...WP, id: "wd", title: "Benford (nouvelle)", impact: { state: "current", reasons: [], superseded_by: null } }];
    mock(calls, {
      [`GET ${B}/versions`]: vers, [`GET ${B}/versions/compare`]: cmp, [`GET ${B}/versions/compare?period=2023-12`]: { ...cmp, period: "2023-12" },
      [`GET ${B}/workpapers`]: wps,
    });
    show("versions");
    const sum = await screen.findByTestId("versions-summary");
    expect(sum).toHaveTextContent("1 créé(s)");
    expect(sum).toHaveTextContent("1 supprimé(s)");
    expect(sum).toHaveTextContent("2 modifié(s)");
    expect(sum).toHaveTextContent("1 ≥ seuil de travail");
    expect(screen.getByTestId("versions-result")).toHaveTextContent("Impact indicatif sur le résultat");
    expect(screen.getByText("622000")).toBeInTheDocument();
    expect(screen.getByText("411000")).toBeInTheDocument();
    const sheets = await screen.findByTestId("versions-sheets");
    expect(within(sheets).getByText("À revoir ou à refaire")).toBeInTheDocument();
    expect(within(sheets).getByText("Non impactée")).toBeInTheDocument();
    expect(within(sheets).getByText("Remplacée")).toBeInTheDocument();
    expect(within(sheets).queryByText("Benford (nouvelle)")).not.toBeInTheDocument(); // feuille courante : rien à signaler
    await userEvent.selectOptions(screen.getByLabelText("Période de balance"), "2023-12");
    await waitFor(() => expect(calls.some((c) => c.key === `GET ${B}/versions/compare?period=2023-12`)).toBe(true));
    expect(calls.some((c) => c.key.startsWith("POST"))).toBe(false); // lecture seule
  });

  it("versions de balance : une seule version, le dit sans inventer de comparaison", async () => {
    mock([], {
      [`GET ${B}/versions`]: { current_id: "v1", versions: [{ id: "v1", number: 1, fingerprint: "a", created_at: "2026-02-01T10:00:00Z", action: "initial", imports: [] }] },
      [`GET ${B}/versions/compare`]: { status: "unavailable", reason: "Une seule version de données : rien à comparer.", limits: "l" },
    });
    show("versions");
    expect(await screen.findByText(/Une seule version de données/)).toBeInTheDocument();
  });

  it("pièces & circularisation : écart à expliquer visible, couverture non calculable dite telle, aucun faux zéro", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${B}/requests`]: REQS, [`POST ${B}/requests/r1/status`]: REQS });
    show("requests");
    const sum = await screen.findByTestId("conf-summary");
    expect(sum).toHaveTextContent("1 écart(s) à expliquer");
    const cov = screen.getByRole("table", { name: "Taux de couverture" });
    expect(within(cov).getAllByText(/\(100.0 %\)/, { selector: "td" })).toHaveLength(2); // circularisé et réponses reçues
    expect(within(cov).getByText(/Non calculable : Aucune balance N retenue/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Lettres de confirmation \(Word\)/ })).toHaveAttribute("href", expect.stringContaining("/requests/letters.docx"));
    expect(screen.getByText("en retard")).toBeInTheDocument();
    // « Réponse reçue » exige le solde confirmé : bouton inactif tant qu'il n'est pas saisi
    await userEvent.selectOptions(screen.getByLabelText("Statut de Client Alpha SA"), "explained");
    const ok = within(screen.getByLabelText("Statut de Client Alpha SA").parentElement!).getByRole("button", { name: "OK" });
    expect(ok).toBeDisabled(); // commentaire obligatoire
    await userEvent.type(screen.getByLabelText("Commentaire pour Client Alpha SA"), "Décalage de coupure");
    await userEvent.click(ok);
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${B}/requests/r1/status`)?.body).toEqual({ status: "explained", note: "Décalage de coupure", created_by: "A. Auditeur" }));
  });

  it("pièces demandées : marquer une pièce reçue envoie le statut", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${B}/requests`]: REQS, [`POST ${B}/requests/r2/status`]: REQS });
    show("requests");
    await userEvent.click(await screen.findByRole("button", { name: /Marquer reçue : Relevés bancaires/ }));
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${B}/requests/r2/status`)?.body).toEqual({ status: "received", created_by: "A. Auditeur" }));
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

  const P = `${B}/plan`;
  const PLAN = {
    mission: { id: "a1", title: "Mission test", reference: "REF-1", period: ["2024-01-01", "2024-12-31"], currency: "XOF", responsible: "A. Auditeur",
      status: "in_preparation", status_label: "En préparation", version: 0, updated_at: "2026-02-01T10:00:00Z", engagement_status: "open" },
    modules: { scope: { percent: 50, criteria: [{ label: "cycles définis", ok: true }, { label: "au moins un cycle inclus", ok: false }] },
      objectives: { percent: 0, criteria: [] }, risks: { percent: 25, criteria: [] }, schedule: { percent: 0, criteria: [] }, team: { percent: 0, criteria: [] } },
    figures: { cycles_included: 1, objectives_defined: 4, objectives_validated: 0, risks_to_examine: 2, significant_risks_validated: 0, tasks_planned: 3,
      tasks_unassigned: 3, budget_hours: "40.00", calendar_conflicts: 0, missing_information: 2, pending_decisions: 3 },
    validation: { counts: { error: 1, warning: 2, info: 0 }, can_validate: false, issues: [
      { code: "materiality_missing", severity: "error", message: "Seuil de signification non documenté." },
      { code: "review_missing", severity: "warning", message: "Revue requise mais aucun réviseur : Revue des ventes." }] },
    missing: [], limits: [], completeness_note: "Pourcentage = critères satisfaits.", declarative_note: "Auteurs et validations déclaratifs.",
  };
  const PROPOSAL = { id: "pr1", kind: "cycles", title: "Inclure 2 cycle(s) présentant des soldes", rationale: "Cycles comportant des comptes rattachés.",
    sources: [{ type: "mapping", ref: "balance 2024-12" }], assumptions: ["Un cycle sans compte n'est pas pour autant sans objet."], origin: "deterministic",
    status: "pending", data_version_id: "abcdef1234567890", plan_version: 0, obsolete: false, payload: { items: [] } };

  it("planification : synthèse, erreurs bloquantes visibles, validation impossible", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${P}`]: PLAN, [`GET ${P}/proposals?status=pending`]: { proposals: [] } });
    show("plan");
    expect(await screen.findByTestId("plan-figures")).toHaveTextContent("Budget horaire (h)");
    expect(screen.getByTestId("validation-counts")).toHaveTextContent("1 erreur bloquante");
    expect(screen.getByText(/Seuil de signification non documenté/)).toBeInTheDocument();
    expect(screen.getByText("En préparation")).toBeInTheDocument();
    expect(screen.getByText("version validée : aucune")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Dossier PDF" })).toHaveAttribute("href", expect.stringContaining("/plan/report.pdf"));
    expect(screen.getByText("Aucune proposition en attente.")).toBeInTheDocument();
    expect(calls.some((c) => c.key.startsWith("POST"))).toBe(false); // lecture seule
  });

  it("planification : une proposition de l'assistant est étiquetée non validée et n'est appliquée qu'après décision", async () => {
    const calls: Call[] = [];
    mock(calls, { [`GET ${P}`]: PLAN, [`GET ${P}/proposals?status=pending`]: { proposals: [PROPOSAL] },
      [`POST ${P}/proposals/pr1/decision`]: { proposal: { ...PROPOSAL, status: "accepted" } } });
    show("plan");
    const card = await screen.findByTestId("proposal");
    expect(within(card).getByText("Proposition — non validée")).toBeInTheDocument();
    expect(within(card).getByText(/balance 2024-12/)).toBeInTheDocument();
    expect(calls.some((c) => c.key.startsWith("POST"))).toBe(false);
    const reject = within(card).getByRole("button", { name: "Rejeter" });
    expect(reject).toBeDisabled(); // motif obligatoire
    await userEvent.click(within(card).getByRole("button", { name: "Accepter" }));
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${P}/proposals/pr1/decision`)?.body).toMatchObject({
      author: "A. Auditeur", action: "accept", acknowledge_obsolete: false }));
  });

  it("planification : exclusion d'un cycle exige une justification côté interface et la transmet", async () => {
    const calls: Call[] = [];
    const SCOPE = { engagement_type_label: "Audit financier (externe)", methodology_supported: true, limits: [], missing: [],
      entity: { fields: [{ key: "company_name", label: "Raison sociale", level: "required", value: "Atelier", filled: true }], missing_required: [] },
      cycles: [{ key: "inventory", label: "Stocks", status: "to_review", status_label: "À examiner", justification: null, exclusion_validated_by: null }],
      mapping: { status: "completed", basis: "balance 2024-12", note: "Rattachement par préfixes.", inconsistencies: [],
        cycles: [{ key: "inventory", accounts_count: 0, weight_pct: "0.00", financially_important: false }] }, documents: [] };
    mock(calls, { [`GET ${P}`]: PLAN, [`GET ${P}/proposals?status=pending`]: { proposals: [] }, [`GET ${P}/scope`]: SCOPE,
      [`PATCH ${P}/cycles/inventory`]: { cycle: SCOPE.cycles[0], impact: null } });
    show("plan");
    await userEvent.click(await screen.findByRole("button", { name: "Périmètre" }));
    const table = await screen.findByRole("table", { name: "Cycles" });
    await userEvent.type(within(table).getByLabelText("Justification Stocks"), "Activité de services : aucun stock.");
    await userEvent.click(within(table).getByRole("button", { name: "Exclu" }));
    await waitFor(() => expect(calls.find((c) => c.key === `PATCH ${P}/cycles/inventory`)?.body).toEqual({
      author: "A. Auditeur", status: "excluded", justification: "Activité de services : aucun stock." }));
  });

  it("planification : calendrier avec Gantt, conflits affichés et attribution envoyée", async () => {
    const calls: Call[] = [];
    const TASKS = { tasks: [{ id: "t1", title: "Revue des ventes", work_type_label: "Tests sur les ventes", origin: "template", cycle_keys: ["sales"], hours: "40.00",
      hours_basis: "hypothesis", start_date: "2024-02-05", end_date: "2024-02-09", owner_id: null, reviewer_id: null, status: "planned", depends_on: [], review_required: true }],
      check: { issues: [{ severity: "warning", code: "no_owner", message: "Tâche sans responsable : Revue des ventes." }], budget_hours: "40.00", feasible: true, note: "Charge répartie." },
      settings: {} };
    mock(calls, { [`GET ${P}`]: PLAN, [`GET ${P}/proposals?status=pending`]: { proposals: [] }, [`GET ${P}/tasks`]: TASKS,
      [`GET ${P}/team`]: { members: [{ id: "m1", auditor_id: "u1", name: "Samuel" }], roles: {}, note: "n" },
      [`POST ${P}/tasks/t1/assign`]: { task: {}, warnings: [] } });
    show("plan");
    await userEvent.click(await screen.findByRole("button", { name: "Calendrier des travaux" }));
    expect(await screen.findByTestId("gantt")).toBeInTheDocument();
    expect(screen.getByTestId("schedule-issues")).toHaveTextContent("Tâche sans responsable");
    expect(screen.getByText("hypothèse")).toBeInTheDocument(); // heures non confirmées signalées
    await userEvent.selectOptions(screen.getByLabelText("Responsable Revue des ventes"), "u1");
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${P}/tasks/t1/assign`)?.body).toEqual({ author: "A. Auditeur", owner_id: "u1" }));
  });
  it("planification : correction groupée du rattachement exige une justification et affiche les conséquences", async () => {
    const calls: Call[] = [];
    const SCOPE = { engagement_type_label: "Audit financier (externe)", methodology_supported: true, limits: [], missing: [],
      entity: { fields: [], missing_required: [] }, cycles: [], documents: [],
      mapping: { status: "completed", basis: "balance 2024-12", note: "n", inconsistencies: [], cycles: [] } };
    const ACC = { status: "completed", basis: "balance 2024-12", total: 2, counts: { auto: 1, custom: 0, to_confirm: 0, unrecognised: 1 }, cycles: { inventory: "Stocks", purchases: "Achats" },
      items: [{ account: "601000", label: "Achats", closing_n: "400", cycle_key: "purchases", cycle_label: "Achats", mapping_status: "auto", status_label: "Automatique", override: null },
        { account: "999000", label: "Compte spécifique", closing_n: "175", cycle_key: null, cycle_label: null, mapping_status: "unrecognised", status_label: "Non reconnu", override: null }] };
    mock(calls, { [`GET ${P}`]: PLAN, [`GET ${P}/proposals?status=pending`]: { proposals: [] }, [`GET ${P}/scope`]: SCOPE,
      [`GET ${P}/mapping/accounts?limit=300`]: ACC, [`GET ${P}/checklist`]: { items: [], counts: {}, missing: 0, overdue: 0, statuses: {} },
      [`PUT ${P}/mapping/overrides`]: { moved_accounts: ["601000"], cycles: [{ cycle: "inventory" }], review: ["« Stocks » : 0 objectif(s) conservés."], note: "Aucun objectif, risque ni travail n'a été supprimé." } });
    show("plan");
    await userEvent.click(await screen.findByRole("button", { name: "Périmètre" }));
    const panel = await screen.findByTestId("mapping-panel");
    expect(within(panel).getByText("Non reconnu : 1")).toBeInTheDocument();
    await userEvent.click(within(panel).getByLabelText("Sélectionner 601000"));
    await userEvent.selectOptions(within(panel).getByLabelText("Cycle cible"), "inventory");
    const apply = within(panel).getByRole("button", { name: "Appliquer" });
    expect(apply).toBeDisabled(); // justification obligatoire
    await userEvent.type(within(panel).getByLabelText("Justification du rattachement"), "Achats de marchandises : stocks.");
    await userEvent.click(apply);
    await waitFor(() => expect(calls.find((c) => c.key === `PUT ${P}/mapping/overrides`)?.body).toEqual({
      author: "A. Auditeur", accounts: ["601000"], cycle_key: "inventory", justification: "Achats de marchandises : stocks.", provisional: false }));
    expect(await screen.findByTestId("mapping-impact")).toHaveTextContent("Aucun objectif, risque ni travail n'a été supprimé");
  });

  it("planification : checklist documentaire, changement de statut transmis, manquants signalés", async () => {
    const calls: Call[] = [];
    const SCOPE = { engagement_type_label: "Audit financier (externe)", methodology_supported: true, limits: [], missing: [],
      entity: { fields: [], missing_required: [] }, cycles: [], documents: [], mapping: { status: "insufficient", reason: "Aucune donnée.", cycles: [] } };
    const CK = { items: [{ id: "k1", title: "Relevés bancaires de clôture", cycle_label: "Trésorerie", reason: "Existence des soldes", status: "expected", status_label: "Attendu",
      requested_on: null, received_on: null, due_date: "2024-01-15", comment: null, overdue: true, missing: true }], counts: { expected: 1 }, missing: 1, overdue: 1,
      statuses: { expected: "Attendu", requested: "Demandé", received: "Reçu", incomplete: "Incomplet", validated: "Validé", not_applicable: "Non applicable" } };
    mock(calls, { [`GET ${P}`]: PLAN, [`GET ${P}/proposals?status=pending`]: { proposals: [] }, [`GET ${P}/scope`]: SCOPE, [`GET ${P}/checklist`]: CK,
      [`GET ${P}/mapping/accounts?limit=300`]: { status: "insufficient", reason: "Aucune donnée." }, [`PATCH ${P}/checklist/k1`]: { id: "k1", status: "requested" } });
    show("plan");
    await userEvent.click(await screen.findByRole("button", { name: "Périmètre" }));
    const panel = await screen.findByTestId("checklist-panel");
    expect(within(panel).getByText("1 manquant(s)")).toBeInTheDocument();
    expect(within(panel).getByText("1 en retard")).toBeInTheDocument();
    await userEvent.selectOptions(within(panel).getByLabelText("Statut Relevés bancaires de clôture"), "requested");
    await waitFor(() => expect(calls.find((c) => c.key === `PATCH ${P}/checklist/k1`)?.body).toMatchObject({ author: "A. Auditeur", status: "requested" }));
  });

  it("planification : un risque important d'un cycle exclu est signalé et la décision exige une justification", async () => {
    const calls: Call[] = [];
    const COV = { program_exists: true, totals: { covered: 0, shared: 0, partial: 0, not_applicable: 0, provisional: 0, uncovered: 0, no_program: 0 }, cycles: [], tasks: [],
      summary: { objectives: 0, tasks: 0, risks_without_task: 0, tasks_without_owner: 0, review_gaps: 0 }, states: { covered: "Couvert" },
      excluded_cycle_risks: [{ id: "r1", title: "Soldes de trésorerie non justifiés", cycle_label: "Trésorerie", important: true, decision: null, needs_decision: true }] };
    mock(calls, { [`GET ${P}`]: PLAN, [`GET ${P}/proposals?status=pending`]: { proposals: [] }, [`GET ${P}/coverage`]: COV, [`GET ${P}/tasks`]: { tasks: [], check: { issues: [] } },
      [`GET ${P}/objectives`]: { objectives: [], coverage: { issues: [], matrix: { rows: [], assertions: [] } }, general_objective: "x", cycle_labels: {} },
      [`POST ${P}/risks/r1/excluded-cycle-decision`]: { kind: "justified" } });
    show("plan");
    await userEvent.click(await screen.findByRole("button", { name: "Objectifs" }));
    const box = await screen.findByTestId("excluded-risks");
    expect(within(box).getByText("important")).toBeInTheDocument();
    const save = within(box).getByRole("button", { name: "Enregistrer la décision" });
    expect(save).toBeDisabled();
    await userEvent.type(within(box).getByLabelText("Justification de la décision"), "Couvert par la mission bancaire distincte.");
    await userEvent.click(save);
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${P}/risks/r1/excluded-cycle-decision`)?.body).toEqual({
      author: "A. Auditeur", kind: "justified", note: "Couvert par la mission bancaire distincte." }));
  });
  it("planification : une erreur bloquante renvoie vers l'onglet concerné et l'échéance se règle depuis l'interface", async () => {
    const calls: Call[] = [];
    const P2 = { ...PLAN, mission: { ...PLAN.mission, deadline: null, settings: { hours_per_day: "8", holidays: [], review_hours_ratio: "0.15", importance_weight_pct: "5" } },
      validation: { counts: { error: 1, warning: 0, info: 0 }, can_validate: false, issues: [{ code: "owner_unavailable", severity: "error", message: "1 tâche(s) dont le responsable est indisponible.", entity: "task", entity_id: "t1" }] } };
    mock(calls, { [`GET ${P}`]: P2, [`GET ${P}/proposals?status=pending`]: { proposals: [] }, [`PUT ${P}/header`]: {},
      [`GET ${P}/tasks`]: { tasks: [], check: { issues: [] }, settings: {} }, [`GET ${P}/schedule/critical-path`]: { feasible: true, tasks: [], project_working_days: 0 },
      [`GET ${P}/team`]: { members: [], roles: {}, note: "n" } });
    show("plan");
    const dl = await screen.findByLabelText(/Échéance de la mission/);
    await userEvent.type(dl, "2025-02-28");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer les paramètres" }));
    await waitFor(() => expect(calls.find((c) => c.key === `PUT ${P}/header`)?.body).toMatchObject({ author: "A. Auditeur", deadline: "2025-02-28" }));
    await userEvent.click(screen.getByRole("button", { name: /Corriger : 1 tâche/ }));
    expect(await screen.findByText("Programme prévisionnel de travail")).toBeInTheDocument(); // on arrive sur l'onglet Calendrier
  });
  it("planification : propositions de risque non examinées visibles, décision groupée explicite et validation préliminaire justifiée", async () => {
    const calls: Call[] = [];
    const P3 = { ...PLAN, mission: { ...PLAN.mission, status: "in_review", status_label: "En revue" },
      validation: { counts: { error: 1, warning: 0, info: 0 }, can_validate: false, preliminary_possible: true,
        issues: [{ code: "risks_open_proposals", severity: "error", message: "2 proposition(s) de risque restant à examiner.", entity: "risk" }] } };
    const RISKS = { risks: [{ id: "r1", title: "Risque A", status: "proposed", cycle_key: "sales", evidence: [], assertions: [] }, { id: "r2", title: "Risque B", status: "proposed", cycle_key: "sales", evidence: [], assertions: [] }], cycle_labels: {} };
    mock(calls, { [`GET ${P}`]: P3, [`GET ${P}/proposals?status=pending`]: { proposals: [] }, [`GET ${P}/risks`]: RISKS, [`GET ${P}/analysis`]: { analysis: null },
      [`GET ${P}/materiality`]: { defined: false, benchmark_labels: {} }, [`GET ${P}/tasks`]: { tasks: [], check: { issues: [] } }, [`GET ${P}/analysis/comparison`]: { available: false, reason: "n" },
      [`GET /planning/risk-grid`]: { current: { version: 0, mapping: { low: "high", moderate: "moderate", high: "low" } }, versions: [], rule: "r" },
      [`POST ${P}/risks/bulk-decision`]: { done: ["r1"] }, [`POST ${P}/validate`]: { version: 1 } });
    show("plan");
    const box = await screen.findByTestId("preliminary-box");
    const btn = within(box).getByRole("button", { name: "Valider à titre préliminaire" });
    expect(btn).toBeDisabled(); // justification de 30 caractères exigée
    await userEvent.type(within(box).getByLabelText("Justification de la validation préliminaire"), "Balance âgée attendue ; propositions à examiner après réception.");
    await userEvent.click(btn);
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${P}/validate`)?.body).toMatchObject({ accept_open: true }));
    await userEvent.click(screen.getByRole("button", { name: "Risques majeurs" }));
    const bulk = await screen.findByTestId("bulk-risks");
    expect(bulk).toHaveTextContent("2 proposition(s) de risque à examiner");
    await userEvent.click(within(bulk).getByLabelText("Tout sélectionner"));
    await userEvent.type(within(bulk).getByLabelText("Justification commune"), "Sans objet pour ce dossier (cycle traité ailleurs).");
    await userEvent.click(within(bulk).getByRole("button", { name: "Rejeter avec motif" }));
    await waitFor(() => expect(calls.find((c) => c.key === `POST ${P}/risks/bulk-decision`)?.body).toMatchObject({ status: "rejected", ids: ["r1", "r2"] }));
  });
});
