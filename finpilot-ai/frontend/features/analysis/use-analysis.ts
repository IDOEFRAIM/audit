"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, ApiError, qs } from "@/lib/api";
import { analysisSchema, type Analysis } from "@/lib/schemas";

export type Filters = {
  source: string;
  currency: string;
  year: string;
  period_from: string;
  period_to: string;
};
export const NO_FILTERS: Filters = { source: "", currency: "", year: "", period_from: "", period_to: "" };

export function currenciesFromError(err: unknown): string[] {
  if (err instanceof ApiError && err.status === 422) {
    const d = err.details as { currencies?: unknown } | undefined;
    if (Array.isArray(d?.currencies)) return d.currencies.filter((c): c is string => typeof c === "string");
  }
  return [];
}

export function useAnalysis(orgId: string) {
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const run = (f: Partial<Filters>) =>
    api(`/organizations/${orgId}/analysis${qs(f)}`, analysisSchema);

  // Requête de base (sans filtre de période) : fournit les périodes et sources disponibles.
  const base = useQuery({
    queryKey: ["analysis-base", orgId, filters.source, filters.currency],
    queryFn: () => run({ source: filters.source, currency: filters.currency }),
    retry: false,
  });
  const data = useQuery<Analysis>({
    queryKey: ["analysis", orgId, filters],
    queryFn: () => run(filters),
    retry: false,
    enabled: base.isSuccess,
  });
  return { filters, setFilters, base, data, currencies: currenciesFromError(base.error) };
}

export function findMetric(a: Analysis, code: string, period: string | undefined) {
  return (
    a.metrics.find((m) => m.code === code && m.period === period) ??
    a.metrics.find((m) => m.code === code && m.period === "global")
  );
}
