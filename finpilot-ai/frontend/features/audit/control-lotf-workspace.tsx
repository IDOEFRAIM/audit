"use client";

import { useRef, useState } from "react";
import { Notice, Panel, Pill, WorkspaceLayout, type Tone } from "@/components/ds";
import { ProvLink, type Kind } from "@/components/provenance";
import { Button } from "@/components/ui/button";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE } from "@/lib/api";
import { cn } from "@/lib/utils";
import { s } from "./common";
import { type CP, obj, rows, strs } from "./control-common";
import { FindingPanel, useF, useFCall } from "./control-lotf";

/**
 * Constats et rapport : trois zones. À gauche la liste des constats (on passe de l'un à l'autre sans perdre ses brouillons : les fiches
 * déjà ouvertes restent montées) ; au centre la fiche de travail ou la prévisualisation du rapport ; à droite le contexte (statuts
 * indépendants et objets liés, ouverts dans le panneau de provenance). Qualification, revue et communication restent des décisions
 * distinctes de l'auditeur ; rien n'est communiqué automatiquement.
 */
const SEV_TONE: Record<string, Tone> = { high: "error", moderate: "attention", low: "neutral" };
const REPORT_STEPS = [["draft", "Brouillon"], ["reviewed", "Revu"], ["prepared", "Préparé pour communication"], ["communicated", "Communication enregistrée"]] as const;
const stage = (state: string) => (state === "communicated" ? 3 : state === "prepared" ? 2 : state === "reviewed" ? 1 : 0);

export function FindingsWorkspace(p: CP) {
  const q = useF(p.base, "findings");
  const [sel, setSel] = useState<string | null>(null);
  const [visited, setVisited] = useState<string[]>([]);
  const [text, setText] = useState("");
  const [view, setView] = useState<"sheet" | "report">("sheet");
  const listRef = useRef<HTMLUListElement>(null);
  const all = rows(q.data);
  const list = all.filter((f) => !text || `${s(f.ref)} ${s(f.title)}`.toLowerCase().includes(text.toLowerCase()));
  const cur = all.find((f) => f.id === sel) ?? list[0] ?? null;
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  if (!all.length) return <EmptyBox>Aucun constat. Créez-en un depuis le centre de consolidation : chaque constat potentiel part d&apos;un résultat réel (exception, limitation, contradiction).</EmptyBox>;

  const choose = (id: string) => { setSel(id); setView("sheet"); setVisited((v) => (v.includes(id) ? v : [...v.slice(-7), id])); };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const i = list.findIndex((f) => f.id === cur?.id);
    const next = list[Math.max(0, Math.min(list.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))];
    if (next) { choose(s(next.id)); listRef.current?.querySelector<HTMLElement>(`[data-fid="${s(next.id)}"]`)?.focus(); }
  };
  const mounted = cur && !visited.includes(s(cur.id)) ? [...visited, s(cur.id)] : visited;

  return (
    <div data-testid="findings-workspace"><WorkspaceLayout
      list={<div className="space-y-2">
        <input className={`${fieldClass} !h-8 !text-xs`} placeholder="Rechercher un constat…" aria-label="Recherche de constats" value={text} onChange={(e) => setText(e.target.value)} />
        <ul ref={listRef} aria-label="Constats" onKeyDown={onKey} className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
          {list.map((f) => {
            const on = cur?.id === f.id;
            return (
              <li key={s(f.id)}>
                <button type="button" data-fid={s(f.id)} aria-current={on ? "true" : undefined} onClick={() => choose(s(f.id))}
                  className={cn("block w-full border-l-2 px-3 py-2 text-left", on ? "border-navy-800 bg-navy-50" : "border-transparent hover:bg-slate-50")}>
                  <span className="flex items-center justify-between gap-2 text-xs text-slate-500"><span>{s(f.ref)}</span><Pill tone={SEV_TONE[s(f.severity)] ?? "neutral"}>{s(f.severity_label)}</Pill></span>
                  <span className="mt-0.5 line-clamp-2 text-sm font-medium text-slate-900">{s(f.title)}</span>
                  <span className="mt-1 block text-[11px] text-slate-600">{s(f.qualification_label)} · {s(f.review_label)} · {s(f.communication_label)}</span>
                  {obj(f.freshness).state !== "ok" && <span className="mt-0.5 block text-[11px] font-medium text-amber-800">{s(obj(f.freshness).label)}</span>}
                </button>
              </li>
            );
          })}
          {list.length === 0 && <li className="px-3 py-3 text-xs text-slate-500">Aucun constat ne correspond.</li>}
        </ul>
        <p className="text-[11px] text-slate-500">↑ ↓ pour passer d&apos;un constat à l&apos;autre ; vos saisies non enregistrées sont conservées.</p>
      </div>}
      main={<div className="space-y-2">
        <div className="flex gap-4 border-b border-slate-200" role="tablist" aria-label="Fiche ou rapport">
          {([["sheet", "Fiche de travail"], ["report", "Rapport et prévisualisation"]] as const).map(([k, l]) => (
            <button key={k} type="button" role="tab" aria-selected={view === k} onClick={() => setView(k)} className={cn("-mb-px border-b-2 px-0.5 pb-2 pt-1 text-sm", view === k ? "border-navy-800 font-semibold text-navy-900" : "border-transparent text-slate-600 hover:text-slate-900")}>{l}</button>
          ))}
        </div>
        {view === "sheet" ? mounted.map((id) => <div key={id} hidden={cur?.id !== id}><FindingPanel {...p} id={id} /></div>) : <ReportPane {...p} />}
      </div>}
      context={cur ? <Context base={p.base} id={s(cur.id)} /> : undefined}
    /></div>
  );
}

