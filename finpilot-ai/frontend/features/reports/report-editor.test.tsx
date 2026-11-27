import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { reportDraftSchema, type ReportDraft, type ReportSection } from "@/lib/schemas";
import { ReportEditor } from "./report-editor";

const sections = (): ReportSection[] => [
  {
    key: "comparison", kind: "comparison", title: "Comparaison 2024-01 → 2024-02", origin: "engine", included: true,
    required: false, commentary: "", run_id: null,
    blocks: [{ type: "table", header: ["Agrégat", "Écart"], rows: [["Résultat", "-300,00"]], widths: [30, 30] }],
  },
  {
    key: "sources", kind: "sources", title: "Sources, hypothèses et limites", origin: "engine", included: true,
    required: true, commentary: "", run_id: null, blocks: [{ type: "bullets", items: ["Fichier importé : j.csv"] }],
  },
];

const draft = (over: Partial<ReportDraft> = {}): ReportDraft => ({
  id: "d1".padEnd(32, "0"), title: "Rapport — ACME", status: "draft", revision: 1,
  data_version: { id: "v1", number: 1, fingerprint: "f1" }, current_version: { id: "v1", number: 1, fingerprint: "f1" },
  stale: false, sections: sections(), params: {}, previous_draft_id: null, report_id: null, finalized_at: null,
  stale_at_finalization: false, created_at: "2026-02-01T10:00:00Z", updated_at: "2026-02-01T10:00:00Z", ...over,
});

type Call = { key: string; body: unknown };

function mockApi(handlers: Record<string, (body: unknown) => { status?: number; body: unknown }>) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = new URL(url).pathname.replace(/^\/api/, "");
      const key = `${init?.method ?? "GET"} ${path}`;
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ key, body });
      const h = handlers[key];
      if (!h) return new Response(JSON.stringify({ error: { message: `non simulé : ${key}` } }), { status: 500 });
      const { status = 200, body: out } = h(body);
      return new Response(JSON.stringify(out), { status, headers: { "Content-Type": "application/json" } });
    }),
  );
  return calls;
}

function show(onOpen = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={qc}>
      <ReportEditor orgId="o1" draftId={"d1".padEnd(32, "0")} onBack={() => {}} onOpenDraft={onOpen} />
    </QueryClientProvider>,
  );
  return onOpen;
}

const GET = `GET /organizations/o1/report-drafts/${"d1".padEnd(32, "0")}`;
const PATCH = `PATCH /organizations/o1/report-drafts/${"d1".padEnd(32, "0")}`;
const FINALIZE = `POST /organizations/o1/report-drafts/${"d1".padEnd(32, "0")}/finalize`;
const REVISE = `POST /organizations/o1/report-drafts/${"d1".padEnd(32, "0")}/revise`;

afterEach(() => vi.unstubAllGlobals());

