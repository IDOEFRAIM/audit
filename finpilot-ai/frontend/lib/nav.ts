/**
 * Architecture de navigation (voir docs/ux/FINPILOT_INFORMATION_ARCHITECTURE.md) :
 * 1. « Espace mission » : ce qui sert à toute la mission (vue d'ensemble, documents, données, paramètres) ;
 * 2. les 7 étapes de la démarche d'audit, dans l'ordre de la méthodologie (= les 7 phases suivies par le serveur).
 * Un écran a un seul emplacement principal. Les écrans historiques restent accessibles, signalés « historique ».
 */

export type NavItem = { label: string; href: string; legacy?: boolean; soon?: boolean; hint?: string };
export type Stage = { id: string; n: number; label: string; short: string; partial?: boolean; items: readonly NavItem[] };

export const WORKSPACE: readonly NavItem[] = [
  { label: "Vue d'ensemble de la mission", href: "/audit" },
  { label: "Documents", href: "/documents" },
  { label: "Imports et balances", href: "/imports" },
  { label: "Versions de balance", href: "/audit/versions" },
  { label: "Travaux à revoir", href: "#a-venir-travaux-a-revoir", soon: true, hint: "Écran transversal prévu : pas encore développé." },
  { label: "Dossiers et paramètres", href: "/dossiers" },
];

export const STAGES: readonly Stage[] = [
  {
    id: "planification", n: 1, label: "Planification", short: "Planification",
    items: [
      { label: "Dossier de planification", href: "/audit/plan" },
      { label: "Seuils et périodes", href: "/audit/planification" },
      { label: "Revue analytique et diagnostic", href: "/revue-analytique" },
      { label: "Investigations", href: "/investigations" },
    ],
  },
  {
    id: "connaissance", n: 2, label: "Prise de connaissance", short: "Connaissance",
    items: [
      { label: "Dossier de prise de connaissance", href: "/audit/prise-de-connaissance" },
      { label: "Notes libres", href: "/audit/connaissance", legacy: true },
    ],
  },
  {
    id: "controle", n: 3, label: "Évaluation du contrôle interne", short: "Contrôle interne",
    items: [
      { label: "Évaluation du contrôle interne", href: "/audit/evaluation-controle" },
      { label: "Saisie des contrôles", href: "/audit/controle-interne", legacy: true },
    ],
  },
  {
    id: "tests", n: 4, label: "Tests d'audit", short: "Tests", partial: true,
    items: [
      { label: "Contrôle des cycles", href: "/audit/cycles" },
      { label: "Rapprochement bancaire", href: "/audit/rapprochement" },
      { label: "Pièces et circularisation", href: "/audit/demandes" },
      { label: "Anomalies", href: "/anomalies" },
    ],
  },
  {
    id: "constats", n: 5, label: "Analyse des constats", short: "Constats",
    items: [
      { label: "Écarts d'audit", href: "/audit/ecarts" },
      { label: "Points d'audit", href: "/audit/points" },
    ],
  },
  {
    id: "rapport", n: 6, label: "Rapport d'audit", short: "Rapport",
    items: [
      { label: "Rapports", href: "/rapports" },
      { label: "Synthèse et clôture", href: "/audit/synthese" },
    ],
  },
  {
    id: "suivi", n: 7, label: "Suivi des recommandations", short: "Suivi",
    items: [{ label: "Suivi des recommandations", href: "/audit/suivi" }],
  },
];

export function isCurrent(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(href + "/");
}

export type Located = { stage: Stage | null; item: NavItem };

/** Écran courant : la correspondance la plus spécifique l'emporte (/audit/cycles avant /audit). */
export function findCurrent(pathname: string): Located | null {
  let best: Located | null = null;
  const consider = (stage: Stage | null, item: NavItem) => {
    if (!item.soon && isCurrent(pathname, item.href) && (!best || item.href.length > best.item.href.length)) best = { stage, item };
  };
  WORKSPACE.forEach((i) => consider(null, i));
  STAGES.forEach((s) => s.items.forEach((i) => consider(s, i)));
  return best;
}
