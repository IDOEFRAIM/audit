"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { areaCls, s } from "./common";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { type P, obj, rows, useGo, useK, useKCall } from "./understanding-common";
import { z } from "zod";

/** Étape II — preuves, contradictions, procédures détaillées (étapes, règles de l'entité, matrice procédure/pratique). */
const SOURCE_TYPES: Record<string, string> = {
  interview: "Entretien", observation: "Observation", procedure_manual: "Manuel de procédures", org_chart: "Organigramme",
  operational_document: "Document opérationnel", accounting_document: "Pièce comptable", transaction: "Transaction", photo: "Photographie",
  screenshot: "Capture d'écran", prior_report: "Rapport antérieur", system_extract: "Extrait de système informatique",
};
const EV_STATUS: Record<string, string> = { declared: "Déclaré", observed: "Observé", documented: "Documenté", corroborated: "Corroboré", contradictory: "Contradictoire", unverified: "Non vérifié" };
const RULE_KINDS: Record<string, string> = { delegation: "Délégation", ceiling: "Plafond d'autorisation", numbering: "Numérotation", retention: "Conservation", control: "Contrôle prévu", frequency: "Fréquence des contrôles", reconciliation: "Rapprochement", validation: "Validation", responsibility: "Responsabilité", exception: "Gestion des exceptions" };
const PROC_STATUS: Record<string, string> = { written: "Écrite", unwritten: "Non écrite", partial: "Partiellement formalisée", unknown: "Inconnue", obsolete: "Obsolète", na: "Non applicable" };
const TAB_OF: Record<string, string> = { interview: "interviews", observation: "observations", procedure: "procedures", process: "processes" };
const LINK_KINDS: Record<string, string> = { interview: "Entretien", observation: "Observation", procedure: "Procédure", process: "Processus" };

export function useTargets(base: string) {
  const iv = useK(base, "interviews");
  const ob = useK(base, "observations");
  const pr = useK(base, "procedures");
  const pc = useK(base, "processes");
  return [
    ...rows(iv.data).map((x) => ({ kind: "interview", id: s(x.id), label: `Entretien : ${s(x.title)}` })),
    ...rows(ob.data).map((x) => ({ kind: "observation", id: s(x.id), label: `Observation : ${s(x.title)}` })),
    ...rows(obj(pr.data).procedures).map((x) => ({ kind: "procedure", id: s(x.id), label: `Procédure : ${s(x.title)}` })),
    ...rows(pc.data).map((x) => ({ kind: "process", id: s(x.id), label: `Processus : ${s(x.title)}` })),
  ];
}

