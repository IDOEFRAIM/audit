"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { Limit, type Row, asRows, loose, money, s } from "./common";

/** Feuilles maîtresses : soldes N-1 / N par cycle, revue analytique, contrôles balance/journal et ouverture. */
export function LeadTab({ base, open, author }: { base: string; open: boolean; author: string }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["audit-lead", base], queryFn: () => api(`${base}/lead-schedule`, loose) });
  const [only, setOnly] = useState(false);
  const freeze = useMutation({
    mutationFn: () => api(`${base}/lead-schedule/freeze`, loose, { json: { created_by: author } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["workpapers", base] }),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  if (d.status !== "completed") {
    return (
      <EmptyBox>
        Feuilles maîtresses indisponibles : {s(d.reason)}{" "}
        {asRows(d.available_periods).length > 0 && `Périodes de balance disponibles : ${(d.available_periods as string[]).join(", ")} (à choisir dans la planification).`}
      </EmptyBox>
    );
  }
  const ck = (d.checks ?? {}) as Row;
  const check = (label: string, v: unknown, okWhen: (x: unknown) => boolean) => (
    <li className="flex items-center gap-2">
      <Badge tone={v === null || v === undefined ? "neutral" : okWhen(v) ? "ok" : "warn"}>{v === null || v === undefined ? "Non vérifiable" : String(v)}</Badge>
      <span>{label}</span>
    </li>
  );
  return (
    <div className="space-y-4">
      <Card>
        <CardTitle hint={`seuil de travail ${money(d.threshold)}`}>Contrôles de cohérence — N-1 {s(d.period_n1)} → N {s(d.period_n)}</CardTitle>
        <ul className="grid gap-1 text-sm sm:grid-cols-2" data-testid="lead-checks">
          {check("Balance N équilibrée", ck.balance_n_balanced === true ? "Oui" : ck.balance_n_balanced === false ? "Non" : null, (x) => x === "Oui")}
          {check("Écarts balance / journal", ck.recon_gaps, (x) => x === 0)}
          {check("Écarts ouverture N / clôture N-1", ck.opening_gaps, (x) => x === 0)}
          {check("Variations ≥ seuil de travail", ck.significant_variations, (x) => x === 0)}
          {check("Comptes non affectés à un cycle", ck.unassigned_accounts, (x) => x === 0)}
        </ul>
        {asRows(d.notes).map((n, i) => <p key={i} className="mt-1 text-xs text-amber-800">{String(n)}</p>)}
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-1 text-xs text-slate-600"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} />Seulement les comptes signalés</label>
          {open && <Button disabled={!author.trim() || freeze.isPending} onClick={() => freeze.mutate()}>Figer en feuille de travail</Button>}
          {freeze.isSuccess && <span className="text-xs text-emerald-700">Feuille créée (onglet Travaux).</span>}
        </div>
        {freeze.error != null && <div className="mt-2"><ErrorBox error={freeze.error} /></div>}
        <Limit>{s(d.limits, "")} {s(d.cycles_note, "")}</Limit>
      </Card>
      {asRows(d.cycles).map((c) => {
        const rows = asRows(c.accounts).filter((a) => !only || asRows(a.flags).length > 0);
        if (only && rows.length === 0) return null;
        return (
          <Card key={s(c.key)} className="overflow-x-auto" data-testid={`lead-${s(c.key)}`}>
            <CardTitle hint={`${s(c.significant_accounts)} compte(s) ≥ seuil`}>{s(c.label)} — N {money(c.total_n)} · variation {money(c.total_delta)}</CardTitle>
            <table className="w-full text-left text-xs">
              <thead><tr className="text-slate-500"><th className="pr-2">Compte</th><th className="pr-2">N-1</th><th className="pr-2">N</th><th className="pr-2">Variation</th><th className="pr-2">%</th><th className="pr-2">% seuil</th><th className="pr-2">Journal</th><th>Signalements</th></tr></thead>
              <tbody>
                {rows.map((a) => (
                  <tr key={s(a.account)} className={`border-t border-slate-100 ${a.significant ? "bg-amber-50" : ""}`}>
                    <td className="pr-2">{s(a.account)} <span className="text-slate-500">{s(a.label, "")}</span></td>
                    <td className="pr-2 tabular">{money(a.n1)}</td><td className="pr-2 tabular">{money(a.n)}</td>
                    <td className="pr-2 tabular">{money(a.delta)}</td><td className="pr-2 tabular">{a.delta_pct == null ? "n/d" : `${s(a.delta_pct)} %`}</td>
                    <td className="pr-2 tabular">{a.of_threshold_pct == null ? "n/d" : `${s(a.of_threshold_pct)} %`}</td>
                    <td className="pr-2 tabular">{money(a.journal_movement)}</td>
                    <td className="text-amber-800">{asRows(a.flags).map(String).join(" · ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        );
      })}
    </div>
  );
}
