"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox } from "@/components/ui/states";
import { formatNumber, toChartNumber } from "@/lib/format";
import type { Analysis } from "@/lib/schemas";

const COLORS = { revenue: "#2563eb", expenses: "#f59e0b", result: "#0f766e" };
const compact = (v: number) => new Intl.NumberFormat("fr-FR", { notation: "compact" }).format(v);
const tip = (v: unknown) => formatNumber(v === null || v === undefined ? null : String(v), 0);

export function TrendChart({ data }: { data: Analysis }) {
  const rows = data.series.map((s) => ({
    period: s.period,
    Produits: toChartNumber(s.revenue),
    Charges: toChartNumber(s.expenses),
    Résultat: toChartNumber(s.result),
  }));
  const hasAny = rows.some((r) => r.Produits !== null || r.Charges !== null);
  return (
    <Card>
      <CardTitle hint={data.currency ?? undefined}>Produits, charges et résultat par période</CardTitle>
      {!hasAny ? (
        <EmptyBox>Données insuffisantes : aucun compte de produits ou de charges.</EmptyBox>
      ) : (
        <div className="h-72" role="img" aria-label="Graphique des produits, charges et résultat par période">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <ComposedChart data={rows} margin={{ left: 8, right: 8 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="period" tick={{ fontSize: 12 }} />
              <YAxis tickFormatter={compact} tick={{ fontSize: 12 }} width={56} />
              <Tooltip formatter={tip} />
              <Legend />
              <Bar dataKey="Produits" fill={COLORS.revenue} radius={[3, 3, 0, 0]} />
              <Bar dataKey="Charges" fill={COLORS.expenses} radius={[3, 3, 0, 0]} />
              <Line dataKey="Résultat" stroke={COLORS.result} strokeWidth={2} dot connectNulls={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}

export function ExpenseBreakdown({ data }: { data: Analysis }) {
  const rows = data.expense_breakdown.map((b) => ({
    label: b.label,
    Montant: toChartNumber(b.amount),
  }));
  return (
    <Card>
      <CardTitle hint="cumul des périodes affichées">Répartition des charges par catégorie</CardTitle>
      {rows.length === 0 ? (
        <EmptyBox>Aucune charge (classe 6) dans les données.</EmptyBox>
      ) : (
        <div className="h-72" role="img" aria-label="Répartition des charges par catégorie">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 16 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
              <XAxis type="number" tickFormatter={compact} tick={{ fontSize: 12 }} />
              <YAxis type="category" dataKey="label" width={150} tick={{ fontSize: 11 }} />
              <Tooltip formatter={tip} />
              <Bar dataKey="Montant" fill={COLORS.expenses} radius={[0, 3, 3, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  );
}