export function Evidence({ base, canWrite, who }: P) {
  const q = useK(base, "evidence");
  const call = useKCall(base);
  const targets = useTargets(base);
  const go = useGo();
  const docs = useQuery({ queryKey: ["kn-docs", base], queryFn: () => api(`${base.split("/audits")[0]}/documents`, z.unknown()) });
  const [f, setF] = useState({ source_type: "operational_document", title: "", status: "unverified", source_person: "", page_ref: "", limits: "", link: "", document_id: "", document_version: "" });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const create = () => {
    const { link, ...body } = f;
    call.mutate({ path: "evidence", json: { author: who, collector: who, ...Object.fromEntries(Object.entries(body).filter(([, v]) => v !== "")) } }, {
      onSuccess: (r) => {
        const id = s((r as Record<string, unknown>).id, "");
        const t = targets.find((x) => `${x.kind}:${x.id}` === link);
        if (id && t) call.mutate({ path: `evidence/${id}/links`, json: { author: who, kind: t.kind, target_id: t.id } });
        setF({ ...f, title: "", page_ref: "", limits: "", link: "", document_id: "", document_version: "" });
      },
    });
  };
  return (
    <div className="space-y-3" data-testid="evidence-tab">
      <Card>
        <CardTitle>Enregistrer une preuve</CardTitle>
        <p className="text-xs text-slate-500">La présence d&apos;un document n&apos;établit pas l&apos;efficacité d&apos;un contrôle. Une preuve peut être liée à plusieurs éléments sans être dupliquée.</p>
        <div className="mt-2 grid gap-2 md:grid-cols-3">
          <input className={fieldClass} placeholder="Titre de la preuve" value={f.title} onChange={(e) => set("title", e.target.value)} aria-label="Titre de la preuve" />
          <select className={fieldClass} value={f.source_type} onChange={(e) => set("source_type", e.target.value)} aria-label="Type de source">{Object.entries(SOURCE_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select className={fieldClass} value={f.status} onChange={(e) => set("status", e.target.value)} aria-label="Statut de la preuve">{Object.entries(EV_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <input className={fieldClass} placeholder="Personne source" value={f.source_person} onChange={(e) => set("source_person", e.target.value)} aria-label="Personne source" />
          <input className={fieldClass} placeholder="Page ou référence" value={f.page_ref} onChange={(e) => set("page_ref", e.target.value)} aria-label="Page ou référence" />
          <select className={fieldClass} value={f.document_id} onChange={(e) => set("document_id", e.target.value)} aria-label="Document de la bibliothèque"><option value="">Document de la bibliothèque…</option>{rows(docs.data).map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.original_name)}</option>)}</select>
          <input className={fieldClass} placeholder="Version du document" value={f.document_version} onChange={(e) => set("document_version", e.target.value)} aria-label="Version du document" />
          <select className={fieldClass} value={f.link} onChange={(e) => set("link", e.target.value)} aria-label="Lier à"><option value="">Lier à (facultatif)…</option>{targets.map((t) => <option key={`${t.kind}:${t.id}`} value={`${t.kind}:${t.id}`}>{t.label}</option>)}</select>
        </div>
        <textarea className={areaCls} placeholder="Limites de la preuve" value={f.limits} onChange={(e) => set("limits", e.target.value)} aria-label="Limites" />
        <Button size="sm" disabled={!canWrite || !f.title.trim() || call.isPending} onClick={create}>Enregistrer la preuve</Button>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      {rows(q.data).length === 0 ? <EmptyBox>Aucune preuve enregistrée.</EmptyBox> : (
        <table className="w-full text-left text-sm">
          <thead><tr><th>Preuve</th><th>Type</th><th>Statut</th><th>Source</th><th>Référence</th><th>Document</th><th>Liens</th><th>Limites</th></tr></thead>
          <tbody>{rows(q.data).map((x) => <tr key={s(x.id)}><td>{s(x.title)}</td><td>{SOURCE_TYPES[s(x.source_type)] ?? s(x.source_type)}</td><td>{EV_STATUS[s(x.status)] ?? s(x.status)}</td><td>{s(x.source_person)}</td><td>{s(x.page_ref)}</td><td>{x.document_name ? `${s(x.document_name)}${x.document_version ? ` v${s(x.document_version)}` : ""}` : "—"}</td><td>{rows(x.links).length === 0 ? "—" : rows(x.links).map((l) => <button key={`${s(l.kind)}${s(l.id)}`} type="button" className="mr-1 underline" onClick={() => go(TAB_OF[s(l.kind)] ?? "dossier")}>{LINK_KINDS[s(l.kind)] ?? s(l.kind)}</button>)}</td><td>{s(x.limits)}</td></tr>)}</tbody>
        </table>
      )}
    </div>
  );
}

/** Contradiction : deux déclarations conservées côte à côte, sources associées ; le logiciel ne tranche pas. */
export function ContradictionForm({ base, canWrite, who }: P) {
  const iv = useK(base, "interviews");
  const call = useKCall(base);
  const [f, setF] = useState({ title: "", a: "", ta: "", b: "", tb: "" });
  const opts = rows(iv.data).flatMap((v) => rows(v.questions).filter((qq) => s(qq.answer, "") !== "").map((qq) => ({ key: `${s(v.id)}:${s(qq.id)}`, iv: s(v.id), q: s(qq.id), label: `${s(v.title)} — ${s(qq.text).slice(0, 60)}`, answer: s(qq.answer) })));
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const pick = (k: string, key: string) => { const o = opts.find((x) => x.key === key); setF({ ...f, [k]: key, [k === "a" ? "ta" : "tb"]: o?.answer ?? "" }); };
  const sourceOf = (key: string, st: string) => { const o = opts.find((x) => x.key === key); return { kind: "interview", id: o?.iv ?? "", ref: o?.q ?? "", statement: st }; };
  return (
    <Card>
      <CardTitle>Enregistrer une contradiction</CardTitle>
      <p className="text-xs text-slate-500">Les deux déclarations sont conservées ; le logiciel ne décide pas laquelle est exacte. Un point à approfondir est créé.</p>
      <div className="mt-2 grid gap-2 md:grid-cols-2">
        <input className={`${fieldClass} md:col-span-2`} placeholder="Objet de la contradiction" value={f.title} onChange={(e) => set("title", e.target.value)} aria-label="Objet de la contradiction" />
        <select className={fieldClass} value={f.a} onChange={(e) => pick("a", e.target.value)} aria-label="Déclaration A"><option value="">Déclaration A (réponse d&apos;entretien)…</option>{opts.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}</select>
        <select className={fieldClass} value={f.b} onChange={(e) => pick("b", e.target.value)} aria-label="Déclaration B"><option value="">Déclaration B (réponse d&apos;entretien)…</option>{opts.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}</select>
        <textarea className={areaCls} value={f.ta} onChange={(e) => set("ta", e.target.value)} aria-label="Texte de la déclaration A" />
        <textarea className={areaCls} value={f.tb} onChange={(e) => set("tb", e.target.value)} aria-label="Texte de la déclaration B" />
      </div>
      <Button size="sm" className="mt-2" disabled={!canWrite || !f.title.trim() || !f.a || !f.b || f.a === f.b || call.isPending}
        onClick={() => call.mutate({ path: "items", json: { author: who, kind: "contradiction", title: f.title.trim(), sources: [sourceOf(f.a, f.ta), sourceOf(f.b, f.tb)], for_step3: true } }, { onSuccess: () => setF({ title: "", a: "", ta: "", b: "", tb: "" }) })}>Enregistrer la contradiction</Button>
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}

type Step = Record<string, unknown>;

export function ProcedureCard({ base, p, canWrite, who }: { base: string; p: Record<string, unknown>; canWrite: boolean; who: string }) {
  const call = useKCall(base);
  const actors = useK(base, "actors");
  const impact = useK(base, `procedures/${s(p.id)}/impact`);
  const [ver, setVer] = useState(s(p.version, ""));
  const [st, setSt] = useState<Step>({ activity: "", control: "", output_doc: "", approver: "" });
  const [rule, setRule] = useState({ kind: "control", text: "", value: "", currency: "", source: "", basis: "formal", authority: "", operation: "", scope: "", from: "", to: "", exceptions: "", docs: "" });
  const [mx, setMx] = useState({ criterion: "", declared: "", observed: "", outcome: "unknown", explanation: "" });
  const steps = rows(p.steps);
  const rules = rows(p.rules);
  const matrix = rows(p.matrix);
  const locked = !canWrite || call.isPending;
  const patch = (json: Record<string, unknown>) => call.mutate({ path: `procedures/${s(p.id)}`, method: "PATCH", json: { author: who, ...json } });
  const imp = obj(impact.data);
  const actorList = rows(obj(actors.data).actors);
  return (
    <Card>
      <div className="flex items-center justify-between gap-2"><CardTitle>{s(p.title)}</CardTitle><Badge>{PROC_STATUS[s(p.status)] ?? s(p.status)} · v{s(p.version, "—")}</Badge></div>
      <p className="text-xs text-slate-500">{steps.length} étape(s) · {rules.length} règle(s) · {matrix.length} ligne(s) de comparaison · {rows(p.history).length} version(s) archivée(s)</p>
      <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
        <select className={`${fieldClass} !w-52`} value={s(p.status)} disabled={locked} onChange={(e) => patch({ status: e.target.value })} aria-label={`Statut de ${s(p.title)}`}>{Object.entries(PROC_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <input className={`${fieldClass} !w-32`} value={ver} onChange={(e) => setVer(e.target.value)} aria-label={`Version de ${s(p.title)}`} placeholder="Version" />
        <Button size="sm" variant="outline" disabled={locked || !ver.trim() || ver === s(p.version, "")} onClick={() => patch({ version: ver.trim() })}>Enregistrer la nouvelle version</Button>
      </div>
      {imp.review_suggested === true && (
        <div role="status" className="mt-2 rounded border border-amber-300 bg-amber-50 p-2 text-sm">
          Impact de cette procédure (indicatif) : {rows(imp.processes).length} cartographie(s) citée(s) dont {rows(imp.validated_processes_to_review).length} validée(s) à revoir ; {rows(imp.risks).length} risque(s) lié(s). Rien n&apos;est modifié automatiquement.
        </div>
      )}
      <details className="mt-2"><summary className="cursor-pointer text-sm font-medium">Étapes ({steps.length})</summary>
        <ol className="mt-1 list-decimal pl-5 text-sm">{steps.map((x) => <li key={s(x.order)}>{s(x.activity)}{x.control ? <> — contrôle prévu : {s(x.control)}</> : null}{x.output_doc ? <> — document : {s(x.output_doc)}</> : null}</li>)}</ol>
        <div className="mt-1 grid gap-2 md:grid-cols-5">
          <input className={fieldClass} placeholder="Activité" value={s(st.activity, "")} onChange={(e) => setSt({ ...st, activity: e.target.value })} aria-label="Activité de l'étape" />
          <select className={fieldClass} value={s(st.actor_id, "")} onChange={(e) => setSt({ ...st, actor_id: e.target.value || null })} aria-label="Acteur de l'étape"><option value="">Acteur…</option>{actorList.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <input className={fieldClass} placeholder="Contrôle prévu" value={s(st.control, "")} onChange={(e) => setSt({ ...st, control: e.target.value })} aria-label="Contrôle prévu" />
          <input className={fieldClass} placeholder="Document de sortie" value={s(st.output_doc, "")} onChange={(e) => setSt({ ...st, output_doc: e.target.value })} aria-label="Document de sortie" />
          <Button size="sm" disabled={locked || !s(st.activity, "").trim()} onClick={() => { patch({ steps: [...steps, { ...st, order: steps.length + 1 }] }); setSt({ activity: "", control: "", output_doc: "", approver: "" }); }}>Ajouter l&apos;étape</Button>
        </div>
      </details>
      <details className="mt-2"><summary className="cursor-pointer text-sm font-medium">Règles de l&apos;entité ({rules.length})</summary>
        <ul className="mt-1 list-disc pl-5 text-sm">{rules.map((r, i) => <li key={i}><b>{RULE_KINDS[s(r.kind)] ?? s(r.kind)}</b> [{({ formal: "formalisée", declared: "pratique déclarée", observed: "pratique observée" } as Record<string, string>)[s(r.basis, "formal")]}] : {s(r.text)}{r.value ? ` (${s(r.value)}${r.currency ? ` ${s(r.currency)}` : ""})` : ""}{r.scope ? ` — périmètre : ${s(r.scope)}` : ""}{r.authority_id ? ` — autorité : ${s(actorList.find((a) => a.id === r.authority_id)?.name)}` : ""}{r.valid_from || r.valid_to ? ` — validité ${s(r.valid_from, "?")} → ${s(r.valid_to, "?")}` : ""} — source : {s(r.source)}{r.procedure_version ? ` (procédure v${s(r.procedure_version)})` : ""}</li>)}</ul>
        <p className="text-xs text-slate-500">Règles de l&apos;entreprise auditée, avec leur source : aucun seuil ni fréquence n&apos;est inventé.</p>
        <div className="mt-1 grid gap-2 md:grid-cols-4">
          <select className={fieldClass} value={rule.kind} onChange={(e) => setRule({ ...rule, kind: e.target.value })} aria-label="Type de règle">{Object.entries(RULE_KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select className={fieldClass} value={rule.basis} onChange={(e) => setRule({ ...rule, basis: e.target.value })} aria-label="Base de la règle"><option value="formal">Règle formalisée</option><option value="declared">Pratique déclarée</option><option value="observed">Pratique observée</option></select>
          <input className={fieldClass} placeholder="Règle" value={rule.text} onChange={(e) => setRule({ ...rule, text: e.target.value })} aria-label="Texte de la règle" />
          <input className={fieldClass} placeholder="Source (manuel, section, entretien…)" value={rule.source} onChange={(e) => setRule({ ...rule, source: e.target.value })} aria-label="Source de la règle" />
          <select className={fieldClass} value={rule.authority} onChange={(e) => setRule({ ...rule, authority: e.target.value })} aria-label="Autorité compétente"><option value="">Autorité compétente…</option>{actorList.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <input className={fieldClass} placeholder="Nature de l'opération" value={rule.operation} onChange={(e) => setRule({ ...rule, operation: e.target.value })} aria-label="Nature de l'opération" />
          <input className={fieldClass} placeholder="Périmètre d'autorisation" value={rule.scope} onChange={(e) => setRule({ ...rule, scope: e.target.value })} aria-label="Périmètre d'autorisation" />
          <div className="flex gap-1"><input className={fieldClass} placeholder="Seuil si connu" value={rule.value} onChange={(e) => setRule({ ...rule, value: e.target.value })} aria-label="Seuil de la règle" /><input className={`${fieldClass} !w-20`} placeholder="Devise" value={rule.currency} onChange={(e) => setRule({ ...rule, currency: e.target.value })} aria-label="Devise du seuil" /></div>
          <input className={fieldClass} type="date" value={rule.from} onChange={(e) => setRule({ ...rule, from: e.target.value })} aria-label="Début de validité de la règle" />
          <input className={fieldClass} type="date" value={rule.to} onChange={(e) => setRule({ ...rule, to: e.target.value })} aria-label="Fin de validité de la règle" />
          <input className={fieldClass} placeholder="Exceptions (séparées par ;)" value={rule.exceptions} onChange={(e) => setRule({ ...rule, exceptions: e.target.value })} aria-label="Exceptions de la règle" />
          <input className={fieldClass} placeholder="Justificatifs attendus (séparés par ;)" value={rule.docs} onChange={(e) => setRule({ ...rule, docs: e.target.value })} aria-label="Justificatifs attendus" />
        </div>
        <Button className="mt-1" size="sm" disabled={locked || !rule.text.trim() || !rule.source.trim()} onClick={() => {
          const sp = (v: string) => v.split(";").map((x) => x.trim()).filter(Boolean);
          patch({ rules: [...rules, { kind: rule.kind, text: rule.text.trim(), source: rule.source.trim(), basis: rule.basis, ...(rule.authority ? { authority_id: rule.authority } : {}), ...(rule.operation ? { operation: rule.operation } : {}), ...(rule.scope ? { scope: rule.scope } : {}), ...(rule.value.trim() ? { value: rule.value.trim(), ...(rule.currency.trim() ? { currency: rule.currency.trim() } : {}) } : {}), ...(rule.from ? { valid_from: rule.from } : {}), ...(rule.to ? { valid_to: rule.to } : {}), exceptions: sp(rule.exceptions), expected_documents: sp(rule.docs) }] });
          setRule({ ...rule, text: "", value: "", currency: "", source: "", operation: "", scope: "", exceptions: "", docs: "" });
        }}>Ajouter la règle</Button>
      </details>
      <details className="mt-2"><summary className="cursor-pointer text-sm font-medium">Comparaison procédure / pratique ({matrix.length})</summary>
        <table className="mt-1 w-full text-left text-sm"><thead><tr><th>Critère attendu</th><th>Déclaré</th><th>Observé</th><th>Issue</th><th>Explication</th></tr></thead>
          <tbody>{matrix.map((m, i) => <tr key={i}><td>{s(m.criterion)}</td><td>{s(m.declared)}</td><td>{s(m.observed)}</td><td>{{ match: "Concordance", gap: "Écart", unknown: "Inconnu" }[s(m.outcome)] ?? s(m.outcome)}</td><td>{s(m.explanation)}</td></tr>)}</tbody></table>
        <div className="mt-1 grid gap-2 md:grid-cols-6">
          <input className={fieldClass} placeholder="Critère attendu" value={mx.criterion} onChange={(e) => setMx({ ...mx, criterion: e.target.value })} aria-label="Critère attendu" />
          <input className={fieldClass} placeholder="Pratique déclarée" value={mx.declared} onChange={(e) => setMx({ ...mx, declared: e.target.value })} aria-label="Pratique déclarée (matrice)" />
          <input className={fieldClass} placeholder="Pratique observée" value={mx.observed} onChange={(e) => setMx({ ...mx, observed: e.target.value })} aria-label="Pratique observée (matrice)" />
          <select className={fieldClass} value={mx.outcome} onChange={(e) => setMx({ ...mx, outcome: e.target.value })} aria-label="Issue"><option value="unknown">Inconnu</option><option value="match">Concordance</option><option value="gap">Écart</option></select>
          <input className={fieldClass} placeholder="Explication" value={mx.explanation} onChange={(e) => setMx({ ...mx, explanation: e.target.value })} aria-label="Explication de l'écart" />
          <Button size="sm" disabled={locked || !mx.criterion.trim()} onClick={() => { patch({ matrix: [...matrix, { ...mx, criterion: mx.criterion.trim(), declared: mx.declared || null, observed: mx.observed || null, explanation: mx.explanation || null, source: "Auditeur" }] }); setMx({ criterion: "", declared: "", observed: "", outcome: "unknown", explanation: "" }); }}>Ajouter</Button>
        </div>
      </details>
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}

export { LINK_KINDS };
