"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE } from "@/lib/api";
import { areaCls, s } from "./common";
import { FilterBar, NavContext, type P, fr, obj, rows, useFilter, useK, useKCall } from "./understanding-common";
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
  ["dossier", "Synthèse"], ["sheet", "Fiche de l'entité"], ["actors", "Organisation"], ["interviews", "Entretiens"],
  ["observations", "Observations"], ["procedures", "Procédures"], ["processes", "Processus"], ["themes", "Thèmes à documenter"],
  ["items", "Points à approfondir"], ["evidence", "Preuves"], ["systems", "Systèmes"], ["resp", "Responsabilités"], ["risks", "Risques"], ["review", "Revue, tableau de bord et exports"],
] as const;
type Tab = (typeof TABS)[number][0];

export function UnderstandingView({ base, open, author }: { base: string; open: boolean; author: string }) {
  const [tab, setTab] = useState<Tab>("dossier");
  const who = author.trim();
  const canWrite = open && !!who;
  const rv = obj(useK(base, "review").data);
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
      <nav className="flex flex-wrap gap-1" aria-label="Modules de la prise de connaissance">
        {TABS.map(([k, label]) => (
          <Button key={k} size="sm" variant={tab === k ? "primary" : "outline"} onClick={() => setTab(k)}>{label}</Button>
        ))}
      </nav>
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
  const [name, setName] = useState("");
  const [kind, setKind] = useState("person");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  return (
    <div className="space-y-3">
      <Card>
        <CardTitle>Ajouter un acteur de l&apos;entité auditée</CardTitle>
        <div className="mt-2 flex flex-wrap gap-2">
          <input className={fieldClass + " max-w-xs"} placeholder="Nom (personne, fonction, service…)" value={name} onChange={(e) => setName(e.target.value)} />
          <select className={fieldClass + " max-w-40"} value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Type">
            {[["direction", "Direction"], ["department", "Département"], ["service", "Service"], ["function", "Fonction"], ["person", "Personne"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <Button size="sm" disabled={!canWrite || !name.trim() || call.isPending} onClick={() => call.mutate({ path: "actors", json: { author: who, name: name.trim(), kind } }, { onSuccess: () => setName("") })}>Ajouter</Button>
        </div>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      {rows(d.actors).length === 0 ? <EmptyBox>Aucun acteur enregistré.</EmptyBox> : (
        <ul className="space-y-1 text-sm">{rows(d.actors).map((a) => <li key={s(a.id)}><b>{s(a.name)}</b> — {fr(a.kind)}{a.parent_id ? " (rattaché)" : ""}</li>)}</ul>
      )}
      <p className="text-xs text-slate-500">{rows(d.auditors).length} auditeur(s) du cabinet restent dans le référentiel de l&apos;équipe : {s(d.note)}</p>
    </div>
  );
}

function Interviews({ base, canWrite, who }: P) {
  const q = useK(base, "interviews");
  const g = useK(base, "guides");
  const act = useK(base, "actors");
  const ev = useK(base, "evidence");
  const cal = useK(base, "calendar");
  const flt = useFilter();
  const call = useKCall(base);
  const [f, setF] = useState({ title: "", guide: "", who: "", cycle: "", docs: "", date: "", lead: "" });
  const [answers, setAnswers] = useState<Record<string, { a?: string; by?: string; ctl?: string; ev?: string; rt?: string }>>({});
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const actors = rows(obj(act.data).actors);
  const evid = rows(ev.data);
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const create = () => call.mutate({ path: "interviews", json: {
    author: who, title: f.title.trim(), ...(f.guide ? { guide_key: f.guide } : {}), ...(f.who ? { interviewee_id: f.who } : {}),
    ...(f.cycle ? { cycle_keys: [f.cycle] } : {}), ...(f.docs.trim() ? { documents_requested: f.docs.split(";").map((x) => x.trim()).filter(Boolean) } : {}),
    ...(f.date ? { planned_date: f.date } : {}), ...(f.lead ? { lead_auditor_id: f.lead } : {}),
  } }, { onSuccess: () => setF({ title: "", guide: "", who: "", cycle: "", docs: "", date: "", lead: "" }) });
  return (
    <div className="space-y-3">
      <Card>
        <CardTitle>Préparer un entretien</CardTitle>
        <p className="text-xs text-slate-500">Les guides sont des questions ouvertes adaptées du référentiel QCI : elles servent à comprendre les pratiques, pas à noter le contrôle interne.</p>
        <div className="mt-2 grid gap-2 md:grid-cols-3">
          <input className={fieldClass} placeholder="Intitulé" value={f.title} onChange={(e) => set("title", e.target.value)} aria-label="Intitulé de l'entretien" />
          <select className={fieldClass} value={f.guide} onChange={(e) => set("guide", e.target.value)} aria-label="Guide">
            <option value="">Sans guide</option>
            {rows(g.data).map((x) => <option key={s(x.key)} value={s(x.key)}>{s(x.label)}</option>)}
          </select>
          <select className={fieldClass} value={f.who} onChange={(e) => set("who", e.target.value)} aria-label="Personne interrogée"><option value="">Personne interrogée…</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
          <select className={fieldClass} value={f.cycle} onChange={(e) => set("cycle", e.target.value)} aria-label="Cycle de l'entretien"><option value="">Cycle…</option>{Object.entries(CYCLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select className={fieldClass} value="" onChange={(e) => { const t = rows(cal.data).find((x) => x.id === e.target.value); if (t) setF({ ...f, date: s(t.start_date, ""), lead: s(t.owner_id, "") }); }} aria-label="Tâche du calendrier de la mission"><option value="">Date depuis le calendrier de la mission…</option>{rows(cal.data).map((t) => <option key={s(t.id)} value={s(t.id)}>{s(t.start_date, "sans date")} — {s(t.title)}{t.owner ? ` (${s(t.owner)})` : ""}</option>)}</select>
          <input className={fieldClass} type="date" value={f.date} onChange={(e) => set("date", e.target.value)} aria-label="Date prévue" />
          <input className={fieldClass} placeholder="Documents à demander (séparés par ;)" value={f.docs} onChange={(e) => set("docs", e.target.value)} aria-label="Documents à demander" />
        </div>
        <Button className="mt-2" size="sm" disabled={!canWrite || !f.title.trim() || call.isPending} onClick={create}>Créer</Button>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      <FilterBar flt={flt} statuses={{ planned: "Prévu", held: "Tenu", reviewed: "Revu", cancelled: "Annulé" }} />
      {rows(q.data).length === 0 && <EmptyBox>Aucun entretien enregistré.</EmptyBox>}
      {rows(q.data).filter((iv) => flt.match(`${s(iv.title)} ${rows(iv.questions).map((x) => s(x.text, "")).join(" ")}`, (iv.cycle_keys as string[] | undefined)?.[0], s(iv.status))).map((iv) => (
        <Card key={s(iv.id)}>
          <div className="flex items-center justify-between gap-2">
            <CardTitle>{s(iv.title)}</CardTitle>
            <span className="flex items-center gap-2"><a className="text-xs underline" href={`${API_BASE}${base}/knowledge/interviews/${s(iv.id)}/minutes.pdf`} target="_blank" rel="noreferrer">Compte rendu (PDF)</a><Badge>{iv.status === "planned" ? "Prévu" : fr(iv.status)}</Badge>
              {iv.status === "planned" && <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: `interviews/${s(iv.id)}`, method: "PATCH", json: { author: who, status: "held", actual_date: new Date().toISOString().slice(0, 10) } })}>Marquer comme tenu</Button>}
              {iv.status === "held" && <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: `interviews/${s(iv.id)}`, method: "PATCH", json: { author: who, status: "reviewed" } })}>Marquer comme revu</Button>}
            </span>
          </div>
          {Array.isArray(iv.documents_requested) && (iv.documents_requested as string[]).length > 0 && <p className="text-xs text-slate-500">Documents demandés : {(iv.documents_requested as string[]).join(" ; ")}</p>}
          {rows(iv.questions).map((qq) => {
            const k = `${s(iv.id)}:${s(qq.id)}`;
            const cur = answers[k] ?? {};
            const val = cur.a ?? (qq.answer ? String(qq.answer) : "");
            const upd = (p: object) => setAnswers({ ...answers, [k]: { ...cur, ...p } });
            return (
              <div key={k} className="mt-2 border-t border-slate-100 pt-2 text-sm">
                <p>{s(qq.text)} {Array.isArray(qq.theme_keys) && qq.theme_keys.length ? <span className="text-xs text-slate-500">[{(qq.theme_keys as string[]).join(", ")}]</span> : null}</p>
                <textarea className={areaCls} value={val} disabled={!canWrite} onChange={(e) => upd({ a: e.target.value })} aria-label={`Réponse : ${s(qq.text)}`} />
                <div className="flex flex-wrap gap-2">
                  <input className={`${fieldClass} !w-44`} placeholder="Personne ayant répondu" value={cur.by ?? s(qq.answered_by, "")} onChange={(e) => upd({ by: e.target.value })} aria-label={`Personne ayant répondu : ${s(qq.text)}`} />
                  <input className={`${fieldClass} !w-56`} placeholder="Contrôles déclarés (séparés par ;)" value={cur.ctl ?? ""} onChange={(e) => upd({ ctl: e.target.value })} aria-label={`Contrôles déclarés : ${s(qq.text)}`} />
                  <select className={`${fieldClass} !w-48`} value={cur.ev ?? ""} onChange={(e) => upd({ ev: e.target.value })} aria-label={`Preuve associée : ${s(qq.text)}`}><option value="">Preuve associée…</option>{evid.map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.title)}</option>)}</select>
                </div>
                <input className={`${fieldClass} mt-1 !w-full`} placeholder="Intitulé du risque ou du signal (facultatif ; par défaut : la question)" value={cur.rt ?? ""} onChange={(e) => upd({ rt: e.target.value })} aria-label={`Intitulé du risque : ${s(qq.text)}`} />
                <div className="mt-1 flex flex-wrap gap-2">
                  <Button size="sm" disabled={!canWrite || !val.trim() || call.isPending} onClick={() => call.mutate({ path: `interviews/${s(iv.id)}/questions/${s(qq.id)}`, method: "PUT", json: { author: who, answer: val, answered_by: (cur.by ?? s(qq.answered_by, "")) || "Interlocuteur", ...(cur.ctl?.trim() ? { structured: { controls_declared: cur.ctl.split(";").map((x) => x.trim()).filter(Boolean) } } : {}), ...(cur.ev ? { evidence_ids: [cur.ev] } : {}) } })}>Enregistrer la déclaration</Button>
                  <Button size="sm" variant="outline" disabled={!canWrite || !val.trim() || call.isPending} onClick={() => call.mutate({ path: "convert", json: { author: who, source: { kind: "interview", id: s(iv.id), ref: s(qq.id) }, target: "to_deepen", title: s(qq.text).slice(0, 200) } })}>Point à approfondir</Button>
                  <Button size="sm" variant="outline" disabled={!canWrite || !val.trim() || call.isPending} onClick={() => call.mutate({ path: "convert", json: { author: who, source: { kind: "interview", id: s(iv.id), ref: s(qq.id) }, target: "doc_request", title: `Document à obtenir : ${s(qq.text).slice(0, 150)}` } })}>Demande documentaire</Button>
                  <Button size="sm" variant="outline" disabled={!canWrite || !val.trim() || call.isPending} onClick={() => call.mutate({ path: "convert", json: { author: who, source: { kind: "interview", id: s(iv.id), ref: s(qq.id) }, target: "risk", title: (cur.rt ?? "").trim() || s(qq.text).slice(0, 200) } })}>Proposer un risque</Button>
                  <Button size="sm" variant="outline" disabled={!canWrite || !val.trim() || call.isPending} onClick={() => call.mutate({ path: "convert", json: { author: who, source: { kind: "interview", id: s(iv.id), ref: s(qq.id) }, target: "signal", title: (cur.rt ?? "").trim() || s(qq.text).slice(0, 200) } })}>Signal de risque</Button>
                </div>
              </div>
            );
          })}
        </Card>
      ))}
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
  return (
    <div className="space-y-3">
      <Card>
        <CardTitle>Nouvelle fiche d&apos;observation</CardTitle>
        <p className="text-xs text-slate-500">Une observation ponctuelle ne se généralise pas à l&apos;ensemble des transactions.</p>
        <div className="mt-2 grid gap-2 md:grid-cols-3">
          <input className={fieldClass} placeholder="Intitulé" value={f.title} onChange={(e) => set("title", e.target.value)} aria-label="Intitulé de l'observation" />
          <select className={fieldClass} value={f.cycle} onChange={(e) => set("cycle", e.target.value)} aria-label="Cycle de l'observation"><option value="">Cycle…</option>{Object.entries(CYCLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <select className={fieldClass} value={f.process} onChange={(e) => set("process", e.target.value)} aria-label="Processus observé"><option value="">Processus…</option>{rows(pc.data).map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.title)}</option>)}</select>
          <input className={fieldClass} placeholder="Activité observée" value={f.activity} onChange={(e) => set("activity", e.target.value)} aria-label="Activité observée" />
          <select className={fieldClass} value={f.comparison} onChange={(e) => set("comparison", e.target.value)} aria-label="Comparaison avec l'entretien">
            {Object.entries(COMPARISON).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <select className={fieldClass} value={f.evidence} onChange={(e) => set("evidence", e.target.value)} aria-label="Preuve de l'observation"><option value="">Preuve associée…</option>{rows(ev.data).map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.title)}</option>)}</select>
          <textarea className={areaCls} placeholder="Pratique attendue (procédure)" value={f.expected} onChange={(e) => set("expected", e.target.value)} aria-label="Pratique attendue" />
          <textarea className={areaCls} placeholder="Pratique déclarée" value={f.declared} onChange={(e) => set("declared", e.target.value)} aria-label="Pratique déclarée" />
          <textarea className={areaCls} placeholder="Pratique observée" value={f.observed} onChange={(e) => set("observed", e.target.value)} aria-label="Pratique observée" />
          <input className={fieldClass} placeholder="Contrôles observés (séparés par ;)" value={f.controls} onChange={(e) => set("controls", e.target.value)} aria-label="Contrôles observés" />
          <input className={fieldClass} placeholder="Documents consultés (séparés par ;)" value={f.docs} onChange={(e) => set("docs", e.target.value)} aria-label="Documents consultés" />
          <input className={fieldClass} placeholder="Exceptions (séparées par ;)" value={f.exceptions} onChange={(e) => set("exceptions", e.target.value)} aria-label="Exceptions observées" />
        </div>
        <textarea className={areaCls} placeholder="Limites de l'observation" value={f.limits} onChange={(e) => set("limits", e.target.value)} aria-label="Limites de l'observation" />
        <textarea className={areaCls} placeholder="Explication (obligatoire en cas de divergence)" value={f.note} onChange={(e) => set("note", e.target.value)} aria-label="Explication de la divergence" />
        <Button size="sm" disabled={!canWrite || !f.title.trim() || call.isPending} onClick={save}>Enregistrer</Button>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      <FilterBar flt={flt} statuses={COMPARISON} />
      {rows(q.data).length === 0 && <EmptyBox>Aucune observation enregistrée.</EmptyBox>}
      {rows(q.data).filter((o) => flt.match(`${s(o.title)} ${s(o.observed_practice, "")} ${s(o.declared_practice, "")}`, s(o.cycle_key, ""), s(o.comparison))).map((o) => (
        <Card key={s(o.id)}><CardTitle>{s(o.title)}</CardTitle><p className="text-sm">{COMPARISON[s(o.comparison)] ?? s(o.comparison)} — déclaré : {s(o.declared_practice)} / observé : {s(o.observed_practice)}</p>{o.limits ? <p className="text-xs text-slate-500">Limites : {s(o.limits)}</p> : null}</Card>
      ))}
    </div>
  );
}

