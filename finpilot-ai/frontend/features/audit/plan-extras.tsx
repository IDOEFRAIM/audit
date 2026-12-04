"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { type Row, asRows, loose, money, s } from "./common";
import { type Tone, useCall, useGet } from "./plan-hooks";

type P = { base: string; canWrite: boolean; who: string };

const MAP_TONE: Record<string, Tone> = { auto: "neutral", custom: "ok", to_confirm: "warn", unrecognised: "bad" };
const MAP_LABEL: Record<string, string> = { auto: "Automatique", custom: "Personnalisé", to_confirm: "À confirmer", unrecognised: "Non reconnu" };

/** Rattachement des comptes : consultation par cycle, recherche, correction individuelle ou groupée, historique. */
export function MappingPanel({ base, canWrite, who }: P) {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [cycle, setCycle] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [target, setTarget] = useState("");
  const [why, setWhy] = useState("");
  const [prov, setProv] = useState(false);
  const [impact, setImpact] = useState<Row | null>(null);
  const [showHist, setShowHist] = useState(false);
  const qs = `?limit=300${q ? `&q=${encodeURIComponent(q)}` : ""}${status ? `&status=${status}` : ""}${cycle ? `&cycle=${cycle}` : ""}`;
  const list = useGet(base, "mapping/accounts", qs);
  const hist = useGet(base, showHist ? "mapping/history" : "mapping/history", showHist ? "" : "?account=__none__");
  const call = useCall(base);
  if (list.isLoading) return <Loading />;
  if (list.error) return <ErrorBox error={list.error} />;
  const d = list.data!;
  if (d.status !== "completed") return <Card><CardTitle>Rattachement des comptes</CardTitle><p className="text-sm text-amber-700">{s(d.reason)}</p></Card>;
  const items = asRows(d.items);
  const counts = (d.counts ?? {}) as Record<string, number>;
  const cycles = (d.cycles ?? {}) as Record<string, string>;
  const toggle = (a: string) => setPicked((p) => (p.includes(a) ? p.filter((x) => x !== a) : [...p, a]));
  const apply = async () => {
    setImpact(await call.mutateAsync({ path: "mapping/overrides", method: "PUT", json: { author: who, accounts: picked, cycle_key: target, justification: why, provisional: prov } }));
    setPicked([]); setWhy("");
  };
  const clear = async () => { setImpact(await call.mutateAsync({ path: "mapping/overrides/clear", json: { author: who, accounts: picked } })); setPicked([]); };
  return (
    <Card className="overflow-x-auto" data-testid="mapping-panel">
      <CardTitle hint="une correction manuelle prime sur la règle automatique ; elle survit à une réimportation">Rattachement des comptes aux cycles</CardTitle>
      {call.error != null && <ErrorBox error={call.error} />}
      <div className="mb-2 flex flex-wrap items-end gap-2 text-xs">
        {Object.entries(MAP_LABEL).map(([k, v]) => (
          <button key={k} type="button" aria-pressed={status === k} onClick={() => setStatus(status === k ? "" : k)}><Badge tone={MAP_TONE[k]}>{v} : {counts[k] ?? 0}</Badge></button>
        ))}
        <label className="text-slate-600">Recherche (numéro ou libellé)<input className={fieldClass + " max-w-48"} value={q} onChange={(e) => setQ(e.target.value)} aria-label="Rechercher un compte" /></label>
        <label className="text-slate-600">Cycle
          <select className={fieldClass} value={cycle} onChange={(e) => setCycle(e.target.value)} aria-label="Filtrer par cycle">
            <option value="">Tous</option><option value="none">Non rattachés</option>
            {Object.entries(cycles).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select></label>
      </div>
      <table className="w-full text-left text-xs" aria-label="Comptes">
        <thead><tr className="text-slate-500"><th /><th className="pr-3">Compte</th><th className="pr-3">Libellé</th><th className="pr-3" data-num>Solde N</th><th className="pr-3">Cycle</th><th>Rattachement</th></tr></thead>
        <tbody>{items.map((a) => (
          <tr key={s(a.account)} className="border-t border-slate-100">
            <td><input type="checkbox" disabled={!canWrite} checked={picked.includes(s(a.account))} onChange={() => toggle(s(a.account))} aria-label={`Sélectionner ${s(a.account)}`} /></td>
            <td className="pr-3 tabular">{s(a.account)}</td><td className="pr-3">{s(a.label)}</td><td className="pr-3 tabular">{money(a.closing_n)}</td>
            <td className="pr-3">{s(a.cycle_label, "Non rattaché")}</td>
            <td><Badge tone={MAP_TONE[s(a.mapping_status)] ?? "neutral"}>{s(a.status_label)}</Badge>{!!a.override && <div className="text-slate-500">{s((a.override as Row).justification)}</div>}</td>
          </tr>))}
        </tbody>
      </table>
      <p className="mt-1 text-xs text-slate-500">{s(d.total)} compte(s) affiché(s) sur la base {s(d.basis)}.</p>
      {canWrite && (
        <div className="mt-2 grid gap-2 sm:grid-cols-5" data-testid="mapping-bulk">
          <label className="text-xs text-slate-600">Rattacher {picked.length} compte(s) à
            <select className={fieldClass} value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Cycle cible">
              <option value="">— cycle —</option>{Object.entries(cycles).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="text-xs text-slate-600 sm:col-span-2">Justification (10 caractères min.)<input className={fieldClass} value={why} onChange={(e) => setWhy(e.target.value)} aria-label="Justification du rattachement" /></label>
          <label className="self-end text-xs text-slate-600"><input type="checkbox" checked={prov} onChange={(e) => setProv(e.target.checked)} /> provisoire (à confirmer)</label>
          <div className="flex items-end gap-1">
            <Button size="sm" disabled={call.isPending || picked.length === 0 || !target || why.trim().length < 10} onClick={apply}>Appliquer</Button>
            <Button size="sm" variant="outline" disabled={call.isPending || picked.length === 0} onClick={clear}>Retirer la correction</Button>
          </div>
        </div>
      )}
      {impact && (
        <div className="mt-2 rounded border border-slate-200 p-2 text-xs" data-testid="mapping-impact">
          <div className="font-medium">Conséquences : {asRows(impact.cycles).length} cycle(s) modifié(s), {((impact.moved_accounts as string[]) ?? []).length} compte(s) déplacé(s)</div>
          <ul className="list-disc pl-5">{(impact.review as string[] | undefined)?.map((m) => <li key={m}>{m}</li>)}</ul>
          <p className="text-slate-500">{s(impact.note)}</p>
        </div>
      )}
      <div className="mt-2"><Button size="sm" variant="outline" onClick={() => setShowHist(!showHist)}>{showHist ? "Masquer" : "Afficher"} l&apos;historique des corrections</Button></div>
      {showHist && (
        <ul className="mt-1 space-y-1 text-xs" data-testid="mapping-history">
          {asRows(hist.data?.events).length === 0 ? <li>Aucune correction.</li> : asRows(hist.data?.events).map((e) => (
            <li key={s(e.id)}>{s(e.at).slice(0, 16).replace("T", " ")} · {s(e.author)} · compte {s(e.account)} : {s((e.old as Row | null)?.cycle, "—")} → {s((e.new as Row | null)?.cycle ?? (e.new as Row | null)?.status)} — {s(e.justification, "")}</li>))}
        </ul>
      )}
    </Card>
  );
}

const CK_TONE: Record<string, Tone> = { expected: "neutral", requested: "warn", received: "ok", incomplete: "bad", validated: "ok", not_applicable: "neutral" };

/** Checklist documentaire : documents attendus par cycle, statuts, dates, vue des documents manquants. */
export function ChecklistPanel({ base, canWrite, who }: P) {
  const [onlyMissing, setOnlyMissing] = useState(false);
  const q = useGet(base, "checklist", onlyMissing ? "?missing=true" : "");
  const call = useCall(base);
  const [com, setCom] = useState<Record<string, string>>({});
  const [f, setF] = useState({ title: "", reason: "" });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const statuses = (d.statuses ?? {}) as Record<string, string>;
  const items = asRows(d.items);
  const patch = (id: string, json: Record<string, unknown>) => call.mutate({ path: `checklist/${id}`, method: "PATCH", json: { author: who, ...json } });
  return (
    <Card className="overflow-x-auto" data-testid="checklist-panel">
      <CardTitle hint="liste de travail à adapter ; « reçu » ne vaut pas « validé » ; aucun contenu n'est analysé">Checklist documentaire</CardTitle>
      {call.error != null && <ErrorBox error={call.error} />}
      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
        <Button size="sm" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: "checklist/generate", json: { author: who } })}>Générer la checklist des cycles inclus</Button>
        <label><input type="checkbox" checked={onlyMissing} onChange={(e) => setOnlyMissing(e.target.checked)} /> Documents manquants seulement</label>
        <Badge tone={Number(d.missing) > 0 ? "warn" : "ok"}>{s(d.missing, "0")} manquant(s)</Badge>
        {Number(d.overdue) > 0 && <Badge tone="bad">{s(d.overdue)} en retard</Badge>}
      </div>
      {items.length === 0 ? <p className="text-sm text-slate-600">Aucun document attendu.</p> : (
        <table className="w-full text-left text-xs" aria-label="Documents attendus">
          <thead><tr className="text-slate-500"><th className="pr-3">Document</th><th className="pr-3">Cycle</th><th className="pr-3">Motif</th><th className="pr-3">Statut</th><th className="pr-3">Demande</th><th className="pr-3">Réception</th><th className="pr-3">Échéance</th><th>Commentaire</th></tr></thead>
          <tbody>{items.map((i) => {
            const id = s(i.id);
            return (
              <tr key={id} className="border-t border-slate-100 align-top">
                <td className="pr-3 font-medium">{s(i.title)}</td><td className="pr-3">{s(i.cycle_label)}</td><td className="pr-3 text-slate-500">{s(i.reason)}</td>
                <td className="pr-3">
                  {canWrite ? (
                    <select className={fieldClass + " min-w-36"} value={s(i.status)} aria-label={`Statut ${s(i.title)}`} onChange={(e) => patch(id, { status: e.target.value, comment: com[id] ?? (i.comment as string | null) ?? undefined })}>
                      {Object.entries(statuses).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
                  ) : <Badge tone={CK_TONE[s(i.status)] ?? "neutral"}>{s(i.status_label)}</Badge>}
                  {i.overdue === true && <div className="text-red-700">en retard</div>}
                </td>
                <td className="pr-3 tabular">{s(i.requested_on)}</td><td className="pr-3 tabular">{s(i.received_on)}</td>
                <td className="pr-3"><input type="date" className={fieldClass} disabled={!canWrite} defaultValue={s(i.due_date, "")} aria-label={`Échéance ${s(i.title)}`} onBlur={(e) => e.target.value !== s(i.due_date, "") && patch(id, { due_date: e.target.value || null })} /></td>
                <td><input className={fieldClass} disabled={!canWrite} defaultValue={s(i.comment, "")} placeholder="Commentaire" aria-label={`Commentaire ${s(i.title)}`} onChange={(e) => setCom({ ...com, [id]: e.target.value })} onBlur={(e) => e.target.value !== s(i.comment, "") && patch(id, { comment: e.target.value })} /></td>
              </tr>);
          })}
          </tbody>
        </table>
      )}
      {canWrite && (
        <div className="mt-2 grid gap-2 sm:grid-cols-3">
          <label className="text-xs text-slate-600">Document supplémentaire<input className={fieldClass} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
          <label className="text-xs text-slate-600">Motif de la demande<input className={fieldClass} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></label>
          <div className="self-end"><Button size="sm" variant="outline" disabled={call.isPending || f.title.trim().length < 3 || f.reason.trim().length < 5} onClick={() => { call.mutate({ path: "checklist", json: { author: who, title: f.title, reason: f.reason } }); setF({ title: "", reason: "" }); }}>Ajouter</Button></div>
        </div>
      )}
    </Card>
  );
}

