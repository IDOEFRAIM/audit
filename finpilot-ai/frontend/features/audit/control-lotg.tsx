"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { loose, s } from "./common";
import { type CP, cyc, obj, rows, strs } from "./control-common";
import { FormRow, Know, Panel, Pill, Stat, SubTabs } from "@/components/ds";

/**
 * Étape III, LOT G — validation par cycle, réserves, appréciation globale, clôture technique de l'étape III et historique des preuves.
 * La validation d'un cycle ne signifie pas que les contrôles sont efficaces ; aucun score global ; aucune opinion d'audit.
 */
const looseAny = z.unknown();

export function useG(base: string, path: string) {
  return useQuery({ queryKey: ["ic", base, "lotg", path], queryFn: () => api(`${base}/control/lotg/${path}`, looseAny) });
}

export function useGCall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; method?: string; json?: unknown }) => api(`${base}/control/lotg/${a.path}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ic", base] }),
  });
}

const VSTATE: Record<string, string> = { draft: "En préparation", in_review: "Soumis à revue", to_fix: "À corriger", validated: "Validé", reopened: "Réouvert", to_review: "À revoir après modification" };
const TABS = [["dashboard", "Tableau de bord"], ["cycles", "Validation des cycles"], ["closure", "Clôture de l'étape III"], ["evidence", "Preuves : alertes et historique"]] as const;

function Note({ children }: { children: React.ReactNode }) {
  return <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">{children}</p>;
}

function Dashboard({ base }: { base: string }) {
  const q = useG(base, "dashboard");
  const rs = useG(base, "reserves");
  const dl = useG(base, "deliverables");
  const al = useG(base, "evidence-alerts");
  if (q.isLoading || rs.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const cy = obj(d.cycles);
  const un = obj(d.unfinished_work);
  const r = obj(rs.data);
  const states = Object.entries(obj(cy.states));
  const n = (st: string) => states.filter(([, v]) => s(v) === st).length;
  const blockers = rows(r.integrity_blockers);
  const pending = rows(r.pending_work);
  const limits = rows(r.legitimate_limitations);
  const stale = Number(obj(obj(al.data).status).total ?? 0);
  const del = obj(dl.data);
  const toReview = strs(cy.to_review_in_plan);
  return (
    <div className="space-y-3" data-testid="lotg-dashboard">
      <p className="text-xs text-slate-600">{s(d.reading_note)}</p>
      <div className="flex flex-wrap items-center gap-2" aria-label="Cycles par état">
        <Pill tone="neutral">{s(obj(d.step3).state_label)}</Pill>
        <Stat label="en préparation" value={n("draft")} />
        <Stat label="soumis à revue" value={n("in_review")} tone={n("in_review") ? "info" : "neutral"} />
        <Stat label="à corriger" value={n("to_fix")} tone={n("to_fix") ? "warn" : "neutral"} />
        <Stat label="à revoir après modification" value={n("to_review")} tone={n("to_review") ? "warn" : "neutral"} />
        <Stat label="validés" value={n("validated")} tone="ok" />
        <Stat label="rouverts" value={n("reopened")} tone={n("reopened") ? "warn" : "neutral"} />
      </div>
      <div className="grid gap-3 lg:grid-cols-3">
        <section aria-label="Blocages d'intégrité" className={`rounded-md border p-3 ${blockers.length ? "border-red-300 bg-red-50" : "border-slate-200 bg-white"}`} data-testid="lotg-blockers">
          <h3 className={`text-sm font-semibold ${blockers.length ? "text-red-900" : "text-navy-900"}`}>Blocages d&apos;intégrité : {blockers.length}</h3>
          <p className="text-xs text-slate-600">Références invalides ou incohérentes. À corriger : aucune justification ne les contourne.</p>
          <ul className="mt-1 space-y-1 text-xs">{blockers.map((x, i) => <li key={i} className="text-red-900">{s(x.message ?? x.label)}</li>)}</ul>
          {!blockers.length && <p className="mt-1 text-xs text-emerald-800">Aucun blocage.</p>}
        </section>
        <section aria-label="Travaux en suspens" className="rounded-md border border-amber-300 bg-amber-50 p-3" data-testid="lotg-pending">
          <h3 className="text-sm font-semibold text-amber-950">Travaux en suspens : {s(un.pending, String(pending.length))} · preuves modifiées : {stale}</h3>
          <p className="text-xs text-slate-700">À traiter ou à conserver explicitement comme travaux ouverts (réserve motivée).</p>
          <ul className="mt-1 max-h-40 space-y-1 overflow-y-auto text-xs">{pending.slice(0, 8).map((x, i) => <li key={i}>{s(x.label)}</li>)}{pending.length > 8 && <li className="text-slate-500">… et {pending.length - 8} autre(s)</li>}</ul>
        </section>
        <section aria-label="Limitations légitimes" className="rounded-md border border-slate-200 bg-white p-3" data-testid="lotg-limits">
          <h3 className="text-sm font-semibold text-navy-900">Limitations légitimes : {limits.length}</h3>
          <p className="text-xs text-slate-600">Décidées par l&apos;auditeur : elles se documentent dans une appréciation limitée ; ce ne sont pas des erreurs.</p>
          <ul className="mt-1 max-h-40 space-y-1 overflow-y-auto text-xs">{limits.slice(0, 8).map((x, i) => <li key={i}>{s(x.label)}</li>)}</ul>
        </section>
      </div>
      <Panel title="Périmètre des cycles" flush>
        <table className="w-full text-sm" aria-label="Cycles">
          <thead><tr className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600"><th className="px-3 py-1.5 text-left">Cycle</th><th className="px-2 text-left">État de validation</th></tr></thead>
          <tbody>
            {states.map(([k, v]) => <tr key={k} className="border-t border-slate-100"><td className="px-3 py-1.5">{cyc(k)}</td><td className="px-2"><Pill tone={s(v) === "validated" ? "ok" : s(v) === "to_fix" || s(v) === "reopened" || s(v) === "to_review" ? "attention" : s(v) === "in_review" ? "info" : "neutral"}>{VSTATE[s(v)] ?? s(v)}</Pill></td></tr>)}
            {rows(cy.excluded).map((c) => <tr key={s(c.cycle_key)} className="border-t border-slate-100"><td className="px-3 py-1.5">{cyc(c.cycle_key)}</td><td className="px-2 text-xs text-slate-600">Exclu : {s(c.justification)} (jamais compté comme évalué)</td></tr>)}
            {toReview.map((k) => <tr key={k} className="border-t border-slate-100"><td className="px-3 py-1.5">{cyc(k)}</td><td className="px-2 text-xs text-amber-900">Ni inclus ni exclu : à décider en planification (jamais compté comme évalué)</td></tr>)}
          </tbody>
        </table>
      </Panel>
      <Panel title="Livrables à revoir">
        <ul className="space-y-1 text-sm">
          <li>Matrice : <Pill tone={obj(del.matrix).state === "reviewed" ? "ok" : "attention"}>{s(obj(del.matrix).label)}</Pill></li>
          <li>Rapport : <Pill tone={obj(del.report).ok === true ? "ok" : "attention"}>{s(obj(del.report).label)}</Pill> <span className="text-xs text-slate-500">version {s(obj(del.report).version, "—")}</span></li>
        </ul>
      </Panel>
    </div>
  );
}

const STATE_TONE: Record<string, "ok" | "warn" | "neutral" | "info"> = { validated: "ok", in_review: "info", to_fix: "warn", reopened: "warn", to_review: "warn", draft: "neutral" };

function Cycles({ base, canWrite, who }: CP) {
  const sc = useG(base, "scope");
  const [key, setKey] = useState("");
  const [note, setNote] = useState("");
  const [why, setWhy] = useState("");
  const call = useGCall(base);
  const dash = useG(base, "dashboard");
  const states = obj(obj(obj(dash.data).cycles).states);
  const ordered = [...rows(sc.data)].sort((a, b) => Number(!!b.included) - Number(!!a.included));
  const included = ordered.filter((c) => c.included);
  const cur = key || s(included[0]?.cycle_key, "");
  const det = useG(base, cur ? `cycles/${cur}` : "scope");
  if (sc.isLoading) return <Loading />;
  const busy = det.isLoading || det.isFetching;
  const d = obj(det.data);
  const v = obj(d.validation);
  const res = obj(d.reserves);
  const blockers = rows(res.integrity_blockers);
  const keep = [...rows(res.pending_work).map((p) => s(p.label)), ...strs(res.pending_stale_sources)];
  const st = s(v.state, "draft");
  const act = (path: string, json: Record<string, unknown>) => call.mutate({ path: `cycles/${cur}/${path}`, json: { author: who, ...json } }, { onSuccess: () => { setNote(""); } });
  return (
    <div className="space-y-3" data-testid="lotg-cycles">
      <Know title="Que signifie « valider un cycle » ?"><p>Valider un cycle signifie que son dossier a été relu dans l&apos;état où il est documenté. Cela ne signifie pas que les contrôles sont efficaces.</p></Know>
      <div className="grid gap-3 md:grid-cols-[14rem_1fr]">
        <ul className="space-y-1" aria-label="Cycles">
          {ordered.map((c) => {
            const on = s(c.cycle_key) === cur;
            const cs = s(states[s(c.cycle_key)], "");
            return (
              <li key={s(c.cycle_key)}>
                <button type="button" disabled={!c.included} onClick={() => setKey(s(c.cycle_key))} aria-pressed={on} className={`flex w-full items-center justify-between rounded-md border px-3 py-2 text-left text-sm ${on ? "border-slate-900 bg-white font-semibold" : "border-slate-200 bg-slate-50 hover:bg-white"} disabled:opacity-50`}>
                  <span>{cyc(c.cycle_key)}</span>
                  {!c.included ? <span className="text-xs text-slate-500">hors périmètre</span> : cs ? <Badge tone={STATE_TONE[cs] ?? "neutral"}>{VSTATE[cs] ?? cs}</Badge> : null}
                </button>
              </li>
            );
          })}
        </ul>
        <div className="space-y-3">
          {busy ? <Loading /> : det.error ? <ErrorBox error={det.error} /> : !v.cycle_key ? <EmptyBox>Aucun cycle.</EmptyBox> : (
            <Card>
              <CardTitle>{cyc(v.cycle_key)} <Badge tone={STATE_TONE[st] ?? "neutral"}>{s(v.state_label)}</Badge></CardTitle>
              {v.modified_since_validation ? <p className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">Le dossier a changé depuis la validation : il doit être relu à nouveau.</p> : null}
              {v.excluded ? <p className="text-xs">Cycle exclu : {s(v.exclusion_justification)}</p> : null}
              <p className="text-xs text-slate-600">Préparé par : {s(v.prepared_by, "—")} · Validé par : {s(v.reviewer, "—")}</p>
              <div className="grid gap-2 sm:grid-cols-3">
                <div className={`rounded-md border p-2 ${blockers.length ? "border-red-300 bg-red-50" : "border-slate-200"}`}><p className="text-xs font-semibold">À corriger obligatoirement</p><p className="text-sm">{blockers.length ? blockers.map((b) => s(b.label)).join(" ; ") : "Rien"}</p></div>
                <div className={`rounded-md border p-2 ${keep.length ? "border-amber-300 bg-amber-50" : "border-slate-200"}`}><p className="text-xs font-semibold">Travaux en suspens</p><p className="text-sm">{keep.length ? `${keep.length} à traiter ou à conserver comme réserve : ${keep.slice(0, 3).join(" ; ")}${keep.length > 3 ? " …" : ""}` : "Aucun"}</p></div>
                <div className="rounded-md border border-slate-200 p-2"><p className="text-xs font-semibold">Limitations connues</p><p className="text-sm">{rows(res.legitimate_limitations).length || "Aucune"}</p></div>
              </div>
              {canWrite && !v.excluded && (
                <div className="space-y-2 border-t border-slate-100 pt-2">
                  {(st === "draft" || st === "to_fix" || st === "reopened") && <Button size="sm" onClick={() => act("submit", {})}>Soumettre à revue</Button>}
                  {st === "in_review" && (
                    <>
                      <FormRow label="Note de validation" hint="15 caractères au moins. Le validateur doit être une autre personne que le préparateur."><input className={fieldClass} aria-label="Note de validation ou motif" value={note} onChange={(e) => setNote(e.target.value)} /></FormRow>
                      {keep.length > 0 && <FormRow label="Pourquoi conserver ces travaux comme réserves ?"><input className={fieldClass} aria-label="Justification des réserves" value={why} onChange={(e) => setWhy(e.target.value)} /></FormRow>}
                      <div className="flex flex-wrap gap-2">
                        <Button size="sm" disabled={blockers.length > 0} onClick={() => act("validate", { note, reserves: keep.map((l) => ({ label: l, note: why })) })}>Valider le dossier (autre personne)</Button>
                        <Button size="sm" variant="outline" onClick={() => act("to-fix", { note })}>Renvoyer à corriger</Button>
                      </div>
                    </>
                  )}
                  {(st === "validated" || st === "to_review") && (
                    <>
                      <FormRow label="Motif de la réouverture" hint="15 caractères au moins"><input className={fieldClass} aria-label="Note de validation ou motif" value={note} onChange={(e) => setNote(e.target.value)} /></FormRow>
                      <Button size="sm" variant="outline" onClick={() => act("reopen", { reason: note })}>Rouvrir le dossier</Button>
                    </>
                  )}
                </div>
              )}
            </Card>
          )}
          {call.error && <ErrorBox error={call.error} />}
        </div>
      </div>
    </div>
  );
}

const TODO: Record<string, string> = {
  perimeter: "Décidez, dans « Dossier de planification », des cycles encore « à revoir ».",
  integrity: "Corrigez les références invalides signalées dans « Validation des cycles ».",
  cycles_validated: "Faites valider chaque cycle dans l'onglet « Validation des cycles ».",
  appraisal: "Rédigez l'appréciation globale juste en dessous.",
  pending: "Traitez ou conservez comme réserves les travaux en suspens de chaque cycle.",
  evidence: "Réexaminez les preuves modifiées dans l'onglet « Preuves : alertes et historique ».",
  matrix: "Enregistrez la revue de la matrice dans la carte « Livrables ».",
  report: "Faites relire le rapport par une autre personne (Conclure › Constats et rapport › Rapports) et révisez-le s'il est obsolète.",
};

function Closure({ base, canWrite, who }: CP) {
  const q = useG(base, "closure");
  const ap = useG(base, "appraisal");
  const call = useGCall(base);
  const [note, setNote] = useState("");
  const [cycles, setCycles] = useState<string[]>([]);
  const [lim, setLim] = useState("");
  const sc = useG(base, "scope");
  const dl = useG(base, "deliverables");
  const lg = useG(base, "legacy-status");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const rd = obj(obj(q.data).readiness);
  const state = obj(rd.state);
  const conds = rows(rd.conditions);
  const missing = conds.filter((c) => !c.ok);
  return (
    <div className="space-y-3" data-testid="lotg-closure">
      <Card>
        <CardTitle>{missing.length ? `Encore ${missing.length} point(s) avant la clôture` : "Tout est prêt pour la clôture"} <Badge tone={missing.length ? "warn" : "ok"}>{s(state.state_label)}</Badge></CardTitle>
        <ul className="space-y-1.5">
          {conds.map((c) => (
            <li key={s(c.key)} className="flex gap-2 text-sm">
              <span aria-hidden className={c.ok ? "text-emerald-600" : "text-amber-600"}>{c.ok ? "✔" : "●"}</span>
              <span><span className={c.ok ? "text-slate-700" : "font-medium"}>{s(c.label)}</span> <span className="text-xs text-slate-500">— {s(c.detail)}</span>{!c.ok && TODO[s(c.key)] ? <span className="block text-xs text-amber-800">À faire : {TODO[s(c.key)]}</span> : null}</span>
            </li>
          ))}
        </ul>
        {state.snapshot_hash ? <p className="mt-1 text-xs text-slate-500">Empreinte de l&apos;instantané : {s(state.snapshot_hash)}</p> : null}
      </Card>
      <div className="grid gap-3 md:grid-cols-2">
        <Card data-testid="lotg-deliverables">
          <CardTitle>Livrables : matrice et rapport</CardTitle>
          <p className="text-sm">Matrice : {s(obj(obj(dl.data).matrix).label)}</p>
          <p className="text-sm">Rapport : {s(obj(obj(dl.data).report).label)}</p>
          {canWrite && <Button size="sm" className="mt-2" onClick={() => call.mutate({ path: "matrix/review", json: { author: who, note: note || "Matrice revue dans son état courant, sans présumer de l'efficacité." } })}>Enregistrer la revue de la matrice</Button>}
        </Card>
        <Card data-testid="lotg-legacy">
          <CardTitle>Anciennes saisies (AuditControl) <Badge>{s(obj(lg.data).mode_label)}</Badge></CardTitle>
          <p className="text-sm">{s(obj(lg.data).legacy_controls)} ancienne(s) saisie(s) · {s(obj(lg.data).registry_controls)} contrôle(s) dans le registre. Modification des anciennes saisies : {obj(lg.data).legacy_writes_blocked ? "bloquée (consultation seule)" : "autorisée"}.</p>
          {canWrite && !obj(lg.data).legacy_writes_blocked && <Button size="sm" variant="outline" className="mt-2" onClick={() => call.mutate({ path: "legacy/adopt", json: { author: who, reason: note } })}>Adopter le registre consolidé (non révocable)</Button>}
        </Card>
      </div>
      <Card>
        <CardTitle>Appréciation globale</CardTitle>
        <p className="text-xs text-slate-600">Rédigée par vous, sans opinion d&apos;audit générée. Version {s(obj(ap.data).version)} — limitations actuelles : {s(obj(obj(ap.data).content).limitations, "non renseignées")}</p>
        {canWrite && (
          <div className="mt-1 flex items-end gap-2">
            <div className="flex-1"><FormRow label="Limitations globales"><input className={fieldClass} aria-label="Limitations globales" value={lim} onChange={(e) => setLim(e.target.value)} /></FormRow></div>
            <Button size="sm" disabled={!lim.trim()} onClick={() => call.mutate({ path: "appraisal", method: "PUT", json: { author: who, limitations: lim } })}>Enregistrer</Button>
          </div>
        )}
      </Card>
      {canWrite && (
        <Card>
          <CardTitle>Clôturer ou rouvrir</CardTitle>
          <FormRow label="Note de clôture ou motif de réouverture" hint="15 caractères au moins"><input className={fieldClass} aria-label="Note de clôture ou motif de réouverture" value={note} onChange={(e) => setNote(e.target.value)} /></FormRow>
          <fieldset className="my-2 flex flex-wrap gap-3 text-sm"><legend className="mb-1 text-xs font-medium text-slate-700">Cycles à rouvrir (réouverture ciblée)</legend>
            {rows(sc.data).filter((c) => c.included).map((c) => (
              <label key={s(c.cycle_key)} className="flex items-center gap-1"><input type="checkbox" checked={cycles.includes(s(c.cycle_key))} onChange={(e) => setCycles(e.target.checked ? [...cycles, s(c.cycle_key)] : cycles.filter((k) => k !== s(c.cycle_key)))} />{cyc(c.cycle_key)}</label>
            ))}
          </fieldset>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" disabled={!rd.ready} onClick={() => call.mutate({ path: "closure/close", json: { author: who, note } })}>Clôturer techniquement l&apos;étape III</Button>
            <Button size="sm" variant="outline" onClick={() => call.mutate({ path: "closure/reopen", json: { author: who, reason: note, cycles } })}>Rouvrir (ciblé)</Button>
          </div>
          <p className="mt-2 text-xs text-slate-500">{s(rd.note)}</p>
        </Card>
      )}
      <Card>
        <CardTitle>Historique des clôtures et réouvertures</CardTitle>
        {!rows(obj(q.data).history).length ? <EmptyBox>Aucune clôture.</EmptyBox> : rows(obj(q.data).history).map((h) => <p key={s(h.id)} className="text-xs">#{s(h.seq)} {s(h.kind) === "closed" ? "Clôture" : "Réouverture"} — {s(h.author)} — {s(h.reason)} {h.snapshot_hash ? `— empreinte ${s(h.snapshot_hash).slice(0, 12)}… (${s(h.immutable_check)})` : ""}</p>)}
      </Card>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

export function AlertRow({ base, p, canWrite, who }: { base: string; p: Record<string, unknown>; canWrite: boolean; who: string }) {
  const call = useGCall(base);
  const [dec, setDec] = useState("maintained");
  const [why, setWhy] = useState("");
  const [impact, setImpact] = useState("");
  const [again, setAgain] = useState(false);
  const diff = useQuery({ queryKey: ["ic", base, "lotg", "diff", s(p.holder_id), s(p.evidence_id)], queryFn: () => api(`${base}/control/lotg/evidence-differences?holder_kind=${s(p.holder_kind)}&holder_id=${s(p.holder_id)}&evidence_id=${s(p.evidence_id)}`, looseAny) });
  const lost = s(p.state) !== "modified";
  return (
    <Card data-testid="evidence-alert">
      <CardTitle>{s(p.evidence)} <Badge>{s(p.state_label)}</Badge></CardTitle>
      <p className="text-xs">Travail : {s(p.holder_label)} · Version fixée par le travail : {s(p.pinned_seq, "non rangée")} ({s(p.pin_basis)}){obj(p.last_review).label ? ` · Dernière décision : ${s(obj(p.last_review).label)}` : " · Aucun réexamen"}</p>
      {rows(obj(diff.data).differences).map((d, i) => <p key={i} className="text-xs">Différence — {s(d.label)} : {d.field === null || d.field === undefined ? s(d.note) : `« ${s(d.before, "non conservé")} » → « ${s(d.after, "—")} »${d.note ? ` (${s(d.note)})` : ""}`}</p>)}
      <p className="text-xs">Travaux concernés : {rows(obj(obj(diff.data).impacted).assessments).length} appréciation(s), {rows(obj(obj(diff.data).impacted).tests).length} test(s), {rows(obj(obj(diff.data).impacted).controls).length} contrôle(s), {rows(obj(obj(diff.data).impacted).findings).length} constat(s)</p>
      {canWrite && (
        <div className="space-y-1">
          <select className={fieldClass} aria-label="Décision de réexamen" value={dec} onChange={(e) => setDec(e.target.value)}>
            {[["maintained", "Conclusion maintenue (justification)"], ["to_modify", "Conclusion à modifier"], ["more_work", "Travaux complémentaires nécessaires"], ["unusable", "Preuve devenue inutilisable"], ["postponed", "Réexamen reporté"]].filter(([k]) => !(lost && k === "maintained")).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
          <input className={fieldClass} aria-label="Justification du réexamen" placeholder="Justification (15 caractères au moins)" value={why} onChange={(e) => setWhy(e.target.value)} />
          <input className={fieldClass} aria-label="Impact apprécié" placeholder="Impact apprécié sur la conclusion" value={impact} onChange={(e) => setImpact(e.target.value)} />
          <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={again} onChange={(e) => setAgain(e.target.checked)} />Nouvelle revue nécessaire</label>
          <Button size="sm" onClick={() => call.mutate({ path: "evidence-reexamine", json: { author: who, holder_kind: p.holder_kind, holder_id: p.holder_id, evidence_id: p.evidence_id, decision: dec, justification: why, impact, needs_review: again } })}>Enregistrer le réexamen</Button>
          {call.error && <ErrorBox error={call.error} />}
        </div>
      )}
    </Card>
  );
}

function EvidenceAlerts({ base, canWrite, who }: CP) {
  const q = useG(base, "evidence-alerts");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const st = obj(obj(q.data).status);
  return (
    <div className="space-y-2" data-testid="lotg-evidence-alerts">
      <Note>Une sauvegarde ordinaire d&apos;un travail n&apos;acquitte jamais une alerte : seul un réexamen explicite et motivé le fait. Une preuve supprimée ou inaccessible ne peut pas être reconfirmée comme disponible.</Note>
      <p className="text-xs">Alertes : {s(st.total)} · non réexaminées : {s(st.unexamined)} · réexaminées restées ouvertes : {s(st.examined_open)}</p>
      {!rows(obj(q.data).problems).length ? <EmptyBox>Aucune alerte de preuve.</EmptyBox> : rows(obj(q.data).problems).map((p) => <AlertRow key={`${s(p.holder_id)}-${s(p.evidence_id)}`} base={base} p={p} canWrite={canWrite} who={who} />)}
    </div>
  );
}

function EvidenceHistory({ base }: { base: string }) {
  const q = useG(base, "evidence-history");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2" data-testid="lotg-evidence">
      <Note>Chaque modification est classée : contenu modifié, document remplacé, métadonnées seules (sans effet sur le contenu probant), suppression logique, inaccessibilité ou rétablissement.</Note>
      {!rows(q.data).length ? <EmptyBox>Aucune preuve suivie.</EmptyBox> : rows(q.data).map((e) => (
        <Card key={s(e.evidence_id)}>
          <CardTitle>{s(e.title)}</CardTitle>
          {rows(e.versions).map((v) => <p key={s(v.seq)} className="text-xs">v{s(v.seq)} — {s(v.label)} ({s(v.detected_at)})</p>)}
        </Card>
      ))}
    </div>
  );
}

export function LotGTab(p: CP) {
  const [t, setT] = useState<(typeof TABS)[number][0]>("dashboard");
  return (
    <div className="space-y-2" data-testid="lotg-tab">
      <SubTabs label="Validation et clôture" tabs={TABS} value={t} onChange={setT} />
      {t === "dashboard" && <Dashboard base={p.base} />}
      {t === "cycles" && <Cycles {...p} />}
      {t === "closure" && <Closure {...p} />}
      {t === "evidence" && <><EvidenceAlerts {...p} /><EvidenceHistory base={p.base} /></>}
    </div>
  );
}
