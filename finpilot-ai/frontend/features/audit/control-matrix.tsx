"use client";

import { Fragment, useMemo, useState } from "react";
import { Pill, TableShell } from "@/components/ds";
import { useProvenance } from "@/components/provenance";
import { Badge } from "@/components/ui/badge";
import { API_BASE } from "@/lib/api";
import { usePersistentState } from "@/lib/use-persistent";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { type Row, s } from "./common";
import { CYC, type CP, REVIEW, Statuses, cyc, obj, rows, strs, useC, Caveats } from "./control-common";

const VIEWS: Record<string, string> = { risk: "Par risque", objective: "Par objectif", control: "Par contrôle", cycle: "Par cycle", process: "Par processus" };

function Gaps({ gaps }: { gaps: Row[] }) {
  if (!gaps.length) return <span className="text-xs text-slate-400">Aucune lacune documentaire</span>;
  return <span className="flex flex-wrap gap-1">{gaps.map((g, i) => <Badge key={i} tone="warn" title="Lacune documentaire : ce n'est pas une faiblesse du contrôle interne">{s(g.label)}</Badge>)}</span>;
}

type Line = { key: string; group: string; groupSub?: string; risk?: Row; ctl?: Row; gaps: Row[]; objectives?: string };
type ColKey = "group" | "control" | "design" | "impl" | "operating" | "review" | "gaps" | "type" | "mode" | "owner" | "frequency" | "version" | "objectives";
const COLS: { key: ColKey; label: string; essential: boolean }[] = [
  { key: "group", label: "Risque / objectif / cycle", essential: true }, { key: "control", label: "Contrôle", essential: true }, { key: "design", label: "Conception", essential: true },
  { key: "impl", label: "Mise en œuvre", essential: true }, { key: "operating", label: "Fonctionnement", essential: true }, { key: "review", label: "Revue", essential: true }, { key: "gaps", label: "Lacunes documentaires", essential: true },
  { key: "type", label: "Type", essential: false }, { key: "mode", label: "Mode", essential: false }, { key: "owner", label: "Responsable", essential: false }, { key: "frequency", label: "Fréquence", essential: false },
  { key: "version", label: "Version", essential: false }, { key: "objectives", label: "Objectifs", essential: false },
];
const LEVEL: Record<string, string> = { high: "élevé", moderate: "modéré", low: "faible", not_assessed: "non apprécié" };
const DESIGN: Record<string, string> = { not_assessed: "Non évaluée", adequate: "Adéquate", partial: "Partiellement adéquate", inadequate: "Inadéquate", inconclusive: "Non concluante" };
const IMPL: Record<string, string> = { not_verified: "Non vérifiée", established: "Constatée", partial: "Partiellement constatée", not_established: "Non constatée", inconclusive: "Non concluante" };
const OPER: Record<string, string> = { not_tested: "Non testé", not_assessed: "Non évalué", effective_on_scope: "Efficace sur le périmètre testé", deficient_on_scope: "Déficient sur le périmètre testé", inconclusive: "Non concluant" };

/** Aplatit les vues du serveur en lignes de tableau (risque × contrôle, objectif × contrôle…). Aucune donnée n'est recalculée ni copiée. */
function lines(view: string, m: Row): Line[] {
  const out: Line[] = [];
  if (view === "risk") rows(m.by_risk).forEach((r) => {
    const rk = obj(r.risk);
    const objs = rows(r.objectives).map((o) => s(o.title)).join(" ; ");
    const base = { group: s(rk.title), groupSub: `${cyc(rk.cycle_key)} · niveau inhérent ${LEVEL[s(rk.inherent_level)] ?? s(rk.inherent_level)}`, risk: rk, objectives: objs };
    if (!rows(r.controls).length) out.push({ ...base, key: `${s(rk.id)}-none`, gaps: rows(r.gaps) });
    rows(r.controls).forEach((c) => out.push({ ...base, key: `${s(rk.id)}-${s(c.id)}`, ctl: c, gaps: rows(c.gaps) }));
  });
  if (view === "objective") rows(m.by_objective).forEach((o) => {
    const ob = obj(o.objective);
    if (!rows(o.controls).length) out.push({ key: `${s(ob.id)}-none`, group: s(ob.title), gaps: rows(o.gaps) });
    rows(o.controls).forEach((c) => out.push({ key: `${s(ob.id)}-${s(c.id)}`, group: s(ob.title), ctl: c, gaps: rows(c.gaps) }));
  });
  if (view === "control") rows(m.by_control).forEach((c) => out.push({ key: s(c.id), group: "—", ctl: c, gaps: rows(c.gaps) }));
  if (view === "cycle" || view === "process") rows(m.groups).forEach((g) => {
    rows(g.controls).forEach((c) => out.push({ key: `${s(g.key)}-${s(c.id)}`, group: s(g.label), groupSub: rows(g.risks).length ? `${rows(g.risks).length} risque(s)` : undefined, ctl: c, gaps: rows(c.gaps) }));
  });
  return out;
}

