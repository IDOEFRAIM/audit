"use client";

import { usePersistentState } from "@/lib/use-persistent";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { FormRow, Notice, Pill, Rail, TableShell } from "@/components/ds";
import { Drawer } from "@/components/ui/drawer";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { areaCls, s } from "./common";
import { FilterBar, NavContext, type P, fr, obj, rows, useFilter, useK, useKCall } from "./understanding-common";
import { Interviews } from "./understanding-interviews";
import { Responsibilities, Systems } from "./understanding-systems";
import { ProcessWorkbench } from "./process-flow";
import { ContradictionForm, Evidence, ProcedureCard } from "./understanding-forms";
import { Review, Risks } from "./understanding-review";

/**
 * Étape II — dossier de prise de connaissance de l'entité (entretiens, observations, procédures, processus, thèmes).
 * Le logiciel structure et vérifie ; l'auditeur observe, juge et valide. Aucune information absente n'est lue comme une
 * réponse négative ; une déclaration n'est jamais un contrôle efficace (évaluation = étape III, non développée ici).
 */
const TABS = [
  ["dossier", "Vue d'ensemble"], ["sheet", "Fiche de l'entité"], ["actors", "Organisation"], ["systems", "Systèmes"], ["resp", "Responsabilités"],
  ["interviews", "Entretiens"], ["observations", "Observations"], ["procedures", "Procédures"], ["processes", "Processus"],
  ["risks", "Risques"], ["items", "Points à approfondir"], ["themes", "Thèmes à documenter"],
  ["evidence", "Preuves"], ["review", "Revue, tableau de bord et exports"],
] as const;
type Tab = (typeof TABS)[number][0];
const LABELS = Object.fromEntries(TABS) as Record<Tab, string>;
const GROUPS: { title: string; keys: Tab[] }[] = [
  { title: "Connaître l'entité", keys: ["dossier", "sheet", "actors", "systems", "resp"] },
  { title: "Travaux de terrain", keys: ["interviews", "observations", "procedures", "processes"] },
  { title: "Analyser", keys: ["risks", "items", "themes"] },
  { title: "Preuves et revue", keys: ["evidence", "review"] },
];

export function UnderstandingView({ base, open, author }: { base: string; open: boolean; author: string }) {
  const [tab, setTab] = usePersistentState<Tab>(base, "knowledge-tab", "dossier");
  const who = author.trim();
  const canWrite = open && !!who;
  const rv = obj(useK(base, "review").data);
  const c = obj(obj(useK(base, "dossier").data).counts);
  const counts: Partial<Record<Tab, number>> = { actors: Number(c.actors ?? 0), interviews: Number(c.interviews ?? 0), observations: Number(c.observations ?? 0), procedures: Number(c.procedures ?? 0), processes: Number(c.processes ?? 0), evidence: Number(c.evidence ?? 0), items: Number(c.open_items ?? 0) };
  return (
    <NavContext.Provider value={(t) => setTab(t as Tab)}>
    <div className="space-y-4" data-testid="understanding-view">
      {rv.status === "validated" && (
        <p role="status" className={`rounded border p-2 text-sm ${rv.needs_review === true ? "border-amber-400 bg-amber-50 text-amber-900" : "border-green-300 bg-green-50 text-green-900"}`}>
          {rv.needs_review === true
            ? `Dossier validé (v${s(rv.version)}) puis modifié (${Array.isArray(rv.changed_modules) ? (rv.changed_modules as string[]).join(", ") : ""}) : une nouvelle revue est requise (onglet Revue).`
            : `Dossier validé (v${s(rv.version)}) par ${s(rv.validated_by)} : toute modification imposera une nouvelle revue.`}
        </p>
      )}
      {!who && <p className="text-xs text-amber-700">Renseignez le champ Intervenant (barre du haut) pour saisir.</p>}
      <div className={tab === "processes" ? "grid gap-3" : "grid gap-4 lg:grid-cols-[13.5rem_minmax(0,1fr)]"}>
        {tab === "processes" ? (
          <div className="flex items-center gap-3">
            <Button size="sm" variant="outline" onClick={() => setTab("dossier")}>← Prise de connaissance</Button>
            <h2 className="text-base font-semibold text-navy-900">Cartographie des processus</h2>
          </div>
        ) : <Rail
          label="Modules de la prise de connaissance" value={tab} onChange={setTab}
          groups={GROUPS.map((g) => ({ title: g.title, items: g.keys.map((k) => ({ key: k, label: LABELS[k], count: counts[k], tone: k === "items" && Number(counts[k] ?? 0) > 0 ? ("attention" as const) : undefined })) }))}
        />}
        <div className="min-w-0 space-y-3">
          {tab !== "processes" && <h2 className="text-base font-semibold text-navy-900">{LABELS[tab]}</h2>}
      {tab === "dossier" && <Dossier base={base} />}
      {tab === "sheet" && <Sheet base={base} canWrite={canWrite} who={who} />}
      {tab === "actors" && <Actors base={base} canWrite={canWrite} who={who} />}
      {tab === "interviews" && <Interviews base={base} canWrite={canWrite} who={who} />}
      {tab === "observations" && <Observations base={base} canWrite={canWrite} who={who} />}
      {tab === "procedures" && <Procedures base={base} canWrite={canWrite} who={who} />}
      {tab === "processes" && <Processes base={base} canWrite={canWrite} who={who} />}
      {tab === "themes" && <Themes base={base} />}
      {tab === "items" && <Items base={base} canWrite={canWrite} who={who} />}
      {tab === "evidence" && <Evidence base={base} canWrite={canWrite} who={who} />}
      {tab === "systems" && <Systems base={base} canWrite={canWrite} who={who} />}
      {tab === "resp" && <Responsibilities base={base} canWrite={canWrite} who={who} />}
      {tab === "risks" && <Risks base={base} canWrite={canWrite} who={who} />}
      {tab === "review" && <Review base={base} canWrite={canWrite} who={who} />}
        </div>
      </div>
    </div>
    </NavContext.Provider>
  );
}


