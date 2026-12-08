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

/** Retire les références internes aux anciens « lots » dans les textes fournis par le serveur (présentation seulement). */
export const plain = (x: string) => x.replace(/\s(en|au)\s+LOT\s+[A-G]\b/gi, " à ce stade").replace(/\bLOT\s+[A-G]\b/gi, "cette étape");
export function Caveats({ items }: { items: unknown }) {
  const l = strs(items).map(plain);
  if (!l.length) return null;
  return (
    <ul className="list-disc space-y-0.5 pl-5 text-xs text-slate-600" aria-label="Précautions de lecture">
      {l.map((t) => <li key={t}>{t}</li>)}
    </ul>
  );
}

/** Libellés métier des compteurs d'avancement documentaire (jamais les clés techniques ni du JSON brut). */
const COUNT_LABELS: Record<string, string> = {
  persons_analysed: "Personnes analysées", functions_analysed: "Fonctions analysées", processes_analysed: "Processus analysés", structured_responsibilities: "Responsabilités structurées",
  without_actor: "Responsabilités sans acteur", unclassified: "Responsabilités non classées", homonyms: "Homonymes à lever", stale_sources: "Sources modifiées", source_changed: "Sources modifiées",
  application_controls: "Contrôles applicatifs", accounts: "Comptes", access_candidates: "Candidats de revue des accès", interfaces: "Interfaces", alerts: "Alertes",
  rules: "Règles", candidates: "Candidats détectés", compensating: "Contrôles compensatoires", systems: "Systèmes", domains: "Domaines", dependencies: "Dépendances", records: "Éléments recueillis",
  assessments: "Appréciations", delegations: "Délégations", tests: "Tests d'opérations",
  total: "Au total", count: "Au total", adopted: "Adoptées", active: "Actives", excluded: "Exclus", library: "Dans la bibliothèque", to_examine: "À examiner", observed: "Observés", dismissed: "Écartés",
  insufficient: "Information insuffisante", obsolete: "Obsolètes", to_reconfirm: "À reconfirmer", flagged_lot_f: "Signalés pour consolidation", identified: "Identifiés", to_verify: "À vérifier",
  linked_unverified: "Reliés non vérifiés", significant: "Significatifs", not_significant: "Non significatifs", undecided: "Non décidés", retained: "Retenus", not_decided: "À décider", assessed: "Appréciés",
  confirmed: "Confirmées", rejected: "Rejetées", unassessed: "Non appréciées", parameter: "Paramétrages", backup: "Sauvegardes", restore: "Restaurations", report: "Rapports",
  structured: "Structurées", to_structure: "À structurer", draft: "Brouillons", ambiguous: "Ambiguës", invalid: "Invalides", retired: "Retirées", source_total: "Règles sources", source_relevant: "Règles sources pertinentes",
  contradictions: "Contradictions", gaps: "Lacunes", overlaps: "Chevauchements", documented: "Documentées", insufficiently_documented: "Insuffisamment documentées", with_errors: "Avec erreurs", stale: "Sources modifiées",
  concurrent: "Concurrentes", circular: "Circulaires", to_review: "À revoir", with_exceptions: "Avec exceptions",
};
const cl = (k: string) => COUNT_LABELS[k] ?? k.replace(/_/g, " ");
const entries = (v: Row) => Object.entries(v).filter(([k, x]) => k !== "by_state" && k !== "by_result" && (typeof x !== "object" || x === null));
export const flatSummary = (v: unknown): string =>
  v && typeof v === "object" ? entries(v as Row).map(([k, x]) => `${cl(k)} : ${s(x)}`).join(" · ") || "aucun" : s(v);

function CountBlock({ title, items }: { title: string; items: [string, unknown][] }) {
  return (
    <section className="rounded-md border border-slate-200 bg-white" aria-label={title}>
      <h3 className="border-b border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700">{title}</h3>
      <dl className="px-3 py-1">
        {items.map(([k, v]) => (
          <div key={k} className="flex items-baseline justify-between gap-3 border-b border-slate-100 py-1 text-[13px] last:border-0">
            <dt className="text-slate-600">{cl(k)}</dt>
            <dd className={`tabular font-semibold ${Number(v) === 0 ? "text-slate-400" : "text-slate-900"}`}>{s(v)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
export function DocCounters({ data }: { data: Row }) {
  const all = Object.entries(data).filter(([k]) => k !== "reading_note");
  const simple = all.filter(([, v]) => typeof v !== "object" || v === null);
  return (
    <div className="grid items-start gap-3 md:grid-cols-2 xl:grid-cols-3" aria-label="Avancement documentaire">
      {simple.length > 0 && <CountBlock title="Vue d'ensemble" items={simple} />}
      {all.filter(([, v]) => v && typeof v === "object").map(([k, v]) => <CountBlock key={k} title={cl(k)} items={entries(v as Row)} />)}
    </div>
  );
}
