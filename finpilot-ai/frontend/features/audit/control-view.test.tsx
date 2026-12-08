import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ControlView } from "./control-view";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));

const B = "/organizations/o1/audits/a1";
const CAV = ["L'absence de preuve ne permet jamais une conclusion positive ; une information inconnue n'est pas une réponse négative.", "Aucune efficacité n'est calculée."];
const GAPS = { risk_no_control: "Aucun contrôle identifié rattaché à ce risque" };
const CAND = {
  id: "k1", kind: "process_node", kind_label: "Cartographie", basis: "declared", text: "Triple rapprochement avant paiement", context: { process_title: "Cycle achats", activity: "Traitement de la facture" },
  source_ref: { label: "Cycle achats › Traitement de la facture", version: "v1" }, cycle_key: "purchases", state: "candidate", state_label: "À traiter", control_id: null,
  source_state: "up_to_date", source_state_label: "À jour", text_history: [], link_history: [], similar_controls: [{ id: "c9", title: "Rapprochement facture, commande, réception", score: 0.7 }],
};
const CTL = {
  id: "c1", title: "Triple rapprochement avant paiement", control_type: "unknown", control_type_label: "Type non déterminé", execution_mode: "unknown", execution_mode_label: "Mode non déterminé",
  design_status: "not_assessed", implementation_status: "not_verified", operating_status: "not_tested", review_state: "validated", version: 2, history: [], risk_ids: [], objective_ids: [],
  affected_cycles: ["purchases"], source_refs: [{ candidate_id: "k1", source_version: "v1" }], identification_status: "identified",
  origins: [{ ...CAND, state: "linked", source_state: "modified", source_state_label: "Source modifiée", source_ref: { label: "Cycle achats › Traitement de la facture", version: "v2" } }],
  source_alerts: [{ candidate_id: "k1", state: "modified", state_label: "Source modifiée", label: "Cycle achats › Traitement de la facture", previous_text: "Triple rapprochement", current_text: "Triple rapprochement ET visa" }],
};
const DASH = {
  pending_sync: { new: 0, changed: 1, missing: 0, total: 1 },
  step2_dossier: { status: "validated", version: 1, needs_review: true, changed_modules: ["processes"] },
  risks: { total: 2, with_objective: 1, with_control: 1 }, objectives: {},
  controls: { total: 1, design_not_assessed: 1, implementation_not_verified: 1, operating_not_tested: 1 },
  candidates: { by_state: { candidate: 3, linked: 1 }, unlinked_source_changes: 1 }, legacy: { pending: 1, resumed: 0, positive_historical: 1 },
  alerts: [{ state_label: "Source modifiée", control: "Triple rapprochement avant paiement", label: "Cycle achats", control_id: "c1" }],
  gap_counts: { risk_no_control: 1 }, gap_labels: GAPS, gap_note: "Les lacunes sont documentaires : ce ne sont pas des faiblesses.", caveats: CAV,
  referential: { version: "lot-a-0.1", status: "Référentiel PROPOSÉ par FinPilot : non validé par un professionnel." },
};
const MATRIX = {
  projection: true, note: "Projection calculée à la demande : ce n'est pas une source de données.", gap_note: "Les lacunes sont documentaires : ce ne sont pas des faiblesses.", gap_labels: GAPS, gap_counts: { risk_no_control: 1 }, caveats: CAV,
  by_risk: [{ risk: { id: "r1", title: "Règlement non réceptionné", cycle_key: "purchases", inherent_level: "moderate" }, objectives: [], controls: [], gaps: [{ code: "risk_no_control", label: GAPS.risk_no_control }] }],
};
const LEGACY = {
  legacy_total: 1, strategy: ["Les anciennes saisies restent lisibles et intactes."],
  items: [{ ...CAND, id: "k2", kind: "legacy_control", kind_label: "Ancienne saisie", basis: "historical", text: "Visa du comptable avant paiement", legacy: { risk_text: "Paiement sans réception", risk_level: "high", design: "effective", operating: "effective" }, historical_positive: true, reconfirmation: "Appréciation historique non reprise : à refaire sur les preuves actuelles.", similar_controls: [], similar_risks: [] }],
};

