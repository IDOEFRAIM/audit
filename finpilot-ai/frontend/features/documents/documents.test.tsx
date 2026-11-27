import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DocumentsView } from "./documents-view";

vi.mock("@/lib/org-context", () => ({
  useOrg: () => ({ active: { id: "o1", name: "Dossier" }, orgs: [], isLoading: false, error: null }),
  isDemo: () => false,
}));

const B = "/organizations/o1";
const DOC = {
  id: "d1", original_name: "facture.pdf", sha256: "a".repeat(64), size_bytes: 2048, mime: "application/pdf", doc_type: "purchase_invoice",
  status: "active", uploaded_by: "A", uploaded_at: "2026-02-01T10:00:00Z", doc_date: null, amount_ttc: null, amount_ht: null, amount_vat: null,
  currency: null, third_party: null, reference: null, notes: null, confirmed_by: null, confirmed_at: null, archived_by: null, archived_at: null,
  links: [], duplicate: false,
  extraction: {
    method: "pdf_text", status: "ok", warnings: [],
    candidates: {
      totals: { ht: { value: "1000000", line: "Total HT : 1 000 000" }, vat: { value: "180000", line: "TVA 18 % : 180 000" }, ttc: { value: "1180000", line: "Total TTC : 1 180 000" } },
      dates: [{ value: "2024-01-15", raw: "15/01/2024" }], references: ["FA-2024-017"], tax_ids: [], checks: ["Cohérence vérifiée : HT 1000000 + TVA 180000 = TTC 1180000."],
    },
  },
};
const SUG = {
  amount: "1180000", date: "2024-01-15", references: ["FA-2024-017"], basis: "propositions d'extraction (non confirmées)", window_days: 31,
  items: [{ entry_id: "P1", date: "2024-01-16", amount: "1180000.0000", accounts: ["401000"], description: "Papeterie", reasons: ["montant exact 1180000"], already_linked: false }],
  note: "Propositions de rapprochement : aucun rattachement n'est fait sans votre validation.",
};
const JUST = { pieces: 3, justified_pieces: 1, pieces_pct: "33.33", amount_pct: "48.96", missing: [{ entry_id: "P2", date: "2024-03-20", amount: "1180000", description: "Achat divers" }], note: "Le rattachement ne prouve pas que le document est probant." };

type Call = { key: string; body: unknown };
function mock(calls: Call[], ocr = false) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const u = new URL(url);
    const key = `${init?.method ?? "GET"} ${u.pathname.replace(/^\/api/, "")}`;
    calls.push({ key, body: init?.body && typeof init.body === "string" ? JSON.parse(init.body) : init?.body });
    const out: Record<string, unknown> = {
      "GET /documents/meta": { doc_types: { purchase_invoice: "Facture d'achat", other: "Autre" }, targets: {}, ocr_available: ocr, accepted: [] },
      [`GET ${B}/documents`]: [DOC], [`GET ${B}/documents/d1`]: DOC, [`GET ${B}/documents/d1/suggestions`]: SUG,
      [`GET ${B}/justification`]: JUST, [`POST ${B}/documents/d1/links`]: { id: "l1" }, [`PATCH ${B}/documents/d1`]: DOC,
    };
    if (!(key in out)) return new Response(JSON.stringify({ error: { message: `non simulé : ${key}` } }), { status: 500 });
    return new Response(JSON.stringify(out[key]), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
}
const show = () => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><DocumentsView /></QueryClientProvider>);
afterEach(() => vi.unstubAllGlobals());

describe("DocumentsView", () => {
  it("taux de justification, OCR absent signalé, dépôt impossible sans nom", async () => {
    mock([]);
    show();
    const j = await screen.findByTestId("justification");
    expect(j).toHaveTextContent("1 pièce(s) justifiée(s) sur 3");
    expect(j).toHaveTextContent("P2");
    expect(await screen.findByText(/OCR non installé/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Déposer" })).toBeDisabled();
  });

  it("pièce : données proposées reprises dans le formulaire puis confirmées avec un nom ; rattachement validé par l'utilisateur", async () => {
    const calls: Call[] = [];
    mock(calls);
    show();
    await userEvent.type(screen.getByLabelText(/Votre nom/), "A. Comptable");
    await userEvent.click(await screen.findByRole("button", { name: /facture\.pdf/ }));
    const cand = await screen.findByTestId("candidates");
    expect(cand).toHaveTextContent("Cohérence vérifiée");
    expect(screen.getByText("Métadonnées non confirmées")).toBeInTheDocument();
    await userEvent.click(within(cand).getByRole("button", { name: "Reprendre dans le formulaire" }));
    await userEvent.click(screen.getByRole("button", { name: "Confirmer les métadonnées" }));
    await waitFor(() => expect(calls.some((c) => c.key === `PATCH ${B}/documents/d1`)).toBe(true));
    expect(calls.find((c) => c.key === `PATCH ${B}/documents/d1`)!.body).toMatchObject({
      confirmed_by: "A. Comptable", amount_ht: "1000000", amount_vat: "180000", amount_ttc: "1180000", doc_date: "2024-01-15", reference: "FA-2024-017",
    });
    const sug = await screen.findByTestId("suggestions");
    expect(calls.some((c) => c.key === `POST ${B}/documents/d1/links`)).toBe(false); // rien d'automatique
    await userEvent.click(within(sug).getByRole("button", { name: "Rattacher" }));
    await waitFor(() => expect(calls.some((c) => c.key === `POST ${B}/documents/d1/links`)).toBe(true));
    expect(calls.find((c) => c.key === `POST ${B}/documents/d1/links`)!.body).toMatchObject({ target_kind: "journal_entry", target_id: "P1", created_by: "A. Comptable" });
  });
});