/** Comparaison de la dernière analyse avec la précédente : signaux nouveaux / disparus / modifiés, risques à réexaminer. */
export function ComparisonPanel({ base }: { base: string }) {
  const q = useGet(base, "analysis/comparison");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  if (d.available !== true) return <p className="text-xs text-slate-500" data-testid="comparison">Comparaison : {s(d.reason)}</p>;
  const causes = (d.causes ?? {}) as Record<string, unknown>;
  return (
    <div className="mt-3 rounded border border-slate-200 p-2 text-xs" data-testid="comparison">
      <div className="font-medium">Comparaison avec l&apos;analyse précédente</div>
      <div className="mt-1 flex flex-wrap gap-2">
        <Badge tone="warn">{asRows(d.new).length} nouveau(x)</Badge><Badge tone="neutral">{asRows(d.disappeared).length} disparu(s)</Badge><Badge tone="warn">{asRows(d.changed).length} modifié(s)</Badge>
        {causes.data_changed === true && <Badge tone="neutral">données modifiées</Badge>}{causes.thresholds_changed === true && <Badge tone="neutral">seuil modifié</Badge>}{causes.mapping_changed === true && <Badge tone="neutral">rattachement modifié</Badge>}
      </div>
      {asRows(d.changed).map((c) => <div key={s(c.id)}>Modifié : {s(c.title)} — {Object.entries((c.changes ?? {}) as Record<string, Row>).map(([k, v]) => `${k} ${s(v.old)} → ${s(v.new)}`).join(" ; ")}</div>)}
      {asRows(d.new).map((c) => <div key={s(c.id)}>Nouveau : {s(c.title)}</div>)}
      {asRows(d.disappeared).map((c) => <div key={s(c.id)}>Disparu : {s(c.title)}</div>)}
      {asRows(d.risks_to_review).length > 0 && <div className="mt-1 text-amber-700">Risques à réexaminer : {asRows(d.risks_to_review).map((r) => s(r.title)).join(" ; ")}</div>}
      {asRows(d.tasks_to_review).length > 0 && <div className="text-amber-700">Travaux potentiellement affectés : {asRows(d.tasks_to_review).map((r) => s(r.title)).join(" ; ")}</div>}
      <p className="text-slate-500">{s(d.note)}</p>
    </div>
  );
}

