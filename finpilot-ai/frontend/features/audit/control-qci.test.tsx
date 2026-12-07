import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { QciTab } from "./control-qci";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));

const B = "/organizations/o1/audits/a1";
const NOTE = "Formulations PROPOSÉES par FinPilot : elles ne reproduisent pas le document métier.";
const ANSWER_ALERT = {
  id: "an1", value: "yes", value_label: "Oui", basis: "declared", basis_label: "Déclaratif", flag: null, declared_by: "Resp. achats", observation: "Déclaré", justification: null, source_refs: [{ kind: "interview", id: "iv1", ref: "q8" }],
  evidence_ids: [], control_ids: ["c1"], risk_ids: ["r1"], objective_ids: [], contradiction_refs: [], missing_info: [], no_control_identified: false, answered_at: "2026-12-06T10:00:00", item_version: 1, review_state: "reviewed",
  effective_review_state: "to_review", effective_review_label: "À revoir après modification", needs_review: true, question_changed: false, history: [{ at: "2026-12-06T10:00:00", by: "A", action: "answer", previous: { value: "no", basis: "observed" } }],
  source_alerts: [{ kind: "interview", kind_label: "Entretien", id: "iv1", ref: "q8", state: "modified", state_label: "Source modifiée", label: "Entretien achats", previous_text: "Triple rapprochement", current_text: "Rapprochement en deux temps" }],
};
const ITEM = (code: string, answer: unknown = null) => ({
  id: `i-${code}`, code, kind: "library", theme_key: code, domain: code[0], domain_label: "Achats et fournisseurs", question: `Question ${code} ?`, origin: "finpilot_proposal", origin_label: "Proposée par FinPilot", version: 1, library_version: 1,
  cycle_keys: ["purchases"], transversal: false, scope_state: "proposed", answer, assertion_labels: ["Occurrence"], typical_evidence: ["États de rapprochement"], suggested_followups: [], instructions: "Suivre une opération.",
});
const DASH = {
  instantiated: true, library_status: NOTE, counts: { yes: 1, no: 0, na: 0, not_filled: 62, declared: 1, documented: 0, observed: 0, corroborated: 0, open_contradictions: 1, with_missing_info: 0, source_changed: 1, needs_review: 1, investigating: 0, insufficient: 0, not_linked: 0, followups_open: 0 },
  progress: { applicable: 63, answered: 1, percent: 2 }, by_cycle: { purchases: { label: "Achats et fournisseurs", answered: 1, applicable: 10, percent: 10, plan_status: "included" } }, by_domain: { B: { label: "Achats et fournisseurs", answered: 1, applicable: 10, percent: 10 } },
  contradictions: { total: 1, step2_without_cycle: 2 },
  reading_note: "L'avancement mesure la complétude documentaire, pas l'efficacité des contrôles : un questionnaire rempli à 100 % ne signifie pas que le contrôle interne est efficace.",
};
const DETAIL = {
  ...ITEM("B8", ANSWER_ALERT), previous_id: "i-B7", next_id: "i-B9", followups: [], objective_candidates: [{ id: "o1", title: "Tout paiement correspond à une réception" }], states_note: "Une réponse « Oui » reste déclarative.",
  linked: { controls: [{ id: "c1", title: "Triple rapprochement", version: 1, review_state: "draft" }], risks: [{ id: "r1", title: "Règlement non réceptionné" }], objectives: [] },
  knowledge: {
    note: "Informations déjà saisies à l'étape II. FinPilot ne propose aucune réponse.", basis_labels: { planned: "Prévu", declared: "Déclaré", observed: "Observé", documented: "Documenté", corroborated: "Corroboré", contradictory: "Contradictoire" }, unknown: [], controls: [{ id: "c1", title: "Triple rapprochement", why: "même cycle" }],
    by_basis: {
      planned: [{ kind: "procedure", kind_label: "Procédure", label: "Manuel d'achat (v2)", text: "Traitement de la facture", source_ref: { kind: "procedure", id: "p1", ref: "" } }],
      declared: [{ kind: "interview", kind_label: "Entretien", label: "Entretien achats", text: "Rapprochement avant paiement", source_ref: { kind: "interview", id: "iv1", ref: "q8" } }, { kind: "interview", kind_label: "Entretien", label: "Entretien comptable", text: "Facture et bon de commande seulement", source_ref: { kind: "interview", id: "iv2", ref: "q8" } }],
      observed: [], documented: [], corroborated: [],
      contradictory: [{ kind: "observation", id: "ob1", kind_label: "Observation", label: "Facture sans bon de réception", text: "F-2024-0912 payée sans bon de réception", source_ref: { kind: "observation", id: "ob1", ref: "" } }],
    },
  },
};
const READY = { note: "Propositions de préparation : aucun test n'est créé.", proposals: [{ control_id: "c1", title: "Triple rapprochement", version: 1, risks: ["Règlement non réceptionné"], objectives: [], questions: [{ code: "B8", value_label: "Oui", basis_label: "Déclaratif" }], contradictions: ["B8 : Facture sans bon de réception"], frequency: "Inconnue", owner_known: true, period: "2024-01-01 → 2024-12-31", expected_documents: [], missing: ["Fréquence non renseignée"], justification: "Réponses uniquement déclaratives : non corroborées", decision: null }] };

