"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { type Row, s } from "./common";
import { DockedPanel, Pill, Stat, TableShell } from "@/components/ds";
import { useProvenance } from "@/components/provenance";
import { usePersistentState } from "@/lib/use-persistent";
import { BASIS, CTYPE, type CP, MODE, REVIEW, SourceBadge, Statuses, cyc, obj, rows, strs, useC, useCCall } from "./control-common";

const looseAny = z.unknown();

/** Risques du registre UNIQUE de la planification (aucun registre de risques propre à l'étape III). */
export function usePlanRisks(base: string) {
  return useQuery({ queryKey: ["ic-risks", base], queryFn: () => api(`${base}/plan/risks`, looseAny) });
}

function Context({ c }: { c: Row }) {
  const x = obj(c.context);
  const bits = [x.process_title && `Processus : ${s(x.process_title)}`, x.activity && `Activité : ${s(x.activity)}`, x.actor && `Responsable déclaré : ${s(x.actor)}`, x.frequency && `Fréquence : ${s(x.frequency)}`, x.system && `Système : ${s(x.system)}`].filter(Boolean);
  return bits.length ? <p className="text-xs text-slate-600">{bits.join(" · ")}</p> : null;
}

/** Candidat : formulation d'origine (jamais écrasée), contexte, source, état de la source et actions de l'auditeur. */
export function CandidateCard({ c, controls, call, canWrite, who }: { c: Row; controls: Row[]; call: ReturnType<typeof useCCall>; canWrite: boolean; who: string }) {
  const [note, setNote] = useState("");
  const [target, setTarget] = useState("");
  const [more, setMore] = useState(false);
  const [detail, setDetail] = useState(false);
  const id = s(c.id);
  const act = (path: string, json: Record<string, unknown> = {}) => call.mutate({ path: `candidates/${id}/${path}`, json: { author: who, ...json } }, { onSuccess: () => { setNote(""); setMore(false); } });
  const srcState = s(c.source_state, "up_to_date");
  const history = rows(c.text_history);
  const similar = rows(c.similar_controls);
  const done = c.state !== "candidate";
  return (
    <Card data-testid="candidate-card">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-medium">{s(c.text)}</p>
          <p className="mt-0.5 text-xs text-slate-500">{s(c.kind_label)}{c.cycle_key ? ` · ${cyc(c.cycle_key)}` : ""} · {BASIS[s(c.basis, "")] ?? s(c.basis)}</p>
        </div>
        <Badge tone={c.state === "linked" ? "ok" : c.state === "rejected" ? "neutral" : "warn"}>{s(c.state_label)}</Badge>
      </div>
      {srcState !== "up_to_date" && <div className="mt-1"><SourceBadge state={srcState} label={c.source_state_label} /></div>}
      {c.state === "rejected" && <p className="mt-1 text-xs text-slate-600">Écarté : {s(c.reject_reason)}</p>}
      {similar.length > 0 && (
        <div className="mt-2 rounded-md border border-sky-200 bg-sky-50 p-2 text-xs" data-testid="similar-proposals">
          Ce contrôle ressemble à un contrôle déjà enregistré (similitude de texte, non une identité) :{" "}
          {similar.map((m) => (
            <span key={s(m.id)} className="mr-2">
              « {s(m.title)} » ({s(m.score)}){" "}
              {canWrite && <button type="button" className="font-medium underline" onClick={() => act("link", { control_id: m.id })}>Associer</button>}
            </span>
          ))}
        </div>
      )}
      <button type="button" className="mt-1 text-xs text-slate-500 underline" aria-expanded={detail} onClick={() => setDetail(!detail)}>{detail ? "Masquer le détail" : "Voir le détail (source, contexte, historique)"}</button>
      {detail && (
        <div className="mt-1 space-y-1 border-l-2 border-slate-200 pl-3">
          <Context c={c} />
          <p className="text-xs text-slate-500">Source : {s(obj(c.source_ref).label)} · version {s(obj(c.source_ref).version)}{c.replaced_by_key ? ` · remplacée par ${s(c.replaced_by_key)}` : ""}</p>
          {history.length > 0 && (
            <ul className="list-disc pl-5 text-xs text-slate-600">{history.map((h, i) => <li key={i}>{s(h.text)} <span className="text-slate-400">(remplacée le {s(h.replaced_at).slice(0, 10)})</span></li>)}</ul>
          )}
        </div>
      )}
      {canWrite && (
        <div className="mt-2 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            {c.state === "candidate" && <Button size="sm" onClick={() => act("confirm")}>Confirmer comme contrôle</Button>}
            {c.state === "candidate" && <Button size="sm" variant="outline" aria-expanded={more} onClick={() => setMore(!more)}>Autres actions ▾</Button>}
            {c.state === "linked" && <Button size="sm" variant="outline" onClick={() => act("dissociate", { note: note || undefined })}>Dissocier</Button>}
            {c.state === "rejected" && <Button size="sm" variant="outline" onClick={() => act("restore")}>Rétablir</Button>}
            {srcState !== "up_to_date" && <Button size="sm" variant="outline" onClick={() => act("acknowledge", { note: note || undefined })}>Prendre en compte le changement</Button>}
          </div>
          {more && !done && (
            <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-2">
              <div className="flex flex-wrap items-center gap-2">
                <select className={`${fieldClass} !w-64`} value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Associer à un contrôle existant">
                  <option value="">Associer à un contrôle existant…</option>
                  {controls.map((k) => <option key={s(k.id)} value={s(k.id)}>{s(k.title)}</option>)}
                </select>
                <Button size="sm" variant="outline" disabled={!target} onClick={() => act("link", { control_id: target })}>Associer</Button>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input className={`${fieldClass} !w-72`} placeholder="Pourquoi écarter ce contrôle ? (5 caractères au moins)" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Motif ou note" />
                <Button size="sm" variant="ghost" disabled={note.trim().length < 5} onClick={() => act("reject", { note })}>Écarter (motif requis)</Button>
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

const KINDS: Record<string, string> = { process_node: "Cartographie", procedure_step: "Procédure", observation: "Observation", interview: "Entretien", system: "Système", legacy_control: "Ancienne saisie" };

export function Candidates({ base, canWrite, who }: CP) {
  const [state, setState] = useState("candidate");
  const [kind, setKind] = useState("");
  const [src, setSrc] = useState("");
  const [q, setQ] = useState("");
  const list = useC(base, "candidates", { state, kind, source_state: src, q });
  const ctl = useC(base, "controls");
  const call = useCCall(base);
  if (list.isLoading) return <Loading />;
  if (list.error) return <ErrorBox error={list.error} />;
  const items = rows(list.data).filter((c) => c.kind !== "legacy_control" || kind === "legacy_control");
  const controls = rows(ctl.data);
  return (
    <div className="space-y-3" data-testid="candidates-tab">
      <p className="text-sm text-slate-700">Pour chaque contrôle repéré : <strong>confirmez-le</strong> s&apos;il s&apos;agit bien d&apos;un contrôle, <strong>associez-le</strong> à un contrôle déjà enregistré, ou <strong>écartez-le</strong> en disant pourquoi. Rien n&apos;est supprimé.</p>
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filtres des candidats">
        <Stat label={state === "candidate" ? "à traiter" : "affichés"} value={items.length} tone={state === "candidate" && items.length ? "warn" : "ok"} />
        <input className={`${fieldClass} !w-56`} placeholder="Rechercher…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Recherche" />
        <select className={`${fieldClass} !w-44`} value={state} onChange={(e) => setState(e.target.value)} aria-label="Filtre par état"><option value="">Tous les états</option><option value="candidate">À traiter</option><option value="linked">Rattachés</option><option value="rejected">Écartés</option></select>
        <select className={`${fieldClass} !w-44`} value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Filtre par origine"><option value="">Toutes les origines</option>{Object.entries(KINDS).filter(([k]) => k !== "legacy_control").map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={`${fieldClass} !w-52`} value={src} onChange={(e) => setSrc(e.target.value)} aria-label="Filtre par état de la source"><option value="">Toutes les sources</option><option value="modified">Source modifiée</option><option value="deleted">Source supprimée</option><option value="replaced">Source remplacée</option><option value="inaccessible">Source inaccessible</option></select>
      </div>
      {!items.length ? <EmptyBox>Aucun candidat. Utilisez « Synchroniser avec l&apos;étape II » dans le tableau de bord.</EmptyBox> : items.map((c) => <CandidateCard key={s(c.id)} c={c} controls={controls} call={call} canWrite={canWrite} who={who} />)}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

/** Panneau de provenance : chaque origine avec sa base, la version de la source liée, la version courante et l'historique. */
export function Provenance({ c, ack }: { c: Row; ack?: (candidateId: string) => void }) {
  const origins = rows(c.origins);
  const alerts = rows(c.source_alerts);
  return (
    <div className="space-y-2" data-testid="provenance-panel">
      <h4 className="text-sm font-semibold">Provenance et versions des sources</h4>
      {!origins.length && <p className="text-xs text-amber-800">Aucune origine rattachée : contrôle saisi directement par l&apos;auditeur (à justifier par une preuve).</p>}
      {origins.map((o) => {
        const ref = rows(c.source_refs).find((r) => r.candidate_id === o.id);
        return (
          <div key={s(o.id)} className="rounded border border-slate-200 p-2 text-xs">
            <div className="flex flex-wrap items-center gap-2"><Badge tone="info">{s(o.kind_label)}</Badge><Badge>{BASIS[s(o.basis, "")] ?? s(o.basis)}</Badge><SourceBadge state={o.source_state} label={o.source_state_label} /></div>
            <p className="mt-1">« {s(o.text)} »</p>
            <p className="text-slate-500">{s(obj(o.source_ref).label)} · version liée : {s(ref?.source_version)} · version courante : {s(obj(o.source_ref).version)}</p>
          </div>
        );
      })}
      {alerts.map((a) => (
        <p key={s(a.candidate_id)} role="alert" className="rounded border border-amber-400 bg-amber-50 p-2 text-xs text-amber-900">
          {s(a.state_label)} — {s(a.label)} : « {s(a.previous_text)} » → « {s(a.current_text)} ». Prenez en compte le changement avant toute validation.
          {ack && <button type="button" className="ml-2 underline" onClick={() => ack(s(a.candidate_id))}>Prendre en compte le changement</button>}
        </p>
      ))}
    </div>
  );
}

function ControlDetail({ c, base, canWrite, who, others }: { c: Row; base: string; canWrite: boolean; who: string; others: Row[] }) {
  const call = useCCall(base);
  const risks = rows(obj(usePlanRisks(base).data).risks);
  const objs = rows(useC(base, "objectives").data);
  const [f, setF] = useState({ title: s(c.title, ""), control_type: s(c.control_type, "unknown"), execution_mode: s(c.execution_mode, "unknown"), frequency: s(c.frequency, ""), frequency_basis: s(c.frequency_basis, ""), trigger: s(c.trigger, ""), reason: "" });
  const [riskIds, setRiskIds] = useState<string[]>(strs(c.risk_ids));
  const [objIds, setObjIds] = useState<string[]>(strs(c.objective_ids));
  const [note, setNote] = useState("");
  const [mergeInto, setMergeInto] = useState("");
  const id = s(c.id);
  const toggle = (l: string[], set: (v: string[]) => void, v: string) => set(l.includes(v) ? l.filter((x) => x !== v) : [...l, v]);
  const save = () => call.mutate({ path: `controls/${id}`, method: "PATCH", json: { author: who, title: f.title, control_type: f.control_type, execution_mode: f.execution_mode, frequency: f.frequency || null, frequency_basis: f.frequency ? f.frequency_basis || "declared" : null, trigger: f.trigger || null, risk_ids: riskIds, objective_ids: objIds, reason: f.reason || undefined } });
  const review = (state: string) => call.mutate({ path: `controls/${id}/review`, json: { author: who, state, note: note || undefined } });
  const hist = rows(c.history);
  return (
    <Card data-testid="control-detail">
      <CardTitle>{s(c.title)} <span className="text-xs font-normal text-slate-500">· version {s(c.version)}</span></CardTitle>
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <Badge>{s(c.control_type_label)}</Badge><Badge>{s(c.execution_mode_label)}</Badge>
        <Badge tone={c.review_state === "validated" ? "ok" : c.review_state === "reopened" ? "warn" : "neutral"}>{REVIEW[s(c.review_state, "")] ?? s(c.review_state)}</Badge>
        {c.identification_status === "dropped" && <Badge tone="bad">Abandonné : {s(c.drop_reason)}</Badge>}
        {rows(c.source_alerts).length > 0 && <Badge tone="warn">Source à prendre en compte</Badge>}
      </div>
      <Statuses c={c} />
      <p className="text-xs text-slate-600">Cycles concernés (si ce contrôle change) : {strs(c.affected_cycles).map(cyc).join(", ") || "—"}</p>
      <Provenance c={c} ack={canWrite ? (cid) => call.mutate({ path: `candidates/${cid}/acknowledge`, json: { author: who, note: note || undefined } }) : undefined} />
      {canWrite && (
        <div className="mt-3 space-y-2">
          <div className="grid gap-2 md:grid-cols-3">
            <input className={fieldClass} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} aria-label="Intitulé du contrôle" />
            <select className={fieldClass} value={f.control_type} onChange={(e) => setF({ ...f, control_type: e.target.value })} aria-label="Type de contrôle">{Object.entries(CTYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <select className={fieldClass} value={f.execution_mode} onChange={(e) => setF({ ...f, execution_mode: e.target.value })} aria-label="Mode d'exécution">{Object.entries(MODE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <input className={fieldClass} placeholder="Fréquence (laisser vide si inconnue)" value={f.frequency} onChange={(e) => setF({ ...f, frequency: e.target.value })} aria-label="Fréquence" />
            <select className={fieldClass} value={f.frequency_basis} onChange={(e) => setF({ ...f, frequency_basis: e.target.value })} aria-label="Base de la fréquence"><option value="">Base…</option><option value="declared">Déclarée</option><option value="planned">Prévue</option><option value="observed">Observée</option></select>
            <input className={fieldClass} placeholder="Déclencheur" value={f.trigger} onChange={(e) => setF({ ...f, trigger: e.target.value })} aria-label="Déclencheur" />
          </div>
          <fieldset className="text-xs"><legend className="font-medium">Risques couverts (registre unique de la planification)</legend>
            {risks.map((r) => <label key={s(r.id)} className="mr-3 inline-flex items-center gap-1"><input type="checkbox" checked={riskIds.includes(s(r.id))} onChange={() => toggle(riskIds, setRiskIds, s(r.id))} />{s(r.title)}</label>)}
          </fieldset>
          <fieldset className="text-xs"><legend className="font-medium">Objectifs de contrôle</legend>
            {objs.filter((o) => o.status !== "rejected").map((o) => <label key={s(o.id)} className="mr-3 inline-flex items-center gap-1"><input type="checkbox" checked={objIds.includes(s(o.id))} onChange={() => toggle(objIds, setObjIds, s(o.id))} />{s(o.title)}</label>)}
          </fieldset>
          <div className="flex flex-wrap gap-2">
            <input className={`${fieldClass} !w-72`} placeholder="Raison de la modification (historisée)" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} aria-label="Raison de la modification" />
            <Button size="sm" onClick={save}>Enregistrer (nouvelle version si modifié)</Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input className={`${fieldClass} !w-60`} placeholder="Note de revue" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Note de revue" />
            <Button size="sm" variant="outline" onClick={() => review("in_review")}>Mettre en revue</Button>
            <Button size="sm" variant="outline" onClick={() => review("validated")}>Valider l&apos;identification</Button>
            <Button size="sm" variant="outline" onClick={() => review("draft")}>Remettre en brouillon</Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select className={`${fieldClass} !w-64`} value={mergeInto} onChange={(e) => setMergeInto(e.target.value)} aria-label="Fusionner dans"><option value="">Fusionner dans…</option>{others.filter((o) => o.id !== c.id).map((o) => <option key={s(o.id)} value={s(o.id)}>{s(o.title)}</option>)}</select>
            <Button size="sm" variant="outline" disabled={!mergeInto} onClick={() => call.mutate({ path: `controls/${id}/merge`, json: { author: who, into_id: mergeInto, reason: note || undefined } })}>Fusionner</Button>
            {c.identification_status === "dropped"
              ? <Button size="sm" variant="outline" onClick={() => call.mutate({ path: `controls/${id}/restore`, json: { author: who } })}>Rétablir</Button>
              : <Button size="sm" variant="ghost" disabled={note.trim().length < 5} onClick={() => call.mutate({ path: `controls/${id}/drop`, json: { author: who, note } })}>Abandonner (motif requis)</Button>}
          </div>
          {call.error && <ErrorBox error={call.error} />}
        </div>
      )}
      {hist.length > 0 && (
        <details className="mt-2 text-xs text-slate-600"><summary>Historique ({hist.length})</summary>
          <ul className="list-disc pl-5">{hist.map((h, i) => <li key={i}>v{s(h.version)} · {s(h.by)} · {s(h.at).slice(0, 16)} — {h.changes ? Object.keys(obj(h.changes)).join(", ") : h.review ? `revue : ${s(h.review)}` : h.merged_from ? "fusion" : h.source_ack ? "prise en compte d'un changement de source" : "dissociation"}{h.reason ? ` (${s(h.reason)})` : ""}</li>)}</ul>
        </details>
      )}
    </Card>
  );
}

export function Registry({ base, canWrite, who }: CP) {
  const q = useC(base, "controls");
  const [sel, setSel] = useState("");
  const [f, setF] = usePersistentState(base, "registry-filters", { text: "", cycle: "", review: "", alert: "" });
  const { open } = useProvenance();
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const list = rows(q.data);
  const shown = list.filter((c) => (!f.text || `${s(c.title)} ${s(c.description, "")}`.toLowerCase().includes(f.text.toLowerCase())) && (!f.cycle || strs(c.affected_cycles).includes(f.cycle))
    && (!f.review || s(c.review_state) === f.review) && (!f.alert || rows(c.source_alerts).length > 0));
  const cur = list.find((c) => c.id === sel);
  const cycles = Array.from(new Set(list.flatMap((c) => strs(c.affected_cycles))));
  const filtered = !!(f.text || f.cycle || f.review || f.alert);
  return (
    <div className="space-y-2" data-testid="registry-tab">
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filtres du registre">
        <input className={`${fieldClass} !h-8 !w-56 !text-xs`} placeholder="Rechercher un contrôle…" aria-label="Recherche" value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} />
        <select className={`${fieldClass} !h-8 !w-40 !text-xs`} aria-label="Filtre par cycle" value={f.cycle} onChange={(e) => setF({ ...f, cycle: e.target.value })}><option value="">Tous les cycles</option>{cycles.map((k) => <option key={k} value={k}>{cyc(k)}</option>)}</select>
        <select className={`${fieldClass} !h-8 !w-40 !text-xs`} aria-label="Filtre par état de revue" value={f.review} onChange={(e) => setF({ ...f, review: e.target.value })}><option value="">Toute revue</option>{Object.entries(REVIEW).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={!!f.alert} onChange={(e) => setF({ ...f, alert: e.target.checked ? "1" : "" })} />Source modifiée seulement</label>
        {filtered && <button type="button" className="text-xs text-navy-700 underline" onClick={() => setF({ text: "", cycle: "", review: "", alert: "" })}>Effacer les filtres ({shown.length} / {list.length})</button>}
        <span className="ml-auto text-xs text-slate-500">{list.length} contrôle(s) · aucune efficacité évaluée à ce stade</span>
      </div>
      {!list.length ? <EmptyBox>Aucun contrôle identifié. Confirmez des candidats ou saisissez un contrôle.</EmptyBox> : (
        <div className={cur ? "grid gap-3 xl:grid-cols-[minmax(0,1fr)_32rem]" : ""}>
          <div className="min-w-0">
            <TableShell label="Contrôles" maxHeight="calc(100vh - 15rem)">
              <table className="w-full text-sm" aria-label="Registre des contrôles">
                <thead><tr><th className="p-2">Contrôle</th><th className="p-2">Type</th>{!cur && <th className="p-2">Mode</th>}<th className="p-2">Cycles</th><th className="p-2">Origines</th><th className="p-2">Revue</th></tr></thead>
                <tbody>
                  {shown.map((c) => (
                    <tr key={s(c.id)} aria-selected={sel === c.id} className={`cursor-pointer ${sel === c.id ? "bg-navy-50" : "hover:bg-slate-50"}`} onClick={() => setSel(s(c.id))}>
                      <td className="p-2 font-medium"><button type="button" className="text-left underline decoration-dotted" onClick={() => setSel(s(c.id))}>{s(c.title)}</button> {rows(c.source_alerts).length > 0 && <Pill tone="attention">Source modifiée</Pill>}</td>
                      <td className="p-2 text-xs">{s(c.control_type_label)}</td>{!cur && <td className="p-2 text-xs">{s(c.execution_mode_label)}</td>}
                      <td className="p-2 text-xs">{strs(c.affected_cycles).map(cyc).join(", ") || "—"}</td><td className="p-2 text-xs tabular">{rows(c.origins).length}</td>
                      <td className="p-2 text-xs">{REVIEW[s(c.review_state, "")] ?? s(c.review_state)}</td>
                    </tr>
                  ))}
                  {shown.length === 0 && <tr><td colSpan={6} className="p-3 text-xs text-slate-500">Aucun contrôle ne correspond aux filtres.</td></tr>}
                </tbody>
              </table>
            </TableShell>
          </div>
          {cur && (
            <DockedPanel title={s(cur.title)} subtitle={`Version ${s(cur.version)} · ${REVIEW[s(cur.review_state, "")] ?? s(cur.review_state)}`} onClose={() => setSel("")}>
              <div className="mb-2"><Button size="sm" variant="outline" onClick={() => open({ kind: "control", id: s(cur.id), label: s(cur.title) })}>Voir la provenance : risques, tests, preuves, constats, historique</Button></div>
              <ControlDetail key={`${s(cur.id)}-${s(cur.version)}-${s(cur.review_state)}`} c={cur} base={base} canWrite={canWrite} who={who} others={list} />
            </DockedPanel>
          )}
        </div>
      )}
      {canWrite && <NewControl base={base} who={who} />}
    </div>
  );
}

function NewControl({ base, who }: { base: string; who: string }) {
  const [title, setTitle] = useState("");
  const call = useCCall(base);
  return (
    <Card>
      <CardTitle>Saisir un contrôle sans candidat</CardTitle>
      <div className="mt-2 flex gap-2">
        <input className={fieldClass} placeholder="Intitulé du contrôle" value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Intitulé du nouveau contrôle" />
        <Button size="sm" disabled={title.trim().length < 3} onClick={() => call.mutate({ path: "controls", json: { author: who, title: title.trim() } }, { onSuccess: () => setTitle("") })}>Ajouter</Button>
      </div>
      <p className="mt-1 text-xs text-slate-500">Sans origine ni preuve, ce contrôle ne pourra pas être validé.</p>
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}
