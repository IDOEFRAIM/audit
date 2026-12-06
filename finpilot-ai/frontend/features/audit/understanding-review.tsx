"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE } from "@/lib/api";
import { areaCls, s } from "./common";
import { FilterBar, type P, fr, obj, rows, useFilter, useGo, useK, useKCall } from "./understanding-common";

/**
 * Étape II — module Risques (registre UNIQUE de la planification), revue du dossier, tableau de bord et exports.
 * Un signal n'est pas un risque ; une proposition n'est pas un risque retenu ; aucun niveau n'est posé par le logiciel et
 * aucun risque résiduel n'est calculé. Les indicateurs décrivent l'avancement, jamais la qualité du contrôle interne.
 */
const LEVELS: Record<string, string> = { not_assessed: "Non évalué", low: "Faible", moderate: "Modéré", high: "Élevé" };
const RESERVE: Record<string, string> = {
  structural_warnings: "avertissements de cartographie", unconfirmed_template_activities: "activités de modèle non confirmées",
  open_to_deepen: "points à approfondir", open_contradictions: "contradictions", open_doc_requests: "demandes documentaires",
  open_todo: "observations ou procédures à réaliser", risk_signals_open: "signaux de risque", plan_revisions_open: "révisions de planification",
  update_requests_open: "actualisations demandées", risk_proposals_to_examine: "propositions de risque à examiner", divergences: "divergences",
  documents_not_in_checklist: "documents hors checklist", sheet_fields_missing: "champs de fiche inconnus", themes_not_filled: "thèmes non renseignés",
};
const IMPACTS: Record<string, string> = { scope: "Périmètre", objectives: "Objectifs", cycles: "Cycles", calendar: "Calendrier" };
const CYCLES: Record<string, string> = { purchases: "Achats", sales: "Ventes", treasury: "Trésorerie", payroll: "Paie", taxes: "Fiscalité", accounting: "Comptabilité", inventory: "Stocks", fixed_assets: "Immobilisations" };

