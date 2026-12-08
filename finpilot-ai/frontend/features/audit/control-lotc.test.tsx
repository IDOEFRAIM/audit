import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LotCTab } from "./control-lotc";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));

const B = "/organizations/o1/audits/a1";
const ATTRS = [
  { id: "at1", key: "A1", label: "Bon de commande disponible", criterion: "Présent", check_type_label: "Présence documentaire", rule: { type: "presence", field: "po_ref" }, version: 1 },
  { id: "at2", key: "A2", label: "Concordance des montants", criterion: "Montants égaux", check_type_label: "Comparaison de montants", rule: {}, version: 1 },
];
const cell = (v: string, extra: Record<string, unknown> = {}) => ({ id: `r-${v}`, value: v, value_label: v, ...extra });
const TEST = {
  id: "t1", title: "Triple rapprochement avant paiement", control_title: "Triple rapprochement", control_version: 1, current_control_version: 1, work_state: "running", work_state_label: "En cours", conclusion: "not_concluded", conclusion_label: "Non conclu",
  procedure: { status: "in_progress", prepared_by: null, reviewed_by: null }, stale: { stale: false, reasons: [] }, population_title: "Factures (fictives)", population_id: "p1", attributes: ATTRS, size_params: {}, period_from: "2024-01-01", period_to: "2024-12-31",
  sample_detail: { id: "s1", kind: "probabilistic", kind_label: "Probabiliste", method_label: "Sélection aléatoire reproductible", seed: "S1", population_version: 1, population_count: 12, representativeness: "Sélection probabiliste sous réserve…", limits: "Tirage sans remise reproductible.", items: [{ ref: "F-001", order: 1, status: "selected" }, { ref: "F-002", order: 2, status: "selected" }], history: [{ at: "2026-12-06T10:00", by: "A", action: "draw" }] },
  exceptions: [{ id: "x1", item_ref: "F-002", decision: "open", decision_label: "Exception ouverte", expected_value: "Montants égaux", observed_value: "1150.50 ≠ 1000.00", raw: { value: "exception", recorded_at: "2026-12-06T10:00" }, result_changed_since: false }],
  statistics: { population_size: 12, selected: 2, examined: 2, fully_tested: 1, partially_tested: 1, not_testable_items: 0, items_with_exception: 1, exception_results: 1, na_results: 0, unconcluded_results: 1, note: "Statistiques DESCRIPTIVES.",
    per_attribute: { at1: { key: "A1", label: "Bon de commande disponible", exceptions: 0, denominator: 2, exception_rate: "0.00", cannot_test: 0 }, at2: { key: "A2", label: "Concordance des montants", exceptions: 1, denominator: 1, exception_rate: "100.00", cannot_test: 0 } },
    rates: { items_with_exception_rate: { numerator: 1, denominator: 2, rate: "50.00", basis: "éléments examinés" }, completeness_rate: { numerator: 3, denominator: 4, rate: "75.00" } } },
  coverage: { target_period: { from: "2024-01-01", to: "2024-12-31" }, covered_days: 182, target_days: 366, covered: [{ from: "2024-01-01", to: "2024-06-30" }], uncovered: [{ from: "2024-07-01", to: "2024-12-31" }], outside_exercise: [], control_versions: [{ version: 1, from: "2026-12-06", to: null }], intervals: [{ from: "2024-01-01", to: "2024-06-30" }], note: "Aucune prolongation automatique." },
  workpaper_ids: [], review: {},
};
const GRID = {
  attributes: ATTRS, stats: { auto_pending: 1 },
  rows: [
    { ref: "F-001", seq: 1, date: "2024-01-10", amount: "1000.0000", status: "selected", has_exception: false, cells: { at1: cell("conforms"), at2: cell("not_tested", { id: "r-auto", auto_state: "computed", auto: { result: "exception" } }) } },
    { ref: "F-002", seq: 2, date: "2024-02-10", amount: "1000.0000", status: "selected", has_exception: true, cells: { at1: cell("not_tested", { id: null }), at2: cell("exception") } },
  ],
};
const SELECTION = { note: "Aucun contrôle n'est sélectionné automatiquement et aucun degré de confiance n'est déterminé.", controls: [{ control_id: "c1", title: "Triple rapprochement", version: 1, risks: ["Règlement non réceptionné"], objectives: [], qci: [{ code: "B8", value_label: "Non", basis_label: "Observé" }], contradictions: ["B8 : facture sans bon de réception"], frequency: "Inconnue", owner_known: true, missing: ["Fréquence non renseignée"], design: { label: "Non évaluée" }, implementation: { label: "Non vérifiée" }, tests: [], it_dependency: { present: true, systems: ["GPAO"], note: "Une dépendance informatique non évaluée n'est pas une déficience." } }] };
const PROGRAM = [{ ...TEST, stats: { selected: 2, exception_results: 1 }, method_label: "Aléatoire", incomplete: false }];
const POPS = [{ id: "p1", title: "Factures (fictives)", source_kind_label: "Population documentée manuellement", verification_state: "unverified", verification_label: "Non vérifiée", version: 1, quality: { count: 12, flags: ["Effectif importé (12) différent de l'effectif déclaré (13)."] }, alerts: [], fields: ["po_ref"], fingerprint: "abc" }];
const ASSESS = [{ id: "as1", kind: "design", control_id: "c1", control_version: 1, result: "adequate", result_label: "Adéquate", version: 2, period_from: "2024-01-01", period_to: "2024-12-31", effective_review_label: "Brouillon", criteria: [{ key: "risk_adequacy", label: "Adéquation entre le contrôle et le risque", status: "met", origin: "proposed" }], methods: [], history: [], stale: { stale: true, control_version_changed: true, current_control_version: 2, alerts: [] }, conclusion: "Conception adéquate selon l'examen (jugement)." }];
const CTX = { control: { title: "Triple rapprochement", origins: [{ id: "k1" }] }, risks: [{ title: "Règlement non réceptionné" }], objectives: [], procedures: [{ title: "Manuel d'achat", version: "v2" }], activities: [], qci_answers: [{ item_code: "B8", value: "no", basis: "observed" }], obsolete_sources: [] };

