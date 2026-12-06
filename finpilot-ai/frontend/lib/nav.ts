/** Architecture de navigation : 5 « paniers » qui suivent le déroulement d'une mission d'audit. */

export type NavItem = { label: string; href: string };
export type Panier = { id: string; n: number; label: string; short: string; items: readonly NavItem[] };

export const PANIERS: readonly Panier[] = [
  {
    id: "mission",
    n: 1,
    label: "Mission & Cadrage",
    short: "Cadrage",
    items: [
      { label: "Accueil de la mission", href: "/audit" },
      { label: "Dossiers & Paramètres", href: "/dossiers" },
      { label: "Imports", href: "/imports" },
      { label: "Versions de balance", href: "/audit/versions" },
      { label: "Documents", href: "/documents" },
    ],
  },
  {
    id: "planification",
    n: 2,
    label: "Planification & Risques",
    short: "Planification",
    items: [
      { label: "Dossier de planification", href: "/audit/plan" },
      { label: "Dossier de prise de connaissance", href: "/audit/prise-de-connaissance" },
      { label: "Prise de connaissance (notes libres)", href: "/audit/connaissance" },
      { label: "Vue d'ensemble & Diagnostic", href: "/revue-analytique" },
      { label: "Planification & Seuils", href: "/audit/planification" },
      { label: "Contrôle interne", href: "/audit/controle-interne" },
      { label: "Évaluation du contrôle interne", href: "/audit/evaluation-controle" },
      { label: "Investigations", href: "/investigations" },
    ],
  },
  {
    id: "cycles",
    n: 3,
    label: "Contrôle des Cycles",
    short: "Cycles",
    items: [
      { label: "Contrôle des cycles", href: "/audit/cycles" },
      { label: "Rapprochement bancaire", href: "/audit/rapprochement" },
      { label: "Pièces & circularisation", href: "/audit/demandes" },
    ],
  },
  {
    id: "supervision",
    n: 4,
    label: "Synthèse & Supervision",
    short: "Supervision",
    items: [
      { label: "Anomalies", href: "/anomalies" },
      { label: "Écarts d'audit", href: "/audit/ecarts" },
      { label: "Points d'audit", href: "/audit/points" },
    ],
  },
  {
    id: "cloture",
    n: 5,
    label: "Rapports & Clôture",
    short: "Clôture",
    items: [
      { label: "Rapports", href: "/rapports" },
      { label: "Synthèse et clôture", href: "/audit/synthese" },
      { label: "Suivi des recommandations", href: "/audit/suivi" },
    ],
  },
];

/** Écrans utilisés en continu, épinglés en tête de la barre latérale. */
export const PINNED: readonly NavItem[] = [
  { label: "Vue d'ensemble & Diagnostic", href: "/revue-analytique" },
  { label: "Contrôle des cycles", href: "/audit/cycles" },
  { label: "Anomalies", href: "/anomalies" },
];

export function isCurrent(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(href + "/");
}

/** Écran courant : la correspondance la plus spécifique l'emporte (/audit/cycles avant /audit). */
export function findCurrent(pathname: string): { panier: Panier; item: NavItem } | null {
  let best: { panier: Panier; item: NavItem } | null = null;
  for (const panier of PANIERS) {
    for (const item of panier.items) {
      if (isCurrent(pathname, item.href) && (!best || item.href.length > best.item.href.length)) {
        best = { panier, item };
      }
    }
  }
  return best;
}