/** Matrice des risques et des contrôles : projection calculée à la demande (pas une seconde source de vérité), exploitable comme outil de travail. */
export function MatrixTab({ base }: CP) {
  const [view, setView] = usePersistentState(base, "matrix-view", "risk");
  const [cycle, setCycle] = useState("");
  const [gap, setGap] = useState("");
  const [status, setStatus] = useState("");
  const [text, setText] = useState("");
  const [cols, setCols] = usePersistentState<string[]>(base, "matrix-cols", COLS.filter((c) => c.essential).map((c) => c.key));
  const [openRow, setOpenRow] = useState<string | null>(null);
  const { open } = useProvenance();
  const q = useC(base, "matrix", { view, cycle, gap, status });
  const m = obj(q.data);
  const all = useMemo(() => lines(view, m), [view, m]);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const labels = obj(m.gap_labels) as Record<string, string>;
  const shown = all.filter((l) => !text || `${l.group} ${s(l.ctl?.title, "")}`.toLowerCase().includes(text.toLowerCase()));
  const on = (k: ColKey) => cols.includes(k);
  const visible = COLS.filter((c) => on(c.key));
  const cell = (l: Line, k: ColKey) => {
    const c = l.ctl;
    switch (k) {
      case "group": return <><span className="font-medium">{l.group}</span>{l.groupSub && <span className="block text-[11px] text-slate-500">{l.groupSub}</span>}</>;
      case "control": return c ? <><button type="button" className="text-left underline decoration-dotted" onClick={() => open({ kind: "control", id: s(c.id), label: s(c.title) })}>{s(c.title)}</button>{c.source_alert === true && <span className="ml-1"><Pill tone="attention">Source modifiée</Pill></span>}</> : <span className="text-xs italic text-slate-500">Aucun contrôle rattaché</span>;
      case "design": return c ? DESIGN[s(c.design_status)] ?? s(c.design_status) : "—";
      case "impl": return c ? IMPL[s(c.implementation_status)] ?? s(c.implementation_status) : "—";
      case "operating": return c ? OPER[s(c.operating_status)] ?? s(c.operating_status) : "—";
      case "review": return c ? REVIEW[s(c.review_state, "")] ?? s(c.review_state) : "—";
      case "gaps": return <Gaps gaps={l.gaps} />;
      case "type": return c ? s(c.control_type_label) : "—";
      case "mode": return c ? s(c.execution_mode_label) : "—";
      case "owner": return c ? strs(c.actors).join(", ") || <span className="italic text-amber-800">Inconnu</span> : "—";
      case "frequency": return c ? s(c.frequency, "Inconnue") : "—";
      case "version": return c ? `v${s(c.version)}` : "—";
      case "objectives": return l.objectives || "—";
    }
  };
  return (
    <div className="space-y-2" data-testid="matrix-tab">
      <p className="text-xs text-slate-600">{s(m.note)} {s(m.gap_note)}</p>
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Vues et filtres de la matrice">
        {Object.entries(VIEWS).map(([k, v]) => (
          <button key={k} type="button" aria-pressed={view === k} className={`rounded border px-2 py-1 text-xs ${view === k ? "border-navy-800 bg-navy-800 text-white" : "bg-white"}`} onClick={() => setView(k)}>{v}</button>
        ))}
        <input className={`${fieldClass} !h-8 !w-48 !text-xs`} placeholder="Rechercher…" aria-label="Recherche dans la matrice" value={text} onChange={(e) => setText(e.target.value)} />
        <select className={`${fieldClass} !h-8 !w-36 !text-xs`} value={cycle} onChange={(e) => setCycle(e.target.value)} aria-label="Filtre par cycle"><option value="">Tous les cycles</option>{Object.entries(CYC).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={`${fieldClass} !h-8 !w-52 !text-xs`} value={gap} onChange={(e) => setGap(e.target.value)} aria-label="Filtre par lacune"><option value="">Toutes les lacunes</option>{Object.entries(labels).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={`${fieldClass} !h-8 !w-36 !text-xs`} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filtre par état de revue"><option value="">Tous les états</option>{Object.entries(REVIEW).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <details className="relative">
          <summary className="cursor-pointer select-none rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs">Colonnes ({visible.length}/{COLS.length})</summary>
          <div className="absolute left-0 z-20 mt-1 w-56 space-y-1 rounded-md border border-slate-200 bg-white p-2 shadow-md" role="group" aria-label="Colonnes affichées">
            {COLS.map((c) => <label key={c.key} className="flex items-center gap-2 text-xs"><input type="checkbox" checked={on(c.key)} disabled={c.key === "group" || c.key === "control"} onChange={(e) => setCols(e.target.checked ? [...cols, c.key] : cols.filter((x) => x !== c.key))} />{c.label}</label>)}
            <button type="button" className="text-xs text-navy-700 underline" onClick={() => setCols(COLS.filter((c) => c.essential).map((c) => c.key))}>Colonnes essentielles</button>
          </div>
        </details>
        <a className="text-xs text-navy-700 underline" href={`${API_BASE}${base}/control/lotf/export.xlsx?doc=matrix`}>Export Excel</a>
        <span className="ml-auto text-xs text-slate-500">{shown.length} ligne(s)</span>
      </div>
      {shown.length === 0 ? <EmptyBox>Aucune ligne pour ces filtres ou cette vue.</EmptyBox> : (
        <TableShell label="Matrice des risques et des contrôles" maxHeight="calc(100vh - 17rem)">
          <table className="w-full text-sm" aria-label="Matrice">
            <thead><tr><th className="w-6" />{visible.map((c) => <th key={c.key} className="py-1.5 pr-2">{c.label}</th>)}</tr></thead>
            <tbody>
              {shown.map((l) => (
                <Fragment key={l.key}>
                  <tr data-testid={view === "risk" ? "matrix-risk-row" : "matrix-row"} className="align-top">
                    <td className="py-1.5"><button type="button" aria-expanded={openRow === l.key} aria-label={`Détail : ${l.group}`} className="px-1 text-slate-500" onClick={() => setOpenRow(openRow === l.key ? null : l.key)}>{openRow === l.key ? "▾" : "▸"}</button></td>
                    {visible.map((c) => <td key={c.key} className="py-1.5 pr-2 text-xs">{cell(l, c.key)}</td>)}
                  </tr>
                  {openRow === l.key && (
                    <tr className="bg-slate-50"><td /><td colSpan={visible.length} className="py-2 pr-2 text-xs text-slate-700">
                      {l.ctl ? <Statuses c={l.ctl} /> : null}
                      <p>Responsable : {l.ctl ? strs(l.ctl.actors).join(", ") || "non renseigné" : "—"} · Fréquence : {l.ctl ? s(l.ctl.frequency, "non renseignée") : "—"}</p>
                      {l.objectives ? <p>Objectifs : {l.objectives}</p> : null}
                      <p className="mt-1 flex gap-3">{l.risk && <button type="button" className="text-navy-700 underline" onClick={() => open({ kind: "risk", id: s(l.risk?.id), label: l.group })}>Ouvrir le risque dans la provenance</button>}{l.ctl && <button type="button" className="text-navy-700 underline" onClick={() => open({ kind: "control", id: s(l.ctl?.id), label: s(l.ctl?.title) })}>Ouvrir le contrôle (tests, preuves, constats)</button>}</p>
                    </td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </TableShell>
      )}
      <Caveats items={m.caveats} />
    </div>
  );
}
