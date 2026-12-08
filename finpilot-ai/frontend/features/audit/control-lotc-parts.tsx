"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { s } from "./common";
import { type CP, obj, rows, strs, useC } from "./control-common";
import { CRITERION_STATES, KIND_LABEL, METHODS, RESULTS, useL, useLCall } from "./control-lotc-common";

const area = "min-h-12 w-full rounded-md border border-slate-300 p-2 text-sm";
const list = (v: string) => v.split("\n").map((x) => x.trim()).filter(Boolean);

/** Appréciations d'un contrôle : conception, mise en œuvre, fonctionnement (indépendantes), avec le contexte déjà connu. */
export function Assessments({ base, canWrite, who }: CP) {
  const ctl = useC(base, "controls");
  const [cid, setCid] = useState("");
  const controls = rows(ctl.data);
  const call = useLCall(base);
  const ctx = useL(base, `controls/${cid}/context`, undefined, !!cid);
  const ass = useL(base, "assessments", { control_id: cid }, !!cid);
  const [kind, setKind] = useState("design");
  const [sel, setSel] = useState("");
  const c = obj(ctx.data);
  const items = rows(ass.data);
  const cur = items.find((a) => a.id === sel);
  const control = obj(c.control);
  return (
    <div className="space-y-3" data-testid="assessments-tab">
      <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">Conception, mise en œuvre et fonctionnement sont trois appréciations <strong>indépendantes</strong> : aucune ne se déduit d&apos;une autre et aucune n&apos;est un score calculé. Les critères sont proposés par FinPilot, configurables, non normatifs.</p>
      <select className={`${fieldClass} !w-96`} value={cid} onChange={(e) => { setCid(e.target.value); setSel(""); }} aria-label="Contrôle à apprécier">
        <option value="">Choisir un contrôle consolidé…</option>{controls.map((k) => <option key={s(k.id)} value={s(k.id)}>{s(k.title)} (v{s(k.version)})</option>)}
      </select>
      {!cid ? <EmptyBox>Choisissez un contrôle : ses origines, risques, objectifs, réponses du QCI et sources sont repris sans ressaisie.</EmptyBox> : ctx.isLoading ? <Loading /> : (
        <>
          <Card data-testid="assessment-context">
            <CardTitle>Ce que l&apos;on sait déjà de « {s(control.title)} »</CardTitle>
            <p className="text-xs text-slate-700">Origines : {rows(control.origins).length} · Risques : {rows(c.risks).map((r) => s(r.title)).join(" ; ") || "—"} · Objectifs : {rows(c.objectives).map((o) => s(o.title)).join(" ; ") || "—"}</p>
            <p className="text-xs text-slate-700">Procédures : {rows(c.procedures).map((p) => `${s(p.title)} (v${s(p.version)})`).join(" ; ") || "—"} · Activités cartographiées : {rows(c.activities).map((a) => `${s(a.process)} › ${s(a.label)}`).join(" ; ") || "—"}</p>
            <p className="text-xs text-slate-700">Réponses du QCI : {rows(c.qci_answers).map((a) => `${s(a.item_code)} = ${s(a.value)} (${s(a.basis)})`).join(" ; ") || "—"}</p>
            {rows(c.obsolete_sources).length > 0 && <p role="alert" className="mt-1 rounded border border-amber-400 bg-amber-50 p-1.5 text-xs text-amber-900">Sources devenues obsolètes : {rows(c.obsolete_sources).map((x) => `${s(x.state_label)} — ${s(x.label)}`).join(" ; ")}</p>}
          </Card>
          <div className="grid gap-3 md:grid-cols-3">
            {(["design", "implementation", "functioning"] as const).map((k) => (
              <Card key={k} data-testid={`dimension-${k}`}>
                <CardTitle>{KIND_LABEL[k]}</CardTitle>
                {items.filter((a) => a.kind === k).map((a) => (
                  <button key={s(a.id)} type="button" className={`mb-1 block w-full rounded border p-1.5 text-left text-xs ${sel === a.id ? "border-blue-500 bg-navy-50" : "border-slate-200"}`} onClick={() => { setSel(s(a.id)); setKind(k); }}>
                    <Badge tone={a.result === "adequate" || a.result === "established" || a.result === "effective_on_scope" ? "ok" : String(a.result).startsWith("not_") ? "neutral" : "warn"}>{s(a.result_label)}</Badge> {s(a.period_from)} → {s(a.period_to)} · v{s(a.version)} · {s(a.effective_review_label)}
                    {obj(a.stale).stale === true && <Badge tone="warn">Obsolète</Badge>}
                  </button>
                ))}
                {!items.some((a) => a.kind === k) && <p className="text-xs text-slate-500">{RESULTS[k][k === "implementation" ? "not_verified" : "not_assessed"]} (aucune fiche)</p>}
                {canWrite && <Button size="sm" variant="outline" onClick={() => call.mutate({ path: "assessments", json: { author: who, kind: k, control_id: cid } }, { onSuccess: (r) => { setSel(s(obj(r).id)); setKind(k); } })}>Nouvelle fiche</Button>}
              </Card>
            ))}
          </div>
          {call.error && <ErrorBox error={call.error} />}
          {cur && <AssessmentEditor key={`${s(cur.id)}-${s(cur.version)}`} a={cur} kind={kind} base={base} canWrite={canWrite} who={who} />}
        </>
      )}
    </div>
  );
}

