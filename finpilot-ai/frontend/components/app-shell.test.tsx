import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PANIERS, PINNED, findCurrent } from "@/lib/nav";
import { AppShell } from "./app-shell";

const push = vi.hoisted(() => vi.fn());
const path = vi.hoisted(() => ({ value: "/audit/cycles" }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => path.value }));
vi.mock("@/lib/org-context", () => ({
  useOrg: () => ({ active: { id: "o1", name: "Dossier" }, orgs: [{ id: "o1", name: "Dossier" }], setActiveId: vi.fn() }),
  isDemo: () => false,
}));

const MISSION = vi.hoisted(() => ({ id: "a1", title: "Mission test", date_from: "2024-01-01", date_to: "2024-03-31", materiality: "1000000", status: "open" }));
vi.mock("@/lib/mission-context", () => ({
  useMission: () => ({ missions: [MISSION], current: MISSION, select: vi.fn(), base: "/organizations/o1/audits/a1", author: "A. Auditeur", setAuthor: vi.fn() }),
}));
vi.mock("@/features/ai/chat-view", () => ({ ChatView: () => <p>conversation</p> }));

const show = () => {
  const phases = [1, 2, 3, 4, 5, 6, 7].map((n) => ({ number: n, label: `Phase ${n}`, hint: "", state: "not_started", detail: "à faire" }));
  vi.stubGlobal("fetch", vi.fn(async (url: string) => new Response(JSON.stringify(String(url).includes("/phases") ? phases : { status: "ok", mode: "local", multi_tenant_security: false, llm_configured_url: "http://127.0.0.1:8080/v1" }), { status: 200 })));
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <AppShell><p>contenu</p></AppShell>
    </QueryClientProvider>,
  );
};
afterEach(() => { vi.unstubAllGlobals(); push.mockClear(); path.value = "/audit/cycles"; });

describe("navigation en paniers", () => {
  it("5 paniers chronologiques dans l'ordre méthodologique, aucun écran existant perdu", () => {
    expect(PANIERS.map((p) => p.label)).toEqual([
      "Mission & Cadrage", "Planification & Risques", "Contrôle des Cycles", "Synthèse & Supervision", "Rapports & Clôture",
    ]);
    expect(PANIERS[1].items.map((i) => i.label)).toEqual([
      "Dossier de planification", "Dossier de prise de connaissance", "Prise de connaissance (notes libres)", "Vue d'ensemble & Diagnostic", "Planification & Seuils", "Contrôle interne", "Évaluation du contrôle interne", "Investigations",
    ]);
    expect(PANIERS[0].items.map((i) => i.label)).toEqual(["Accueil de la mission", "Dossiers & Paramètres", "Imports", "Versions de balance", "Documents"]);
    expect(PANIERS[2].items.map((i) => i.label)).toEqual(["Contrôle des cycles", "Rapprochement bancaire", "Pièces & circularisation"]);
    const hrefs = PANIERS.flatMap((p) => p.items.map((i) => i.href));
    for (const h of ["/audit", "/dossiers", "/imports", "/documents", "/revue-analytique", "/investigations", "/anomalies", "/rapports"]) {
      expect(hrefs).toContain(h);
    }
    expect(new Set(hrefs).size).toBe(hrefs.length); // un écran = un seul panier
    expect(PINNED.map((i) => i.label)).toEqual(["Vue d'ensemble & Diagnostic", "Contrôle des cycles", "Anomalies"]); // Imports (usage unique) n'y est plus
  });

  it("l'écran courant est le plus spécifique (/audit/cycles ≠ /audit)", () => {
    expect(findCurrent("/audit/cycles")?.panier.id).toBe("cycles");
    expect(findCurrent("/audit")?.panier.id).toBe("mission");
    expect(findCurrent("/anomalies")?.panier.id).toBe("supervision");
    expect(findCurrent("/parametres")).toBeNull();
  });

  it("une seule navigation : barre latérale, sans barre de paniers ni sous-onglets en haut", () => {
    show();
    const pinned = screen.getByRole("navigation", { name: "Écrans épinglés" });
    expect(within(pinned).getAllByRole("link")).toHaveLength(3);
    const side = screen.getByRole("navigation", { name: "Paniers de la mission" });
    expect(within(side).getAllByRole("link", { name: /Mission & Cadrage|Planification & Risques|Contrôle des Cycles|Synthèse & Supervision|Rapports & Clôture/ })).toHaveLength(5);
    expect(within(side).getByRole("link", { name: "Contrôle des cycles" })).toHaveAttribute("aria-current", "page"); // panier 3 déplié
    expect(within(side).getByRole("link", { name: "Rapprochement bancaire" })).toBeInTheDocument();
    expect(within(side).queryByRole("link", { name: "Documents" })).not.toBeInTheDocument(); // panier 1 replié
    expect(screen.queryByRole("navigation", { name: "Changer de panier" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("navigation")).toHaveLength(2);
    // ni raccourcis ni statut technique en bas de la barre latérale
    expect(screen.queryByText(/Alt\+1/)).not.toBeInTheDocument();
    expect(screen.queryByText("Connecté")).not.toBeInTheDocument();
  });

  it("barre supérieure unique : dossier › mission | période | seuil | avancement, assistant", async () => {
    show();
    expect(screen.getByRole("combobox", { name: "Dossier client" })).toHaveValue("o1");
    expect(screen.getByRole("combobox", { name: "Mission active" })).toHaveValue("a1");
    expect(screen.getByText(/2024-01-01 → 2024-03-31/)).toBeInTheDocument();
    expect(screen.getByText(/Seuil global/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /Intervenant/ })).toHaveValue("A. Auditeur");
    expect(await screen.findByRole("status", { name: "Serveur connecté" })).toBeInTheDocument(); // point de connexion à côté du dossier
  });

  it("avancement de la barre du haut : n/5, comme les 5 paniers", async () => {
    show();
    expect(await screen.findByText("1/5")).toBeInTheDocument();
    expect(screen.queryByText(/\/7/)).not.toBeInTheDocument();
  });

  it("assistant : bouton global qui ouvre un tiroir (Alt+A), sans quitter l'écran", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: /Assistant Audit/ }));
    const dlg = screen.getByRole("dialog", { name: "Assistant Audit" });
    expect(within(dlg).getByText("conversation")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: "a", altKey: true });
    expect(screen.getByRole("dialog", { name: "Assistant Audit" })).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
  });

  it("Alt+1 à Alt+5 changent de panier", () => {
    show();
    fireEvent.keyDown(window, { key: "4", altKey: true });
    expect(push).toHaveBeenCalledWith("/anomalies");
    fireEvent.keyDown(window, { key: "4" }); // sans Alt : ignoré (saisie de texte)
    expect(push).toHaveBeenCalledTimes(1);
  });

  it("montants : l'en-tête d'une colonne de montants est aligné à droite comme ses valeurs", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 200 })));
    render(
      <QueryClientProvider client={new QueryClient()}>
        <AppShell>
          <table><thead><tr><th>Compte</th><th>Montant</th></tr></thead>
            <tbody><tr><td>601000</td><td className="tabular">1 000</td></tr></tbody></table>
        </AppShell>
      </QueryClientProvider>,
    );
    const th = await screen.findByRole("columnheader", { name: "Montant" });
    await vi.waitFor(() => expect(th).toHaveAttribute("data-num"));
    expect(screen.getByRole("columnheader", { name: "Compte" })).not.toHaveAttribute("data-num");
  });
});