let instantiated = true;
function route(path: string): unknown {
  if (path.includes("/qci/dashboard")) return { ...DASH, instantiated };
  if (path.includes("/qci/review")) return { status_label: "Brouillon", version: 0 };
  if (path.includes("/qci/lot-c-readiness")) return READY;
  if (path.includes("/untagged")) return [{ kind: "observation", kind_label: "Observation", id: "ob9", ref: "", label: "Facture sans réception", text: "Aucun bon de réception." }];
  if (/\/qci\/items\/i-B8/.test(path)) return DETAIL;
  if (path.includes("/qci/items")) return [ITEM("B7"), ITEM("B8", ANSWER_ALERT), ITEM("B9")];
  if (path.includes("/control/controls")) return [{ id: "c1", title: "Triple rapprochement" }];
  if (path.includes("/plan/risks")) return { risks: [{ id: "r1", title: "Règlement non réceptionné" }] };
  return {};
}
function renderTab(who = "A. Auditeur") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><QciTab base={B} canWrite={!!who} who={who} /></QueryClientProvider>);
}
const lastCall = (suffix: string) => api.mock.calls.filter((c) => String(c[0]).endsWith(suffix)).at(-1);

beforeEach(() => {
  instantiated = true;
  api.mockReset();
  api.mockImplementation((path: string) => Promise.resolve(route(path)));
});