/** Fusion de risques : sélection, titre et justification obligatoires ; le logiciel refuse sans base commune. */
export function MergeRisks({ base, who, risks }: { base: string; who: string; risks: Row[] }) {
  const [ids, setIds] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [why, setWhy] = useState("");
  const call = useCall(base);
  const live = risks.filter((r) => r.status !== "rejected");
  return (
    <div className="mt-3 rounded border border-slate-200 p-2 text-xs" data-testid="merge-risks">
      <div className="font-medium">Fusionner des risques similaires (jamais au seul motif du même cycle)</div>
      {call.error != null && <ErrorBox error={call.error} />}
      <div className="mt-1 flex flex-wrap gap-x-3">{live.map((r) => (
        <label key={s(r.id)}><input type="checkbox" checked={ids.includes(s(r.id))} onChange={() => setIds((p) => (p.includes(s(r.id)) ? p.filter((x) => x !== s(r.id)) : [...p, s(r.id)]))} /> {s(r.title)}</label>))}
      </div>
      <div className="mt-1 grid gap-2 sm:grid-cols-3">
        <label className="text-slate-600">Titre du risque fusionné<input className={fieldClass} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
        <label className="text-slate-600">Justification<input className={fieldClass} value={why} onChange={(e) => setWhy(e.target.value)} /></label>
        <div className="self-end"><Button size="sm" variant="outline" disabled={call.isPending || ids.length < 2 || title.trim().length < 3 || why.trim().length < 10} onClick={() => { call.mutate({ path: "risks/merge", json: { author: who, ids, title, justification: why } }); setIds([]); setTitle(""); setWhy(""); }}>Fusionner la sélection</Button></div>
      </div>
    </div>
  );
}

