"use client";

import { fieldClass } from "@/components/ui/states";
import type { Analysis } from "@/lib/schemas";
import type { Filters } from "./use-analysis";

const SOURCE_LABEL: Record<string, string> = { journal: "Journal", trial_balance: "Balance" };

function Sel({ label, value, onChange, children }: {
  label: string; value: string; onChange: (v: string) => void; children: React.ReactNode;
}) {
  return (
    <label className="text-xs text-slate-600">
      {label}
      <select className={`${fieldClass} mt-1 min-w-32`} value={value} onChange={(e) => onChange(e.target.value)}>
        {children}
      </select>
    </label>
  );
}

export function FilterBar({ filters, setFilters, base, currencies }: {
  filters: Filters;
  setFilters: (f: Filters) => void;
  base: Analysis | undefined;
  currencies: string[];
}) {
  const set = (k: keyof Filters) => (v: string) => setFilters({ ...filters, [k]: v });
  const periods = base?.periods ?? [];
  const years = [...new Set(periods.map((p) => p.slice(0, 4)))];
  const sources = base?.available_sources ?? [];
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3" role="group" aria-label="Filtres">
      {sources.length > 1 && (
        <Sel label="Source" value={filters.source} onChange={set("source")}>
          <option value="">Automatique</option>
          {sources.map((s) => <option key={s} value={s}>{SOURCE_LABEL[s] ?? s}</option>)}
        </Sel>
      )}
      {currencies.length > 0 && (
        <Sel label="Devise (obligatoire)" value={filters.currency} onChange={set("currency")}>
          <option value="">Choisir…</option>
          {currencies.map((c) => <option key={c} value={c}>{c}</option>)}
        </Sel>
      )}
      {base && base.currency && currencies.length === 0 && (
        <p className="pb-2 text-xs text-slate-600">Devise : <strong>{base.currency}</strong></p>
      )}
      {years.length > 1 && (
        <Sel label="Exercice" value={filters.year} onChange={set("year")}>
          <option value="">Tous</option>
          {years.map((y) => <option key={y} value={y}>{y}</option>)}
        </Sel>
      )}
      {periods.length > 1 && (
        <>
          <Sel label="De" value={filters.period_from} onChange={set("period_from")}>
            <option value="">Début</option>
            {periods.map((p) => <option key={p} value={p}>{p}</option>)}
          </Sel>
          <Sel label="À" value={filters.period_to} onChange={set("period_to")}>
            <option value="">Fin</option>
            {periods.map((p) => <option key={p} value={p}>{p}</option>)}
          </Sel>
        </>
      )}
    </div>
  );
}