function Dossier({ base }: { base: string }) {
  const q = useK(base, "dossier");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const c = obj(d.counts);
  const imp = obj(d.planning_impact);
  return (
    <div className="space-y-3">
      <Card>
        <CardTitle>Dossier de prise de connaissance</CardTitle>
        <dl className="mt-2 grid grid-cols-2 gap-2 text-sm md:grid-cols-4">
          {[["Acteurs", c.actors], ["Entretiens", c.interviews], ["Observations", c.observations], ["Procédures", c.procedures], ["Processus", c.processes], ["Preuves", c.evidence], ["Points ouverts", c.open_items], ["Contradictions ouvertes", c.contradictions_open]].map(([k, v]) => (
            <div key={String(k)}><dt className="text-xs text-slate-500">{String(k)}</dt><dd className="font-semibold">{s(v, "0")}</dd></div>
          ))}
        </dl>
      </Card>
      <Card>
        <CardTitle>Lacunes explicites</CardTitle>
        {Array.isArray(d.gaps) && d.gaps.length ? <ul className="mt-2 list-disc pl-5 text-sm">{(d.gaps as string[]).map((g) => <li key={g}>{g}</li>)}</ul> : <p className="text-sm text-slate-600">Aucune lacune relevée.</p>}
      </Card>
      <Card>
        <CardTitle>Impact sur la planification (indicatif)</CardTitle>
        <p className="mt-1 text-sm">{imp.review_suggested ? "Une révision de la planification peut être utile : voir les éléments ci-dessous." : "Aucun impact identifié à ce stade."}</p>
        <ul className="mt-2 list-disc pl-5 text-sm">
          {rows(imp.cycles_excluded_but_worked).map((x) => <li key={s(x.cycle_key)}>{s(x.message)} ({s(x.cycle_key)})</li>)}
          {(imp.documents_requested_not_in_checklist as string[] | undefined)?.map((x) => <li key={x}>Document demandé absent de la checklist : {x}</li>)}
          {(imp.risk_proposals_to_examine as string[] | undefined)?.length ? <li>{(imp.risk_proposals_to_examine as string[]).length} proposition(s) de risque à examiner dans le registre.</li> : null}
        </ul>
      </Card>
      <p className="text-xs text-slate-500">{s(d.note)}</p>
    </div>
  );
}