function route(path: string): unknown {
  if (path.includes("/control/dashboard")) return DASH;
  if (path.includes("/control/candidates")) return [CAND];
  if (path.includes("/control/controls")) return [CTL];
  if (path.includes("/control/objectives")) return [];
  if (path.includes("/control/matrix")) return MATRIX;
  if (path.includes("/control/legacy")) return LEGACY;
  if (path.includes("/plan/risks")) return { risks: [{ id: "r1", title: "Règlement non réceptionné" }] };
  return {};
}

function renderView(author = "A. Auditeur", open = true) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><ControlView base={B} open={open} author={author} /></QueryClientProvider>);
}

/** Ouvre un outil : d'abord l'étape qui le contient, puis l'outil (parcours en 4 étapes). */
async function open(step: string, tool: string) {
  await userEvent.click(await screen.findByRole("tab", { name: new RegExp(step) }));
  await userEvent.click(await screen.findByRole("button", { name: tool }));
}

beforeEach(() => {
  api.mockReset();
  api.mockImplementation((path: string) => Promise.resolve(route(path)));
});

describe("Évaluation du contrôle interne (étape III, lot A)", () => {
  it("tableau de bord : référentiel proposé, statuts non évalués, alertes de source, aucune efficacité", async () => {
    renderView();
    expect(await screen.findByText(/Référentiel PROPOSÉ/)).toBeInTheDocument();
    expect(screen.getByText(/Conception non évaluée : 1 · mise en œuvre non vérifiée : 1 · fonctionnement non testé : 1/)).toBeInTheDocument();
    const alerts = screen.getByTestId("source-alerts");
    expect(within(alerts).getByText("Source modifiée")).toBeInTheDocument();
    expect(screen.getByText(/dossier de l'étape II a été modifié/)).toBeInTheDocument();
    expect(screen.getByTestId("pending-sync")).toHaveTextContent(/1 modifié\(s\)/);
    expect(screen.getByText(/ne permet jamais une conclusion positive/)).toBeInTheDocument();
    expect(screen.queryByText(/efficace/i)).not.toBeInTheDocument();
  });

  it("parcours guidé : 4 étapes nommées, fil d'ariane, prochaine action suggérée cliquable", async () => {
    renderView();
    const nav = await screen.findByRole("navigation", { name: /Parcours de l'évaluation/ });
    for (const t of ["Préparer", "Évaluer", "Conclure", "Valider"]) expect(within(nav).getByText(t)).toBeInTheDocument();
    expect(within(nav).queryByText(/LOT [A-G]/i)).not.toBeInTheDocument();
    const next = await screen.findByTestId("next-action");
    await userEvent.click(within(next).getByRole("button"));
    expect(await screen.findByTestId("control-breadcrumb")).toHaveTextContent(/Étape 1 · Préparer/);
  });

  it("synchronisation : envoie l'auteur et affiche le résultat", async () => {
    api.mockImplementation((path: string, _s: unknown, init?: { method?: string; json?: unknown }) =>
      Promise.resolve(init?.method === "POST" && path.endsWith("/control/sync") ? { created: 5, modified: 0, deleted: 0, replaced: 0, inaccessible: 0 } : route(path)));
    renderView();
    await userEvent.click(await screen.findByRole("button", { name: "Synchroniser avec l'étape II" }));
    await waitFor(() => expect(screen.getByText(/5 nouveau\(x\)/)).toBeInTheDocument());
    const call = api.mock.calls.find((c) => String(c[0]).endsWith("/control/sync"));
    expect(call?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur" } });
  });

  it("candidats : formulation d'origine, proposition de rapprochement non automatique, confirmation par l'auditeur", async () => {
    renderView();
    await open("Préparer", "Contrôles candidats");
    const card = await screen.findByTestId("candidate-card");
    expect(within(card).getByText("Triple rapprochement avant paiement", { selector: "p" })).toBeInTheDocument();
    expect(within(card).getByTestId("similar-proposals")).toHaveTextContent(/non une identité/);
    api.mockClear();
    await userEvent.click(within(card).getByRole("button", { name: "Confirmer comme contrôle" }));
    await waitFor(() => expect(api.mock.calls.some((c) => String(c[0]).endsWith("/control/candidates/k1/confirm"))).toBe(true));
    expect(api.mock.calls.find((c) => String(c[0]).endsWith("/confirm"))?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur" } });
  });

  it("écarter un candidat exige un motif", async () => {
    renderView();
    await open("Préparer", "Contrôles candidats");
    const card = await screen.findByTestId("candidate-card");
    await userEvent.click(within(card).getByRole("button", { name: /Autres actions/ }));
    const reject = within(card).getByRole("button", { name: /Écarter/ });
    expect(reject).toBeDisabled();
    await userEvent.type(within(card).getByLabelText("Motif ou note"), "Doublon avec une autre formulation");
    expect(reject).toBeEnabled();
  });

  it("registre : statuts indépendants, provenance avec versions et alerte à prendre en compte", async () => {
    renderView();
    await open("Préparer", "Registre des contrôles");
    await userEvent.click(await screen.findByRole("button", { name: "Triple rapprochement avant paiement" }));
    const detail = await screen.findByTestId("control-detail");
    expect(within(detail).getByTestId("independent-statuses")).toHaveTextContent("Conception : non évaluée · Mise en œuvre : non vérifiée · Fonctionnement : non testé");
    const prov = within(detail).getByTestId("provenance-panel");
    expect(prov).toHaveTextContent(/version liée : v1 · version courante : v2/);
    expect(within(prov).getByRole("alert")).toHaveTextContent(/Triple rapprochement ET visa/);
    api.mockClear();
    await userEvent.click(within(prov).getByRole("button", { name: "Prendre en compte le changement" }));
    await waitFor(() => expect(api.mock.calls.some((c) => String(c[0]).endsWith("/control/candidates/k1/acknowledge"))).toBe(true));
    expect(within(detail).getByText(/Cycles concernés/)).toHaveTextContent("Achats");
  });

  it("matrice : projection documentaire, lacunes non assimilées à des faiblesses", async () => {
    renderView();
    await open("Conclure", "Matrice risques / contrôles");
    const m = await screen.findByTestId("matrix-tab");
    expect(within(m).getByText(/ce n'est pas une source de données/)).toBeInTheDocument();
    const row = within(m).getByTestId("matrix-risk-row");
    const gap = within(row).getByText("Aucun contrôle identifié rattaché à ce risque");
    expect(gap).toHaveAttribute("title", expect.stringContaining("pas une faiblesse"));
    expect(within(m).getByRole("button", { name: "Par processus" })).toBeInTheDocument();
  });

  it("reprise de l'historique : appréciation positive à reconfirmer, jamais validée", async () => {
    renderView();
    await open("Préparer", "Reprise de l'historique");
    const item = await screen.findByTestId("legacy-item");
    expect(item).toHaveTextContent(/à refaire sur les preuves actuelles/);
    expect(item).toHaveTextContent(/conception effective/);
    expect(within(item).getByRole("button", { name: "Confirmer comme contrôle" })).toBeInTheDocument();
  });

  it("lecture seule : sans intervenant ou mission clôturée, aucune action d'écriture", async () => {
    renderView("", true);
    await open("Préparer", "Contrôles candidats");
    await screen.findByTestId("candidate-card");
    expect(screen.queryByRole("button", { name: "Confirmer comme contrôle" })).not.toBeInTheDocument();
    expect(screen.getByText(/Renseignez le champ Intervenant/)).toBeInTheDocument();
  });
});