function Context({ base, id }: { base: string; id: string }) {
  const q = useF(base, `findings/${id}`);
  const d = obj(q.data);
  if (q.isLoading) return <Loading />;
  if (!d.id) return null;
  const objs: [Kind, string, string][] = [
    ...strs(d.control_ids).map((i) => ["control", i, "Contrôle"] as [Kind, string, string]),
    ...strs(d.risk_ids).map((i) => ["risk", i, "Risque"] as [Kind, string, string]),
    ...strs(d.objective_ids).map((i) => ["objective", i, "Objectif"] as [Kind, string, string]),
    ...strs(d.evidence_ids).map((i) => ["evidence", i, "Preuve"] as [Kind, string, string]),
  ];
  const fresh = obj(d.freshness);
  return (
    <Panel title="Contexte du constat" flush>
      <dl className="divide-y divide-slate-100 text-sm" data-testid="finding-context">
        {[["Qualification", d.qualification_label], ["Revue", d.review_label], ["Communication", d.communication_label], ["Actualité", fresh.label]].map(([k, v]) => (
          <div key={String(k)} className="flex justify-between gap-2 px-3 py-1.5"><dt className="text-xs text-slate-500">{String(k)}</dt><dd className="text-right text-xs font-medium">{s(v)}</dd></div>
        ))}
      </dl>
      <div className="border-t border-slate-200 px-3 py-2">
        <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Objets liés</h3>
        {objs.length === 0 && rows(d.links).length === 0 ? <p className="text-xs italic text-slate-500">Aucun objet lié.</p> : (
          <ul className="space-y-1 text-xs">
            {objs.map(([k, i, l], n) => <li key={`${k}${i}`}><span className="mr-2 text-slate-500">{l}</span><ProvLink kind={k} id={i}>{l} {n + 1}</ProvLink></li>)}
            {rows(d.links).map((l) => <li key={s(l.id)} className="text-slate-700"><span className="mr-2 text-slate-500">{s(l.source_kind_label)}</span>{s(l.label)}</li>)}
          </ul>
        )}
      </div>
      {strs(d.contradictions).length > 0 && <div className="border-t border-slate-200 px-3 py-2 text-xs text-red-800"><b>Contradictions :</b> {strs(d.contradictions).join(" ; ")}</div>}
    </Panel>
  );
}

