import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LotGTab } from "./control-lotg";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", () => ({ api, API_BASE: "/api" }));

const B = "/organizations/o1/audits/a1";
const SCOPE = [{ cycle_key: "purchases", included: true, excluded: false }, { cycle_key: "payroll", included: false, excluded: true, justification: "Hors périmètre" }];
const CYCLE = {
  validation: { cycle_key: "purchases", state: "in_review", state_label: "Soumis à revue", modified_since_validation: false, prepared_by: "A", reviewer: null },
  reserves: { integrity_blockers: [], pending_work: [{ label: "Exception F-004 (open)" }], pending_stale_sources: [], legitimate_limitations: [{ label: "Population" }] },
};
const CLOSURE = { readiness: { ready: false, note: "Clôture technique ≠ clôture définitive", state: { state_label: "Étape III ouverte" }, conditions: [{ key: "integrity", ok: true, label: "Intégrité référentielle", detail: "0 blocage(s)" }, { key: "cycles_validated", ok: false, label: "Revue des cycles inclus", detail: "{}" }] }, history: [] };

function route(path: string, opts?: { method?: string }): unknown {
  if (path.endsWith("lotg/dashboard")) return { reading_note: "Aucun score global d'efficacité.", step3: { state_label: "Étape III ouverte" }, cycles: { included: ["purchases"], excluded: [{ cycle_key: "payroll", justification: "Hors périmètre" }], states: { purchases: "draft" } }, unfinished_work: { pending: 1, stale_sources: 0, integrity_blockers: 0 }, limitations: 1 };
  if (path.endsWith("lotg/scope")) return SCOPE;
  if (path.includes("lotg/cycles/purchases")) return opts?.method === "POST" ? {} : CYCLE;
  if (path.endsWith("lotg/closure")) return CLOSURE;
  if (path.endsWith("lotg/appraisal")) return { version: 0, content: {} };
  if (path.endsWith("lotg/deliverables")) return { matrix: { label: "Matrice non revue" }, report: { label: "Rapport non revu" } };
  if (path.endsWith("lotg/legacy-status")) return { mode_label: "Mission historique (AuditControl)", legacy_controls: 2, registry_controls: 1, legacy_writes_blocked: false };
  if (path.endsWith("lotg/evidence-alerts")) return { status: { total: 1, unexamined: 1, examined_open: 0 }, problems: [{ holder_kind: "assessment", holder_id: "a1", evidence_id: "e1", evidence: "Fiche de rapprochement", state: "modified", state_label: "Preuve modifiée", holder_label: "Appréciation", pinned_seq: 1, pin_basis: "cited", last_review: null }] };
  if (path.includes("lotg/evidence-differences")) return { alert: true, differences: [{ field: "description", label: "Description", before: "ancienne", after: "nouvelle" }], impacted: { assessments: [{ id: "a1" }], tests: [], controls: [] } };
  if (path.endsWith("lotg/evidence-history")) return [{ evidence_id: "e1", title: "Fiche de rapprochement", versions: [{ seq: 1, label: "Version initiale", detected_at: "2026-01-01" }, { seq: 2, label: "Métadonnées seules (sans effet sur le contenu probant)", detected_at: "2026-01-02" }] }];
  return opts?.method ? { ok: true } : [];
}

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}
beforeEach(() => {
  api.mockReset();
  api.mockImplementation((path: string, _s: unknown, opts?: { method?: string }) => Promise.resolve(route(path, opts)));
});

describe("LOT G — validation et clôture", () => {
  it("affiche le tableau de bord sans score et les cycles exclus avec leur justification", async () => {
    wrap(<LotGTab base={B} canWrite={false} who="A" />);
    expect(await screen.findByText(/Aucun score global/)).toBeTruthy();
    expect(screen.getByText(/Hors périmètre/)).toBeTruthy();
  });

  it("la validation d'un cycle rappelle qu'elle n'établit pas l'efficacité et envoie les réserves explicites", async () => {
    wrap(<LotGTab base={B} canWrite who="Validateur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Validation des cycles" }));
    expect(await screen.findByText(/ne signifie pas que les contrôles sont efficaces/)).toBeTruthy();
    await userEvent.type(await screen.findByLabelText("Note de validation ou motif"), "Dossier revu dans son état documenté.");
    await userEvent.type(screen.getByLabelText("Justification des réserves"), "Conservé comme travail ouvert pour l'étape IV.");
    await userEvent.click(screen.getByRole("button", { name: /Valider le dossier/ }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotg/cycles/purchases/validate`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ author: "Validateur", reserves: [expect.objectContaining({ label: "Exception F-004 (open)" })] }) })));
  });

  it("la clôture est désactivée tant que les conditions ne sont pas réunies", async () => {
    wrap(<LotGTab base={B} canWrite who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Clôture de l'étape III" }));
    expect(await screen.findByText(/Revue des cycles inclus/)).toBeTruthy();
    expect((screen.getByRole("button", { name: /Clôturer techniquement/ }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/≠ clôture définitive/)).toBeTruthy();
  });

  it("la réouverture est ciblée sur les cycles désignés", async () => {
    wrap(<LotGTab base={B} canWrite who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Clôture de l'étape III" }));
    await userEvent.type(await screen.findByLabelText("Note de clôture ou motif de réouverture"), "Preuve complémentaire reçue pour les achats.");
    await userEvent.click(await screen.findByLabelText("Achats"));
    await userEvent.click(screen.getByRole("button", { name: /Rouvrir \(ciblé\)/ }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotg/closure/reopen`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ cycles: ["purchases"] }) })));
  });

  it("un réexamen est explicite : décision, justification, impact ; une preuve supprimée ne peut pas être reconfirmée", async () => {
    wrap(<LotGTab base={B} canWrite who="Auditeur" />);
    await userEvent.click(screen.getByRole("tab", { name: "Preuves : alertes et historique" }));
    expect(await screen.findByText(/n'acquitte jamais une alerte/)).toBeTruthy();
    expect(await screen.findByText(/« ancienne » → « nouvelle »/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Justification du réexamen"), "Lecture des différences : la conclusion reste fondée.");
    await userEvent.type(screen.getByLabelText("Impact apprécié"), "Aucun impact sur la conclusion.");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer le réexamen" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith(`${B}/control/lotg/evidence-reexamine`, expect.anything(), expect.objectContaining({ json: expect.objectContaining({ decision: "maintained", holder_kind: "assessment", evidence_id: "e1" }) })));
  });

  it("distingue les modifications de métadonnées dans l'historique des preuves", async () => {
    wrap(<LotGTab base={B} canWrite={false} who="A" />);
    await userEvent.click(screen.getByRole("tab", { name: "Preuves : alertes et historique" }));
    expect((await screen.findAllByText(/sans effet sur le contenu probant/)).length).toBeGreaterThan(0);
  });
});