export function Risks({ base, canWrite, who }: P) {
  const q = useK(base, "risks/register");
  const iv = useK(base, "interviews");
  const ob = useK(base, "observations");
  const pr = useK(base, "procedures");
  const call = useKCall(base);
  const [f, setF] = useState({ title: "", cycle: "", source: "", causes: "" });
  const [asm, setAsm] = useState<Record<string, { level: string; why: string; note?: string; other?: string; dec?: string; rwhy?: string }>>({});
  const [revWhy, setRevWhy] = useState<Record<string, string>>({});
  const flt = useFilter();
  const go = useGo();
  const [rev, setRev] = useState({ title: "", reason: "", impact: "cycles" });
  const [similar, setSimilar] = useState<unknown[]>([]);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const sources = [
    ...rows(iv.data).map((x) => ({ k: "interview", id: s(x.id), label: `Entretien : ${s(x.title)}` })),
    ...rows(ob.data).map((x) => ({ k: "observation", id: s(x.id), label: `Observation : ${s(x.title)}` })),
    ...rows(obj(pr.data).procedures).map((x) => ({ k: "procedure", id: s(x.id), label: `Procédure : ${s(x.title)}` })),
  ];
  const src = sources.find((x) => `${x.k}:${x.id}` === f.source);
  const propose = () =>
    call.mutate(
      { path: "risk-proposals", json: { author: who, title: f.title.trim(), cycle_key: f.cycle || null, causes: f.causes || null, sources: src ? [{ kind: src.k, id: src.id }] : [] } },
      { onSuccess: (r) => { setSimilar(Array.isArray(obj(r).similar) ? (obj(r).similar as unknown[]) : []); setF({ title: "", cycle: "", source: "", causes: "" }); } },
    );
  return (
    <div className="space-y-3" data-testid="understanding-risks">
      <p className="text-sm text-slate-600">{s(d.note)}</p>
      <Card>
        <CardTitle>Proposer un risque à partir d&apos;une source</CardTitle>
        <div className="mt-2 grid gap-2 md:grid-cols-2">
          <input className={fieldClass} placeholder="Intitulé du risque" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
          <select className={fieldClass} value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} aria-label="Source du risque">
            <option value="">Source (obligatoire)…</option>
            {sources.map((x) => <option key={`${x.k}:${x.id}`} value={`${x.k}:${x.id}`}>{x.label}</option>)}
          </select>
          <select className={fieldClass} value={f.cycle} onChange={(e) => setF({ ...f, cycle: e.target.value })} aria-label="Cycle">
            <option value="">Cycle (facultatif)</option>
            {Object.entries(CYCLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <input className={fieldClass} placeholder="Causes (facultatif)" value={f.causes} onChange={(e) => setF({ ...f, causes: e.target.value })} />
        </div>
        <Button className="mt-2" size="sm" disabled={!canWrite || !f.title.trim() || !src || call.isPending} onClick={propose}>Proposer (non évalué)</Button>
        {similar.length > 0 && (
          <div className="mt-2 rounded border border-amber-300 bg-amber-50 p-2 text-sm" role="status">
            Risques potentiellement similaires (aucune fusion automatique) :
            <ul className="list-disc pl-5">{rows(similar).map((x) => <li key={s(x.risk_id)}>{s(x.title)} — {Array.isArray(x.reasons) ? (x.reasons as string[]).join(", ") : ""}</li>)}</ul>
          </div>
        )}
      </Card>
      {rows(d.signals).length > 0 && (
        <Card>
          <CardTitle>Signaux à examiner</CardTitle>
          <ul className="mt-1 space-y-1 text-sm">{rows(d.signals).map((x) => (
            <li key={s(x.id)} className="flex items-center justify-between gap-2"><span>{s(x.title)}</span>
              <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: "risk-proposals", json: { author: who, title: s(x.title), cycle_key: x.cycle_key ?? null, sources: [{ kind: "item", id: s(x.id) }, ...rows(x.sources).map((z) => ({ kind: z.kind, id: z.id }))] } }, { onSuccess: () => call.mutate({ path: `items/${s(x.id)}`, method: "PATCH", json: { author: who, status: "resolved", resolution: "Signal promu en proposition de risque dans le registre." } }) })}>Promouvoir en proposition</Button></li>
          ))}</ul>
        </Card>
      )}
      <FilterBar flt={flt} statuses={{ proposal: "Proposition", retained: "Retenu", rejected: "Écarté" }} />
      {rows(d.risks).length === 0 ? <EmptyBox>Aucun risque dans le registre.</EmptyBox> : rows(d.risks).filter((r) => flt.match(`${s(r.title)} ${s(r.rationale, "")}`, s(r.cycle_key, ""), s(r.stage))).map((r) => {
        const id = s(r.id);
        const link = obj(r.link);
        const a = asm[id] ?? { level: "", why: "" };
        const upd = (p: object) => setAsm({ ...asm, [id]: { ...a, ...p } });
        const similar = rows(r.similar);
        return (
          <Card key={id}>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>{s(r.title)}</CardTitle>
              <Badge>{s(r.stage_label)} · {LEVELS[s(r.inherent_level)] ?? s(r.inherent_level)}</Badge>
            </div>
            <p className="text-xs text-slate-500">
              {r.cycle_key ? CYCLES[s(r.cycle_key)] ?? s(r.cycle_key) : "Cycle non précisé"} · {rows(link.sources).length} source(s) · {rows(link.controls).length} contrôle(s) identifié(s), non évalué(s)
              {rows(link.sources).map((x, i) => <button key={i} type="button" className="ml-2 underline" onClick={() => go(({ interview: "interviews", observation: "observations", procedure: "procedures", process: "processes", item: "items", evidence: "evidence" } as Record<string, string>)[s(x.kind)] ?? "dossier")}>Ouvrir {({ interview: "l'entretien", observation: "l'observation", procedure: "la procédure", process: "la cartographie", item: "le point", evidence: "la preuve" } as Record<string, string>)[s(x.kind)] ?? "la source"}</button>)}
            </p>
            {r.stage === "proposal" && (
              <div className="mt-2 flex flex-wrap gap-2">
                <select className={`${fieldClass} !w-40`} value={a.level} onChange={(e) => setAsm({ ...asm, [id]: { ...a, level: e.target.value } })} aria-label={`Niveau inhérent de ${s(r.title)}`}>
                  <option value="">Niveau inhérent…</option>
                  {["low", "moderate", "high"].map((k) => <option key={k} value={k}>{LEVELS[k]}</option>)}
                </select>
                <input className={`${fieldClass} !w-72`} placeholder="Justification (10 caractères au moins)" value={a.why} onChange={(e) => setAsm({ ...asm, [id]: { ...a, why: e.target.value } })} />
                <Button size="sm" variant="outline" disabled={!canWrite || !a.level || a.why.trim().length < 10 || call.isPending}
                  onClick={() => call.mutate({ path: `risks/${id}/assessment`, method: "PATCH", json: { author: who, inherent_level: a.level, rationale: a.why.trim() } })}>Enregistrer l&apos;appréciation</Button>
                <Button size="sm" disabled={!canWrite || r.inherent_level === "not_assessed" || call.isPending}
                  onClick={() => call.mutate({ path: `risks/${id}/decision`, json: { author: who, status: "validated" } })}>Retenir</Button>
                <input className={`${fieldClass} !w-64`} placeholder="Motif d'écartement (5 caractères au moins)" value={a.note ?? ""} onChange={(e) => upd({ note: e.target.value })} aria-label={`Motif d'écartement de ${s(r.title)}`} />
                <Button size="sm" variant="outline" disabled={!canWrite || (a.note ?? "").trim().length < 5 || call.isPending}
                  onClick={() => call.mutate({ path: `risks/${id}/decision`, json: { author: who, status: "rejected", comment: (a.note ?? "").trim() } })}>Écarter</Button>
              </div>
            )}
            {r.stage === "proposal" && (
              <div className="mt-2 rounded border border-amber-300 bg-amber-50 p-2 text-sm" role="status">
                <b>Rapprochement avec un autre risque</b> (aucune fusion automatique ; décision documentée de l&apos;auditeur).
                {similar.length > 0 ? <> Potentiellement similaires :
                  <ul className="list-disc pl-5">{similar.map((x) => <li key={s(x.risk_id)}>{s(x.title)} — {Array.isArray(x.reasons) ? (x.reasons as string[]).join(", ") : ""}</li>)}</ul></> : <> Aucun risque similaire détecté automatiquement ; vous pouvez rapprocher manuellement.</>}
                <div className="mt-1 flex flex-wrap gap-2">
                  <select className={`${fieldClass} !w-64`} value={a.other ?? ""} onChange={(e) => upd({ other: e.target.value })} aria-label={`Risque à rapprocher de ${s(r.title)}`}><option value="">Rapprocher avec…</option>{rows(d.risks).filter((x) => x.id !== r.id).map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.title)}{similar.some((y) => y.risk_id === x.id) ? " (suggéré)" : ""}</option>)}</select>
                  <select className={`${fieldClass} !w-40`} value={a.dec ?? "related"} onChange={(e) => upd({ dec: e.target.value })} aria-label="Décision de rapprochement"><option value="same">Même risque</option><option value="related">Risque lié</option><option value="distinct">Risque distinct</option></select>
                  <input className={`${fieldClass} !w-72`} placeholder="Justification du rapprochement (10 car. min.)" value={a.rwhy ?? ""} onChange={(e) => upd({ rwhy: e.target.value })} aria-label="Justification du rapprochement" />
                  <Button size="sm" variant="outline" disabled={!canWrite || !a.other || (a.rwhy ?? "").trim().length < 10 || call.isPending}
                    onClick={() => call.mutate({ path: `risks/${id}/reconcile`, json: { author: who, other_risk_id: a.other, decision: a.dec ?? "related", justification: (a.rwhy ?? "").trim() } })}>Documenter le rapprochement</Button>
                </div>
              </div>
            )}
            {rows(link.reconciliations).length > 0 && <ul className="mt-1 list-disc pl-5 text-xs text-slate-600">{rows(link.reconciliations).map((x, i) => <li key={i}>Rapprochement « {({ same: "même risque", related: "lié", distinct: "distinct" } as Record<string, string>)[s(x.decision)] ?? s(x.decision)} » avec un autre risque, par {s(x.by)} : {s(x.justification)}</li>)}</ul>}
          </Card>
        );
      })}
      <Card>
        <CardTitle>Proposition de révision de la planification</CardTitle>
        <p className="text-xs text-slate-500">Jamais appliquée silencieusement : l&apos;acceptation ouvre une révision justifiée, à valider normalement.</p>
        <div className="mt-2 grid gap-2 md:grid-cols-3">
          <input className={fieldClass} placeholder="Intitulé" value={rev.title} onChange={(e) => setRev({ ...rev, title: e.target.value })} />
          <input className={fieldClass} placeholder="Motif (10 caractères au moins)" value={rev.reason} onChange={(e) => setRev({ ...rev, reason: e.target.value })} />
          <select className={fieldClass} value={rev.impact} onChange={(e) => setRev({ ...rev, impact: e.target.value })} aria-label="Impact">
            {Object.entries(IMPACTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <Button className="mt-2" size="sm" disabled={!canWrite || !rev.title.trim() || rev.reason.trim().length < 10 || call.isPending}
          onClick={() => call.mutate({ path: "plan-revisions", json: { author: who, title: rev.title.trim(), reason: rev.reason.trim(), impacts: [rev.impact] } }, { onSuccess: () => setRev({ title: "", reason: "", impact: "cycles" }) })}>Proposer la révision</Button>
        {rows(d.plan_revisions).map((x) => (
          <div key={s(x.id)} className="mt-2 flex items-center justify-between gap-2 text-sm">
            <span>{s(x.title)} <Badge>{fr(x.status)}</Badge></span>
            {(x.status === "open" || x.status === "in_progress") && (
              <span className="flex flex-wrap gap-1">
                <input className={`${fieldClass} !w-64`} placeholder="Justification (10 caractères au moins)" value={revWhy[s(x.id)] ?? ""} onChange={(e) => setRevWhy({ ...revWhy, [s(x.id)]: e.target.value })} aria-label={`Justification de la décision sur ${s(x.title)}`} />
                <Button size="sm" disabled={!canWrite || (revWhy[s(x.id)] ?? "").trim().length < 10 || call.isPending} onClick={() => call.mutate({ path: `plan-revisions/${s(x.id)}/decision`, json: { author: who, accept: true, justification: (revWhy[s(x.id)] ?? "").trim() } })}>Accepter</Button>
                <Button size="sm" variant="outline" disabled={!canWrite || (revWhy[s(x.id)] ?? "").trim().length < 10 || call.isPending} onClick={() => call.mutate({ path: `plan-revisions/${s(x.id)}/decision`, json: { author: who, accept: false, justification: (revWhy[s(x.id)] ?? "").trim() } })}>Refuser</Button>
              </span>
            )}
          </div>
        ))}
      </Card>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

export function Review({ base, canWrite, who }: P) {
  const q = useK(base, "dashboard");
  const call = useKCall(base);
  const [why, setWhy] = useState("");
  const [decision, setDecision] = useState("");
  const [cycle, setCycle] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const st = obj(d.dossier);
  const res = obj(d.reserves);
  const counts = obj(res.counts);
  const toReview = obj(d.to_review);
  const qs = cycle ? `?cycle_key=${cycle}` : "";
  const status = s(st.status);
  return (
    <div className="space-y-3" data-testid="understanding-review">
      <Card>
        <div className="flex items-center justify-between gap-2">
          <CardTitle>{s(st.label)}</CardTitle>
          <Badge>Version {s(st.version, "0")}</Badge>
        </div>
        <p className="text-xs text-slate-500">
          Préparé par {s(st.prepared_by)} · validé par {s(st.validated_by)} · empreinte {s(st.fingerprint)}
        </p>
        {st.needs_review === true && Array.isArray(st.changed_modules) && (
          <p role="alert" className="mt-1 text-sm text-amber-800">Modifié depuis la validation ({(st.changed_modules as string[]).join(", ")}) : nouvelle revue requise.</p>
        )}
        <div className="mt-2 grid gap-2 md:grid-cols-2">
          <input className={fieldClass} placeholder="Justification (10 caractères au moins)" value={why} onChange={(e) => setWhy(e.target.value)} />
          <textarea className={areaCls} placeholder="Décision sur les réserves et limites (30 caractères au moins si des réserves subsistent)" value={decision} onChange={(e) => setDecision(e.target.value)} />
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          {status !== "in_review" && <Button size="sm" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: "review/submit", json: { author: who } })}>Soumettre en revue</Button>}
          {status === "in_review" && <Button size="sm" disabled={!canWrite || why.trim().length < 10 || call.isPending} onClick={() => call.mutate({ path: "review/validate", json: { author: who, justification: why.trim(), decision: decision.trim() || null } })}>Valider le dossier</Button>}
          {status !== "draft" && <Button size="sm" variant="outline" disabled={!canWrite || why.trim().length < 10 || call.isPending} onClick={() => call.mutate({ path: "review/reopen", json: { author: who, reason: why.trim() } })}>Rouvrir (motif = justification)</Button>}
        </div>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      <Card>
        <CardTitle>Avancement par module (règles explicites)</CardTitle>
        <table className="mt-2 w-full text-left text-sm">
          <thead><tr><th>Module</th><th>Fait / total</th><th>Règle</th></tr></thead>
          <tbody>{Object.values(obj(d.modules)).map((m) => { const x = obj(m); return <tr key={s(x.label)}><td>{s(x.label)}</td><td>{s(x.done, "0")} / {s(x.total, "0")}</td><td className="text-xs text-slate-500">{s(x.rule)}</td></tr>; })}</tbody>
        </table>
      </Card>
      <Card>
        <CardTitle>Avancement par cycle</CardTitle>
        <table className="mt-2 w-full text-left text-sm">
          <thead><tr><th>Cycle</th><th>Entretiens</th><th>Observ.</th><th>Procédures</th><th>Processus validés</th><th>Points ouverts</th><th>Thèmes non renseignés</th></tr></thead>
          <tbody>{rows(d.cycles).map((c) => <tr key={s(c.cycle_key)}><td>{s(c.label)}</td><td>{s(c.interviews, "0")}</td><td>{s(c.observations, "0")}</td><td>{s(c.procedures, "0")}</td><td>{s(c.processes_validated, "0")} / {s(c.processes, "0")}</td><td>{s(c.open_items, "0")}</td><td>{s(c.themes_not_filled, "0")} / {s(c.themes_total, "0")}</td></tr>)}</tbody>
        </table>
      </Card>
      <Card>
        <CardTitle>À revoir</CardTitle>
        <ul className="mt-1 list-disc pl-5 text-sm">
          <li>{s(toReview.open_items, "0")} point(s) de suivi ouvert(s), {s(toReview.divergences_open, "0")} divergence(s), {s(toReview.risks_to_validate, "0")} risque(s) à examiner</li>
          {rows(toReview.incomplete_processes).map((p) => <li key={s(p.id)}>Cartographie incomplète : {s(p.title)} ({s(p.warnings)} avertissement(s))</li>)}
          {(toReview.missing_documents as string[] | undefined)?.map((x) => <li key={x}>Document à obtenir : {x}</li>)}
        </ul>
        <p className="mt-2 text-xs text-slate-500">Réserves à documenter avant validation : {s(res.total, "0")} ({Object.entries(counts).filter(([, v]) => Number(v) > 0).map(([k, v]) => `${RESERVE[k] ?? k} : ${String(v)}`).join(" ; ") || "aucune"}).</p>
      </Card>
      <Card>
        <CardTitle>Exports</CardTitle>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <select className={`${fieldClass} !w-48`} value={cycle} onChange={(e) => setCycle(e.target.value)} aria-label="Filtre de cycle">
            <option value="">Tous les cycles</option>
            {Object.entries(CYCLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <a className="text-sm underline" href={`${API_BASE}${base}/knowledge/export.pdf${qs}`} target="_blank" rel="noreferrer">Dossier PDF</a>
          <a className="text-sm underline" href={`${API_BASE}${base}/knowledge/export.xlsx${qs}`}>Export Excel</a>
        </div>
        <p className="mt-1 text-xs text-slate-500">Les exports portent l&apos;état et l&apos;empreinte du dossier et signalent les éléments non validés.</p>
      </Card>
      <p className="text-xs text-slate-500">{s(d.note)}</p>
    </div>
  );
}
