"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, fieldClass, Loading } from "@/components/ui/states";
import { api, qs } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { comparisonSchema } from "@/lib/schemas";

const NAME: Record<string, string> = { revenue: "Produits", expenses: "Charges", result: "Résultat" };

export function CompareCard({
  orgId, periods, source, currency,
}: { orgId: string; periods: string[]; source: string; currency: string }) {
  const [a, setA] = useState(periods.length > 1 ? periods[periods.length - 2] : "");
  const [b, setB] = useState(periods.at(-1) ?? "");
  const enabled = !!a && !!b && a !== b;
  const q = useQuery({
    queryKey: ["compare", orgId, a, b, source, currency],
    queryFn: () =>
      api(`/organizations/${orgId}/analysis/compare${qs({ period_a: a, period_b: b, source, currency })}`, comparisonSchema),
    enabled,
    retry: false,
  });
  return (
    <Card>
      <CardTitle>Comparer deux périodes</CardTitle>
      {periods.length < 2 ? (
        <EmptyBox>Au moins deux périodes sont nécessaires pour comparer.</EmptyBox>
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-3">
            {([["Période A (référence)", a, setA], ["Période B", b, setB]] as const).map(([label, v, set]) => (
              <label key={label} className="text-xs text-slate-600">
                {label}
                <select className={`${fieldClass} mt-1 min-w-32`} value={v} onChange={(e) => set(e.target.value)}>
                  {periods.map((p) => <option key={p}>{p}</option>)}
                </select>
              </label>
            ))}
          </div>
          {!enabled && <p className="text-sm text-slate-500">Choisissez deux périodes différentes.</p>}
          {q.isLoading && <Loading />}
          {q.error && <ErrorBox error={q.error} />}
          {q.data && (
            <div className="space-y-4 text-sm">
              <table className="w-full text-left">
                <thead>
                  <tr className="text-xs text-slate-500">
                    <th className="py-1">Indicateur</th><th>{a}</th><th>{b}</th><th>Écart</th><th>Écart %</th>
                  </tr>
                </thead>
                <tbody>
                  {q.data.deltas.map((d) => (
                    <tr key={d.name} className="border-t border-slate-100">
                      <td className="py-1.5">{NAME[d.name] ?? d.name}</td>
                      <td className="tabular">{formatNumber(d.value_a, 0)}</td>
                      <td className="tabular">{formatNumber(d.value_b, 0)}</td>
                      <td className="tabular font-medium">{formatNumber(d.delta, 0)}</td>
                      <td className="tabular" title={d.reason ?? undefined}>
                        {d.delta_pct === null ? "n.d." : `${formatNumber(d.delta_pct)} %`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div>
                <h3 className="mb-1 font-medium">Comptes expliquant l&apos;évolution du résultat</h3>
                {q.data.account_impacts.length === 0 ? (
                  <p className="text-slate-500">Aucun écart par compte.</p>
                ) : (
                  <table className="w-full text-left">
                    <thead>
                      <tr className="text-xs text-slate-500">
                        <th className="py-1">Compte</th><th>{a}</th><th>{b}</th><th>Impact sur le résultat</th>
                      </tr>
                    </thead>
                    <tbody>
                      {q.data.account_impacts.map((i) => (
                        <tr key={i.account_code} className="border-t border-slate-100">
                          <td className="py-1.5"><span className="tabular text-slate-500">{i.account_code}</span> {i.account_label}</td>
                          <td className="tabular">{formatNumber(i.amount_a, 0)}</td>
                          <td className="tabular">{formatNumber(i.amount_b, 0)}</td>
                          <td className={`tabular font-medium ${i.impact_on_result.startsWith("-") ? "text-red-700" : "text-emerald-700"}`}>
                            {formatNumber(i.impact_on_result, 0)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
              <p className="text-xs text-slate-500">{q.data.formula}</p>
            </div>
          )}
        </>
      )}
    </Card>
  );
}