/** Chemin critique (dépendances) et marges ; le retard dû aux ressources ou aux dates fixées est affiché à part. */
export function CriticalPath({ base }: { base: string }) {
  const q = useGet(base, "schedule/critical-path");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  if (d.feasible !== true) return <Card><CardTitle>Chemin critique</CardTitle><p className="text-sm text-amber-700">{s(d.reason)}</p></Card>;
  const rows = asRows(d.tasks);
  return (
    <Card className="overflow-x-auto" data-testid="critical-path">
      <CardTitle hint="fondé sur les dépendances et les durées seules ; distinct des contraintes de ressources">Chemin critique et marges</CardTitle>
      {rows.length === 0 ? <p className="text-sm text-slate-600">Aucun travail.</p> : (
        <table className="w-full text-left text-xs" aria-label="Chemin critique">
          <thead><tr className="text-slate-500"><th className="pr-3">Travail</th><th className="pr-3" data-num>Durée (j)</th><th className="pr-3" data-num>Marge (j)</th><th className="pr-3" data-num>Retard vs idéal (j)</th><th>Critique</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={s(r.id)} className="border-t border-slate-100">
              <td className="pr-3">{s(r.title)}</td><td className="pr-3 tabular">{s(r.duration_days)}</td><td className="pr-3 tabular">{s(r.float_days)}</td>
              <td className="pr-3 tabular">{r.delay_days == null ? "—" : s(r.delay_days)}</td><td>{r.critical === true ? <Badge tone="bad">critique</Badge> : ""}</td>
            </tr>))}
          </tbody>
        </table>
      )}
      <p className="mt-2 text-xs text-slate-500">Durée idéale du projet : {s(d.project_working_days)} jours travaillés. {s(d.note)}</p>
    </Card>
  );
}

const RND: Record<string, string> = { low: "Faible", moderate: "Modéré", high: "Élevé" };

