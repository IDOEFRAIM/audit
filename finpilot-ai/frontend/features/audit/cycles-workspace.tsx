"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { Drawer } from "@/components/ui/drawer";
import { EmptyBox, ErrorBox, Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { CYCLE_LABEL, asRows, loose, looseList, s } from "./common";
import { NewMisstatement } from "./findings-tabs";
import { LeadTab } from "./lead-tab";
import { LedgerDrawer } from "./ledger-drawer";
import { ProgramTab } from "./program-tab";
import { WorkTab } from "./work-tab";

type CycleItem = { key: string; label: string; flagged: number; procs: number; done: number };

function cycleStatus(c: CycleItem): { label: string; dot: string } {
  if (c.procs > 0 && c.done === c.procs) return { label: "Validé", dot: "bg-emerald-500" };
  if (c.done > 0) return { label: "En cours", dot: "bg-blue-500" };
  return { label: "À faire", dot: "bg-slate-300" };
}

/**
 * Poste de travail du contrôle des cycles, en 3 colonnes côte à côte, chacune défilant seule :
 * 1. la liste verticale des cycles (statut et alertes) ; 2. la feuille maîtresse du cycle choisi (les chiffres, un compte
 * s'ouvre dans le grand livre) ; 3. les diligences : programme de travail, visas, feuilles de travail, et la
 * proposition d'ajustement (écart d'audit) sans quitter le cycle.
 */
export function CycleWorkspace({ base, open, author }: { base: string; open: boolean; author: string }) {
  const lead = useQuery({ queryKey: ["audit-lead", base], queryFn: () => api(`${base}/lead-schedule`, loose) });
  const prog = useQuery({ queryKey: ["audit-program", base], queryFn: () => api(`${base}/program`, looseList) });
  const [picked, setPicked] = useState<string | null>(null);
  const [ledger, setLedger] = useState<{ account: string; label: string } | null>(null);
  const [adjust, setAdjust] = useState(false);

  if (lead.isLoading || prog.isLoading) return <Loading />;
  if (lead.error) return <ErrorBox error={lead.error} />;
  if (prog.error) return <ErrorBox error={prog.error} />;

  const items = new Map<string, CycleItem>();
  const touch = (key: string, label: string) => {
    if (!items.has(key)) items.set(key, { key, label, flagged: 0, procs: 0, done: 0 });
    return items.get(key)!;
  };
  if (lead.data?.status === "completed") {
    for (const c of asRows(lead.data.cycles)) touch(s(c.key), s(c.label)).flagged = Number(c.significant_accounts ?? 0);
  }
  const procs = prog.data ?? [];
  for (const p of procs) {
    const it = touch(s(p.cycle), CYCLE_LABEL[s(p.cycle)] ?? s(p.cycle));
    it.procs += 1;
    if (p.status === "done" || p.status === "not_applicable") it.done += 1;
  }
  const cycles = [...items.values()];
  const selected = cycles.find((c) => c.key === picked) ?? cycles[0] ?? null;
  const idsOf = (list: typeof procs) => list.flatMap((p) => (Array.isArray(p.workpaper_ids) ? (p.workpaper_ids as string[]) : []));
  const linkedAll = idsOf(procs);
  const linkedSel = idsOf(procs.filter((p) => s(p.cycle) === selected?.key));
  const col = "min-w-0 space-y-3 xl:h-[calc(100vh-7.5rem)] xl:overflow-y-auto xl:pr-1";

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)_minmax(0,2fr)]">
      <nav aria-label="Cycles" className={col}>
        <h2 className="px-1 text-[11px] font-medium uppercase tracking-wide text-slate-500">Cycles</h2>
        {cycles.length === 0 ? (
          <EmptyBox>Aucun cycle : la feuille maîtresse suppose une balance retenue en planification ; le programme se charge à droite.</EmptyBox>
        ) : (
          <ul className="space-y-1">
            {cycles.map((c) => {
              const st = cycleStatus(c);
              const on = c.key === selected?.key;
              return (
                <li key={c.key}>
                  <button
                    type="button"
                    aria-pressed={on}
                    onClick={() => setPicked(c.key)}
                    className={cn(
                      "flex w-full items-center gap-2 rounded-md border px-2.5 py-1.5 text-left text-sm",
                      on ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white text-slate-800 hover:bg-slate-50",
                    )}
                  >
                    <span role="img" aria-label={st.label} title={st.label} className={cn("h-2.5 w-2.5 shrink-0 rounded-full", st.dot, on && "ring-2 ring-white/60")} />
                    <span className="min-w-0 flex-1 truncate">{c.label}</span>
                    {c.procs > 0 && <span className={cn("text-xs tabular", on ? "text-slate-300" : "text-slate-500")}>{c.done}/{c.procs}</span>}
                    {c.flagged > 0 && <Badge tone="warn">{c.flagged} ≥ seuil</Badge>}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </nav>

      <section aria-label="Feuille maîtresse" className={col}>
        <LeadTab base={base} open={open} author={author} cycle={selected?.key ?? null} onAccount={(account, label) => setLedger({ account, label })} />
      </section>

      <section aria-label="Diligences et visas" className={col}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold">Diligences &amp; visas{selected ? ` — ${selected.label}` : ""}</h2>
          {open && (
            <Button size="sm" variant="outline" onClick={() => setAdjust(true)}>+ Proposer un ajustement</Button>
          )}
        </div>
        <ProgramTab base={base} open={open} author={author} cycle={selected?.key ?? null} />
        {selected && (
          <Card>
            <CardTitle>Feuilles de travail — {selected.label}</CardTitle>
            <WorkTab base={base} open={open} author={author} ids={linkedSel} tools={false} />
          </Card>
        )}
        <details className="rounded-xl border border-slate-200 bg-white p-4">
          <summary className="cursor-pointer select-none text-sm font-semibold">Tests d&apos;écritures, échantillonnage et autres feuilles</summary>
          <div className="mt-3">
            <WorkTab base={base} open={open} author={author} excludeIds={linkedAll} tools />
          </div>
        </details>
      </section>

      <LedgerDrawer base={base} account={ledger?.account ?? null} label={ledger?.label ?? ""} onClose={() => setLedger(null)} />
      <Drawer open={adjust} title={`Proposer un ajustement${selected ? ` — ${selected.label}` : ""}`} onClose={() => setAdjust(false)}>
        <p className="mb-3 text-xs text-slate-600">
          L&apos;écart est enregistré dans les écarts d&apos;audit (Synthèse &amp; Supervision) avec son écriture de correction ; ses effets sont calculés par le serveur.
        </p>
        <NewMisstatement base={base} author={author} cycle={selected?.key ?? null} onCreated={() => setAdjust(false)} />
      </Drawer>
    </div>
  );
}