function AssessmentEditor({ a, kind, base, canWrite, who }: { a: Record<string, unknown>; kind: string; base: string; canWrite: boolean; who: string }) {
  const call = useLCall(base);
  const [f, setF] = useState({ result: s(a.result), conclusion: s(a.conclusion, ""), scope: s(a.scope, ""), expected: s(a.expected, ""), observed: s(a.observed, ""), verified_on: s(a.verified_on, ""), info: s(a.info_examined, ""), limits: s(a.limits, ""), people: strs(a.people).join("\n"), documents: strs(a.documents).join("\n"), operations: strs(a.operations).join("\n") });
  const [crit, setCrit] = useState(rows(a.criteria));
  const [meths, setMeths] = useState<string[]>(strs(a.methods));
  const [note, setNote] = useState("");
  const id = s(a.id);
  const st = obj(a.stale);
  const save = () => call.mutate({ path: `assessments/${id}`, method: "PATCH", json: {
    author: who, result: f.result, conclusion: f.conclusion || null, scope: f.scope || null, expected: f.expected || null, limits: f.limits || null, info_examined: f.info || null,
    ...(kind === "design" ? { criteria: crit } : {}),
    ...(kind === "implementation" ? { methods: meths, observed: f.observed || null, verified_on: f.verified_on || null, people: list(f.people), documents: list(f.documents), operations: list(f.operations) } : {}),
  } });
  return (
    <Card data-testid="assessment-editor">
      <CardTitle>Fiche {KIND_LABEL[kind]?.toLowerCase()} — v{s(a.version)} <span className="text-xs font-normal text-slate-500">· contrôle v{s(a.control_version)}</span></CardTitle>
      {st.stale === true && (
        <div role="alert" className="my-1 rounded border border-amber-400 bg-amber-50 p-2 text-xs text-amber-900" data-testid="assessment-stale">
          Appréciation obsolète : {st.control_version_changed === true ? `le contrôle est passé en v${s(st.current_control_version)}. ` : ""}{rows(st.alerts).map((x) => `${s(x.state_label)} — ${s(x.label)}`).join(" ; ")}
          {canWrite && <span className="ml-2 inline-flex gap-1"><input className={`${fieldClass} !h-7 !w-64`} placeholder="Justification de la reconfirmation" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Justification de la reconfirmation de l'appréciation" /><Button size="sm" disabled={note.trim().length < 10} onClick={() => call.mutate({ path: `assessments/${id}/reconfirm`, json: { author: who, note } })}>Reconfirmer</Button></span>}
        </div>
      )}
      <div className="grid gap-2 md:grid-cols-2">
        <label className="text-xs">Résultat (appréciation professionnelle)
          <select className={fieldClass} disabled={!canWrite} value={f.result} onChange={(e) => setF({ ...f, result: e.target.value })} aria-label="Résultat de l'appréciation">{Object.entries(RESULTS[kind]).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        </label>
        <label className="text-xs">Périmètre<input className={fieldClass} disabled={!canWrite} value={f.scope} onChange={(e) => setF({ ...f, scope: e.target.value })} aria-label="Périmètre de l'appréciation" /></label>
      </div>
      {kind === "design" && (
        <div className="mt-2 space-y-1" data-testid="criteria">
          <p className="text-xs font-medium">Critères d&apos;appréciation (proposés par FinPilot ; le nombre de critères satisfaits ne fixe pas le résultat)</p>
          {crit.map((c, i) => (
            <div key={s(c.key)} className="flex flex-wrap items-center gap-2 text-xs">
              <span className="w-64">{s(c.label)}</span>
              <select className={`${fieldClass} !h-7 !w-44`} disabled={!canWrite} value={s(c.status)} aria-label={`Critère ${s(c.label)}`} onChange={(e) => setCrit(crit.map((x, j) => (j === i ? { ...x, status: e.target.value } : x)))}>{Object.entries(CRITERION_STATES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
              {c.status === "excluded" && <input className={`${fieldClass} !h-7 !w-64`} placeholder="Justification de l'exclusion" value={s(c.justification, "")} onChange={(e) => setCrit(crit.map((x, j) => (j === i ? { ...x, justification: e.target.value } : x)))} aria-label={`Justification d'exclusion ${s(c.label)}`} />}
            </div>
          ))}
        </div>
      )}
      {kind === "implementation" && (
        <div className="mt-2 space-y-1">
          <fieldset className="text-xs"><legend className="font-medium">Méthodes de vérification (une déclaration seule ne suffit pas)</legend>
            {Object.entries(METHODS).map(([k, v]) => <label key={k} className="mr-3 inline-flex items-center gap-1"><input type="checkbox" disabled={!canWrite} checked={meths.includes(k)} onChange={() => setMeths(meths.includes(k) ? meths.filter((x) => x !== k) : [...meths, k])} />{v}</label>)}
          </fieldset>
          <textarea className={area} disabled={!canWrite} placeholder="Contrôle effectivement constaté" value={f.observed} onChange={(e) => setF({ ...f, observed: e.target.value })} aria-label="Contrôle effectivement constaté" />
          <div className="grid gap-2 md:grid-cols-3">
            <input type="date" className={fieldClass} disabled={!canWrite} value={f.verified_on} onChange={(e) => setF({ ...f, verified_on: e.target.value })} aria-label="Date de vérification" />
            <textarea className={area} disabled={!canWrite} placeholder="Personnes rencontrées (une par ligne)" value={f.people} onChange={(e) => setF({ ...f, people: e.target.value })} aria-label="Personnes rencontrées" />
            <textarea className={area} disabled={!canWrite} placeholder="Opérations examinées (une par ligne)" value={f.operations} onChange={(e) => setF({ ...f, operations: e.target.value })} aria-label="Opérations examinées" />
          </div>
        </div>
      )}
      <textarea className={`${area} mt-2`} disabled={!canWrite} placeholder="Informations examinées" value={f.info} onChange={(e) => setF({ ...f, info: e.target.value })} aria-label="Informations examinées" />
      <textarea className={`${area} mt-1`} disabled={!canWrite} placeholder="Limites" value={f.limits} onChange={(e) => setF({ ...f, limits: e.target.value })} aria-label="Limites" />
      <textarea className={`${area} mt-1`} disabled={!canWrite} placeholder="Conclusion motivée (jugement de l'auditeur, 20 caractères au moins)" value={f.conclusion} onChange={(e) => setF({ ...f, conclusion: e.target.value })} aria-label="Conclusion motivée" />
      {canWrite && <div className="mt-2 flex flex-wrap gap-2"><Button size="sm" onClick={save}>Enregistrer l&apos;appréciation</Button>
        <Button size="sm" variant="outline" onClick={() => call.mutate({ path: `assessments/${id}/review`, json: { author: who, state: "in_review" } })}>Mettre en revue</Button>
        <Button size="sm" variant="outline" onClick={() => call.mutate({ path: `assessments/${id}/review`, json: { author: who, state: "reviewed" } })}>Marquer revue</Button></div>}
      {call.error && <ErrorBox error={call.error} />}
      <details className="mt-2 text-xs text-slate-600"><summary>Historique ({rows(a.history).length})</summary><ul className="list-disc pl-5">{rows(a.history).map((h, i) => <li key={i}>{s(h.at).slice(0, 16)} · {s(h.by)} · {s(h.action, "modification")}{h.reason ? ` — ${s(h.reason)}` : ""}</li>)}</ul></details>
    </Card>
  );
}

/** Populations : documentation, import, qualité, vérification de l'auditeur (jamais présumée exhaustive). */
export function Populations({ base, canWrite, who }: CP) {
  const q = useL(base, "populations");
  const call = useLCall(base);
  const [title, setTitle] = useState("");
  const [csv, setCsv] = useState("");
  const [sel, setSel] = useState("");
  const [note, setNote] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const pops = rows(q.data);
  const cur = pops.find((p) => p.id === sel);
  const header = csv.split("\n")[0]?.split(/[;,\t]/).map((x) => x.trim()).filter(Boolean) ?? [];
  const importCsv = (pid: string) => call.mutate({ path: `populations/${pid}/import-csv`, json: { author: who, csv, mapping: { ref: header[0], ...(header.find((h) => /date/i.test(h)) ? { date: header.find((h) => /date/i.test(h)) } : {}), ...(header.find((h) => /montant|amount/i.test(h)) ? { amount: header.find((h) => /montant|amount/i.test(h)) } : {}) } } }, { onSuccess: () => setCsv("") });
  return (
    <div className="space-y-3" data-testid="populations-tab">
      <p className="text-xs text-slate-600">Une population importée n&apos;est pas automatiquement exhaustive ni adéquate : la vérification de l&apos;auditeur doit être documentée. Les doublons sont conservés et signalés ; les lignes écartées restent visibles.</p>
      {canWrite && (
        <Card>
          <CardTitle>Documenter une population</CardTitle>
          <div className="mt-1 flex flex-wrap gap-2">
            <input className={`${fieldClass} !w-72`} placeholder="Intitulé de la population" value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Intitulé de la population" />
            <Button size="sm" disabled={title.trim().length < 3} onClick={() => call.mutate({ path: "populations", json: { author: who, title: title.trim(), source_kind: "csv" } }, { onSuccess: (r) => { setSel(s(obj(r).id)); setTitle(""); } })}>Créer (import CSV)</Button>
            <Button size="sm" variant="outline" disabled={title.trim().length < 3} onClick={() => call.mutate({ path: "populations/from-journal", json: { author: who, title: title.trim() } }, { onSuccess: () => setTitle("") })}>Construire depuis le journal comptable</Button>
          </div>
        </Card>
      )}
      {!pops.length ? <EmptyBox>Aucune population documentée.</EmptyBox> : pops.map((p) => {
        const quality = obj(p.quality);
        return (
          <Card key={s(p.id)} data-testid="population-card">
            <div className="flex flex-wrap items-center gap-2"><CardTitle>{s(p.title)}</CardTitle><Badge>{s(p.source_kind_label)}</Badge><Badge tone={p.verification_state === "verified" ? "ok" : "warn"}>{s(p.verification_label)}</Badge><span className="text-xs text-slate-500">v{s(p.version)} · {s(quality.count, "0")} élément(s)</span>
              <Button size="sm" variant="ghost" onClick={() => setSel(sel === p.id ? "" : s(p.id))}>{sel === p.id ? "Fermer" : "Ouvrir"}</Button></div>
            {strs(quality.flags).length > 0 ? <ul className="list-disc pl-5 text-xs text-amber-900">{strs(quality.flags).map((x) => <li key={x}>{x}</li>)}</ul> : <p className="text-xs text-slate-500">Aucun constat technique de qualité (ce n&apos;est pas une preuve de complétude).</p>}
            {strs(p.alerts).map((x) => <p key={x} role="alert" className="text-xs text-amber-900">{x}</p>)}
            {sel === p.id && cur && (
              <div className="mt-2 space-y-2">
                <p className="text-xs">Source : {s(p.source_label)} · période {s(p.period_from)} → {s(p.period_to)} · empreinte {s(p.fingerprint)} · champs : {strs(p.fields).join(", ") || "—"}</p>
                {canWrite && (
                  <>
                    <textarea className={`${area} font-mono`} placeholder="Coller un CSV (première ligne : en-têtes ; première colonne : identifiant)" value={csv} onChange={(e) => setCsv(e.target.value)} aria-label="Contenu CSV" />
                    <Button size="sm" disabled={!csv.trim()} onClick={() => importCsv(s(p.id))}>Importer le CSV</Button>
                    <div className="flex gap-2"><input className={`${fieldClass} !w-96`} placeholder="Vérifications de complétude et d'adéquation réalisées (15 caractères au moins)" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Vérifications de complétude" />
                      <Button size="sm" variant="outline" disabled={note.trim().length < 15} onClick={() => call.mutate({ path: `populations/${s(p.id)}/verify`, json: { author: who, state: "verified", note } })}>Marquer vérifiée</Button></div>
                  </>
                )}
              </div>
            )}
          </Card>
        );
      })}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}