/** Grille qualitative RI/RC → RND : consultation, nouvelle version justifiée, historique et missions concernées. */
export function RiskGridPanel({ who, canWrite }: { who: string; canWrite: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["risk-grid"], queryFn: () => api("/planning/risk-grid", loose) });
  const [m, setM] = useState<Record<string, string>>({});
  const [why, setWhy] = useState("");
  const save = useMutation({
    mutationFn: () => api("/planning/risk-grid", loose, { method: "PUT", json: { author: who, mapping: { ...cur, ...m }, rationale: why } }),
    onSuccess: () => { setM({}); setWhy(""); qc.invalidateQueries({ queryKey: ["risk-grid"] }); qc.invalidateQueries({ queryKey: ["plan"] }); },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const cur = ((d.current as Row).mapping ?? {}) as Record<string, string>;
  return (
    <Card data-testid="risk-grid">
      <CardTitle hint="qualitatif ; aucune probabilité ; une nouvelle version n'altère jamais une évaluation validée">Grille du risque de non-détection (RND)</CardTitle>
      <p className="text-xs text-slate-600">{s(d.rule)}</p>
      <table className="mt-2 text-xs" aria-label="Grille RND">
        <thead><tr className="text-slate-500"><th className="pr-4 text-left">Niveau combiné (max RI, RC)</th><th className="text-left">RND acceptable (version {s((d.current as Row).version)})</th></tr></thead>
        <tbody>{(["low", "moderate", "high"] as const).map((k) => (
          <tr key={k} className="border-t border-slate-100"><td className="pr-4">{RND[k]}</td>
            <td>{canWrite ? <select className={fieldClass + " max-w-40"} aria-label={`RND pour risque ${RND[k]}`} value={m[k] ?? cur[k]} onChange={(e) => setM({ ...m, [k]: e.target.value })}>{Object.entries(RND).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select> : RND[cur[k]]}</td></tr>))}
        </tbody>
      </table>
      {canWrite && (
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <label className="text-xs text-slate-600">Justification de la modification (10 caractères min.)<input className={fieldClass + " min-w-80"} value={why} onChange={(e) => setWhy(e.target.value)} aria-label="Justification de la grille" /></label>
          <Button size="sm" disabled={save.isPending || why.trim().length < 10 || Object.keys(m).length === 0} onClick={() => save.mutate()}>Enregistrer une nouvelle version</Button>
        </div>
      )}
      {save.error != null && <ErrorBox error={save.error} />}
      <details className="mt-2 text-xs"><summary className="cursor-pointer underline">Historique des versions et missions concernées</summary>
        <ul className="mt-1 space-y-1">{asRows(d.versions).map((v) => (
          <li key={s(v.version)}>Version {s(v.version)} — {s(v.author)} {v.created_at ? `· ${s(v.created_at).slice(0, 10)}` : ""} : {Object.entries((v.mapping ?? {}) as Record<string, string>).map(([k, x]) => `${RND[k]}→${RND[x]}`).join(", ")}. {s(v.rationale)}
            {asRows(v.missions).length > 0 && <span className="text-slate-500"> Missions : {asRows(v.missions).map((x) => `${s(x.title)} (${s(x.validated_risks)} risque(s) validé(s))`).join(" ; ")}.</span>}</li>))}
        </ul></details>
    </Card>
  );
}

/** Scission d'un risque trop général : parties, répartition des observations (preuves), assertions, travaux ; conséquences et confirmation. */
export function SplitRisk({ base, who, risks, tasks }: { base: string; who: string; risks: Row[]; tasks: Row[] }) {
  const [rid, setRid] = useState("");
  const [parts, setParts] = useState<{ title: string; assertions: string[] }[]>([{ title: "", assertions: [] }, { title: "", assertions: [] }]);
  const [evPart, setEvPart] = useState<Record<number, number>>({});
  const [taskPart, setTaskPart] = useState<Record<string, number | "all">>({});
  const [why, setWhy] = useState("");
  const [sure, setSure] = useState(false);
  const call = useCall(base);
  const risk = risks.find((r) => s(r.id) === rid);
  const evidence = asRows(risk?.evidence);
  const linked = tasks.filter((t) => ((t.risk_ids as string[]) ?? []).includes(rid));
  const assertions = Object.keys(ASSERT_LABELS);
  const ready = !!risk && parts.every((p) => p.title.trim().length >= 3) && evidence.every((_, i) => evPart[i] !== undefined) && why.trim().length >= 10 && sure;
  const submit = async () => {
    await call.mutateAsync({ path: `risks/${rid}/split`, json: { author: who, justification: why, parts: parts.map((p, n) => ({
      title: p.title, assertions: p.assertions, evidence_indexes: evidence.map((_, i) => i).filter((i) => evPart[i] === n),
      task_ids: linked.filter((t) => taskPart[s(t.id)] === n).map((t) => s(t.id)) })) } });
    setRid(""); setWhy(""); setSure(false); setEvPart({}); setTaskPart({});
  };
  return (
    <div className="mt-3 rounded border border-slate-200 p-2 text-xs" data-testid="split-risk">
      <div className="font-medium">Scinder un risque trop général</div>
      {call.error != null && <ErrorBox error={call.error} />}
      <label className="text-slate-600">Risque à scinder
        <select className={fieldClass} value={rid} aria-label="Risque à scinder" onChange={(e) => { setRid(e.target.value); setEvPart({}); setTaskPart({}); setSure(false); }}>
          <option value="">— choisir —</option>{risks.filter((r) => r.status !== "rejected").map((r) => <option key={s(r.id)} value={s(r.id)}>{s(r.title)}</option>)}</select></label>
      {risk && (
        <div className="mt-2 space-y-2">
          <div className="grid gap-2 sm:grid-cols-2">
            {parts.map((p, n) => (
              <div key={n} className="rounded border border-slate-100 p-2">
                <label className="text-slate-600">Nouveau risque {n + 1} — titre<input className={fieldClass} value={p.title} onChange={(e) => setParts(parts.map((x, k) => (k === n ? { ...x, title: e.target.value } : x)))} aria-label={`Titre du nouveau risque ${n + 1}`} /></label>
                <div className="mt-1 flex flex-wrap gap-x-2">{assertions.map((a) => (
                  <label key={a}><input type="checkbox" checked={p.assertions.includes(a)} onChange={(e) => setParts(parts.map((x, k) => (k === n ? { ...x, assertions: e.target.checked ? [...x.assertions, a] : x.assertions.filter((y) => y !== a) } : x)))} /> {ASSERT_LABELS[a]}</label>))}</div>
              </div>))}
          </div>
          <Button size="sm" variant="outline" onClick={() => setParts([...parts, { title: "", assertions: [] }])}>Ajouter une partie</Button>
          {evidence.length > 0 && <div><div className="font-medium">Répartition des observations (chaque observation va à une seule partie)</div>
            {evidence.map((ev, i) => (
              <div key={i} className="flex items-center gap-2">{s(ev.title)}
                <select className={fieldClass + " max-w-40"} aria-label={`Partie de l'observation ${i + 1}`} value={evPart[i] ?? ""} onChange={(e) => setEvPart({ ...evPart, [i]: Number(e.target.value) })}>
                  <option value="">— partie —</option>{parts.map((_, n) => <option key={n} value={n}>Risque {n + 1}</option>)}</select></div>))}</div>}
          {linked.length > 0 && <div><div className="font-medium">Travaux liés (non répartis : rattachés à toutes les parties)</div>
            {linked.map((t) => (
              <div key={s(t.id)} className="flex items-center gap-2">{s(t.title)}
                <select className={fieldClass + " max-w-40"} aria-label={`Partie du travail ${s(t.title)}`} value={taskPart[s(t.id)] ?? "all"} onChange={(e) => setTaskPart({ ...taskPart, [s(t.id)]: e.target.value === "all" ? "all" : Number(e.target.value) })}>
                  <option value="all">Toutes les parties</option>{parts.map((_, n) => <option key={n} value={n}>Risque {n + 1}</option>)}</select></div>))}</div>}
          <div className="rounded bg-slate-50 p-2" data-testid="split-consequences">Conséquences : le risque d&apos;origine devient « rejeté » (non supprimé, filiation conservée) ; {parts.length} nouveaux risques « proposés » héritent du niveau inhérent ({s(risk.inherent_level)}) à réévaluer ; {evidence.length} observation(s) et {linked.length} travail(aux) réassocié(s) ; historique et preuves intégralement conservés.</div>
          <label className="text-slate-600">Justification (10 caractères min.)<input className={fieldClass} value={why} onChange={(e) => setWhy(e.target.value)} aria-label="Justification de la scission" /></label>
          <label><input type="checkbox" checked={sure} onChange={(e) => setSure(e.target.checked)} /> Je confirme la scission</label>
          <div><Button size="sm" disabled={call.isPending || !ready} onClick={submit}>Scinder le risque</Button></div>
        </div>
      )}
    </div>
  );
}

const ASSERT_LABELS: Record<string, string> = {
  existence: "Existence", occurrence: "Réalité", completeness: "Exhaustivité", accuracy: "Exactitude", valuation: "Évaluation",
  rights_obligations: "Droits et obligations", cutoff: "Séparation des exercices", classification: "Classification", presentation: "Présentation",
};

/** Paramètres de la planification : référence, responsable, échéance, calendrier de travail et réglages de travail (hypothèses). */
export function PlanSettings({ base, mission, canWrite, who }: { base: string; mission: Row; canWrite: boolean; who: string }) {
  const st = (mission.settings ?? {}) as Row;
  const [f, setF] = useState<Record<string, string>>({});
  const call = useCall(base);
  const v = (k: string, cur: unknown) => f[k] ?? s(cur, "");
  const holidays = Array.isArray(st.holidays) ? (st.holidays as string[]).join(", ") : "";
  const save = () => {
    const settings: Record<string, unknown> = {};
    if (f.hours_per_day !== undefined) settings.hours_per_day = f.hours_per_day;
    if (f.review_hours_ratio !== undefined) settings.review_hours_ratio = f.review_hours_ratio;
    if (f.importance_weight_pct !== undefined) settings.importance_weight_pct = f.importance_weight_pct;
    if (f.holidays !== undefined) settings.holidays = f.holidays.split(",").map((x) => x.trim()).filter(Boolean);
    call.mutate({ path: "header", method: "PUT", json: { author: who, reference: f.reference ?? undefined, responsible: f.responsible ?? undefined, deadline: f.deadline || undefined, settings: Object.keys(settings).length ? settings : undefined } });
    setF({});
  };
  return (
    <Card data-testid="plan-settings">
      <CardTitle hint="échéance, calendrier de travail et réglages (hypothèses modifiables, à valider)">Paramètres de la planification</CardTitle>
      {call.error != null && <ErrorBox error={call.error} />}
      <div className="grid gap-2 sm:grid-cols-4 text-xs text-slate-600">
        <label>Référence<input className={fieldClass} disabled={!canWrite} value={v("reference", mission.reference)} onChange={(e) => setF({ ...f, reference: e.target.value })} /></label>
        <label>Responsable de mission<input className={fieldClass} disabled={!canWrite} value={v("responsible", mission.responsible)} onChange={(e) => setF({ ...f, responsible: e.target.value })} /></label>
        <label>Échéance de la mission<input type="date" className={fieldClass} disabled={!canWrite} value={v("deadline", mission.deadline)} onChange={(e) => setF({ ...f, deadline: e.target.value })} /></label>
        <label>Heures par jour<input className={fieldClass} inputMode="decimal" disabled={!canWrite} value={v("hours_per_day", st.hours_per_day)} onChange={(e) => setF({ ...f, hours_per_day: e.target.value })} /></label>
        <label className="sm:col-span-2">Jours fériés (AAAA-MM-JJ, virgules)<input className={fieldClass} disabled={!canWrite} value={f.holidays ?? holidays} onChange={(e) => setF({ ...f, holidays: e.target.value })} /></label>
        <label>Part d&apos;heures de revue (0–1)<input className={fieldClass} inputMode="decimal" disabled={!canWrite} value={v("review_hours_ratio", st.review_hours_ratio)} onChange={(e) => setF({ ...f, review_hours_ratio: e.target.value })} /></label>
        <label>Seuil d&apos;importance d&apos;un cycle (%)<input className={fieldClass} inputMode="decimal" disabled={!canWrite} value={v("importance_weight_pct", st.importance_weight_pct)} onChange={(e) => setF({ ...f, importance_weight_pct: e.target.value })} /></label>
      </div>
      {canWrite && <div className="mt-2"><Button size="sm" disabled={call.isPending || Object.keys(f).length === 0} onClick={save}>Enregistrer les paramètres</Button></div>}
    </Card>
  );
}

/** Résultat d'une replanification locale (lecture seule) avec application explicite, tâche par tâche. */
export function ReplanResult({ base, impact, canWrite, who, onClose }: { base: string; impact: Row; canWrite: boolean; who: string; onClose: () => void }) {
  const call = useCall(base);
  const tasks = asRows(impact.tasks);
  return (
    <div className="mt-3 rounded border border-slate-200 p-2 text-xs" data-testid="unavailability-impact">
      <div className="font-medium">Replanification pour {s(impact.auditor)} ({((impact.period as string[]) ?? []).join(" → ")})</div>
      {call.error != null && <ErrorBox error={call.error} />}
      {tasks.length === 0 ? <p>Aucune tâche affectée.</p> : (
        <ul className="mt-1 list-disc pl-5">
          {tasks.map((t) => (
            <li key={s(t.id)}>{s(t.title)} ({s(t.start)} → {s(t.end)}) : {
              t.action === "needs_authorization" ? "travail confirmé, préservé (autorisation explicite requise)"
              : t.action === "reassign" ? `réaffectation possible : ${asRows(t.reassignments).map((r) => `${s(r.name)}${r.skills_verified === true ? "" : " (compétences non vérifiées)"}${r.supervised === true ? " (sous supervision)" : ""}`).join(", ")}`
              : t.action === "shift" ? `décalage possible : ${s((t.shift as Row).start)} → ${s((t.shift as Row).end)}`
              : `CONFLIT IRRÉSOLUBLE : ${((t.reasons as string[]) ?? []).join(" ")}`}
              {canWrite && t.action === "shift" && <Button size="sm" variant="outline" className="ml-2" disabled={call.isPending} onClick={async () => { await call.mutateAsync({ path: `tasks/${s(t.id)}`, method: "PATCH", json: { author: who, start_date: s((t.shift as Row).start), end_date: s((t.shift as Row).end) } }); onClose(); }}>Appliquer le décalage</Button>}
              {canWrite && t.action === "reassign" && asRows(t.reassignments).slice(0, 1).map((r) => <Button key={s(r.auditor_id)} size="sm" variant="outline" className="ml-2" disabled={call.isPending} onClick={async () => { await call.mutateAsync({ path: `tasks/${s(t.id)}/assign`, json: { author: who, owner_id: s(r.auditor_id) } }); onClose(); }}>Réaffecter à {s(r.name)}</Button>)}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-1 text-slate-500">{s(impact.note)} {impact.deadline ? `Échéance de la mission : ${s(impact.deadline)}.` : ""}</p>
      <Button size="sm" variant="outline" onClick={onClose}>Fermer</Button>
    </div>
  );
}

/** Décisions groupées EXPLICITES sur les propositions de risque non examinées (rejet motivé / évaluation provisoire documentée). */
export function BulkRisks({ base, who, risks }: { base: string; who: string; risks: Row[] }) {
  const open = risks.filter((r) => r.status === "proposed");
  const [ids, setIds] = useState<string[]>([]);
  const [why, setWhy] = useState("");
  const [lvl, setLvl] = useState("moderate");
  const call = useCall(base);
  if (open.length === 0) return <p className="mt-3 text-xs text-slate-500" data-testid="bulk-risks">Aucune proposition de risque à examiner.</p>;
  const act = (status: string) => { call.mutate({ path: "risks/bulk-decision", json: { author: who, ids, status, comment: why, inherent_level: status === "provisional" ? lvl : undefined } }); setIds([]); setWhy(""); };
  return (
    <div className="mt-3 rounded border border-amber-300 p-2 text-xs" data-testid="bulk-risks">
      <div className="font-medium">{open.length} proposition(s) de risque à examiner — aucune n&apos;est ignorée silencieusement</div>
      {call.error != null && <ErrorBox error={call.error} />}
      <div className="mt-1 flex flex-wrap gap-x-3">
        <label><input type="checkbox" checked={ids.length === open.length} onChange={(e) => setIds(e.target.checked ? open.map((r) => s(r.id)) : [])} aria-label="Tout sélectionner" /> tout sélectionner</label>
        {open.map((r) => <label key={s(r.id)}><input type="checkbox" checked={ids.includes(s(r.id))} onChange={() => setIds((p) => (p.includes(s(r.id)) ? p.filter((x) => x !== s(r.id)) : [...p, s(r.id)]))} /> {s(r.title)}</label>)}
      </div>
      <div className="mt-1 flex flex-wrap items-end gap-2">
        <label className="text-slate-600">Justification commune (10 caractères min.)<input className={fieldClass + " min-w-72"} value={why} onChange={(e) => setWhy(e.target.value)} aria-label="Justification commune" /></label>
        <label className="text-slate-600">Niveau inhérent (provisoire)<select className={fieldClass} value={lvl} onChange={(e) => setLvl(e.target.value)}><option value="low">Faible</option><option value="moderate">Modéré</option><option value="high">Élevé</option></select></label>
        <Button size="sm" variant="outline" disabled={call.isPending || ids.length === 0 || why.trim().length < 10} onClick={() => act("rejected")}>Rejeter avec motif</Button>
        <Button size="sm" variant="outline" disabled={call.isPending || ids.length === 0 || why.trim().length < 10} onClick={() => act("provisional")}>Évaluer provisoirement</Button>
      </div>
      <p className="mt-1 text-slate-500">Aucune validation groupée : retenir un risque reste une évaluation individuelle (onglet Évaluer).</p>
    </div>
  );
}

/** Données en devise étrangère exclues : montants par devise, analyses non couvertes, décision documentée. */
export function CurrencyPanel({ base, canWrite, who }: P) {
  const q = useGet(base, "currency");
  const call = useCall(base);
  const [note, setNote] = useState("");
  if (q.isLoading || q.error || !q.data || q.data.excluded !== true) return null;
  const d = q.data;
  const dec = d.decision as Row | null;
  return (
    <Card data-testid="currency-panel">
      <CardTitle hint="une mission = une devise ; aucune conversion">Données en devise étrangère exclues de l&apos;analyse</CardTitle>
      <p className="text-xs text-amber-700">L&apos;analyse présentée ne couvre pas ces données ({s(d.mission_currency)} = devise de la mission).</p>
      <ul className="mt-1 list-disc pl-5 text-xs">{Object.entries((d.amounts ?? {}) as Record<string, Record<string, string>>).map(([cur, v]) => <li key={cur}>{cur} : {Object.entries(v).map(([k, x]) => `${k.replace(/_/g, " ")} ${money(x)}`).join(" ; ")}</li>)}</ul>
      <div className="mt-1 text-xs">Analyses non couvertes : {((d.affected as string[]) ?? []).join(" ; ")}</div>
      {dec ? <p className="mt-1 text-xs text-slate-600">Décision documentée par {s(dec.by)} : {s(dec.note)}</p> : canWrite && (
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <label className="text-xs text-slate-600">Décision documentée (20 caractères min.)<input className={fieldClass + " min-w-80"} value={note} onChange={(e) => setNote(e.target.value)} aria-label="Décision sur les devises" /></label>
          <Button size="sm" disabled={call.isPending || note.trim().length < 20} onClick={() => { call.mutate({ path: "currency-decision", json: { author: who, note } }); setNote(""); }}>Enregistrer la décision</Button>
        </div>
      )}
      {call.error != null && <ErrorBox error={call.error} />}
    </Card>
  );
}