const PROC: Record<string, string> = { written: "Écrite", unwritten: "Non écrite", partial: "Partiellement formalisée", unknown: "Inconnue", obsolete: "Obsolète", na: "Non applicable" };

function Procedures({ base, canWrite, who }: P) {
  const q = useK(base, "procedures");
  const flt = useFilter();
  const call = useKCall(base);
  const [f, setF] = useState({ title: "", status: "unknown", cycle: "", version: "", manual: "" });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  return (
    <div className="space-y-3">
      <Card>
        <CardTitle>Enregistrer une procédure</CardTitle>
        <div className="mt-2 grid gap-2 md:grid-cols-5">
          <input className={fieldClass} placeholder="Intitulé" value={f.title} onChange={(e) => set("title", e.target.value)} aria-label="Intitulé de la procédure" />
          <select className={fieldClass} value={f.status} onChange={(e) => set("status", e.target.value)} aria-label="Statut">
            {Object.entries(PROC).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <select className={fieldClass} value={f.cycle} onChange={(e) => set("cycle", e.target.value)} aria-label="Cycle de la procédure"><option value="">Cycle…</option>{Object.entries(CYCLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <input className={fieldClass} placeholder="Version" value={f.version} onChange={(e) => set("version", e.target.value)} aria-label="Version" />
          <input className={fieldClass} placeholder="Manuel associé" value={f.manual} onChange={(e) => set("manual", e.target.value)} aria-label="Manuel associé" />
        </div>
        <Button className="mt-2" size="sm" disabled={!canWrite || !f.title.trim() || call.isPending} onClick={() => call.mutate({ path: "procedures", json: { author: who, title: f.title.trim(), status: f.status, ...(f.cycle ? { cycle_key: f.cycle } : {}), ...(f.version ? { version: f.version } : {}), ...(f.manual ? { manual_ref: f.manual } : {}) } }, { onSuccess: () => setF({ title: "", status: "unknown", cycle: "", version: "", manual: "" }) })}>Ajouter</Button>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      <FilterBar flt={flt} statuses={PROC} />
      {rows(d.procedures).length === 0 && <EmptyBox>Aucune procédure enregistrée.</EmptyBox>}
      {rows(d.procedures).filter((p) => flt.match(`${s(p.title)} ${s(p.code, "")}`, s(p.cycle_key, ""), s(p.status))).map((p) => <ProcedureCard key={s(p.id)} base={base} p={p} canWrite={canWrite} who={who} />)}
      <p className="text-xs text-slate-500">{s(d.note)}</p>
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
  const [just, setJust] = useState<Record<string, string>>({});
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const templates = Object.keys(obj(obj(t.data).templates));
  return (
    <div className="space-y-3">
      <Card>
        <CardTitle>Nouvelle cartographie</CardTitle>
        <p className="text-xs text-slate-500">{s(obj(t.data).note)}</p>
        <div className="mt-2 flex flex-wrap gap-2">
          <input className={fieldClass + " max-w-xs"} placeholder="Intitulé du processus" value={title} onChange={(e) => setTitle(e.target.value)} />
          <select className={fieldClass + " max-w-56"} value={tpl} onChange={(e) => setTpl(e.target.value)} aria-label="Modèle">
            <option value="">Vierge</option>
            {templates.map((k) => <option key={k} value={k}>Modèle : {CYCLE[k] ?? k}</option>)}
          </select>
          <Button size="sm" disabled={!canWrite || !title.trim() || call.isPending} onClick={() => call.mutate({ path: "processes", json: { author: who, title: title.trim(), ...(tpl ? { template_key: tpl } : {}) } }, { onSuccess: () => setTitle("") })}>Créer</Button>
        </div>
        {call.error && <ErrorBox error={call.error} />}
      </Card>
      {rows(q.data).length === 0 && <EmptyBox>Aucun processus cartographié.</EmptyBox>}
      {rows(q.data).map((p) => (
        <Card key={s(p.id)}>
          <div className="flex items-center justify-between"><CardTitle>{s(p.title)}</CardTitle><Badge>{fr(p.status)} · v{s(p.version)}</Badge></div>
          <ProcessWorkbench base={base} p={p} canWrite={canWrite} who={who} />
          <div className="mt-2 flex flex-wrap gap-2">
            <input className={fieldClass + " max-w-md"} placeholder="Justification de la validation (10 caractères au moins)" value={just[s(p.id)] ?? ""} onChange={(e) => setJust({ ...just, [s(p.id)]: e.target.value })} />
            <Button size="sm" disabled={!canWrite || p.status === "validated" || (just[s(p.id)] ?? "").trim().length < 10 || call.isPending} onClick={() => call.mutate({ path: `processes/${s(p.id)}/validate`, json: { author: who, justification: (just[s(p.id)] ?? "").trim() } })}>Valider (déclaratif)</Button>
          </div>
        </Card>
      ))}
      <p className="text-xs text-slate-500">Le graphe (glisser-déposer, zoom, couloirs) et la table éditent le même modèle, enregistré explicitement. La validation est une décision déclarative de l&apos;auditeur, justifiée par lui.</p>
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