describe("Questionnaire de contrôle interne (étape III, lot B)", () => {
  it("avant instanciation : explique la provenance et n'invente aucune réponse", async () => {
    instantiated = false;
    renderTab();
    const box = await screen.findByTestId("qci-instantiate");
    expect(box).toHaveTextContent(/ne reproduisent pas/);
    expect(box).toHaveTextContent(/aucune réponse n'est préremplie/);
    await userEvent.click(within(box).getByRole("button", { name: "Instancier le questionnaire" }));
    await waitFor(() => expect(lastCall("/control/qci/instantiate")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur" } }));
  });

  it("tableau de bord : complétude documentaire, aucun score d'efficacité", async () => {
    renderTab();
    const d = await screen.findByTestId("qci-dashboard");
    expect(d).toHaveTextContent("1 / 63");
    expect(d).toHaveTextContent(/complétude, pas efficacité/);
    expect(d).toHaveTextContent(/Contradictions ouvertes 1 · informations manquantes 0 · sources modifiées 1/);
    expect(d).toHaveTextContent(/pas l'efficacité des contrôles/);
    expect(d.textContent?.toLowerCase()).not.toContain("score");
  });

  it("vue tabulaire : colonnes Oui / Non / N-A / Non renseigné, fondement, revue et alertes", async () => {
    renderTab();
    const table = await screen.findByRole("table", { name: "Questionnaire de contrôle interne" });
    for (const h of ["N°", "Question", "Oui", "Non", "N-A", "Non renseigné", "Observations", "Risques", "Contrôles", "Fondement", "Revue"]) expect(within(table).getByRole("columnheader", { name: h })).toBeInTheDocument();
    const rowsEl = within(table).getAllByTestId("qci-row");
    expect(rowsEl).toHaveLength(3);
    const b8 = rowsEl[1];
    expect(b8).toHaveTextContent("Déclaratif");
    expect(b8).toHaveTextContent("À revoir après modification");
    expect(within(b8).getAllByText("●")).toHaveLength(1);
    expect(rowsEl[0].textContent).toContain("●"); // question non renseignée : la colonne « Non renseigné » est marquée, jamais « Non »
  });

  it("filtres : envoie les critères à l'API", async () => {
    renderTab();
    await screen.findByRole("table");
    await userEvent.selectOptions(screen.getByLabelText("Filtre par domaine"), "B");
    await userEvent.selectOptions(screen.getByLabelText("Filtre par réponse"), "not_filled");
    await waitFor(() => expect(api.mock.calls.some((c) => /qci\/items\?.*domain=B.*value=not_filled/.test(String(c[0])))).toBe(true));
    expect(screen.getByRole("link", { name: /Exporter en PDF \(filtre actif\)/ })).toHaveAttribute("href", expect.stringContaining("export.pdf?domain=B"));
  });

  it("détail : informations de l'étape II par nature, contradiction visible, aucune réponse suggérée", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("button", { name: "Ouvrir la question B8" }));
    const det = await screen.findByTestId("qci-detail");
    const k = within(det).getByTestId("knowledge-panel");
    expect(k).toHaveTextContent(/ne propose aucune réponse/);
    for (const h of ["Prévu (1)", "Déclaré (2)", "Observé (0)", "Documenté (0)", "Corroboré (0)", "Contradictoire (1)"]) expect(within(k).getByRole("heading", { name: h })).toBeInTheDocument();
    expect(within(k).getByText("Facture sans bon de réception")).toBeInTheDocument();
    expect(within(det).getByTestId("linked-panel")).toHaveTextContent(/Contrôle : Triple rapprochement/);
    expect(within(det).getByText(/Formulation proposée par FinPilot/)).toBeInTheDocument();
    expect(within(det).getByRole("button", { name: "Suivante →" })).toBeEnabled();
  });

  it("détail ancré à côté du tableau : la liste garde sa position, le tableau se resserre, Échap ferme", async () => {
    renderTab();
    const table = await screen.findByRole("table", { name: "Questionnaire de contrôle interne" });
    expect(within(table).getByRole("columnheader", { name: "Observations" })).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Ouvrir la question B8" }));
    const panel = await screen.findByRole("complementary", { name: "Question B8" });
    expect(screen.getByRole("table", { name: "Questionnaire de contrôle interne" })).toBeInTheDocument(); // toujours visible
    expect(within(screen.getByRole("table", { name: "Questionnaire de contrôle interne" })).queryByRole("columnheader", { name: "Observations" })).not.toBeInTheDocument();
    expect(within(panel).getByTestId("answer-more")).toBeInTheDocument(); // compléments repliés par défaut : essentiel d'abord
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("complementary", { name: "Question B8" })).not.toBeInTheDocument();
  });

  it("détail : alerte de source modifiée et reconfirmation motivée", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("button", { name: "Ouvrir la question B8" }));
    const al = await screen.findByTestId("answer-alerts");
    expect(al).toHaveTextContent(/Réponse à revoir : une source a changé/);
    expect(al).toHaveTextContent(/« Triple rapprochement » → « Rapprochement en deux temps »/);
    const btn = within(al).getByRole("button", { name: "Reconfirmer la réponse" });
    expect(btn).toBeDisabled();
    await userEvent.type(within(al).getByLabelText("Justification de la reconfirmation"), "Relu : la réponse reste fondée.");
    await userEvent.click(btn);
    await waitFor(() => expect(lastCall("/qci/items/i-B8/reconfirm")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur", justification: "Relu : la réponse reste fondée." } }));
  });

  it("détail : enregistre une réponse avec fondement et sources choisies ; historique accessible", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("button", { name: "Ouvrir la question B8" }));
    const form = await screen.findByTestId("answer-form");
    await userEvent.click(within(form).getByRole("radio", { name: "Non" }));
    await userEvent.selectOptions(within(form).getByLabelText("Fondement de la réponse"), "observed");
    const obs = within(within(form).getByLabelText("Contradictoire")).getByRole("checkbox", { name: /Utiliser comme source/ });
    await userEvent.click(obs);
    await userEvent.click(within(form).getByRole("checkbox", { name: "Facture sans bon de réception" })); // divergence observée conservée visible
    await userEvent.type(within(form).getByLabelText("Observations"), " Facture payée sans bon de réception.");
    await userEvent.click(within(form).getByRole("button", { name: "Enregistrer la réponse" }));
    await waitFor(() => expect(lastCall("/qci/items/i-B8/answer")?.[2]).toMatchObject({ method: "PUT" }));
    const body = (lastCall("/qci/items/i-B8/answer")?.[2] as { json: Record<string, unknown> }).json;
    expect(body).toMatchObject({ author: "A. Auditeur", value: "no", basis: "observed", control_ids: ["c1"], risk_ids: ["r1"] });
    expect(body.sources).toEqual(expect.arrayContaining([{ kind: "interview", id: "iv1", ref: "q8" }, { kind: "observation", id: "ob1", ref: "" }]));
    expect(String(body.observation)).toContain("sans bon de réception");
    expect(body.contradictions).toEqual([{ kind: "observation", id: "ob1" }]);
    expect(screen.getByTestId("history-panel")).toHaveTextContent("Historique de la réponse (1)");
  });

  it("détail : création d'une demande complémentaire liée à la question", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("button", { name: "Ouvrir la question B8" }));
    const fu = await screen.findByTestId("followups-panel");
    expect(fu).toHaveTextContent(/aucun test ni examen n'est réalisé/);
    await userEvent.selectOptions(within(fu).getByLabelText("Type de demande"), "doc_request");
    await userEvent.type(within(fu).getByLabelText("Intitulé de la demande"), "Demander le bon de réception");
    await userEvent.click(within(fu).getByRole("button", { name: "Créer la demande" }));
    await waitFor(() => expect(lastCall("/qci/followups")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur", item_id: "i-B8", kind: "doc_request", title: "Demander le bon de réception" } }));
  });

  it("préparation du LOT C : propositions sans test ni échantillon, décision de l'auditeur", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("button", { name: "Préparation des tests" }));
    const card = await screen.findByTestId("readiness-card");
    expect(card).toHaveTextContent(/Fréquence : Inconnue/);
    expect(card).toHaveTextContent(/Réponses uniquement déclaratives/);
    expect(card).toHaveTextContent(/Contradictions : B8/);
    expect(screen.getByTestId("readiness-panel")).toHaveTextContent(/aucun test n'est créé/);
    expect(within(card).getByRole("button", { name: /Écarter/ })).toBeDisabled();
    await userEvent.click(within(card).getByRole("button", { name: "Retenir" }));
    await waitFor(() => expect(lastCall("/lot-c-readiness/c1/decide")?.[2]).toMatchObject({ json: { decision: "retain" } }));
  });

  it("lecture seule : sans intervenant, aucune action d'écriture", async () => {
    renderTab("");
    await userEvent.click(await screen.findByRole("button", { name: "Ouvrir la question B8" }));
    await screen.findByTestId("qci-detail");
    expect(screen.queryByRole("button", { name: "Enregistrer la réponse" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reconfirmer la réponse" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Créer la demande" })).not.toBeInTheDocument();
  });

  it("contradictions : le périmètre filtré ne s'attribue pas celles qui n'ont pas de cycle", async () => {
    renderTab();
    await screen.findByTestId("qci-dashboard");
    expect(screen.getByTestId("contradictions-scope")).toHaveTextContent(/2 contradiction\(s\) de l'étape II sans cycle ne sont attribuées à aucun cycle/);
    await userEvent.selectOptions(screen.getByLabelText("Filtre par cycle"), "purchases");
    await waitFor(() => expect(api.mock.calls.some((c) => /qci\/dashboard\?.*cycle=purchases/.test(String(c[0])))).toBe(true));
    expect(await screen.findByText(/seules les contradictions de ce cycle sont comptées/)).toBeInTheDocument();
  });

  it("association assistée d'un élément non étiqueté, sans modifier l'étape II", async () => {
    renderTab();
    await userEvent.click(await screen.findByRole("button", { name: "Ouvrir la question B8" }));
    const p = await screen.findByTestId("untagged-panel");
    p.setAttribute("open", "");
    p.dispatchEvent(new Event("toggle", { bubbles: true }));
    expect(await within(p).findByText("Facture sans réception")).toBeInTheDocument();
    expect(p).toHaveTextContent(/l'étape II n'est pas modifiée/);
    await userEvent.click(within(p).getByRole("button", { name: "Associer à ce thème" }));
    await waitFor(() => expect(lastCall("/qci/items/i-B8/theme-links")?.[2]).toMatchObject({ method: "POST", json: { author: "A. Auditeur", kind: "observation", id: "ob9" } }));
  });
});
