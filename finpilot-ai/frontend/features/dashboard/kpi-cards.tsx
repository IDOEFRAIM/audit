import { Card } from "@/components/ui/card";
import { formatMetric, INSUFFICIENT } from "@/lib/format";
import type { Analysis } from "@/lib/schemas";
import { findMetric } from "../analysis/use-analysis";

const KPIS = ["revenue", "expenses", "result", "net_margin_rate", "treasury", "working_capital"] as const;

export function KpiCards({ data }: { data: Analysis }) {
  const latest = data.periods.at(-1);
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {KPIS.map((code) => {
        const m = findMetric(data, code, latest);
        if (!m) return null;
        const missing = m.value === null;
        return (
          <Card key={code} className="p-4" title={m.formula}>
            <p className="text-xs text-slate-500">
              {m.label} · {m.period === "global" ? "global" : m.period}
            </p>
            <p className={`mt-1 tabular ${missing ? "text-base font-medium text-slate-400" : "text-2xl font-semibold"}`}>
              {missing ? INSUFFICIENT : formatMetric(m.value, m.unit)}
            </p>
            {missing && <p className="mt-1 text-xs text-slate-500">{m.reason}</p>}
          </Card>
        );
      })}
    </div>
  );
}