function Sheet({ base, canWrite, who }: P) {
  const q = useK(base, "sheet");
  const call = useKCall(base);
  const [edit, setEdit] = useState<Record<string, string>>({});
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">Les informations déjà saisies dans la planification sont reprises (origine indiquée). Une information manquante reste « inconnue » : rien n&apos;est inventé.</p>
      {rows(d.fields).map((f) => {
        const k = s(f.key);
        const val = edit[k] ?? (f.value ? String(f.value) : "");
        return (
          <Card key={k}>
            <div className="flex items-center justify-between"><CardTitle>{s(f.label)}</CardTitle><Badge>{f.status === "filled" ? `Renseigné (${s(f.origin, "—")})` : f.status === "not_applicable" ? "Non applicable" : "Inconnu"}</Badge></div>
            <textarea className={areaCls} value={val} disabled={!canWrite} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} aria-label={s(f.label)} />
            <div className="mt-1 flex gap-2">
              <Button size="sm" disabled={!canWrite || !val.trim() || call.isPending} onClick={() => call.mutate({ path: `sheet/${k}`, method: "PUT", json: { author: who, value: val, source: "Saisie de l'auditeur" } })}>Enregistrer</Button>
              <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: `sheet/${k}`, method: "PUT", json: { author: who, status: "unknown" } })}>Marquer inconnu</Button>
            </div>
          </Card>
        );
      })}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Actors({ base, canWrite, who }: P) {
  const q = useK(base, "actors");
  const call = useKCall(base);
  const flt = useFilter();
  const [name, setName] = useState("");
  const [kind, setKind] = useState("person");
  const [creating, setCreating] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const list = rows(d.actors).filter((a) => flt.match(s(a.name)));
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <input className={`${fieldClass} !w-64`} placeholder="Rechercher un acteur…" aria-label="Recherche" value={flt.text} onChange={(e) => flt.setText(e.target.value)} />
        <Button size="sm" disabled={!canWrite} onClick={() => setCreating(true)}>Ajouter un acteur</Button>
      </div>
      {rows(d.actors).length === 0 ? <EmptyBox>Aucun acteur enregistré. Ajoutez les directions, services, fonctions et personnes de l&apos;entité auditée.</EmptyBox> : (
        <TableShell label="Acteurs" maxHeight="calc(100vh - 16rem)">
          <table className="w-full text-sm"><thead><tr><th className="py-1.5">Nom</th><th>Type</th><th>Rattachement</th></tr></thead>
            <tbody>{list.map((a) => <tr key={s(a.id)}><td className="py-1.5 font-medium">{s(a.name)}</td><td className="text-xs text-slate-600">{fr(a.kind)}</td><td className="text-xs text-slate-600">{a.parent_id ? "Rattaché" : "—"}</td></tr>)}
              {list.length === 0 && <tr><td colSpan={3} className="py-3 text-xs text-slate-500">Aucun acteur ne correspond à la recherche.</td></tr>}</tbody></table>
        </TableShell>
      )}
      <p className="text-xs text-slate-500">{rows(d.auditors).length} auditeur(s) du cabinet restent dans le référentiel de l&apos;équipe : {s(d.note)}</p>
      <Drawer open={creating} title="Ajouter un acteur de l'entité auditée" onClose={() => setCreating(false)}>
        <div className="space-y-3">
          <FormRow label="Nom" required hint="Personne, fonction, service…"><input className={fieldClass} value={name} onChange={(e) => setName(e.target.value)} /></FormRow>
          <FormRow label="Type"><select className={fieldClass} value={kind} onChange={(e) => setKind(e.target.value)}>
            {[["direction", "Direction"], ["department", "Département"], ["service", "Service"], ["function", "Fonction"], ["person", "Personne"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select></FormRow>
          <div className="flex gap-2">
            <Button disabled={!canWrite || !name.trim() || call.isPending} onClick={() => call.mutate({ path: "actors", json: { author: who, name: name.trim(), kind } }, { onSuccess: () => { setName(""); setCreating(false); } })}>Ajouter l&apos;acteur</Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>Annuler</Button>
          </div>
          {call.error != null && <ErrorBox error={call.error} />}
        </div>
      </Drawer>
    </div>
  );
}

const COMPARISON: Record<string, string> = { match: "Concordance", partial: "Concordance partielle", divergence: "Divergence", insufficient: "Information insuffisante", na: "Non applicable" };

function Observations({ base, canWrite, who }: P) {
  const q = useK(base, "observations");
  const pc = useK(base, "processes");
  const ev = useK(base, "evidence");
  const flt = useFilter();
  const call = useKCall(base);
  const init = { title: "", cycle: "", process: "", activity: "", expected: "", declared: "", observed: "", comparison: "insufficient", note: "", controls: "", docs: "", exceptions: "", limits: "", evidence: "" };
  const [f, setF] = useState(init);
  const [creating, setCreating] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const list = (v: string) => v.split(";").map((x) => x.trim()).filter(Boolean);
  const save = () => call.mutate({ path: "observations", json: {
    author: who, title: f.title.trim(), ...(f.cycle ? { cycle_key: f.cycle } : {}), ...(f.process ? { process_id: f.process } : {}), ...(f.activity ? { activity: f.activity } : {}),
    expected_practice: f.expected || undefined, declared_practice: f.declared || undefined, observed_practice: f.observed || undefined,
    comparison: f.comparison, comparison_note: f.note || undefined, controls_observed: list(f.controls), documents_seen: list(f.docs), exceptions: list(f.exceptions),
    limits: f.limits || undefined, ...(f.evidence ? { evidence_ids: [f.evidence] } : {}),
  } }, { onSuccess: () => setF(init) });
  const FORM = (
    <div className="space-y-3">
      <p className="text-xs text-slate-500">Une observation ponctuelle ne se généralise pas à l&apos;ensemble des transactions.</p>
      <div className="grid gap-2 md:grid-cols-2">
        <FormRow label="Intitulé" required><input className={fieldClass} value={f.title} onChange={(e) => set("title", e.target.value)} /></FormRow>
        <FormRow label="Cycle"><select className={fieldClass} value={f.cycle} onChange={(e) => set("cycle", e.target.value)}><option value="">Non précisé</option>{Object.entries(CYCLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></FormRow>
        <FormRow label="Processus observé"><select className={fieldClass} value={f.process} onChange={(e) => set("process", e.target.value)}><option value="">Aucun</option>{rows(pc.data).map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.title)}</option>)}</select></FormRow>
        <FormRow label="Activité observée"><input className={fieldClass} value={f.activity} onChange={(e) => set("activity", e.target.value)} /></FormRow>
      </div>
      <FormRow label="Pratique observée" hint="Ce que vous avez vu, sans interprétation."><textarea className={areaCls} value={f.observed} onChange={(e) => set("observed", e.target.value)} /></FormRow>
      <FormRow label="Comparaison avec l'entretien">
        <select className={fieldClass} value={f.comparison} onChange={(e) => set("comparison", e.target.value)}>{Object.entries(COMPARISON).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      </FormRow>
      <FormRow label="Explication" hint="Obligatoire en cas de divergence."><textarea className={areaCls} value={f.note} onChange={(e) => set("note", e.target.value)} /></FormRow>
      <details className="rounded-md border border-slate-200 px-3 py-2">
        <summary className="cursor-pointer select-none text-sm font-medium text-slate-700">Pratiques attendue et déclarée, contrôles, documents, exceptions, limites (complémentaire)</summary>
        <div className="mt-2 space-y-2">
          <FormRow label="Pratique attendue (procédure)"><textarea className={areaCls} value={f.expected} onChange={(e) => set("expected", e.target.value)} /></FormRow>
          <FormRow label="Pratique déclarée"><textarea className={areaCls} value={f.declared} onChange={(e) => set("declared", e.target.value)} /></FormRow>
          <FormRow label="Contrôles observés" hint="Séparez-les par un point-virgule."><input className={fieldClass} value={f.controls} onChange={(e) => set("controls", e.target.value)} /></FormRow>
          <FormRow label="Documents consultés" hint="Séparez-les par un point-virgule."><input className={fieldClass} value={f.docs} onChange={(e) => set("docs", e.target.value)} /></FormRow>
          <FormRow label="Exceptions" hint="Séparez-les par un point-virgule."><input className={fieldClass} value={f.exceptions} onChange={(e) => set("exceptions", e.target.value)} /></FormRow>
          <FormRow label="Limites de l'observation"><textarea className={areaCls} value={f.limits} onChange={(e) => set("limits", e.target.value)} /></FormRow>
          <FormRow label="Preuve associée"><select className={fieldClass} value={f.evidence} onChange={(e) => set("evidence", e.target.value)}><option value="">Aucune</option>{rows(ev.data).map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.title)}</option>)}</select></FormRow>
        </div>
      </details>
      <div className="flex gap-2">
        <Button disabled={!canWrite || !f.title.trim() || call.isPending} onClick={() => { save(); setCreating(false); }}>Enregistrer l&apos;observation</Button>
        <Button variant="ghost" onClick={() => setCreating(false)}>Annuler</Button>
      </div>
      {call.error != null && <ErrorBox error={call.error} />}
    </div>
  );
  const shown = rows(q.data).filter((o) => flt.match(`${s(o.title)} ${s(o.observed_practice, "")} ${s(o.declared_practice, "")}`, s(o.cycle_key, ""), s(o.comparison)));
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <FilterBar flt={flt} statuses={COMPARISON} />
        <Button size="sm" disabled={!canWrite} onClick={() => setCreating(true)}>Nouvelle observation</Button>
      </div>
      {rows(q.data).length === 0 ? <EmptyBox>Aucune observation enregistrée. Une observation compare ce que vous avez vu à ce qui a été déclaré en entretien.</EmptyBox> : (
        <TableShell label="Observations" maxHeight="calc(100vh - 17rem)">
          <table className="w-full text-sm">
            <thead><tr><th className="py-1.5">Observation</th><th>Cycle</th><th>Comparaison</th><th>Déclaré</th><th>Observé</th></tr></thead>
            <tbody>
              {shown.map((o) => (
                <tr key={s(o.id)} className="align-top">
                  <td className="py-2 font-medium">{s(o.title)}{o.limits ? <span className="block text-xs font-normal text-slate-500">Limites : {s(o.limits)}</span> : null}</td>
                  <td className="py-2 text-xs text-slate-600">{CYCLE[s(o.cycle_key, "")] ?? "—"}</td>
                  <td className="py-2"><Pill tone={o.comparison === "divergence" ? "error" : o.comparison === "match" ? "ok" : o.comparison === "partial" ? "attention" : "neutral"}>{COMPARISON[s(o.comparison)] ?? s(o.comparison)}</Pill></td>
                  <td className="max-w-56 py-2 text-xs text-slate-700">{s(o.declared_practice)}</td>
                  <td className="max-w-56 py-2 text-xs text-slate-700">{s(o.observed_practice)}</td>
                </tr>
              ))}
              {shown.length === 0 && <tr><td colSpan={5} className="py-3 text-xs text-slate-500">Aucune observation ne correspond aux filtres.</td></tr>}
            </tbody>
          </table>
        </TableShell>
      )}
      <Drawer open={creating} title="Nouvelle fiche d'observation" onClose={() => setCreating(false)}>{FORM}</Drawer>
    </div>
  );
}

