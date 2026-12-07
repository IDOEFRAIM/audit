import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LotETab } from "./control-lote";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));

const B = "/organizations/o1/audits/a1";
const SYS = [{ id: "s1", name: "GPAO (fictif)", kind_label: "Gestion de production", processes: [{ title: "Production" }], controls: [{ title: "Blocage des sorties" }], accounts: 2,
  scope: { significance_label: "Non décidée", domains: [{ domain: "access", label: "Gestion des accès", state_label: "À décider" }, { domain: "operations", label: "Exploitation et sauvegardes", state_label: "Exclu (justifié) — non évalué", justification: "Exploitation externalisée" }], source_changed: true, source_note: "Le système a été modifié depuis la décision de périmètre : à reconfirmer." } }];
const ACC = [{ id: "a1", account_ref: "gpao.admin", person: null, kind_label: "Compte privilégié", status_label: "Actif", rights_declared: ["admin"], rights_observed: [], verification_label: "Déclaré" }];
const CAND = { candidates: [{ account: "gpao.admin", label: "Compte privilégié sans responsable identifié", detail: "À examiner avec le responsable technique." }] };
const MATRIX = { note: "Les dépendances sont confirmées par l'auditeur.", rows: [{ control_id: "c1", control: "Blocage des sorties", control_version: 2, declared_mode: "automatic", system_id: "s1", system: "GPAO (fictif)", tests: [{ title: "Test v1", control_version: 1 }],
  domains: [{ domain: "change", label: "Gestion des changements", dependency: "not_assessed", assessment: null }, { domain: "access", label: "Gestion des accès", dependency: "confirmed", assessment: { label: "Partiellement adéquat", stale: true } }] }] };
const MAP = { systems: [{ id: "s1", name: "GPAO (fictif)" }, { id: "s2", name: "Stocks (fictif)" }], edges: [{ source_system_id: "s1", dest_system_id: "s2", label: "Sorties de matières", state: "declared" }], note: "Une interface déclarée n'est pas encore documentée dans le détail." };
const RECON = [{ id: "r1", source: "GPAO sorties", dest: "Stocks mouvements", source_version: 1, dest_version: 1, counts: { matched: 3, source_only: 1 }, category_labels: { matched: "Correspondance certaine conforme", source_only: "Présent dans la source, absent de la destination" }, stale: { stale: false, reasons: [] }, missing_info: [], note: "Résultats déterministes et reproductibles." }];

function route(path: string, opts?: { method?: string; json?: unknown }): unknown {
  if (path.includes("knowledge/actors")) return { actors: [{ id: "ac1", name: "Alice Diallo", kind: "person" }] };
  if (path.includes("lote/systems")) return SYS;
  if (path.includes("access-candidates")) return CAND;
  if (path.includes("lote/accounts")) return ACC;
  if (path.includes("dependencies/matrix")) return MATRIX;
  if (path.includes("interfaces/map")) return MAP;
  if (path.includes("lote/recon")) return RECON;
  if (path.includes("lotc/populations")) return [{ id: "p1", title: "GPAO sorties" }, { id: "p2", title: "Stocks mouvements" }];
  if (path.includes("lote/dashboard")) return { systems: { total: 1 }, reading_note: "Avancement documentaire uniquement : aucun score de maturité informatique." };
  if (path.includes("lote/alerts")) return [{ system_id: "s1", system: "GPAO (fictif)", reasons: ["Changement documenté"], impacted: { controls: [{ title: "Blocage des sorties" }], tests: [{ id: "t1" }], assessments: [] } }];
  if (path.includes("lote/records")) return [{ id: "x1", title: "Seuil de blocage", status_label: "Constaté", system: "GPAO (fictif)", notes: ["Un changement urgent n'est pas automatiquement une exception."], comparison: { result: "undetermined", reason: "Paramétrage non accessible : aucune inspection n'a eu lieu." } }];
  return opts?.method ? { ok: true } : [];
}

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}
beforeEach(() => {
  api.mockReset();
  api.mockImplementation((path: string, _s: unknown, opts?: { method?: string; json?: unknown }) => Promise.resolve(route(path, opts)));
});

