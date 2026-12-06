"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE } from "@/lib/api";
import { s } from "./common";
import { type CP, obj, rows, strs } from "./control-common";
import { ABSENCE, CELL_TONE, CHECK_TYPES, CONCLUSIONS, EXC_DECISIONS, METHOD_SEL, RESULT_VALUES, useL, useLCall } from "./control-lotc-common";

const area = "min-h-12 w-full rounded-md border border-slate-300 p-2 text-sm";
const TABS = [["plan", "Plan"], ["attributes", "Attributs"], ["sample", "Échantillon"], ["grid", "Feuille de test"], ["exceptions", "Exceptions"], ["summary", "Statistiques et couverture"], ["conclusion", "Conclusion et revue"]] as const;
type Tab = (typeof TABS)[number][0];
const RULES: Record<string, string> = { "": "Aucune (vérification manuelle)", presence: "Présence d'un champ", equals: "Égalité de deux champs", amount_match: "Concordance de montants (Decimal)", date_order: "Ordre chronologique de deux dates" };

export function TestWorkspace({ id, base, canWrite, who, onClose }: CP & { id: string; onClose: () => void }) {
  const q = useL(base, `tests/${id}`);
  const [tab, setTab] = useState<Tab>("grid");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const t = obj(q.data);
  const frozen = ["submitted", "reviewed", "concluded"].includes(s(t.work_state));
  const w = canWrite && !frozen;
  const st = obj(t.stale);
  return (
    <Card data-testid="test-workspace">
      <div className="flex flex-wrap items-center gap-2">
        <CardTitle>{s(t.title)}</CardTitle><Badge tone="info">Test du contrôle interne</Badge><Badge>{s(t.work_state_label)}</Badge><Badge tone={t.conclusion === "not_concluded" ? "neutral" : t.conclusion === "deficient" ? "bad" : t.conclusion === "effective" ? "ok" : "warn"}>{s(t.conclusion_label)}</Badge>
        {t.incomplete === true && <Badge tone="warn">Test incomplet</Badge>}
        <Button size="sm" variant="ghost" className="ml-auto" onClick={onClose}>Fermer</Button>
      </div>
      <p className="text-xs text-slate-600">Contrôle : {s(t.control_title)} · version testée v{s(t.control_version)} (courante v{s(t.current_control_version)}) · procédure du programme : {s(obj(t.procedure).status)} · préparé : {s(obj(t.procedure).prepared_by)} · revu : {s(obj(t.procedure).reviewed_by)}</p>
      {st.stale === true && <div role="alert" className="mt-1 rounded border border-amber-400 bg-amber-50 p-1.5 text-xs text-amber-900" data-testid="test-stale">{strs(st.reasons).join(" ")}</div>}
      {frozen && <p className="mt-1 text-xs text-slate-600">Feuille figée (soumise à revue, revue ou conclue) : demandez une correction pour la modifier.</p>}
      <nav className="mt-2 flex flex-wrap gap-1" aria-label="Sections du test">{TABS.map(([k, l]) => <Button key={k} size="sm" variant={tab === k ? "primary" : "outline"} onClick={() => setTab(k)}>{l}</Button>)}</nav>
      <div className="mt-2">
        {tab === "plan" && <Plan t={t} base={base} canWrite={w} who={who} />}
        {tab === "attributes" && <Attributes t={t} base={base} canWrite={w} who={who} />}
        {tab === "sample" && <Sample t={t} base={base} canWrite={w} who={who} />}
        {tab === "grid" && <Grid id={id} base={base} canWrite={w} who={who} />}
        {tab === "exceptions" && <Exceptions t={t} base={base} canWrite={w} who={who} />}
        {tab === "summary" && <Summary t={t} base={base} canWrite={w} who={who} />}
        {tab === "conclusion" && <Conclusion t={t} base={base} canWrite={canWrite} who={who} />}
      </div>
    </Card>
  );
}