const PROC: Record<string, string> = { written: "Écrite", unwritten: "Non écrite", partial: "Partiellement formalisée", unknown: "Inconnue", obsolete: "Obsolète", na: "Non applicable" };

function Procedures({ base, canWrite, who }: P) {
  const q = useK(base, "procedures");
  const flt = useFilter();
  const call = useKCall(base);
  const [f, setF] = useState({ title: "", status: "unknown", cycle: "", version: "", manual: "" });
  const [creating, setCreating] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <FilterBar flt={flt} statuses={PROC} />
        <Button size="sm" disabled={!canWrite} onClick={() => setCreating(true)}>Enregistrer une procédure</Button>
      </div>
      {rows(d.procedures).length === 0 && <EmptyBox>Aucune procédure enregistrée. Une procédure écrite décrit ce que l&apos;entité dit faire ; elle ne prouve pas que c&apos;est fait.</EmptyBox>}
      {rows(d.procedures).filter((p) => flt.match(`${s(p.title)} ${s(p.code, "")}`, s(p.cycle_key, ""), s(p.status))).map((p) => <ProcedureCard key={s(p.id)} base={base} p={p} canWrite={canWrite} who={who} />)}
      <p className="text-xs text-slate-500">{s(d.note)}</p>
      <Drawer open={creating} title="Enregistrer une procédure" onClose={() => setCreating(false)}>
        <div className="space-y-3">
          <FormRow label="Intitulé" required><input className={fieldClass} value={f.title} onChange={(e) => set("title", e.target.value)} /></FormRow>
          <FormRow label="Statut de formalisation"><select className={fieldClass} value={f.status} onChange={(e) => set("status", e.target.value)}>{Object.entries(PROC).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></FormRow>
          <FormRow label="Cycle"><select className={fieldClass} value={f.cycle} onChange={(e) => set("cycle", e.target.value)}><option value="">Non précisé</option>{Object.entries(CYCLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></FormRow>
          <details className="rounded-md border border-slate-200 px-3 py-2"><summary className="cursor-pointer select-none text-sm font-medium text-slate-700">Version et manuel associé (facultatif)</summary>
            <div className="mt-2 space-y-2"><FormRow label="Version"><input className={fieldClass} value={f.version} onChange={(e) => set("version", e.target.value)} /></FormRow><FormRow label="Manuel associé"><input className={fieldClass} value={f.manual} onChange={(e) => set("manual", e.target.value)} /></FormRow></div>
          </details>
          <div className="flex gap-2">
            <Button disabled={!canWrite || !f.title.trim() || call.isPending} onClick={() => call.mutate({ path: "procedures", json: { author: who, title: f.title.trim(), status: f.status, ...(f.cycle ? { cycle_key: f.cycle } : {}), ...(f.version ? { version: f.version } : {}), ...(f.manual ? { manual_ref: f.manual } : {}) } }, { onSuccess: () => { setF({ title: "", status: "unknown", cycle: "", version: "", manual: "" }); setCreating(false); } })}>Enregistrer la procédure</Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>Annuler</Button>
          </div>
          {call.error != null && <ErrorBox error={call.error} />}
        </div>
      </Drawer>
    </div>
  );
}

const CYCLE: Record<string, string> = { purchases: "Achats", sales: "Ventes", treasury: "Trésorerie", payroll: "Paie", taxes: "Fiscalité", accounting: "Comptabilité", inventory: "Stocks", fixed_assets: "Immobilisations" };

function Processes({ base, canWrite, who }: P) {
  const q = useK(base, "processes");
  const t = useK(base, "process-templates");
  const call = useKCall(base);
  const [title, setTitle] = useState("");
  const [tpl, setTpl] = useState("");
  const [just, setJust] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const templates = Object.keys(obj(obj(t.data).templates));
  const list = rows(q.data);
  const cur = list.find((x) => x.id === sel) ?? list[0] ?? null;
  return (
    <div className="space-y-3" data-testid="process-studio">
      <div className="grid gap-3 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <div className="space-y-2">
          <Button size="sm" className="w-full" disabled={!canWrite} onClick={() => setCreating(true)}>Nouvelle cartographie</Button>
          <ul aria-label="Cartographies" className="divide-y divide-slate-100 rounded-md border border-slate-200 bg-white">
            {list.map((p) => {
              const on = cur?.id === p.id;
              return (
                <li key={s(p.id)}>
                  <button type="button" aria-current={on ? "true" : undefined} onClick={() => { setSel(s(p.id)); setJust(""); }} className={`block w-full border-l-2 px-3 py-2 text-left ${on ? "border-navy-800 bg-navy-50" : "border-transparent hover:bg-slate-50"}`}>
                    <span className="block text-sm font-medium text-slate-900">{s(p.title)}</span>
                    <span className="mt-0.5 flex items-center gap-2 text-[11px] text-slate-600"><Pill tone={p.status === "validated" ? "ok" : "neutral"}>{fr(p.status)}</Pill>v{s(p.version)} · {rows(p.nodes).length} activités</span>
                  </button>
                </li>
              );
            })}
            {list.length === 0 && <li className="px-3 py-3 text-xs text-slate-500">Aucun processus cartographié.</li>}
          </ul>
        </div>
        <div className="min-w-0 space-y-2">
          {cur ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-navy-900">{s(cur.title)} <span className="ml-1 text-xs font-normal text-slate-500">version {s(cur.version)}{cur.validated_by ? ` · validée par ${s(cur.validated_by)} (déclaratif)` : ""}</span></h3>
                <div className="flex flex-wrap items-center gap-2">
                  <input className={`${fieldClass} !h-8 !w-64 !text-xs`} aria-label="Justification de la validation" placeholder="Justification de la validation (10 caractères au moins)" value={just} onChange={(e) => setJust(e.target.value)} />
                  <Button size="sm" variant="outline" disabled={!canWrite || cur.status === "validated" || just.trim().length < 10 || call.isPending} onClick={() => call.mutate({ path: `processes/${s(cur.id)}/validate`, json: { author: who, justification: just.trim() } }, { onSuccess: () => setJust("") })}>Valider (déclaratif)</Button>
                </div>
              </div>
              {cur.status === "validated" && <Notice tone="attention" title={`Cartographie validée (version ${s(cur.version)})`}>Toute modification du contenu archive cette version et la repasse en brouillon : elle devra être validée à nouveau. Un simple déplacement d&apos;une activité dans le même couloir ne change rien.</Notice>}
              <ProcessWorkbench key={s(cur.id)} base={base} p={cur} canWrite={canWrite} who={who} studio />
            </>
          ) : <EmptyBox>Aucune cartographie. Créez-en une vierge ou à partir d&apos;un modèle de cycle.</EmptyBox>}
        </div>
      </div>
      {call.error != null && <ErrorBox error={call.error} />}
      <p className="text-xs text-slate-500">Le graphe (glisser-déposer, zoom, couloirs) et la table éditent le même modèle, enregistré explicitement. La validation est une décision déclarative de l&apos;auditeur, justifiée par lui.</p>
      <Drawer open={creating} title="Nouvelle cartographie" onClose={() => setCreating(false)}>
        <div className="space-y-3">
          <p className="text-xs text-slate-500">{s(obj(t.data).note)}</p>
          <FormRow label="Intitulé du processus" required><input className={fieldClass} value={title} onChange={(e) => setTitle(e.target.value)} /></FormRow>
          <FormRow label="Point de départ"><select className={fieldClass} value={tpl} onChange={(e) => setTpl(e.target.value)}><option value="">Cartographie vierge</option>{templates.map((k) => <option key={k} value={k}>Modèle : {CYCLE[k] ?? k}</option>)}</select></FormRow>
          <div className="flex gap-2">
            <Button disabled={!canWrite || !title.trim() || call.isPending} onClick={() => call.mutate({ path: "processes", json: { author: who, title: title.trim(), ...(tpl ? { template_key: tpl } : {}) } }, { onSuccess: (r) => { setTitle(""); setCreating(false); const id = s(obj(r).id, ""); if (id) setSel(id); } })}>Créer la cartographie</Button>
            <Button variant="ghost" onClick={() => setCreating(false)}>Annuler</Button>
          </div>
        </div>
      </Drawer>
    </div>
  );
}

const STATE_TONE: Record<string, string> = { not_filled: "Non renseigné", declarative: "Déclaratif", corroborated: "Corroboré", from_control_test: "Issu d'un test", not_applicable: "Non applicable" };

function Themes({ base }: { base: string }) {
  const q = useK(base, "qci-contract");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">{s(d.note)} {s(d.reminder)}</p>
      <table className="w-full text-left text-sm">
        <thead><tr><th>N°</th><th>Information à recueillir</th><th>État</th><th>Contradictions</th></tr></thead>
        <tbody>{rows(d.themes).map((t) => <tr key={s(t.key)}><td>{s(t.number)}</td><td>{s(t.information)}</td><td>{STATE_TONE[s(t.answer_state)] ?? s(t.answer_state)}</td><td>{Array.isArray(t.contradictions_open) ? t.contradictions_open.length : 0}</td></tr>)}</tbody>
      </table>
      <p className="text-xs text-slate-500">{s(d.illustrative)}</p>
    </div>
  );
}

