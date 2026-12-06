"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { type Row, s } from "./common";
import { CYC, type CP, REVIEW, SourceBadge, Statuses, cyc, obj, rows, strs, useC, Caveats } from "./control-common";

const VIEWS: Record<string, string> = { risk: "Par risque", objective: "Par objectif", control: "Par contrôle", cycle: "Par cycle", process: "Par processus" };

function Gaps({ gaps }: { gaps: Row[] }) {
  if (!gaps.length) return <span className="text-xs text-slate-400">Aucune lacune documentaire</span>;
  return <span className="flex flex-wrap gap-1">{gaps.map((g, i) => <Badge key={i} tone="warn" title="Lacune documentaire : ce n'est pas une faiblesse du contrôle interne">{s(g.label)}</Badge>)}</span>;
}

function CtlLine({ c }: { c: Row }) {
  return (
    <li className="text-xs">
      <span className="font-medium">{s(c.title)}</span> · {s(c.control_type_label)} · {s(c.execution_mode_label)} · v{s(c.version)} · {REVIEW[s(c.review_state, "")] ?? s(c.review_state)}
      {c.source_alert === true && <> <SourceBadge state="modified" label="Source à prendre en compte" /></>}
      <div className="text-slate-500">Responsable : {strs(c.actors).join(", ") || "non renseigné"} · Fréquence : {s(c.frequency, "non renseignée")}</div>
      <Statuses c={c} />
      <Gaps gaps={rows(c.gaps)} />
    </li>
  );
}

/** Matrice des risques et des contrôles : projection calculée à la demande (pas une seconde source de vérité). */
export function MatrixTab({ base }: CP) {
  const [view, setView] = useState("risk");
  const [cycle, setCycle] = useState("");
  const [gap, setGap] = useState("");
  const [status, setStatus] = useState("");
  const q = useC(base, "matrix", { view, cycle, gap, status });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const m = obj(q.data);
  const labels = obj(m.gap_labels) as Record<string, string>;
  const counts = obj(m.gap_counts);
  return (
    <div className="space-y-3" data-testid="matrix-tab">
      <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">{s(m.note)} {s(m.gap_note)}</p>
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Vues et filtres de la matrice">
        {Object.entries(VIEWS).map(([k, v]) => (
          <button key={k} type="button" aria-pressed={view === k} className={`rounded border px-2 py-1 text-xs ${view === k ? "bg-slate-900 text-white" : "bg-white"}`} onClick={() => setView(k)}>{v}</button>
        ))}
        <select className={`${fieldClass} !w-40`} value={cycle} onChange={(e) => setCycle(e.target.value)} aria-label="Filtre par cycle"><option value="">Tous les cycles</option>{Object.entries(CYC).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={`${fieldClass} !w-64`} value={gap} onChange={(e) => setGap(e.target.value)} aria-label="Filtre par lacune"><option value="">Toutes les lacunes</option>{Object.entries(labels).map(([k, v]) => <option key={k} value={k}>{v} ({s(counts[k], "0")})</option>)}</select>
        <select className={`${fieldClass} !w-44`} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filtre par état de revue"><option value="">Tous les états</option>{Object.entries(REVIEW).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </div>
      {view === "risk" && (rows(m.by_risk).length ? rows(m.by_risk).map((r) => {
        const rk = obj(r.risk);
        return (
          <Card key={s(rk.id)} data-testid="matrix-risk-row">
            <CardTitle>{s(rk.title)} <span className="text-xs font-normal text-slate-500">· {cyc(rk.cycle_key)} · niveau inhérent {s(rk.inherent_level)}</span></CardTitle>
            <p className="text-xs text-slate-600">Objectifs de contrôle : {rows(r.objectives).map((o) => `${s(o.title)} (${s(o.status_label)})`).join(" ; ") || "aucun"}</p>
            <ul className="mt-1 space-y-2">{rows(r.controls).map((c) => <CtlLine key={s(c.id)} c={c} />)}</ul>
            <div className="mt-1"><Gaps gaps={rows(r.gaps)} /></div>
          </Card>
        );
      }) : <EmptyBox>Aucun risque ne correspond aux filtres.</EmptyBox>)}
      {view === "objective" && (rows(m.by_objective).length ? rows(m.by_objective).map((o) => (
        <Card key={s(obj(o.objective).id)}>
          <CardTitle>{s(obj(o.objective).title)}</CardTitle>
          <ul className="mt-1 space-y-2">{rows(o.controls).map((c) => <CtlLine key={s(c.id)} c={c} />)}</ul>
          <Gaps gaps={rows(o.gaps)} />
        </Card>
      )) : <EmptyBox>Aucun objectif de contrôle.</EmptyBox>)}
      {view === "control" && (rows(m.by_control).length ? <ul className="space-y-2">{rows(m.by_control).map((c) => <li key={s(c.id)} className="rounded border bg-white p-2"><ul><CtlLine c={c} /></ul></li>)}</ul> : <EmptyBox>Aucun contrôle identifié.</EmptyBox>)}
      {(view === "cycle" || view === "process") && (rows(m.groups).length ? rows(m.groups).map((g) => (
        <Card key={s(g.key)}>
          <CardTitle>{s(g.label)}</CardTitle>
          <ul className="mt-1 space-y-2">{rows(g.controls).map((c) => <CtlLine key={s(c.id)} c={c} />)}</ul>
          {rows(g.risks).length > 0 && <p className="text-xs text-slate-600">Risques : {rows(g.risks).map((r) => s(obj(r.risk).title)).join(" ; ")}</p>}
        </Card>
      )) : <EmptyBox>Aucun élément pour cette vue.</EmptyBox>)}
      <Caveats items={m.caveats} />
    </div>
  );
}