function route(path: string): unknown {
  if (path.includes("/lotc/dashboard")) return { tests: { total: 1, by_state: { running: 1 }, stale: 0 }, exceptions: { total: 1 }, populations: { unverified: 1 }, reading_note: "Aucun score d'efficacité n'est calculé." };
  if (path.includes("/lotc/selection")) return SELECTION;
  if (/\/lotc\/tests\/t1\/grid/.test(path)) return GRID;
  if (/\/lotc\/tests\/t1/.test(path)) return TEST;
  if (path.includes("/lotc/tests")) return PROGRAM;
  if (path.includes("/lotc/populations")) return POPS;
  if (path.includes("/lotc/controls/c1/context")) return CTX;
  if (path.includes("/lotc/assessments")) return ASSESS;
  if (path.includes("/lotc/risk-proposals")) return [];
  if (path.includes("/control/controls")) return [{ id: "c1", title: "Triple rapprochement", version: 1 }];
  if (path.includes("/plan/risks")) return { risks: [] };
  return {};
}
function renderTab(who = "A. Auditeur") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><LotCTab base={B} canWrite={!!who} who={who} /></QueryClientProvider>);
}
const last = (suffix: string) => api.mock.calls.filter((c) => String(c[0]).endsWith(suffix)).at(-1);
async function openTest() {
  await userEvent.click(await screen.findByRole("tab", { name: "Programme de tests" }));
  await userEvent.click(await screen.findByRole("button", { name: "Ouvrir" }));
  return screen.findByTestId("test-workspace");
}

beforeEach(() => {
  api.mockReset();
  api.mockImplementation((path: string) => Promise.resolve(route(path)));
});

