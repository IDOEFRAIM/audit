"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { Limit, type Row, areaCls, inputCls, loose, money, s } from "./common";

/** Planification : repères chiffrés (provenance), seuils calculés selon les pourcentages choisis par l'auditeur. */
export function PlanningTab({ base, open, onSaved }: { base: string; open: boolean; onSaved: () => void }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["audit-planning", base], queryFn: () => api(`${base}/planning`, loose) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  return (
    <PlanningForm
      key={JSON.stringify(d.plan ?? null)}
      base={base}
      d={d}
      open={open}
      onSaved={() => { qc.invalidateQueries({ queryKey: ["audit-planning", base] }); onSaved(); }}
    />
  );
}

function PlanningForm({ base, d, open, onSaved }: { base: string; d: Row; open: boolean; onSaved: () => void }) {
  const bms = (d.benchmarks ?? {}) as Record<string, Row>;
  const plan = (d.plan ?? null) as Row | null;
  const periods = (d.balance_periods ?? []) as string[];
  const [f, setF] = useState({
    benchmark: s(plan?.benchmark, "revenue"),
    benchmark_value: s(plan?.benchmark === "manual" ? plan?.benchmark_value : "", ""),
    pct: s(plan?.pct, "1"),
    performance_pct: s(plan?.performance_pct, "75"),
    trivial_pct: s(plan?.trivial_pct, "5"),
    justification: s(plan?.justification, ""),
    decided_by: s(plan?.decided_by, ""),
    n: s(d.balance_period_n, ""),
    n1: s(d.balance_period_n1, ""),
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value });
  const save = useMutation({
    mutationFn: () =>
      api(`${base}/planning`, loose, {
        method: "PUT",
        json: {
          materiality: {
            benchmark: f.benchmark,
            ...(f.benchmark === "manual" ? { benchmark_value: f.benchmark_value } : {}),
            pct: f.pct, performance_pct: f.performance_pct, trivial_pct: f.trivial_pct,
            justification: f.justification, decided_by: f.decided_by,
          },
          balance_period_n: f.n || null,
          balance_period_n1: f.n1 || null,
        },
      }),
    onSuccess: onSaved,
  });
  const chosen = bms[f.benchmark];
  const ok = f.justification.trim().length >= 10 && f.decided_by.trim() && (f.benchmark === "manual" ? Number(f.benchmark_value) > 0 : chosen?.value != null);
  return (
    <div className="space-y-4">
      <Card className="overflow-x-auto">
        <CardTitle hint="valeurs calculées par le moteur, provenance indiquée">Repères disponibles</CardTitle>
        <table className="w-full text-left text-sm">
          <thead><tr className="text-xs text-slate-500"><th className="px-2">Repère</th><th className="px-2">Valeur</th><th className="px-2">Source ou motif</th><th className="px-2">Pratique courante</th></tr></thead>
          <tbody>
            {Object.entries(bms).filter(([k]) => k !== "manual").map(([k, b]) => (
              <tr key={k} className="border-t border-slate-100" data-testid={`bm-${k}`}>
                <td className="px-2 py-1">{s(b.label)}</td>
                <td className="px-2 py-1 tabular">{b.value == null ? <span className="text-slate-500">Indisponible</span> : money(b.value)}</td>
                <td className="px-2 py-1 text-xs text-slate-600">{s(b.source ?? b.reason, "")}</td>
                <td className="px-2 py-1 text-xs text-slate-500">{s(b.practice, "")}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <Limit>{s(d.practice_note, "")}</Limit>
      </Card>

      {plan && (
        <Card data-testid="plan-current">
          <CardTitle hint={`décidé par ${s(plan.decided_by)}`}>Seuils retenus</CardTitle>
          <div className="grid gap-3 text-sm sm:grid-cols-3">
            <div><div className="text-xs text-slate-500">Seuil de signification global</div><strong className="tabular">{money(plan.overall)}</strong><div className="text-xs text-slate-500">{s(plan.pct)} % de {money(plan.benchmark_value)}</div></div>
            <div><div className="text-xs text-slate-500">Seuil de travail (tests)</div><strong className="tabular">{money(plan.performance)}</strong><div className="text-xs text-slate-500">{s(plan.performance_pct)} % du global</div></div>
            <div><div className="text-xs text-slate-500">Anomalies insignifiantes</div><strong className="tabular">{money(plan.trivial)}</strong><div className="text-xs text-slate-500">{s(plan.trivial_pct)} % du global</div></div>
          </div>
          <Limit>Source du repère : {s(plan.benchmark_source)}. Justification : {s(plan.justification)}. {s(plan.formula, "")}</Limit>
        </Card>
      )}

      {open && (
        <Card>
          <CardTitle>{plan ? "Modifier la planification" : "Fixer les seuils"}</CardTitle>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-xs text-slate-600">Repère
              <select className={inputCls} value={f.benchmark} onChange={set("benchmark")}>
                {Object.entries(bms).map(([k, b]) => <option key={k} value={k}>{s(b.label)}</option>)}
              </select>
            </label>
            {f.benchmark === "manual" && (
              <label className="text-xs text-slate-600">Montant du repère<input className={inputCls} inputMode="decimal" value={f.benchmark_value} onChange={set("benchmark_value")} /></label>
            )}
            <label className="text-xs text-slate-600">% du repère (seuil global)<input className={inputCls} inputMode="decimal" value={f.pct} onChange={set("pct")} /></label>
            <label className="text-xs text-slate-600">% du global (seuil de travail)<input className={inputCls} inputMode="decimal" value={f.performance_pct} onChange={set("performance_pct")} /></label>
            <label className="text-xs text-slate-600">% du global (insignifiant)<input className={inputCls} inputMode="decimal" value={f.trivial_pct} onChange={set("trivial_pct")} /></label>
            <label className="text-xs text-slate-600">Balance N
              <select className={inputCls} value={f.n} onChange={set("n")}>
                <option value="">—</option>
                {periods.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </label>
            <label className="text-xs text-slate-600">Balance N-1
              <select className={inputCls} value={f.n1} onChange={set("n1")}>
                <option value="">—</option>
                {periods.map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            </label>
            <label className="text-xs text-slate-600">Décidé par<input className={inputCls} value={f.decided_by} onChange={set("decided_by")} /></label>
          </div>
          <label className="mt-3 block text-xs text-slate-600">Justification du choix (obligatoire)
            <textarea className={areaCls} value={f.justification} onChange={set("justification")} />
          </label>
          {f.benchmark !== "manual" && chosen?.value == null && (
            <p className="mt-2 text-xs text-amber-800">Repère indisponible : {s(chosen?.reason)}</p>
          )}
          <div className="mt-3"><Button disabled={!ok || save.isPending} onClick={() => save.mutate()}>Calculer et enregistrer les seuils</Button></div>
          {save.error != null && <div className="mt-2"><ErrorBox error={save.error} /></div>}
        </Card>
      )}

      <Card className="overflow-x-auto">
        <CardTitle>Cycles d&apos;audit</CardTitle>
        <ul className="grid gap-1 text-sm sm:grid-cols-2">
          {((d.cycles ?? []) as Row[]).map((c) => (
            <li key={s(c.key)}><Badge tone="info">{s(c.label)}</Badge> <span className="text-xs text-slate-500">{((c.prefixes ?? []) as string[]).join(", ")}</span></li>
          ))}
        </ul>
        <Limit>{s(d.cycles_note, "")}</Limit>
      </Card>
    </div>
  );
}