describe("ReportEditor", () => {
  it("brouillon : sections calculées, version des données, commentaire éditable, chiffres en lecture seule", async () => {
    mockApi({ [GET]: () => ({ body: draft() }) });
    show();
    expect(await screen.findByText("Brouillon")).toBeInTheDocument();
    expect(screen.getByText("Données V1")).toBeInTheDocument();
    expect(screen.getAllByText("Calculé par le moteur")).toHaveLength(2);
    expect(screen.getByText("-300,00")).toBeInTheDocument();            // chiffre du moteur, affiché tel quel
    expect(screen.getByRole("textbox", { name: /Commentaire — Comparaison/ })).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /-300/ })).not.toBeInTheDocument();
    // section obligatoire : pas de case « Inclure »
    expect(screen.getByRole("checkbox", { name: /Inclure Comparaison/ })).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /Inclure Sources/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Aucune modification" })).toBeDisabled();
  });

  it("enregistrement : envoie la révision attendue et seulement les modifications", async () => {
    const calls = mockApi({
      [GET]: () => ({ body: draft() }),
      [PATCH]: () => ({ body: draft({ revision: 2 }) }),
    });
    show();
    await userEvent.type(await screen.findByRole("textbox", { name: /Commentaire — Comparaison/ }), "Hausse des achats");
    await userEvent.click(screen.getByRole("checkbox", { name: /Inclure Comparaison/ }));
    expect(screen.getByRole("button", { name: "Finaliser le rapport" })).toBeDisabled();   // modifications non enregistrées
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer les modifications" }));
    await waitFor(() => expect(calls.some((c) => c.key === PATCH)).toBe(true));
    const sent = calls.find((c) => c.key === PATCH)!.body as { expected_revision: number; edits: Record<string, unknown> };
    expect(sent.expected_revision).toBe(1);
    expect(sent.edits).toEqual({ comparison: { commentary: "Hausse des achats", included: false } });
    expect(await screen.findByText("révision 2")).toBeInTheDocument();
  });

  it("conflit de révision : message d'erreur, modifications conservées", async () => {
    mockApi({
      [GET]: () => ({ body: draft() }),
      [PATCH]: () => ({ status: 409, body: { error: { message: "Le brouillon a été modifié ailleurs (révision 3)" } } }),
    });
    show();
    await userEvent.type(await screen.findByRole("textbox", { name: /Commentaire — Comparaison/ }), "x");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer les modifications" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("modifié ailleurs");
    expect(screen.getByRole("textbox", { name: /Commentaire — Comparaison/ })).toHaveValue("x");
  });

  it("section libre : ajout impossible sans titre, puis envoyé", async () => {
    const calls = mockApi({ [GET]: () => ({ body: draft() }), [PATCH]: () => ({ body: draft({ revision: 2 }) }) });
    show();
    const add = await screen.findByRole("button", { name: "Ajouter" });
    expect(add).toBeDisabled();
    await userEvent.type(screen.getByRole("textbox", { name: "Titre de la nouvelle section" }), "Contexte client");
    await userEvent.click(add);
    await waitFor(() => expect(calls.some((c) => c.key === PATCH)).toBe(true));
    expect((calls.find((c) => c.key === PATCH)!.body as { add_free_sections: unknown }).add_free_sections).toEqual([
      { title: "Contexte client" },
    ]);
  });

  it("brouillon obsolète : bandeau, finalisation conditionnée à un consentement explicite", async () => {
    const calls = mockApi({
      [GET]: () => ({ body: draft({ stale: true, current_version: { id: "v2", number: 2, fingerprint: "f2" } }) }),
      [FINALIZE]: () => ({ body: draft({ status: "finalized", revision: 2, stale: true, report_id: "r1", stale_at_finalization: true }) }),
    });
    show();
    expect(await screen.findByRole("note")).toHaveTextContent("repose sur les données V1");
    expect(screen.getByRole("note")).toHaveTextContent("version V2 est maintenant disponible");
    const fin = screen.getByRole("button", { name: "Finaliser le rapport" });
    expect(fin).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /J'émets malgré tout/ }));
    expect(fin).toBeEnabled();
    await userEvent.click(fin);
    await waitFor(() => expect(calls.some((c) => c.key === FINALIZE)).toBe(true));
    expect(calls.find((c) => c.key === FINALIZE)!.body).toEqual({ expected_revision: 1, accept_stale: true });
  });

  it("révision depuis un brouillon obsolète : ouvre le nouveau brouillon", async () => {
    const fresh = draft({ id: "d2".padEnd(32, "0"), previous_draft_id: "d1".padEnd(32, "0") });
    mockApi({
      [GET]: () => ({ body: draft({ stale: true, current_version: { id: "v2", number: 2, fingerprint: "f2" } }) }),
      [REVISE]: () => ({ body: fresh }),
    });
    const onOpen = show();
    await userEvent.click(await screen.findByRole("button", { name: "Créer une révision sur V2" }));
    await waitFor(() => expect(onOpen).toHaveBeenCalledWith("d2".padEnd(32, "0")));
  });

  it("rapport finalisé : lecture seule, PDF final téléchargeable, commentaire affiché", async () => {
    mockApi({
      [GET]: () => ({
        body: draft({
          status: "finalized", report_id: "r1", finalized_at: "2026-02-02T10:00:00Z",
          sections: sections().map((s) => (s.key === "comparison" ? { ...s, commentary: "Relu par l'associé." } : s)),
        }),
      }),
    });
    show();
    expect(await screen.findByText("Finalisé")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Enregistrer|Finaliser/ })).not.toBeInTheDocument();
    expect(screen.getByText("Relu par l'associé.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Télécharger le PDF final" })).toHaveAttribute(
      "href", expect.stringContaining("/organizations/o1/reports/r1/pdf"),
    );
  });

  it("le contrat API est validé (schéma Zod)", () => {
    expect(() => reportDraftSchema.parse(draft())).not.toThrow();
    expect(() => reportDraftSchema.parse({ ...draft(), status: "inconnu" })).toThrow();
  });
});