describe("LOT E — contrôles informatiques", () => {
  it("affiche le tableau de bord sans score", async () => {
    wrap(<LotETab base={B} canWrite who="A" />);
    expect(await screen.findByText(/aucun score de maturité/)).toBeTruthy();
  });
  it("présente un domaine exclu comme non évalué et exige une motivation pour la significativité", async () => {
    wrap(<LotETab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Systèmes et périmètre" }));
    expect(await screen.findByText(/Exclu \(justifié\) — non évalué/)).toBeTruthy();
    expect(screen.getByText(/à reconfirmer/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Motivation de la décision"), "Porte la gestion des stocks : significatif.");
    await userEvent.click(screen.getByRole("button", { name: "Significatif (décision)" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lote/systems/s1/significance`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ significant: true }) })));
  });
  it("ne juge pas un type de compte et liste les candidats à examiner", async () => {
    wrap(<LotETab base={B} canWrite={false} who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Gestion des accès" }));
    expect(await screen.findByText(/n'est jamais une irrégularité en soi/)).toBeTruthy();
    expect(await screen.findByText(/Compte privilégié sans responsable identifié/)).toBeTruthy();
    expect(screen.getByText("(propriétaire inconnu)")).toBeTruthy();
  });
  it("permet de documenter un compte (propriétaire inconnu possible) sans rien déduire du type", async () => {
    wrap(<LotETab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Gestion des accès" }));
    await userEvent.selectOptions(await screen.findByLabelText("Système du compte"), "s1");
    await userEvent.type(screen.getByLabelText("Identifiant du compte"), "gpao.tech");
    await userEvent.selectOptions(screen.getByLabelText("Type de compte"), "technical");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer le compte" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lote/accounts`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ account_kind: "technical", person_id: null, system_id: "s1" }) })));
  });

  it("documente une restauration par un formulaire métier, sans JSON visible", async () => {
    wrap(<LotETab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Changements, exploitation, rapports" }));
    await userEvent.selectOptions(screen.getByLabelText("Type d'enregistrement"), "restore");
    await userEvent.selectOptions(await screen.findByLabelText("Système de l'enregistrement"), "s1");
    await userEvent.type(screen.getByLabelText("Intitulé de l'enregistrement"), "Restauration de test");
    await userEvent.selectOptions(screen.getByLabelText("Restauration testée ?"), "yes");
    await userEvent.type(screen.getByLabelText("Résultat"), "Restauration complète");
    expect(screen.queryByLabelText(/JSON/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lote/records`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ kind: "restore", data: { tested: true, result: "Restauration complète" } }) })));
  });

  it("enregistre une appréciation informatique et propose la revue", async () => {
    wrap(<LotETab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Appréciations, alertes et exports" }));
    await userEvent.selectOptions(await screen.findByLabelText("Système apprécié"), "s1");
    await userEvent.type(screen.getByLabelText("Conclusion motivée"), "Travaux en cours : aucune conclusion possible.");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer l'appréciation" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lote/assessments`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ kind: "it", system_id: "s1", result: "inconclusive" }) })));
  });

  it("affiche un paramétrage inaccessible comme indéterminé, sans prétendre l'avoir inspecté", async () => {
    wrap(<LotETab base={B} canWrite={false} who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Changements, exploitation, rapports" }));
    expect(await screen.findByText(/aucune inspection n'a eu lieu/)).toBeTruthy();
    expect(screen.getByText(/n'est pas automatiquement une exception/)).toBeTruthy();
  });
  it("lance un rapprochement avec des paramètres choisis et montre les résultats figés", async () => {
    wrap(<LotETab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Interfaces et rapprochement" }));
    expect(await screen.findByText(/Déclarée seulement/)).toBeTruthy();
    expect(await screen.findByText(/Présent dans la source, absent de la destination : 1/)).toBeTruthy();
    await userEvent.selectOptions(screen.getByLabelText("Jeu source"), "p1");
    await userEvent.selectOptions(screen.getByLabelText("Jeu destination"), "p2");
    await userEvent.type(screen.getByLabelText("Clé source"), "num");
    await userEvent.type(screen.getByLabelText("Clé destination"), "num");
    await userEvent.click(screen.getByRole("button", { name: "Exécuter le rapprochement" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lote/recon`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ source_population_id: "p1", dest_population_id: "p2" }) })));
  });
  it("montre les dépendances comme non évaluées tant que l'auditeur ne les a pas confirmées", async () => {
    wrap(<LotETab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Contrôles applicatifs et dépendances" }));
    expect(await screen.findByText(/non évaluée/)).toBeTruthy();
    expect(screen.getByText(/OBSOLÈTE/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Motivation de la dépendance"), "Le paramétrage dépend des changements applicatifs.");
    await userEvent.click(screen.getAllByRole("button", { name: "Confirmer" })[0]);
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lote/dependencies`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ domain: "change", state: "confirmed" }) })));
  });
  it("présente les alertes sans effet automatique et les 13 exports", async () => {
    wrap(<LotETab base={B} canWrite={false} who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Appréciations, alertes et exports" }));
    expect(await screen.findByText(/aucun effet automatique/)).toBeTruthy();
    expect(screen.getByTestId("lote-exports").querySelectorAll("a").length).toBe(26);
  });
});
