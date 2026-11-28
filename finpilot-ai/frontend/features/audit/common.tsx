"use client";

import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { StatusChip, type Status } from "@/components/ui/status";
import { formatNumber } from "@/lib/format";

export type Row = Record<string, unknown>;
export const loose = z.record(z.string(), z.unknown());
export const looseList = z.array(loose);
export const asRows = (v: unknown): Row[] => (Array.isArray(v) ? (v as Row[]) : []);
export const s = (v: unknown, fallback = "—") => (v === null || v === undefined || v === "" ? fallback : String(v));
export const money = (v: unknown) => (v === null || v === undefined ? "—" : formatNumber(String(v), 2));

export const inputCls = "h-9 w-full rounded-md border border-slate-300 bg-white px-3 text-sm";
export const areaCls = "mt-1 min-h-16 w-full rounded-md border border-slate-300 p-2 text-sm";

export const REVIEW: Record<string, string> = {
  no_exception: "Aucune exception retenue",
  explained: "Exceptions expliquées",
  unresolved: "Exceptions non résolues",
  not_concluded: "Non conclu",
};
export const REVIEW_TONE: Record<string, "ok" | "warn" | "bad" | "neutral"> = {
  no_exception: "ok", explained: "ok", unresolved: "bad", not_concluded: "warn",
};
export const PROC_STATUS: Record<string, string> = {
  not_started: "Non commencée", in_progress: "En cours", done: "Terminée", not_applicable: "Non applicable",
};
export const RISK: Record<string, string> = { high: "Élevé", medium: "Moyen", low: "Faible" };
export const RISK_TONE: Record<string, "bad" | "warn" | "neutral"> = { high: "bad", medium: "warn", low: "neutral" };
export const MS_KIND: Record<string, string> = { factual: "Factuelle", judgmental: "De jugement", projected: "Extrapolée" };
export const MS_STATUS: Record<string, string> = {
  proposed: "Proposée", corrected: "Corrigée par l'entité", uncorrected: "Non corrigée",
};
export const CYCLE_LABEL: Record<string, string> = {
  journal: "Écritures (journal)", equity: "Capitaux propres", debt: "Emprunts et dettes financières",
  fixed_assets: "Immobilisations", inventory: "Stocks", purchases: "Achats – fournisseurs", sales: "Ventes – clients",
  payroll: "Personnel et organismes sociaux", taxes: "Impôts et taxes", other_third: "Autres tiers", treasury: "Trésorerie",
  financial: "Charges et produits financiers", other_pl: "Autres charges et produits", unassigned: "Non affecté",
};
export const FINDING_STATUS: Record<string, string> = {
  open: "Ouvert", communicated: "Communiqué à la direction", closed: "Clos",
};

export function Limit({ children }: { children: React.ReactNode }) {
  return <p className="mt-2 text-xs text-slate-500">{children}</p>;
}

const REVIEW_STATUS: Record<string, Status> = {
  no_exception: "validated", explained: "validated", unresolved: "anomaly", not_concluded: "progress",
};
const PROC_CHIP: Record<string, Status> = { not_started: "todo", in_progress: "progress", done: "validated" };

/** Conclusion d'une feuille de travail, dans le système de statuts commun (libellé métier conservé). */
export function StatusBadge({ value }: { value: string | null | undefined }) {
  if (!value) return <StatusChip status="todo" label="Sans conclusion" />;
  return <StatusChip status={REVIEW_STATUS[value] ?? "todo"} label={REVIEW[value] ?? value} />;
}

/** Statut d'une procédure du programme (À faire / En cours / Validé ; « non applicable » reste neutre). */
export function ProcStatusChip({ value }: { value: string }) {
  const st = PROC_CHIP[value];
  if (!st) return <Badge tone="neutral">{PROC_STATUS[value] ?? value}</Badge>;
  return <StatusChip status={st} label={PROC_STATUS[value]} />;
}

export function LinesTable({ rows, max = 30 }: { rows: Row[]; max?: number }) {
  if (rows.length === 0) return null;
  return (
    <div className="mt-2 overflow-x-auto">
      <table className="w-full text-left text-xs">
        <thead>
          <tr className="text-slate-500">
            <th className="pr-2">Ligne</th><th className="pr-2">Pièce</th><th className="pr-2">Date</th><th className="pr-2">Compte</th>
            <th className="pr-2">Débit</th><th className="pr-2">Crédit</th><th>Détail</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, max).map((x, i) => (
            <tr key={i} className="border-t border-slate-100">
              <td className="pr-2">{s(x.source_row)}</td><td className="pr-2">{s(x.entry_id, "")}</td>
              <td className="pr-2">{s(x.entry_date, "")}</td><td className="pr-2">{s(x.account_code, "")}</td>
              <td className="pr-2 tabular">{x.debit == null ? "" : money(x.debit)}</td>
              <td className="pr-2 tabular">{x.credit == null ? "" : money(x.credit)}</td><td>{s(x.detail, "")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > max && <p className="text-xs text-slate-500">{rows.length - max} ligne(s) de plus dans l&apos;export.</p>}
    </div>
  );
}