function Items({ base, canWrite, who }: P) {
  const q = useK(base, "items");
  const call = useKCall(base);
  const [res, setRes] = useState<Record<string, string>>({});
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2">
      <ContradictionForm base={base} canWrite={canWrite} who={who} />
      {rows(q.data).length === 0 && <EmptyBox>Aucun point à approfondir, demande documentaire ni contradiction.</EmptyBox>}
      {rows(q.data).map((i) => (
        <Card key={s(i.id)}>
          <div className="flex items-center justify-between"><CardTitle>{s(i.title)}</CardTitle><Badge>{fr(i.kind)} · {fr(i.status)}</Badge></div>
          {(i.status === "open" || i.status === "in_progress") && (
            <div className="mt-1 flex gap-2">
              <input className={fieldClass} placeholder="Résolution motivée (10 caractères au moins)" value={res[s(i.id)] ?? ""} onChange={(e) => setRes({ ...res, [s(i.id)]: e.target.value })} />
              <Button size="sm" disabled={!canWrite || (res[s(i.id)] ?? "").trim().length < 10 || call.isPending} onClick={() => call.mutate({ path: `items/${s(i.id)}`, method: "PATCH", json: { author: who, status: "resolved", resolution: res[s(i.id)] } })}>Clore</Button>
            </div>
          )}
        </Card>
      ))}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}
