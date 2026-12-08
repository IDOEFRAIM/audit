"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DockedPanel } from "@/components/ds";
import { ProvLink } from "@/components/provenance";
import { ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { type Row, s } from "./common";
import { type CP, REVIEW, SourceBadge, cyc, obj, rows, strs, useC } from "./control-common";
import { usePlanRisks } from "./control-registry";
import { useQ, useQCall } from "./control-qci-common";

const VALUES: Record<string, string> = { yes: "Oui", no: "Non", na: "Non applicable", not_filled: "Non renseigné" };
const BASES: Record<string, string> = { declared: "Déclaratif", documented: "Documenté", observed: "Observé", corroborated: "Corroboré" };
const FLAGS: Record<string, string> = { "": "Aucun", investigating: "Investigation en cours", insufficient: "Informations insuffisantes" };
const KINDS: Record<string, string> = {
  doc_request: "Demande documentaire", complementary_question: "Question complémentaire", interview_request: "Demande d'entretien", observation_todo: "Observation à réaliser",
  update_request: "Actualisation de l'étape II", to_deepen: "Point à approfondir", control_candidate: "Contrôle candidat", test_need: "Besoin de test de conformité",
  sod_need: "Examen de la séparation des tâches", authorisation_need: "Examen des autorisations", it_need: "Appréciation informatique",
};
const srcKey = (r: Row) => `${s(r.kind, "")}|${s(r.id, "")}|${s(r.ref, "")}`;

function Knowledge({ k, chosen, toggle, canWrite }: { k: Row; chosen: Set<string>; toggle: (e: Row) => void; canWrite: boolean }) {
  const by = obj(k.by_basis);
  const labels = obj(k.basis_labels);
  const order = ["planned", "declared", "observed", "documented", "corroborated", "contradictory"];
  return (
    <div className="space-y-2" data-testid="knowledge-panel">
      <p className="text-xs text-slate-600">{s(k.note)}</p>
      {order.map((b) => {
        const list = rows(by[b]);
        return (
          <section key={b} aria-label={s(labels[b], b)}>
            <h4 className={`text-xs font-semibold ${b === "contradictory" && list.length ? "text-red-800" : "text-slate-700"}`}>{s(labels[b], b)} ({list.length})</h4>
            {!list.length ? <p className="text-xs text-slate-400">—</p> : (
              <ul className="space-y-1">
                {list.map((e, i) => (
                  <li key={`${srcKey(obj(e.source_ref))}-${i}`} className="rounded border border-slate-200 p-1.5 text-xs">
                    <div className="flex flex-wrap items-center gap-1"><Badge tone={b === "contradictory" ? "bad" : "info"}>{s(e.kind_label)}</Badge><span className="font-medium">{s(e.label)}</span></div>
                    <p className="text-slate-600">{s(e.text)}</p>
                    {e.via ? <p className="italic text-slate-500">{s(e.via)}</p> : null}
                    {e.limits ? <p className="text-amber-800">Limite : {s(e.limits)}</p> : null}
                    {canWrite && <label className="mt-0.5 inline-flex items-center gap-1 text-slate-500"><input type="checkbox" checked={chosen.has(srcKey(obj(e.source_ref)))} onChange={() => toggle(e)} />Utiliser comme source de la réponse</label>}
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
      {strs(k.unknown).map((u) => <p key={u} className="rounded border border-amber-300 bg-amber-50 p-1.5 text-xs text-amber-900">Inconnu : {u}</p>)}
    </div>
  );
}

function AnswerForm({ d, base, who, canWrite, k }: { d: Row; base: string; who: string; canWrite: boolean; k: Row }) {
  const a = obj(d.answer);
  const call = useQCall(base);
  const ctl = rows(useC(base, "controls").data);
  const risks = rows(obj(usePlanRisks(base).data).risks);
  const [f, setF] = useState({ value: s(a.value, "not_filled"), flag: s(a.flag, ""), basis: s(a.basis, ""), declared_by: s(a.declared_by, ""), observation: s(a.observation, ""), justification: s(a.justification, ""), missing: strs(a.missing_info).join("\n"), none: a.no_control_identified === true });
  const [chosen, setChosen] = useState<Set<string>>(new Set(rows(a.source_refs).map(srcKey)));
  const [extra, setExtra] = useState<Row[]>(rows(a.source_refs));
  const [cids, setCids] = useState<string[]>(strs(a.control_ids));
  const [rids, setRids] = useState<string[]>(strs(a.risk_ids));
  const [oids, setOids] = useState<string[]>(strs(a.objective_ids));
  const [contra, setContra] = useState<string[]>(rows(a.contradiction_refs).map((c) => `${s(c.kind)}|${s(c.id)}`));
  const toggle = (e: Row) => {
    const r = obj(e.source_ref);
    const key = srcKey(r);
    const next = new Set(chosen);
    if (next.has(key)) next.delete(key); else next.add(key);
    setChosen(next);
    setExtra(extra.some((x) => srcKey(x) === key) ? extra : [...extra, r]);
  };
  const tgl = (l: string[], set: (v: string[]) => void, v: string) => set(l.includes(v) ? l.filter((x) => x !== v) : [...l, v]);
  const items = rows(obj(k.by_basis).contradictory).filter((e) => ["item", "observation", "evidence"].includes(s(e.kind)));
  const save = () => call.mutate({ path: `items/${s(d.id)}/answer`, method: "PUT", json: {
    author: who, value: f.value, flag: f.flag || null, basis: f.value === "not_filled" ? null : f.basis || null, declared_by: f.declared_by || null, observation: f.observation || null, justification: f.justification || null,
    missing_info: f.missing.split("\n").map((x) => x.trim()).filter(Boolean), no_control_identified: f.none,
    sources: extra.filter((x) => chosen.has(srcKey(x))).map((x) => ({ kind: x.kind, id: x.id, ref: x.ref })), control_ids: cids, risk_ids: rids, objective_ids: oids,
    contradictions: contra.map((x) => ({ kind: x.split("|")[0], id: x.split("|")[1] })),
  } });
  const disabled = !canWrite || d.scope_state === "excluded";
  return (
    <div className="space-y-2" data-testid="answer-form">
      <h4 className="text-sm font-semibold">Réponse de l&apos;auditeur</h4>
      <div className="flex flex-wrap gap-3" role="radiogroup" aria-label="Réponse">
        {Object.entries(VALUES).map(([v, l]) => <label key={v} className="inline-flex items-center gap-1 text-sm"><input type="radio" name={`value-${s(d.id)}`} disabled={disabled} checked={f.value === v} onChange={() => setF({ ...f, value: v })} />{l}</label>)}
      </div>
      <div className="grid gap-2 md:grid-cols-[14rem_1fr]">
        <select className={fieldClass} disabled={disabled} value={f.basis} onChange={(e) => setF({ ...f, basis: e.target.value })} aria-label="Fondement de la réponse"><option value="">Fondement…</option>{Object.entries(BASES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      </div>
      <textarea className="min-h-12 w-full rounded-md border border-slate-300 p-2 text-sm" disabled={disabled} placeholder="Observations de l'auditeur" value={f.observation} onChange={(e) => setF({ ...f, observation: e.target.value })} aria-label="Observations" />
      <details className="rounded-md border border-slate-200 px-3 py-2" data-testid="answer-more">
        <summary className="cursor-pointer select-none text-sm font-medium text-slate-700">Compléments : état, déclarant, justification, informations manquantes, liens</summary>
        <div className="mt-2 space-y-2">
        <select className={fieldClass} disabled={disabled} value={f.flag} onChange={(e) => setF({ ...f, flag: e.target.value })} aria-label="État de la question">{Object.entries(FLAGS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        <input className={fieldClass} disabled={disabled} placeholder="Déclarant (si déclaratif)" value={f.declared_by} onChange={(e) => setF({ ...f, declared_by: e.target.value })} aria-label="Déclarant" />
      <textarea className="min-h-12 w-full rounded-md border border-slate-300 p-2 text-sm" disabled={disabled} placeholder="Justification (obligatoire pour « Non applicable »)" value={f.justification} onChange={(e) => setF({ ...f, justification: e.target.value })} aria-label="Justification" />
      <textarea className="min-h-12 w-full rounded-md border border-slate-300 p-2 text-sm" disabled={disabled} placeholder="Informations manquantes (une par ligne)" value={f.missing} onChange={(e) => setF({ ...f, missing: e.target.value })} aria-label="Informations manquantes" />
      <fieldset className="text-xs"><legend className="font-medium">Contrôles consolidés concernés (plusieurs possibles)</legend>
        {ctl.map((c) => <label key={s(c.id)} className="mr-3 inline-flex items-center gap-1"><input type="checkbox" disabled={disabled || f.none} checked={cids.includes(s(c.id))} onChange={() => tgl(cids, setCids, s(c.id))} />{s(c.title)}</label>)}
        <label className="mr-3 inline-flex items-center gap-1 text-slate-600"><input type="checkbox" disabled={disabled || cids.length > 0} checked={f.none} onChange={(e) => setF({ ...f, none: e.target.checked })} />Aucun contrôle identifié (situation déclarée)</label>
      </fieldset>
      <fieldset className="text-xs"><legend className="font-medium">Risques concernés</legend>
        {risks.map((r) => <label key={s(r.id)} className="mr-3 inline-flex items-center gap-1"><input type="checkbox" disabled={disabled} checked={rids.includes(s(r.id))} onChange={() => tgl(rids, setRids, s(r.id))} />{s(r.title)}</label>)}
      </fieldset>
      <fieldset className="text-xs"><legend className="font-medium">Objectifs de contrôle</legend>
        {rows(d.objective_candidates).map((o) => <label key={s(o.id)} className="mr-3 inline-flex items-center gap-1"><input type="checkbox" disabled={disabled} checked={oids.includes(s(o.id))} onChange={() => tgl(oids, setOids, s(o.id))} />{s(o.title)}</label>)}
      </fieldset>
      {items.length > 0 && (
        <fieldset className="text-xs"><legend className="font-medium">Contradictions et divergences de l&apos;étape II à conserver visibles</legend>
          {items.map((c) => <label key={`${s(c.kind)}|${s(c.id)}`} className="mr-3 inline-flex items-center gap-1"><input type="checkbox" disabled={disabled} checked={contra.includes(`${s(c.kind)}|${s(c.id)}`)} onChange={() => tgl(contra, setContra, `${s(c.kind)}|${s(c.id)}`)} />{s(c.label)}</label>)}
        </fieldset>
      )}
        </div>
      </details>
      <p className="text-xs text-slate-500">Sources retenues : {chosen.size} (cochez-les dans le panneau « Informations de l&apos;étape II »).</p>
      {canWrite && <div className="sticky bottom-0 -mx-3 border-t border-slate-200 bg-white px-3 py-2"><Button size="sm" onClick={save}>Enregistrer la réponse</Button></div>}
      {call.error && <ErrorBox error={call.error} />}
      <Knowledge k={k} chosen={chosen} toggle={toggle} canWrite={canWrite && !disabled} />
    </div>
  );
}

function Untagged({ id, base, canWrite, who, theme }: { id: string; base: string; canWrite: boolean; who: string; theme: string }) {
  const [open, setOpen] = useState(false);
  const q = useQ(base, `items/${id}/untagged`);
  const call = useQCall(base);
  if (!theme) return null;
  const list = open ? rows(q.data) : [];
  return (
    <details className="mt-1 text-xs" data-testid="untagged-panel" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className="cursor-pointer text-slate-600">Éléments de l&apos;étape II non étiquetés à rechercher (association assistée)</summary>
      <p className="text-slate-500">Éléments sans thème dans l&apos;étape II (même cycle). L&apos;association est votre décision ; l&apos;étape II n&apos;est pas modifiée.</p>
      {!list.length ? <p className="text-slate-400">{q.isLoading ? "Chargement…" : "Aucun élément à proposer."}</p> : (
        <ul className="space-y-1">{list.map((e) => (
          <li key={`${s(e.kind)}|${s(e.id)}|${s(e.ref)}`} className="rounded border border-slate-200 p-1.5"><Badge tone="info">{s(e.kind_label)}</Badge> <span className="font-medium">{s(e.label)}</span><p className="text-slate-600">{s(e.text)}</p>
            {canWrite && <Button size="sm" variant="outline" onClick={() => call.mutate({ path: `items/${id}/theme-links`, json: { author: who, kind: e.kind, id: e.id, ref: e.ref ?? "" } })}>Associer à ce thème</Button>}</li>
        ))}</ul>
      )}
      {call.error && <ErrorBox error={call.error} />}
    </details>
  );
}

export function QciDetail({ id, base, canWrite, who, go, onClose }: CP & { id: string; go: (id: string) => void; onClose: () => void }) {
  const q = useQ(base, `items/${id}`);
  const call = useQCall(base);
  const [note, setNote] = useState("");
  const [fuKind, setFuKind] = useState("doc_request");
  const [fuTitle, setFuTitle] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const a = obj(d.answer);
  const alerts = rows(a.source_alerts);
  const k = obj(d.knowledge);
  const act = (path: string, json: Record<string, unknown>) => call.mutate({ path: `items/${id}/${path}`, json: { author: who, ...json } }, { onSuccess: () => setNote("") });
  const hist = rows(a.history);
  const linked = obj(d.linked);
  return (
    <DockedPanel title={`Question ${s(d.code)}`} subtitle={<>{s(d.origin_label)} · version {s(d.version)}{d.transversal === true ? " · transversale" : ""}{strs(d.cycle_keys).length ? ` · ${strs(d.cycle_keys).map((c) => cyc(c)).join(", ")}` : ""}</>} onClose={onClose}>
    <div data-testid="qci-detail">
      <div className="flex gap-1"><Button size="sm" variant="outline" disabled={!d.previous_id} onClick={() => go(s(d.previous_id))}>← Précédente</Button><Button size="sm" variant="outline" disabled={!d.next_id} onClick={() => go(s(d.next_id))}>Suivante →</Button></div>
      <h3 className="mt-2 text-base font-semibold text-navy-900">{s(d.question)}</h3>
      {d.origin === "finpilot_proposal" && <p className="text-xs text-amber-800">Formulation proposée par FinPilot (non validée professionnellement, distincte des règles de l&apos;entité).</p>}
      {d.library_update_available === true && canWrite && <p className="text-xs text-navy-800">Une version plus récente de la bibliothèque existe (v{s(d.library_latest_version)}). <button type="button" className="underline" onClick={() => act("adopt-version", {})}>Adopter cette version</button> (la réponse devra être reconfirmée).</p>}
      {d.cycle_excluded_in_plan === true && <p className="text-xs text-amber-800">Le cycle de cette question est exclu de la planification.</p>}
      {d.scope_state === "excluded" && <p className="rounded border border-slate-300 bg-slate-50 p-1.5 text-xs">Question exclue : {s(d.scope_reason)} {canWrite && <button type="button" className="underline" onClick={() => act("scope", { state: "retained", justification: "Question rétablie par l'auditeur." })}>Rétablir</button>}</p>}
      <details className="mt-1 text-xs text-slate-600"><summary>Instructions, objectif de contrôle et preuves habituellement recherchées</summary>
        <p>{s(d.instructions)}</p>{d.objective_hint ? <p>Objectif de contrôle associé (proposé) : {s(d.objective_hint)}</p> : null}
        <p>Assertions : {strs(d.assertion_labels).join(", ") || "—"}</p><p>Preuves habituelles : {strs(d.typical_evidence).join(" ; ") || "—"}</p><p>Questions complémentaires proposées : {strs(d.suggested_followups).join(" ; ") || "—"}</p>
        <p className="text-slate-500">{s(d.states_note)}</p>
      </details>
      {alerts.length > 0 && (
        <div role="alert" className="mt-2 space-y-1 rounded border border-amber-400 bg-amber-50 p-2 text-sm text-amber-900" data-testid="answer-alerts">
          <strong>Réponse à revoir : une source a changé.</strong>
          {alerts.map((x, i) => <p key={i} className="text-xs"><SourceBadge state={x.state} label={x.state_label} /> {s(x.kind_label)} — {s(x.label)} : « {s(x.previous_text)} » → « {s(x.current_text, "supprimée")} »</p>)}
          {canWrite && (
            <div className="flex flex-wrap gap-2"><input className={`${fieldClass} !w-80`} placeholder="Justification de la reconfirmation (10 caractères au moins)" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Justification de la reconfirmation" />
              <Button size="sm" disabled={note.trim().length < 10} onClick={() => act("reconfirm", { justification: note })}>Reconfirmer la réponse</Button></div>
          )}
        </div>
      )}
      {a.question_changed === true && alerts.length === 0 && <p role="alert" className="mt-2 rounded border border-amber-400 bg-amber-50 p-2 text-xs text-amber-900">La question a changé depuis la réponse (v{s(a.item_version)} → v{s(d.version)}). {canWrite && <button type="button" className="underline" onClick={() => act("reconfirm", { justification: "Question relue : la réponse reste valable." })}>Reconfirmer</button>}</p>}
      <Untagged id={id} base={base} canWrite={canWrite} who={who} theme={s(d.theme_key, "")} />
      <div className="mt-3 grid gap-4">
        <AnswerForm key={`${id}-${s(a.answered_at, "none")}-${s(d.version)}`} d={d} base={base} who={who} canWrite={canWrite} k={k} />
        <div className="space-y-3">
          <section data-testid="linked-panel" className="text-xs">
            <h4 className="text-sm font-semibold">Risques et contrôles reliés</h4>
            {rows(linked.controls).map((c) => <p key={s(c.id)}>Contrôle : <strong><ProvLink kind="control" id={s(c.id)}>{s(c.title)}</ProvLink></strong> (v{s(c.version)}, {REVIEW[s(c.review_state, "")] ?? s(c.review_state)})</p>)}
            {rows(linked.risks).map((r) => <p key={s(r.id)}>Risque : <ProvLink kind="risk" id={s(r.id)}>{s(r.title)}</ProvLink></p>)}
            {rows(linked.objectives).map((o) => <p key={s(o.id)}>Objectif de contrôle : <ProvLink kind="objective" id={s(o.id)}>{s(o.title)}</ProvLink></p>)}
            {!rows(linked.controls).length && !rows(linked.risks).length && <p className="text-slate-500">Aucun lien (relier un contrôle ou un risque est facultatif).</p>}
            {rows(k.controls).length > 0 && <p className="mt-1 text-slate-600">Contrôles consolidés suggérés (même thème ou même cycle) : {rows(k.controls).map((c) => `${s(c.title)} [${s(c.why)}]`).join(" ; ")}</p>}
          </section>
          <section className="text-xs" data-testid="followups-panel">
            <h4 className="text-sm font-semibold">Investigations complémentaires</h4>
            <ul className="space-y-0.5">{rows(d.followups).map((f) => <li key={s(f.id)}><Badge>{s(f.kind_label)}</Badge> {s(f.title)} — {s(f.status)}</li>)}</ul>
            {canWrite && (
              <div className="mt-1 flex flex-wrap gap-1">
                <select className={`${fieldClass} !w-56`} value={fuKind} onChange={(e) => setFuKind(e.target.value)} aria-label="Type de demande">{Object.entries(KINDS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
                <input className={`${fieldClass} !w-64`} placeholder="Intitulé de la demande" value={fuTitle} onChange={(e) => setFuTitle(e.target.value)} aria-label="Intitulé de la demande" />
                <Button size="sm" variant="outline" disabled={fuTitle.trim().length < 5} onClick={() => call.mutate({ path: "followups", json: { author: who, item_id: id, kind: fuKind, title: fuTitle.trim() } }, { onSuccess: () => setFuTitle("") })}>Créer la demande</Button>
              </div>
            )}
            <p className="mt-1 text-slate-500">Demandes de préparation : aucun test ni examen n&apos;est réalisé à ce stade.</p>
          </section>
          <section className="text-xs" data-testid="review-panel">
            <h4 className="text-sm font-semibold">Revue de la réponse : {s(a.effective_review_label, "Brouillon")}</h4>
            {a.review_note ? <p>Note : {s(a.review_note)}</p> : null}
            {canWrite && a.id ? <div className="flex flex-wrap gap-1"><Button size="sm" variant="outline" onClick={() => act("review", { state: "in_review" })}>Mettre en revue</Button><Button size="sm" variant="outline" onClick={() => act("review", { state: "reviewed" })}>Marquer revue</Button><Button size="sm" variant="ghost" onClick={() => act("review", { state: "draft" })}>Brouillon</Button></div> : null}
          </section>
          <details className="text-xs text-slate-600" data-testid="history-panel"><summary>Historique de la réponse ({hist.length})</summary>
            <ul className="list-disc pl-5">{hist.map((h, i) => <li key={i}>{s(h.at).slice(0, 16)} · {s(h.by)} · {s(h.action)}{h.previous ? ` (avant : ${s(obj(h.previous).value)}${obj(h.previous).basis ? ` / ${s(obj(h.previous).basis)}` : ""})` : ""}{h.justification ? ` — ${s(h.justification)}` : ""}{h.note ? ` — ${s(h.note)}` : ""}</li>)}</ul>
          </details>
          {rows(d.text_history).length > 0 && <details className="text-xs text-slate-600"><summary>Formulations antérieures ({rows(d.text_history).length})</summary><ul className="list-disc pl-5">{rows(d.text_history).map((h, i) => <li key={i}>v{s(h.version)} : {s(h.question)}</li>)}</ul></details>}
        </div>
      </div>
      {call.error && <ErrorBox error={call.error} />}
    </div>
    </DockedPanel>
  );
}