function ReportPane({ base, canWrite, who }: CP) {
  const q = useF(base, "reports");
  const call = useFCall(base);
  const [pickedId, setPickedId] = useState<string | null>(null);
  const [pv, setPv] = useState<Record<string, unknown> | null>(null);
  const list = rows(q.data);
  const r = list.find((x) => x.id === pickedId) ?? list[list.length - 1] ?? null;
  if (q.isLoading) return <Loading />;
  const st = r ? stage(s(r.state)) : -1;
  return (
    <div className="space-y-3" data-testid="report-pane">
      <Notice tone="attention" title="Un rapport n'est jamais communiqué automatiquement.">Brouillon, revu et communication enregistrée sont trois états distincts, chacun décidé par l&apos;auditeur. Le document généré n&apos;est ni une certification ni la preuve d&apos;une transmission.</Notice>
      {!r ? (
        <EmptyBox>Aucun rapport généré. Prévisualisez le contenu (rien n&apos;est enregistré), puis générez une version.</EmptyBox>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <select className={`${fieldClass} !h-8 !w-auto !text-xs`} aria-label="Version du rapport" value={s(r.id)} onChange={(e) => setPickedId(e.target.value)}>{list.map((x) => <option key={s(x.id)} value={s(x.id)}>Version {s(x.version)} — {s(x.state_label)}</option>)}</select>
            <ol className="flex flex-wrap items-center gap-1 text-xs" aria-label="État du rapport">
              {REPORT_STEPS.map(([k, l], i) => <li key={k} aria-current={i === st ? "step" : undefined} className={cn("rounded px-2 py-0.5 ring-1 ring-inset", i === st ? "bg-navy-800 text-white ring-navy-800" : i < st ? "bg-emerald-50 text-emerald-800 ring-emerald-200" : "text-slate-500 ring-slate-200")}>{l}</li>)}
            </ol>
            {r.mention ? <span className="text-xs font-semibold text-red-700">{s(r.mention)}</span> : null}
          </div>
          <iframe title="Prévisualisation du rapport (PDF)" src={`${API_BASE}${base}/control/lotf/export.pdf?doc=report&ref_id=${s(r.id)}`} className="h-[28rem] w-full rounded-md border border-slate-200 bg-white" />
          <p className="text-xs text-slate-500">Rendu réel du document généré (PDF). <a className="text-navy-700 underline" href={`${API_BASE}${base}/control/lotf/export.pdf?doc=report&ref_id=${s(r.id)}`} target="_blank" rel="noreferrer">Ouvrir dans un onglet</a> · <a className="text-navy-700 underline" href={`${API_BASE}${base}/control/lotf/export.xlsx?doc=report&ref_id=${s(r.id)}`}>Excel</a></p>
        </>
      )}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="outline" onClick={() => call.mutate({ path: "reports/preview", json: { author: who, level: "management", finding_ids: [] } }, { onSuccess: (x) => setPv(obj(x)) })}>Prévisualiser le contenu actuel</Button>
        {canWrite && <Button size="sm" onClick={() => call.mutate({ path: "reports", json: { author: who, level: "management", finding_ids: [] } })}>Générer une version</Button>}
        <span className="text-xs text-slate-500">La revue, la préparation et la communication se font dans l&apos;onglet « Rapports et exports ».</span>
      </div>
      {pv && <Panel title={s(pv.state_label)}><p className="text-xs" data-testid="report-preview">Faiblesses confirmées retenues : {rows(pv.weaknesses).length} · limitations : {rows(pv.limitations).length} · {s(obj(pv.summary).note)}</p></Panel>}
      {call.error != null && <ErrorBox error={call.error} />}
    </div>
  );
}