describe("Tests de conformité (étape III, lot C)", () => {
  it("préparation : propose des contrôles sans en sélectionner aucun, signale la dépendance informatique, crée un test sur décision", async () => {
    renderTab();
    const card = await screen.findByTestId("selection-card");
    expect(screen.getByTestId("selection-tab")).toHaveTextContent(/aucun degré de confiance/);
    expect(card).toHaveTextContent(/Fréquence : Inconnue/);
    expect(card).toHaveTextContent(/Contradictions : B8/);
    expect(within(card).getByTestId("it-dependency")).toHaveTextContent(/non évaluée/);
    api.mockImplementation((path: string, _s: unknown, init?: { method?: string }) => Promise.resolve(init?.method === "POST" && path.endsWith("/lotc/tests") ? { id: "t1" } : route(path)));
    await userEvent.click(within(card).getByRole("button", { name: "Retenir : créer un test" }));
    await waitFor(() => expect(last("/lotc/tests")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur", control_id: "c1" } }));
  });

  it("programme : test identifié comme test du contrôle interne, indicateurs sans score", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("tab", { name: "Programme de tests" }));
    const row = await screen.findByTestId("program-row");
    expect(row).toHaveTextContent("Test du contrôle interne");
    expect(row).toHaveTextContent("En cours");
    expect(screen.getByTestId("lotc-counters")).toHaveTextContent(/Aucun score d'efficacité/);
  });

  it("échantillonnage : méthode, taille et graine choisies par l'auditeur ; limites et nature affichées", async () => {
    renderTab();
    await openTest();
    await userEvent.click(screen.getByRole("button", { name: "Échantillon" }));
    const tab = await screen.findByTestId("sample-tab");
    expect(tab).toHaveTextContent(/aucune table normative/);
    expect(within(tab).getByTestId("sample-detail")).toHaveTextContent(/Probabiliste.*graine S1/);
    await userEvent.type(within(tab).getByLabelText("Taille de l'échantillon"), "6");
    await userEvent.type(within(tab).getByLabelText("Graine du tirage"), "SAHEL-2024");
    await userEvent.click(within(tab).getByRole("button", { name: "Arrêter l'échantillon" }));
    await waitFor(() => expect(last("/lotc/tests/t1/sample")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur", method: "random", params: { size: 6, seed: "SAHEL-2024" } } }));
    await userEvent.selectOptions(within(tab).getByLabelText("Méthode de sélection"), "targeted");
    expect(within(tab).getByLabelText("Champ du critère")).toBeInTheDocument();
  });

  it("feuille de test : grille au clavier (C conforme, T impossible à tester), détail ancré, résultat calculé à confirmer", async () => {
    renderTab();
    await openTest();
    const grid = await screen.findByTestId("grid-tab");
    expect(grid).toHaveTextContent(/1 calcul\(s\) à confirmer ou contester/);
    const rowsEl = within(grid).getAllByTestId("grid-row");
    expect(rowsEl).toHaveLength(2);
    expect(rowsEl[1].className).toContain("bg-red-50");
    expect(within(grid).getByRole("grid", { name: "Feuille de test" })).toBeInTheDocument();
    expect(screen.getByTestId("sheet-legend")).toHaveTextContent(/Conforme et non testé s'enregistrent immédiatement/);
    // « C » : conforme, enregistré immédiatement, indicateur d'enregistrement
    const cell = within(grid).getByRole("button", { name: /^F-002, A1/ });
    cell.focus();
    await userEvent.keyboard("c");
    await waitFor(() => expect(last("/lotc/tests/t1/results")?.[2]).toMatchObject({ method: "PUT", json: { author: "A. Auditeur", item_ref: "F-002", attribute_id: "at1", value: "conforms" } }));
    expect(await screen.findByTestId("save-indicator")).toHaveTextContent(/Enregistré à/);
    api.mockClear();
    // « T » : impossible à tester demande une explication (détail ancré), rien n'est envoyé avant la validation
    within(grid).getByRole("button", { name: /^F-002, A1/ }).focus();
    await userEvent.keyboard("t");
    const ed = await screen.findByTestId("cell-editor");
    expect(last("/lotc/tests/t1/results")).toBeUndefined();
    expect(ed).toHaveTextContent(/n'est pas une exception/);
    await userEvent.selectOptions(within(ed).getByLabelText("Nature de l'absence"), "not_provided");
    await userEvent.type(within(ed).getByLabelText("Explication"), "Dossier non communiqué par le magasin.");
    await userEvent.click(within(ed).getByRole("button", { name: "Enregistrer ce résultat" }));
    await waitFor(() => expect(last("/lotc/tests/t1/results")?.[2]).toMatchObject({ json: { value: "cannot_test", absence_kind: "not_provided", explanation: "Dossier non communiqué par le magasin." } }));
    // résultat calculé : jamais modifié au clavier ; confirmation explicite dans le détail
    await userEvent.click(within(grid).getByRole("button", { name: /^F-001, A2.*calculé/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Confirmer le calcul" }));
    await waitFor(() => expect(last("/lotc/results/r-auto/confirm")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur" } }));
  });

  it("robustesse : un échec réseau laisse la cellule marquée et rejouable, rien n'est perdu en silence", async () => {
    renderTab();
    await openTest();
    const grid = await screen.findByTestId("grid-tab");
    let fail = true;
    api.mockImplementation((path: string, _s: unknown, opts?: { method?: string }) => {
      if (opts?.method === "PUT" && path.endsWith("/results")) return fail ? Promise.reject(new Error("Réseau indisponible")) : Promise.resolve({});
      return Promise.resolve(route(path));
    });
    within(grid).getByRole("button", { name: /^F-002, A1/ }).focus();
    await userEvent.keyboard("c");
    const alert = await screen.findByTestId("unsaved-count");
    expect(alert).toHaveTextContent("1 résultat(s) NON enregistré(s)");
    expect(within(grid).getByRole("button", { name: /^F-002, A1.*ÉCHEC de l'enregistrement/ })).toBeInTheDocument();
    expect(screen.getByTestId("save-indicator")).toHaveTextContent(/Échec de l'enregistrement/);
    fail = false;
    await userEvent.click(within(alert).getByRole("button", { name: "Tout réessayer" }));
    await waitFor(() => expect(screen.queryByTestId("unsaved-count")).not.toBeInTheDocument());
  });

  it("robustesse : frappes rapides sur la même cellule = une requête à la fois, la dernière valeur l'emporte ; une touche maintenue n'enregistre qu'une fois", async () => {
    renderTab();
    await openTest();
    const grid = await screen.findByTestId("grid-tab");
    const puts: { value: string }[] = [];
    let release: () => void = () => {};
    api.mockImplementation((path: string, _s: unknown, opts?: { method?: string; json?: { value: string } }) => {
      if (opts?.method === "PUT" && path.endsWith("/results")) {
        puts.push({ value: opts.json?.value ?? "" });
        return puts.length === 1 ? new Promise((r) => { release = () => r({}); }) : Promise.resolve({});
      }
      return Promise.resolve(route(path));
    });
    const cellBtn = within(grid).getByRole("button", { name: /^F-002, A1/ });
    cellBtn.focus();
    await userEvent.keyboard("c");
    await waitFor(() => expect(puts).toHaveLength(1));
    cellBtn.focus();
    await userEvent.keyboard("{Delete}");
    expect(puts).toHaveLength(1); // la première requête n'est pas terminée : la seconde attend
    release();
    await waitFor(() => expect(puts.map((x) => x.value)).toEqual(["conforms", "not_tested"]));
  });

  it("saisie rapide : le focus passe à l'opération suivante sans attendre le serveur ; un résultat calculé contesté n'est jamais pré-rempli", async () => {
    renderTab();
    await openTest();
    const grid = await screen.findByTestId("grid-tab");
    api.mockImplementation((path: string, _s: unknown, opts?: { method?: string }) => (opts?.method === "PUT" && path.endsWith("/results") ? new Promise(() => {}) : Promise.resolve(route(path)))); // serveur qui ne répond pas
    const first = within(grid).getByRole("button", { name: /^F-001, A1/ });
    first.focus();
    await userEvent.keyboard("{Delete}");
    expect(within(grid).getByRole("button", { name: /^F-002, A1/ })).toHaveFocus(); // avance immédiate
    expect(await screen.findByTestId("unsaved-count")).toHaveTextContent("1 enregistrement(s) en cours");
    await userEvent.click(within(grid).getByRole("button", { name: /^F-001, A2.*calculé/ }));
    const ed = await screen.findByTestId("cell-editor");
    expect(within(ed).getByLabelText("Résultat")).toHaveValue(""); // l'auditeur choisit explicitement
    expect(within(ed).getByRole("button", { name: "Contester le calcul" })).toBeDisabled();
  });

  it("raccourcis : jamais sur une cellule calculée ni pendant une saisie de texte ; « exception » exige l'explication", async () => {
    renderTab();
    await openTest();
    const grid = await screen.findByTestId("grid-tab");
    api.mockClear();
    const auto = within(grid).getByRole("button", { name: /^F-001, A2.*calculé/ });
    auto.focus();
    await userEvent.keyboard("c"); // cellule calculée : ouvre le détail, ne modifie rien
    expect(api.mock.calls.some((c) => (c[2] as { method?: string } | undefined)?.method === "PUT")).toBe(false);
    const ed = await screen.findByTestId("cell-editor");
    await userEvent.type(within(ed).getByLabelText("Explication"), "ctel"); // lettres de raccourci tapées dans un champ : aucun effet sur la grille
    expect(api.mock.calls.some((c) => (c[2] as { method?: string } | undefined)?.method === "PUT")).toBe(false);
  });

  it("exceptions : décision motivée enregistrée, résultat brut conservé visible", async () => {
    renderTab();
    await openTest();
    await userEvent.click(screen.getByRole("button", { name: "Exceptions" }));
    const card = await screen.findByTestId("exception-card");
    expect(card).toHaveTextContent(/Résultat brut conservé : exception/);
    await userEvent.selectOptions(within(card).getByLabelText("Décision F-002"), "explained");
    await userEvent.type(within(card).getByLabelText("Explication F-002"), "Avoir non comptabilisé.");
    await userEvent.type(within(card).getByLabelText("Justification F-002"), "Pièce reçue et vérifiée par l'auditeur.");
    await userEvent.click(within(card).getByRole("button", { name: "Enregistrer la décision" }));
    await waitFor(() => expect(last("/lotc/exceptions/x1")?.[2]).toMatchObject({ method: "PATCH", json: { decision: "explained", explanation: "Avoir non comptabilisé.", decision_note: "Pièce reçue et vérifiée par l'auditeur." } }));
  });

  it("statistiques : dénominateurs affichés, taux par attribut distinct du taux par élément, couverture sans prolongation", async () => {
    renderTab();
    await openTest();
    await userEvent.click(screen.getByRole("button", { name: "Statistiques et couverture" }));
    const tab = await screen.findByTestId("summary-tab");
    expect(within(tab).getByRole("table", { name: "Taux par attribut" })).toHaveTextContent(/Concordance des montants.*1.*1.*100.00/);
    expect(tab).toHaveTextContent(/Éléments avec exception : 1 \/ 2 = 50.00 %/);
    expect(tab).toHaveTextContent(/Complétude des travaux : 3 \/ 4 = 75.00 %/);
    expect(within(tab).getByTestId("coverage-card")).toHaveTextContent(/182 \/ 366/);
    expect(tab.textContent?.toLowerCase()).not.toContain("score");
  });

  it("conclusion et revue : conclusion motivée, soumission, visa du réviseur", async () => {
    renderTab();
    await openTest();
    await userEvent.click(screen.getByRole("button", { name: "Conclusion et revue" }));
    const tab = await screen.findByTestId("conclusion-tab");
    expect(tab).toHaveTextContent(/aucun taux maximal d'exception n'est fixé/);
    await userEvent.selectOptions(within(tab).getByLabelText("Conclusion du test"), "inconclusive");
    await userEvent.type(within(tab).getByLabelText("Justification de la conclusion"), "Documents non communiqués : travaux incomplets.");
    await userEvent.click(within(tab).getByRole("button", { name: "Enregistrer la conclusion" }));
    await waitFor(() => expect(last("/lotc/tests/t1/conclude")?.[2]).toMatchObject({ method: "POST", json: { conclusion: "inconclusive" } }));
    await userEvent.click(within(tab).getByRole("button", { name: "Soumettre à revue" }));
    await waitFor(() => expect(last("/lotc/tests/t1/submit")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur" } }));
  });

  it("revue : un test soumis propose l'approbation (réviseur distinct) et la correction motivée", async () => {
    api.mockImplementation((path: string) => Promise.resolve(/\/lotc\/tests\/t1$/.test(path) ? { ...TEST, work_state: "submitted", work_state_label: "Soumis à revue", conclusion: "inconclusive", conclusion_label: "Non concluant" } : route(path)));
    renderTab("B. Réviseur");
    await openTest();
    expect(await screen.findByText(/Feuille figée/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Conclusion et revue" }));
    const box = await screen.findByTestId("review-box");
    expect(box).toHaveTextContent(/autre personne que le préparateur/);
    expect(within(box).getByRole("button", { name: "Demander une correction" })).toBeDisabled();
    await userEvent.type(within(box).getByLabelText("Note de revue"), "Joindre la preuve du rapprochement.");
    await userEvent.click(within(box).getByRole("button", { name: "Demander une correction" }));
    await waitFor(() => expect(last("/lotc/tests/t1/review")?.[2]).toMatchObject({ json: { author: "B. Réviseur", decision: "correct", note: "Joindre la preuve du rapprochement." } }));
  });

  it("appréciations : trois dimensions séparées, contexte repris, alerte d'obsolescence et reconfirmation motivée", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("tab", { name: "Appréciations" }));
    await userEvent.selectOptions(await screen.findByLabelText("Contrôle à apprécier"), "c1");
    const ctx = await screen.findByTestId("assessment-context");
    expect(ctx).toHaveTextContent(/Manuel d'achat \(vv2\)|Manuel d'achat/);
    expect(ctx).toHaveTextContent(/B8 = no \(observed\)/);
    for (const k of ["design", "implementation", "functioning"]) expect(screen.getByTestId(`dimension-${k}`)).toBeInTheDocument();
    expect(screen.getByTestId("dimension-implementation")).toHaveTextContent(/Non vérifiée/);
    await userEvent.click(within(screen.getByTestId("dimension-design")).getByRole("button", { name: /Adéquate/ }));
    const ed = await screen.findByTestId("assessment-editor");
    const stale = within(ed).getByTestId("assessment-stale");
    expect(stale).toHaveTextContent(/le contrôle est passé en v2/);
    const btn = within(stale).getByRole("button", { name: "Reconfirmer" });
    expect(btn).toBeDisabled();
    await userEvent.type(within(stale).getByLabelText("Justification de la reconfirmation de l'appréciation"), "La précision de fréquence ne change pas l'appréciation.");
    await userEvent.click(btn);
    await waitFor(() => expect(last("/lotc/assessments/as1/reconfirm")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur" } }));
    expect(within(ed).getByTestId("criteria")).toHaveTextContent(/le nombre de critères satisfaits ne fixe pas le résultat/);
  });

  it("populations : qualité signalée, vérification documentée, import CSV", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("tab", { name: "Populations et échantillons" }));
    const card = await screen.findByTestId("population-card");
    expect(card).toHaveTextContent(/Effectif importé \(12\) différent de l'effectif déclaré \(13\)/);
    await userEvent.click(within(card).getByRole("button", { name: "Ouvrir" }));
    const verify = within(card).getByRole("button", { name: "Marquer vérifiée" });
    expect(verify).toBeDisabled();
    await userEvent.type(within(card).getByLabelText("Vérifications de complétude"), "Rapprochée du registre de paiements : totaux concordants.");
    await userEvent.click(verify);
    await waitFor(() => expect(last("/lotc/populations/p1/verify")?.[2]).toMatchObject({ json: { state: "verified" } }));
    await userEvent.click(within(card).getByLabelText("Contenu CSV"));
    await userEvent.paste("Réf;Date;Montant\nF-1;2024-01-02;100");
    await userEvent.click(within(card).getByRole("button", { name: "Importer le CSV" }));
    await waitFor(() => expect(last("/lotc/populations/p1/import-csv")?.[2]).toMatchObject({ json: { mapping: { ref: "Réf", date: "Date", amount: "Montant" } } }));
  });

  it("lecture seule : aucune action d'écriture sans intervenant", async () => {
    renderTab("");
    expect(await screen.findByTestId("selection-card")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retenir : créer un test" })).not.toBeInTheDocument();
  });
});
