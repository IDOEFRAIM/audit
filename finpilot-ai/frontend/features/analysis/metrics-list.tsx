import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { formatMetric, INSUFFICIENT } from "@/lib/format";
import type { Analysis, Metric } from "@/lib/schemas";

function uniq(items: string[]) {
  return [...new Set(items)];
}

function MetricCard({ metrics }: { metrics: Metric[] }) {
  const first = metrics[0];
  const accounts = uniq(metrics.flatMap((m) => m.source_accounts));
  const assumptions = uniq(metrics.flatMap((m) => m.assumptions));
  const warnings = uniq(metrics.flatMap((m) => m.warnings));
  return (
    <Card className="p-4">
      <h3 className="text-sm font-semibold">{first.label}</h3>
      <p className="text-xs text-slate-500">Formule : {first.formula}</p>
      <table className="mt-3 w-full text-left text-sm">
        <tbody>
          {metrics.map((m) => (
            <tr key={m.period} className="border-t border-slate-100">
              <td className="w-28 py-1.5 text-slate-600">{m.period === "global" ? "Global" : m.period}</td>
              <td className={`tabular py-1.5 ${m.value === null ? "text-slate-400" : "font-medium"}`}>
                {m.value === null ? INSUFFICIENT : formatMetric(m.value, m.unit)}
              </td>
              <td className="py-1.5 text-right">
                {m.status === "insufficient_data" ? (
                  <span className="text-xs text-slate-500">{m.reason}</span>
                ) : (
                  <Badge tone="ok">Calculé</Badge>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {(accounts.length > 0 || assumptions.length > 0 || warnings.length > 0) && (
        <details className="mt-2 text-xs text-slate-600">
          <summary className="cursor-pointer font-medium">Sources, hypothèses et avertissements</summary>
          {accounts.length > 0 && (
            <p className="mt-1">
              Comptes sources : <span className="tabular">{accounts.slice(0, 30).join(", ")}</span>
              {accounts.length > 30 && "…"}
            </p>
          )}
          {assumptions.length > 0 && (
            <ul className="mt-1 list-disc pl-5">{assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
          )}
          {warnings.map((w) => (
            <p key={w} className="mt-1 text-amber-800">⚠ {w}</p>
          ))}
        </details>
      )}
    </Card>
  );
}

export function MetricsList({ data }: { data: Analysis }) {
  const byCode = new Map<string, Metric[]>();
  for (const m of data.metrics) byCode.set(m.code, [...(byCode.get(m.code) ?? []), m]);
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      {[...byCode.entries()].map(([code, ms]) => (
        <MetricCard key={code} metrics={ms} />
      ))}
    </div>
  );
}
