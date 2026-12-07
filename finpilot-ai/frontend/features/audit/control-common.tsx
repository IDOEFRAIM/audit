"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { api } from "@/lib/api";
import { type Row, asRows, loose, s } from "./common";

/**
 * Étape III, LOT A — accès aux données de l'évaluation du contrôle interne. Les statuts de conception, de mise en œuvre et de
 * fonctionnement sont indépendants et restent « non évalué » : aucune efficacité n'est affichée ni déduite.
 */
const looseAny = z.unknown();

export const obj = (v: unknown): Row => (v && typeof v === "object" && !Array.isArray(v) ? (v as Row) : {});
export const rows = (v: unknown): Row[] => asRows(v);
export const strs = (v: unknown): string[] => (Array.isArray(v) ? (v as unknown[]).map(String) : []);

export function useC(base: string, path: string, params?: Record<string, string>) {
  const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString() : "";
  return useQuery({ queryKey: ["ic", base, path, qs], queryFn: () => api(`${base}/control/${path}${qs}`, looseAny) });
}

export function useCCall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; method?: string; json?: unknown; query?: string }) =>
      api(`${base}/control/${a.path}${a.query ?? ""}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ic", base] }),
  });
}

export type CP = { base: string; canWrite: boolean; who: string };

export const CTYPE: Record<string, string> = { preventive: "Préventif", detective: "Détectif", unknown: "Type non déterminé" };
export const MODE: Record<string, string> = { manual: "Manuel", automatic: "Automatique", system_dependent: "Manuel dépendant d'un système", unknown: "Mode non déterminé" };
export const BASIS: Record<string, string> = { planned: "Prévu", declared: "Déclaré", observed: "Observé", documented: "Documenté", historical: "Historique" };
export const REVIEW: Record<string, string> = { draft: "Brouillon", in_review: "En revue", validated: "Validé", reopened: "Rouvert" };
export const CYC: Record<string, string> = { purchases: "Achats", sales: "Ventes", treasury: "Trésorerie", payroll: "Paie", taxes: "Fiscalité", accounting: "Comptabilité", debt: "Emprunts et financement", equity: "Capitaux propres", financial: "Charges et produits financiers", other_third: "Autres tiers", other_pl: "Autres charges et produits", provisions: "Provisions", closing: "Clôture et états financiers", inventory: "Stocks", fixed_assets: "Immobilisations" };
export const cyc = (k: unknown) => CYC[s(k, "")] ?? s(k);

export function SourceBadge({ state, label }: { state: unknown; label?: unknown }) {
  const st = s(state, "up_to_date");
  if (st === "up_to_date") return <Badge tone="ok">Source à jour</Badge>;
  return <Badge tone={st === "modified" || st === "replaced" ? "warn" : "bad"}>{s(label, st)}</Badge>;
}

export function Statuses({ c }: { c: Row }) {
  return (
    <p className="text-xs text-slate-600" data-testid="independent-statuses">
      Conception : {c.design_status === "not_assessed" ? "non évaluée" : s(c.design_status)} · Mise en œuvre :{" "}
      {c.implementation_status === "not_verified" ? "non vérifiée" : s(c.implementation_status)} · Fonctionnement :{" "}
      {c.operating_status === "not_tested" ? "non testé" : s(c.operating_status)}
    </p>
  );
}

export function Caveats({ items }: { items: unknown }) {
  const l = strs(items);
  if (!l.length) return null;
  return (
    <ul className="list-disc space-y-0.5 pl-5 text-xs text-slate-600" aria-label="Précautions de lecture">
      {l.map((t) => <li key={t}>{t}</li>)}
    </ul>
  );
}