function Plan({ t, base, canWrite, who }: { t: Record<string, unknown>; base: string; canWrite: boolean; who: string }) {
  const pops = rows(useL(base, "populations").data);
  const call = useLCall(base);
  const sp = obj(t.size_params);
  const [f, setF] = useState({ title: s(t.title, ""), objective: s(t.objective, ""), scope: s(t.scope, ""), owner: s(t.owner, ""), population_id: s(t.population_id, ""), mj: s(t.method_justification, ""), sj: s(t.size_justification, ""), ec: s(t.exception_criteria, ""), limits: s(t.limits, ""), due: s(t.due_date, ""), tol: s(sp.tolerable_rate, ""), exp: s(sp.expected_rate, ""), ass: s(sp.assurance_level, ""), decision: s(t.decision), note: s(t.decision_note, ""), from: s(t.period_from, ""), to: s(t.period_to, "") });
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const save = () => call.mutate({ path: `tests/${s(t.id)}`, method: "PATCH", json: { author: who, title: f.title, objective: f.objective || null, scope: f.scope || null, owner: f.owner || null, population_id: f.population_id || null, method_justification: f.mj || null, size_justification: f.sj || null, exception_criteria: f.ec || null, limits: f.limits || null, due_date: f.due || null, period_from: f.from || null, period_to: f.to || null, decision: f.decision, decision_note: f.note || null, size_params: { ...(f.tol ? { tolerable_rate: f.tol } : {}), ...(f.exp ? { expected_rate: f.exp } : {}), ...(f.ass ? { assurance_level: f.ass } : {}) }, reason: "Modification du plan de test" } });
  const d = (k: string, label: string, ph = label) => <input className={fieldClass} disabled={!canWrite} placeholder={ph} aria-label={label} value={(f as Record<string, string>)[k]} onChange={(e) => set(k, e.target.value)} />;
  return (
    <div className="space-y-2" data-testid="plan-tab">
      <div className="grid gap-2 md:grid-cols-3">{d("title", "Intitulé du test")}{d("owner", "Responsable du test")}{d("due", "Échéance (AAAA-MM-JJ)")}{d("from", "Début de période")}{d("to", "Fin de période")}
        <select className={fieldClass} disabled={!canWrite} value={f.population_id} onChange={(e) => set("population_id", e.target.value)} aria-label="Population du test"><option value="">Population…</option>{pops.map((p) => <option key={s(p.id)} value={s(p.id)}>{s(p.title)}</option>)}</select></div>
      <textarea className={area} disabled={!canWrite} placeholder="Objectif du test" value={f.objective} onChange={(e) => set("objective", e.target.value)} aria-label="Objectif du test" />
      <textarea className={area} disabled={!canWrite} placeholder="Justification de la méthode (choisie par l'auditeur)" value={f.mj} onChange={(e) => set("mj", e.target.value)} aria-label="Justification de la méthode" />
      <textarea className={area} disabled={!canWrite} placeholder="Justification de la taille de l'échantillon (aucune table normative)" value={f.sj} onChange={(e) => set("sj", e.target.value)} aria-label="Justification de la taille" />
      <div className="grid gap-2 md:grid-cols-3">{d("tol", "Taux d'écart tolérable (%, si choisi)")}{d("exp", "Taux d'écart attendu (%, si choisi)")}{d("ass", "Niveau d'assurance recherché (%, si pertinent)")}</div>
      <textarea className={area} disabled={!canWrite} placeholder="Critères d'exception" value={f.ec} onChange={(e) => set("ec", e.target.value)} aria-label="Critères d'exception" />
      <textarea className={area} disabled={!canWrite} placeholder="Limites" value={f.limits} onChange={(e) => set("limits", e.target.value)} aria-label="Limites du test" />
      <div className="flex flex-wrap gap-2"><select className={`${fieldClass} !w-72`} disabled={!canWrite} value={f.decision} onChange={(e) => set("decision", e.target.value)} aria-label="Décision sur le test"><option value="retained">Retenu pour test</option><option value="postponed">Test reporté</option><option value="dropped">Test écarté (justifié)</option><option value="info_needed">Informations complémentaires demandées</option><option value="other_approach">Autre démarche choisie</option></select>
        <input className={`${fieldClass} !w-80`} disabled={!canWrite} placeholder="Note de décision" value={f.note} onChange={(e) => set("note", e.target.value)} aria-label="Note de décision" />{canWrite && <Button size="sm" onClick={save}>Enregistrer le plan</Button>}</div>
      <p className="text-xs text-slate-500">Un test peut couvrir plusieurs cycles (contrôle partagé) à condition que la réutilisation soit explicite et justifiée.</p>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Attributes({ t, base, canWrite, who }: { t: Record<string, unknown>; base: string; canWrite: boolean; who: string }) {
  const call = useLCall(base);
  const [f, setF] = useState({ key: "", label: "", criterion: "", check_type: "presence", rule: "presence", a: "", b: "", tol: "0" });
  const attrs = rows(t.attributes);
  const rule = () => (f.rule === "presence" ? { type: "presence", field: f.a } : f.rule === "equals" ? { type: "equals", left: f.a, right: f.b } : f.rule === "amount_match" ? { type: "amount_match", left: f.a, right: f.b, tolerance: f.tol } : f.rule === "date_order" ? { type: "date_order", earlier: f.a, later: f.b } : undefined);
  return (
    <div className="space-y-2" data-testid="attributes-tab">
      <table className="w-full text-xs" aria-label="Attributs du test"><thead className="text-left text-slate-600"><tr><th>Clé</th><th>Intitulé</th><th>Critère attendu</th><th>Type</th><th>Règle déterministe</th><th>v</th></tr></thead>
        <tbody>{attrs.map((a) => <tr key={s(a.id)} className="border-t"><td>{s(a.key)}</td><td>{s(a.label)}</td><td>{s(a.criterion)}</td><td>{s(a.check_type_label)}</td><td>{Object.keys(obj(a.rule)).length ? JSON.stringify(a.rule) : "manuelle"}</td><td>{s(a.version)}</td></tr>)}</tbody></table>
      {canWrite && (
        <div className="grid gap-2 md:grid-cols-4">
          <input className={fieldClass} placeholder="Clé (A1)" value={f.key} onChange={(e) => setF({ ...f, key: e.target.value })} aria-label="Clé de l'attribut" />
          <input className={fieldClass} placeholder="Intitulé" value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} aria-label="Intitulé de l'attribut" />
          <input className={fieldClass} placeholder="Critère attendu" value={f.criterion} onChange={(e) => setF({ ...f, criterion: e.target.value })} aria-label="Critère attendu" />
          <select className={fieldClass} value={f.check_type} onChange={(e) => setF({ ...f, check_type: e.target.value })} aria-label="Type de vérification">{Object.entries(CHECK_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select className={fieldClass} value={f.rule} onChange={(e) => setF({ ...f, rule: e.target.value })} aria-label="Règle déterministe">{Object.entries(RULES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          {f.rule && <input className={fieldClass} placeholder="Champ (1)" value={f.a} onChange={(e) => setF({ ...f, a: e.target.value })} aria-label="Champ 1 de la règle" />}
          {["equals", "amount_match", "date_order"].includes(f.rule) && <input className={fieldClass} placeholder="Champ (2)" value={f.b} onChange={(e) => setF({ ...f, b: e.target.value })} aria-label="Champ 2 de la règle" />}
          <Button size="sm" disabled={f.label.trim().length < 3 || f.criterion.trim().length < 3} onClick={() => call.mutate({ path: `tests/${s(t.id)}/attributes`, json: { author: who, key: f.key || undefined, label: f.label, criterion: f.criterion, check_type: f.check_type, rule: rule() } }, { onSuccess: () => setF({ ...f, key: "", label: "", criterion: "" }) })}>Ajouter l&apos;attribut</Button>
        </div>
      )}
      <p className="text-xs text-slate-500">Une règle déterministe lit les données de la population ; une donnée absente donne « non testé » (jamais une exception) et le résultat doit être confirmé ou contesté par l&apos;auditeur.</p>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Sample({ t, base, canWrite, who }: { t: Record<string, unknown>; base: string; canWrite: boolean; who: string }) {
  const call = useLCall(base);
  const [m, setM] = useState("random");
  const [p, setP] = useState({ size: "", seed: "", interval: "", start: "1", field: "amount", op: "gte", value: "", refs: "", reason: "", why: "", add: "", rep: "" });
  const sd = obj(t.sample_detail);
  const params = () => (m === "random" ? { size: Number(p.size), seed: p.seed } : m === "systematic" ? { interval: Number(p.interval), start: Number(p.start) } : m === "targeted" ? { criteria: [{ field: p.field, op: p.op, value: p.value }] } : m === "manual" ? { refs: p.refs.split(/[;,\n]/).map((x) => x.trim()).filter(Boolean), reason: p.reason } : {});
  const draw = () => call.mutate({ path: `tests/${s(t.id)}/sample`, json: { author: who, method: m, params: params(), reason: p.why || undefined } });
  const mod = (op: string, ref: string, rep?: string) => call.mutate({ path: `tests/${s(t.id)}/sample/modify`, json: { author: who, op, ref, replacement_ref: rep, reason: p.why } });
  const items = rows(sd.items);
  return (
    <div className="space-y-2" data-testid="sample-tab">
      <p className="text-xs text-slate-600">Population : {s(t.population_title, "non rattachée")} · la méthode et la taille sont choisies et justifiées par l&apos;auditeur (aucune table normative). Une sélection ciblée ou manuelle n&apos;est pas représentative.</p>
      {canWrite && (
        <div className="space-y-1 rounded border border-slate-200 p-2">
          <div className="flex flex-wrap gap-2">
            <select className={`${fieldClass} !w-64`} value={m} onChange={(e) => setM(e.target.value)} aria-label="Méthode de sélection">{Object.entries(METHOD_SEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            {m === "random" && <><input className={`${fieldClass} !w-32`} placeholder="Taille" value={p.size} onChange={(e) => setP({ ...p, size: e.target.value })} aria-label="Taille de l'échantillon" /><input className={`${fieldClass} !w-44`} placeholder="Graine (conservée)" value={p.seed} onChange={(e) => setP({ ...p, seed: e.target.value })} aria-label="Graine du tirage" /></>}
            {m === "systematic" && <><input className={`${fieldClass} !w-32`} placeholder="Intervalle" value={p.interval} onChange={(e) => setP({ ...p, interval: e.target.value })} aria-label="Intervalle" /><input className={`${fieldClass} !w-32`} placeholder="Départ" value={p.start} onChange={(e) => setP({ ...p, start: e.target.value })} aria-label="Point de départ" /></>}
            {m === "targeted" && <><input className={`${fieldClass} !w-32`} placeholder="Champ" value={p.field} onChange={(e) => setP({ ...p, field: e.target.value })} aria-label="Champ du critère" /><select className={`${fieldClass} !w-24`} value={p.op} onChange={(e) => setP({ ...p, op: e.target.value })} aria-label="Opérateur"><option value="gte">≥</option><option value="lte">≤</option><option value="eq">=</option><option value="contains">contient</option></select><input className={`${fieldClass} !w-40`} placeholder="Valeur" value={p.value} onChange={(e) => setP({ ...p, value: e.target.value })} aria-label="Valeur du critère" /></>}
            {m === "manual" && <><input className={`${fieldClass} !w-64`} placeholder="Références (séparées par ;)" value={p.refs} onChange={(e) => setP({ ...p, refs: e.target.value })} aria-label="Références sélectionnées" /><input className={`${fieldClass} !w-72`} placeholder="Motivation de la démarche" value={p.reason} onChange={(e) => setP({ ...p, reason: e.target.value })} aria-label="Motivation de la sélection" /></>}
            <Button size="sm" onClick={draw}>Arrêter l&apos;échantillon</Button>
          </div>
          <input className={`${fieldClass} !w-[32rem]`} placeholder="Décision documentée (remplacement, ajout, non testable — 10 caractères au moins)" value={p.why} onChange={(e) => setP({ ...p, why: e.target.value })} aria-label="Décision documentée" />
        </div>
      )}
      {call.error && <ErrorBox error={call.error} />}
      {sd.id ? (
        <div data-testid="sample-detail">
          <p className="text-xs"><Badge tone={sd.kind === "probabilistic" ? "ok" : "warn"}>{s(sd.kind_label)}</Badge> {s(sd.method_label)} · graine {s(sd.seed, "—")} · population v{s(sd.population_version)} ({s(sd.population_count)} éléments) · {s(sd.representativeness)}</p>
          {sd.population_changed === true && <p role="alert" className="text-xs text-amber-900">La population a été modifiée depuis l&apos;échantillonnage.</p>}
          <p className="text-xs text-slate-500">{s(sd.limits)}</p>
          <table className="mt-1 w-full text-xs" aria-label="Éléments de l'échantillon"><thead className="text-left text-slate-600"><tr><th>Ordre</th><th>Référence</th><th>Statut</th><th>Motif</th><th /></tr></thead>
            <tbody>{items.map((i) => <tr key={`${s(i.ref)}-${s(i.order)}`} className="border-t"><td>{s(i.order)}</td><td>{s(i.ref)}</td><td>{s(i.status)}</td><td>{s(i.reason, "")}</td>
              <td>{canWrite && i.status !== "replaced" && i.status !== "untestable" && <button type="button" className="underline" onClick={() => mod("untestable", s(i.ref))}>Non testable</button>}</td></tr>)}</tbody></table>
          {canWrite && <div className="mt-1 flex gap-2"><input className={`${fieldClass} !w-40`} placeholder="Référence à ajouter" value={p.add} onChange={(e) => setP({ ...p, add: e.target.value })} aria-label="Référence à ajouter" /><Button size="sm" variant="outline" disabled={!p.add} onClick={() => mod("add", p.add)}>Ajouter (décision documentée)</Button></div>}
          <details className="mt-1 text-xs text-slate-600"><summary>Historique de l&apos;échantillon ({rows(sd.history).length})</summary><ul className="list-disc pl-5">{rows(sd.history).map((h, i) => <li key={i}>{s(h.at).slice(0, 16)} · {s(h.by)} · {s(h.action)}{h.reason ? ` — ${s(h.reason)}` : ""}</li>)}</ul></details>
        </div>
      ) : <p className="text-xs text-slate-500">Aucun échantillon arrêté.</p>}
    </div>
  );
}

function Grid({ id, base, canWrite, who }: { id: string; base: string; canWrite: boolean; who: string }) {
  const [q, setQ] = useState("");
  const [show, setShow] = useState("");
  const g = useL(base, `tests/${id}/grid`, { q, show });
  const call = useLCall(base);
  const [cell, setCell] = useState<{ ref: string; seq: number; attr: string } | null>(null);
  const [f, setF] = useState({ value: "exception", absence: "absent", observed: "", expected: "", explanation: "", doc: "", ev: "" });
  if (g.isLoading) return <Loading />;
  if (g.error) return <ErrorBox error={g.error} />;
  const d = obj(g.data);
  const attrs = rows(d.attributes);
  const body = rows(d.rows);
  const send = (ref: string, seq: number, attr: string, extra: Record<string, unknown>) => call.mutate({ path: `tests/${id}/results`, method: "PUT", json: { author: who, item_ref: ref, item_seq: seq, attribute_id: attr, ...extra } }, { onSuccess: () => setCell(null) });
  const onSelect = (ref: string, seq: number, attr: string, v: string) => {
    if (v === "conforms" || v === "not_tested") send(ref, seq, attr, { value: v });
    else { setCell({ ref, seq, attr }); setF({ ...f, value: v, absence: v === "cannot_test" ? "not_provided" : v === "exception" ? "absent" : "" }); }
  };
  const cur = cell ? obj(obj(body.find((r) => r.ref === cell.ref && r.seq === cell.seq)?.cells)[cell.attr]) : {};
  return (
    <div className="space-y-2" data-testid="grid-tab">
      <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filtres de la feuille">
        <input className={`${fieldClass} !w-52`} placeholder="Rechercher…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Recherche dans la feuille" />
        <select className={`${fieldClass} !w-52`} value={show} onChange={(e) => setShow(e.target.value)} aria-label="Filtre de la feuille"><option value="">Tous les éléments</option><option value="exceptions">Avec exception</option><option value="untested">Non testés</option><option value="cannot_test">Impossibles à tester</option></select>
        {canWrite && <Button size="sm" variant="outline" onClick={() => call.mutate({ path: `tests/${id}/auto`, json: { author: who } })}>Appliquer les règles déterministes</Button>}
        <a className="text-xs underline" href={`${API_BASE}${base}/control/lotc/export.xlsx?doc=sheet&test_id=${id}`}>Export Excel</a><a className="text-xs underline" href={`${API_BASE}${base}/control/lotc/export.pdf?doc=sheet&test_id=${id}`} target="_blank" rel="noreferrer">Export PDF</a>
      </div>
      {obj(d.stats).auto_pending ? <p className="text-xs text-amber-900">{s(obj(d.stats).auto_pending)} résultat(s) calculé(s) à confirmer ou contester.</p> : null}
      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="w-full text-xs" aria-label="Feuille de test">
          <thead className="bg-slate-50 text-left text-slate-600"><tr><th className="p-1.5">Élément</th><th className="p-1.5">Date</th><th className="p-1.5">Montant</th>{attrs.map((a) => <th key={s(a.id)} className="p-1.5" title={s(a.criterion)}>{s(a.key)} · {s(a.label)}</th>)}<th className="p-1.5">Statut</th></tr></thead>
          <tbody>
            {body.map((r) => (
              <tr key={`${s(r.ref)}-${s(r.seq)}`} className={`border-t ${r.has_exception === true ? "bg-red-50" : ""} ${r.status === "replaced" ? "line-through text-slate-400" : ""}`} data-testid="grid-row">
                <td className="p-1.5 font-medium">{s(r.ref)}</td><td className="p-1.5">{s(r.date, "")}</td><td className="p-1.5">{s(r.amount, "")}</td>
                {attrs.map((a) => {
                  const c = obj(obj(r.cells)[s(a.id)]);
                  const v = s(c.value, "not_tested");
                  return (
                    <td key={s(a.id)} className={`p-1 ${CELL_TONE[v] ?? ""}`}>
                      <select className="w-full rounded border border-slate-300 bg-white px-1 py-0.5" disabled={!canWrite || r.status === "replaced" || c.auto_state === "computed"} value={v} aria-label={`${s(r.ref)} ${s(a.key)}`} onChange={(e) => onSelect(s(r.ref), Number(r.seq), s(a.id), e.target.value)}>
                        {Object.entries(RESULT_VALUES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                      </select>
                      {c.auto_state === "computed" && canWrite && <span className="block text-[10px] text-amber-800">calculé — <button type="button" className="underline" onClick={() => call.mutate({ path: `results/${s(c.id)}/confirm`, json: { author: who } })}>confirmer</button> · <button type="button" className="underline" onClick={() => { setCell({ ref: s(r.ref), seq: Number(r.seq), attr: s(a.id) }); setF({ ...f, value: "conforms", absence: "", observed: "", explanation: "" }); }}>contester</button></span>}
                      {c.auto_state === "undetermined" && <span className="block text-[10px] text-slate-500" title={s(obj(c.auto).undetermined_reason)}>règle indéterminée</span>}
                    </td>
                  );
                })}
                <td className="p-1.5">{s(r.status)}{r.cannot_test === true ? " · impossible à tester" : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {cell && (
        <Card data-testid="cell-editor">
          <CardTitle>Résultat {cell.ref} — {s(obj(attrs.find((a) => a.id === cell.attr)).label)}</CardTitle>
          <div className="grid gap-2 md:grid-cols-3">
            <select className={fieldClass} value={f.value} onChange={(e) => setF({ ...f, value: e.target.value })} aria-label="Résultat">{Object.entries(RESULT_VALUES).filter(([k]) => k !== "not_tested").map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
            <select className={fieldClass} value={f.absence} onChange={(e) => setF({ ...f, absence: e.target.value })} aria-label="Nature de l'absence">{Object.entries(ABSENCE).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
            <input className={fieldClass} placeholder="Document et version" value={f.doc} onChange={(e) => setF({ ...f, doc: e.target.value })} aria-label="Document et version" />
          </div>
          <input className={`${fieldClass} mt-1`} placeholder="Valeur attendue" value={f.expected} onChange={(e) => setF({ ...f, expected: e.target.value })} aria-label="Valeur attendue" />
          <input className={`${fieldClass} mt-1`} placeholder="Valeur ou situation constatée" value={f.observed} onChange={(e) => setF({ ...f, observed: e.target.value })} aria-label="Situation constatée" />
          <textarea className={`${area} mt-1`} placeholder="Explication (obligatoire : non applicable, impossible à tester ; contestation d'un résultat calculé : 10 caractères)" value={f.explanation} onChange={(e) => setF({ ...f, explanation: e.target.value })} aria-label="Explication" />
          <p className="text-xs text-slate-500">Une information absente de la population n&apos;est pas une exception ; un document non communiqué ou inaccessible n&apos;est pas une exception (« impossible à tester »).</p>
          <div className="mt-1 flex gap-2">
            {cur.auto_state === "computed"
              ? <Button size="sm" onClick={() => call.mutate({ path: `results/${s(cur.id)}/contest`, json: { author: who, value: f.value, note: f.explanation } }, { onSuccess: () => setCell(null) })}>Contester le calcul</Button>
              : <Button size="sm" onClick={() => send(cell.ref, cell.seq, cell.attr, { value: f.value, absence_kind: f.absence || null, expected_value: f.expected || null, observed_value: f.observed || null, explanation: f.explanation || null, document_ref: f.doc || null })}>Enregistrer le résultat</Button>}
            <Button size="sm" variant="ghost" onClick={() => setCell(null)}>Annuler</Button>
          </div>
        </Card>
      )}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Exceptions({ t, base, canWrite, who }: { t: Record<string, unknown>; base: string; canWrite: boolean; who: string }) {
  const call = useLCall(base);
  const [f, setF] = useState<Record<string, { decision: string; explanation: string; note: string }>>({});
  const list = rows(t.exceptions);
  if (!list.length) return <p className="text-sm text-slate-600" data-testid="exceptions-tab">Aucune exception enregistrée. Une exception n&apos;est pas automatiquement une faiblesse du contrôle interne.</p>;
  return (
    <div className="space-y-2" data-testid="exceptions-tab">
      {list.map((x) => {
        const id = s(x.id);
        const v = f[id] ?? { decision: s(x.decision), explanation: s(x.explanation, ""), note: s(x.decision_note, "") };
        const set = (k: string, val: string) => setF({ ...f, [id]: { ...v, [k]: val } });
        return (
          <Card key={id} data-testid="exception-card">
            <div className="flex flex-wrap items-center gap-2"><Badge tone={x.decision === "open" ? "bad" : "info"}>{s(x.decision_label)}</Badge><span className="text-sm font-medium">{s(x.item_ref)}</span>{x.result_changed_since === true && <Badge tone="warn">Résultat modifié depuis (brut conservé)</Badge>}</div>
            <p className="text-xs">Attendu : {s(x.expected_value)} · Constaté : {s(x.observed_value)}</p>
            <p className="text-xs text-slate-500">Résultat brut conservé : {s(obj(x.raw).value)} le {s(obj(x.raw).recorded_at).slice(0, 10)}</p>
            {canWrite && (
              <div className="mt-1 grid gap-1 md:grid-cols-2">
                <select className={fieldClass} value={v.decision} onChange={(e) => set("decision", e.target.value)} aria-label={`Décision ${s(x.item_ref)}`}>{Object.entries(EXC_DECISIONS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
                <input className={fieldClass} placeholder="Explication reçue" value={v.explanation} onChange={(e) => set("explanation", e.target.value)} aria-label={`Explication ${s(x.item_ref)}`} />
                <input className={`${fieldClass} md:col-span-2`} placeholder="Justification de la décision (10 caractères au moins)" value={v.note} onChange={(e) => set("note", e.target.value)} aria-label={`Justification ${s(x.item_ref)}`} />
                <Button size="sm" onClick={() => call.mutate({ path: `exceptions/${id}`, method: "PATCH", json: { author: who, decision: v.decision, explanation: v.explanation || null, decision_note: v.note || null } })}>Enregistrer la décision</Button>
              </div>
            )}
          </Card>
        );
      })}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Summary({ t, base, canWrite, who }: { t: Record<string, unknown>; base: string; canWrite: boolean; who: string }) {
  const call = useLCall(base);
  const st = obj(t.statistics);
  const cov = obj(t.coverage);
  const rates = obj(st.rates);
  const [txt, setTxt] = useState(rows(t.coverage_intervals ?? cov.intervals).map((i) => `${s(i.from)}..${s(i.to)}`).join("\n"));
  const per = Object.values(obj(st.per_attribute)).map(obj);
  const item = obj(rates.items_with_exception_rate);
  const comp = obj(rates.completeness_rate);
  const save = () => call.mutate({ path: `tests/${s(t.id)}/coverage`, method: "PUT", json: { author: who, intervals: txt.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => ({ from: l.split("..")[0], to: l.split("..")[1] })) } });
  return (
    <div className="space-y-3" data-testid="summary-tab">
      <Card><CardTitle>Statistiques descriptives (dénominateurs affichés)</CardTitle>
        <p className="text-xs">Population {s(st.population_size)} · sélectionnés {s(st.selected)} · examinés {s(st.examined)} · entièrement testés {s(st.fully_tested)} · partiellement {s(st.partially_tested)} · non testables {s(st.not_testable_items)} · éléments avec exception {s(st.items_with_exception)} · exceptions d&apos;attributs {s(st.exception_results)} · non applicables {s(st.na_results)} · non conclus {s(st.unconcluded_results)}</p>
        <table className="mt-1 w-full text-xs" aria-label="Taux par attribut"><thead className="text-left text-slate-600"><tr><th>Attribut</th><th>Exceptions</th><th>Testés (dénominateur)</th><th>Taux d&apos;exception</th><th>Impossibles à tester</th></tr></thead>
          <tbody>{per.map((a) => <tr key={s(a.key)} className="border-t"><td>{s(a.label)}</td><td>{s(a.exceptions)}</td><td>{s(a.denominator)}</td><td>{s(a.exception_rate, "—")} %</td><td>{s(a.cannot_test)}</td></tr>)}</tbody></table>
        <p className="mt-1 text-xs">Éléments avec exception : {s(item.numerator)} / {s(item.denominator)} = {s(item.rate, "—")} % ({s(item.basis)}) · Complétude des travaux : {s(comp.numerator)} / {s(comp.denominator)} = {s(comp.rate, "—")} %</p>
        <p className="text-xs text-slate-500">{s(st.note)}</p></Card>
      <Card data-testid="coverage-card"><CardTitle>Couverture temporelle</CardTitle>
        <p className="text-xs">Période visée : {s(obj(cov.target_period).from)} → {s(obj(cov.target_period).to)} · couverts : {s(cov.covered_days)} / {s(cov.target_days)} jour(s)</p>
        <p className="text-xs">Intervalles couverts : {rows(cov.covered).map((i) => `${s(i.from)} → ${s(i.to)}`).join(" ; ") || "aucun"} · non couverts : {rows(cov.uncovered).map((i) => `${s(i.from)} → ${s(i.to)}`).join(" ; ") || "aucun"}</p>
        {rows(cov.outside_exercise).length > 0 && <p className="text-xs text-amber-900">Hors exercice : {rows(cov.outside_exercise).map((i) => `${s(i.from)} → ${s(i.to)}`).join(" ; ")}</p>}
        <p className="text-xs">Versions du contrôle : {rows(cov.control_versions).map((v) => `v${s(v.version)} (${s(v.from)} → ${s(v.to, "en cours")})`).join(" ; ")}</p>
        {canWrite && <><textarea className={`${area} font-mono`} value={txt} onChange={(e) => setTxt(e.target.value)} placeholder={"AAAA-MM-JJ..AAAA-MM-JJ (un intervalle par ligne)"} aria-label="Intervalles couverts" /><Button size="sm" onClick={save}>Enregistrer la couverture</Button></>}
        <p className="text-xs text-slate-500">{s(cov.note)}</p>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
    </div>
  );
}

function Conclusion({ t, base, canWrite, who }: { t: Record<string, unknown>; base: string; canWrite: boolean; who: string }) {
  const call = useLCall(base);
  const c = obj(t.conclusion_text);
  const [f, setF] = useState({ conclusion: s(t.conclusion, "not_concluded"), justification: s(c.justification, ""), limits: s(c.limits, ""), followup: s(c.followup, ""), note: "" });
  const id = s(t.id);
  const state = s(t.work_state);
  const rv = obj(t.review);
  const post = (path: string, json: Record<string, unknown>) => call.mutate({ path: `tests/${id}/${path}`, json: { author: who, ...json } });
  return (
    <div className="space-y-2" data-testid="conclusion-tab">
      <p className="text-xs text-slate-600">La conclusion est celle de l&apos;auditeur : aucun taux maximal d&apos;exception n&apos;est fixé et aucune conclusion positive n&apos;est possible sans résultats testés, éléments probants, période couverte et justification. La revue est indépendante du résultat professionnel.</p>
      <div className="grid gap-2 md:grid-cols-2">
        <select className={fieldClass} disabled={!canWrite} value={f.conclusion} onChange={(e) => setF({ ...f, conclusion: e.target.value })} aria-label="Conclusion du test">{Object.entries(CONCLUSIONS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <input className={fieldClass} disabled={!canWrite} placeholder="Travaux complémentaires éventuels" value={f.followup} onChange={(e) => setF({ ...f, followup: e.target.value })} aria-label="Travaux complémentaires" />
      </div>
      <textarea className={area} disabled={!canWrite} placeholder="Justification de la conclusion (20 caractères au moins pour une conclusion positive ou négative)" value={f.justification} onChange={(e) => setF({ ...f, justification: e.target.value })} aria-label="Justification de la conclusion" />
      <textarea className={area} disabled={!canWrite} placeholder="Limites (éléments non testables, périodes non couvertes…)" value={f.limits} onChange={(e) => setF({ ...f, limits: e.target.value })} aria-label="Limites de la conclusion" />
      <div className="flex flex-wrap items-center gap-2">
        {canWrite && <Button size="sm" onClick={() => post("conclude", { conclusion: f.conclusion, justification: f.justification, limits: f.limits || undefined, followup: f.followup || undefined })}>Enregistrer la conclusion</Button>}
        {canWrite && ["planned", "preparing", "running", "executed", "to_fix"].includes(state) && <Button size="sm" variant="outline" onClick={() => post("submit", {})}>Soumettre à revue</Button>}
        {canWrite && state === "reviewed" && <Button size="sm" variant="outline" onClick={() => post("finalize", {})}>Finaliser (conclu)</Button>}
      </div>
      {state === "submitted" && canWrite && (
        <div className="flex flex-wrap gap-2 rounded border border-slate-200 p-2" data-testid="review-box">
          <input className={`${fieldClass} !w-80`} placeholder="Note de revue ou motif de correction" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} aria-label="Note de revue" />
          <Button size="sm" onClick={() => call.mutate({ path: `tests/${id}/review`, json: { author: who, decision: "approve", note: f.note || undefined } })}>Approuver (visa du réviseur)</Button>
          <Button size="sm" variant="outline" disabled={f.note.trim().length < 5} onClick={() => call.mutate({ path: `tests/${id}/review`, json: { author: who, decision: "correct", note: f.note } })}>Demander une correction</Button>
          <p className="w-full text-xs text-slate-500">Le réviseur doit être une autre personne que le préparateur (identités déclaratives, sans authentification).</p>
        </div>
      )}
      {rv.state ? <p className="text-xs">Revue : {s(rv.state)} {rv.reviewer ? `par ${s(rv.reviewer)}` : ""} {rv.note ? `— ${s(rv.note)}` : ""}</p> : null}
      {strs(t.workpaper_ids).length > 0 && <p className="text-xs text-slate-600">Instantané(s) figé(s) : {strs(t.workpaper_ids).length}</p>}
      <p className="text-xs">Exports : {["summary", "conclusion", "sample", "exceptions"].map((d) => <span key={d} className="mr-2"><a className="underline" href={`${API_BASE}${base}/control/lotc/export.pdf?doc=${d}&test_id=${id}`} target="_blank" rel="noreferrer">{d} (PDF)</a> <a className="underline" href={`${API_BASE}${base}/control/lotc/export.xlsx?doc=${d}&test_id=${id}`}>(Excel)</a></span>)}</p>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}
