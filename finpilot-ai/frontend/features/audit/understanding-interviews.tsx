"use client";

import { useState } from "react";
import { FormRow, Notice, Panel, Pill, useUnsavedGuard } from "@/components/ds";
import { Button } from "@/components/ui/button";
import { Drawer } from "@/components/ui/drawer";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE } from "@/lib/api";
import { cn } from "@/lib/utils";
import { areaCls, s } from "./common";
import { CYCLE_FILTER as CYCLE, FilterBar, type P, fr, obj, rows, useFilter, useK, useKCall } from "./understanding-common";

/**
 * Entretiens : un espace de travail plutôt qu'une pile de formulaires. La liste des entretiens, les questions de l'entretien choisi et
 * l'éditeur de la réponse sont visibles ensemble ; la création d'un entretien s'ouvre dans un panneau, hors de la liste.
 * Les brouillons de réponses sont conservés quand on change de question : rien n'est perdu avant l'enregistrement.
 */
type Draft = { a?: string; by?: string; ctl?: string; ev?: string; rt?: string };
const STATUS: Record<string, { label: string; tone: "neutral" | "info" | "ok" | "attention" }> = {
  planned: { label: "Prévu", tone: "neutral" }, held: { label: "Tenu", tone: "info" }, reviewed: { label: "Revu", tone: "ok" }, cancelled: { label: "Annulé", tone: "attention" },
};

export function Interviews({ base, canWrite, who }: P) {
  const q = useK(base, "interviews");
  const flt = useFilter();
  const call = useKCall(base);
  const [sel, setSel] = useState<string | null>(null);
  const [qid, setQid] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const stored = (iv: Record<string, unknown>, qq: Record<string, unknown>) => (qq.answer ? String(qq.answer) : "");
  const list = rows(q.data);
  const dirty = Object.entries(drafts).some(([k, d]) => {
    const [ivId, qqId] = k.split(":");
    const qq = rows(list.find((x) => x.id === ivId)?.questions).find((x) => x.id === qqId);
    return d.a !== undefined && d.a !== stored({}, qq ?? {});
  });
  useUnsavedGuard(dirty);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;

  const shown = list.filter((iv) => flt.match(`${s(iv.title)} ${rows(iv.questions).map((x) => s(x.text, "")).join(" ")}`, (iv.cycle_keys as string[] | undefined)?.[0], s(iv.status)));
  const cur = list.find((x) => x.id === sel) ?? shown[0] ?? list[0] ?? null;
  const questions = cur ? rows(cur.questions) : [];
  const curQ = questions.find((x) => x.id === qid) ?? questions.find((x) => !x.answer) ?? questions[0] ?? null;
  const answeredCount = (iv: Record<string, unknown>) => rows(iv.questions).filter((x) => x.answer).length;

  return (
    <div className="space-y-3" data-testid="interviews">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <FilterBar flt={flt} statuses={{ planned: "Prévu", held: "Tenu", reviewed: "Revu", cancelled: "Annulé" }} />
        <Button size="sm" disabled={!canWrite} onClick={() => setCreating(true)}>Préparer un entretien</Button>
      </div>
      {list.length === 0 ? (
        <EmptyBox>Aucun entretien. Préparez-en un à partir d&apos;un guide : les questions sont ouvertes et servent à comprendre les pratiques, pas à noter le contrôle interne.</EmptyBox>
      ) : (
        <>
          <Panel flush>
            <table className="w-full text-sm" aria-label="Entretiens">
              <thead><tr className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600"><th className="px-3 py-1.5 text-left">Entretien</th><th className="px-2 py-1.5 text-left">Cycle</th><th className="px-2 py-1.5 text-left">Réponses</th><th className="px-2 py-1.5 text-left">État</th></tr></thead>
              <tbody>
                {shown.map((iv) => {
                  const st = STATUS[s(iv.status)] ?? { label: fr(iv.status), tone: "neutral" as const };
                  const active = cur?.id === iv.id;
                  return (
                    <tr key={s(iv.id)} className={cn("cursor-pointer border-t border-slate-100", active ? "bg-navy-50" : "hover:bg-slate-50")} onClick={() => { setSel(s(iv.id)); setQid(null); }}>
                      <td className="px-3 py-1.5"><button type="button" aria-current={active ? "true" : undefined} className={cn("text-left", active && "font-semibold text-navy-900")} onClick={() => { setSel(s(iv.id)); setQid(null); }}>{s(iv.title)}</button></td>
                      <td className="px-2 py-1.5 text-xs text-slate-600">{CYCLE[s((iv.cycle_keys as string[] | undefined)?.[0], "")] ?? "—"}</td>
                      <td className="px-2 py-1.5 text-xs tabular text-slate-600">{answeredCount(iv)} / {rows(iv.questions).length}</td>
                      <td className="px-2 py-1.5"><Pill tone={st.tone}>{st.label}</Pill></td>
                    </tr>
                  );
                })}
                {shown.length === 0 && <tr><td colSpan={4} className="px-3 py-3 text-xs text-slate-500">Aucun entretien ne correspond aux filtres.</td></tr>}
              </tbody>
            </table>
          </Panel>
          {cur && (
            <Panel
              title={s(cur.title)}
              aside={cur.documents_requested && (cur.documents_requested as string[]).length ? `Documents demandés : ${(cur.documents_requested as string[]).join(" ; ")}` : undefined}
              actions={
                <>
                  <a className="text-xs text-navy-700 underline" href={`${API_BASE}${base}/knowledge/interviews/${s(cur.id)}/minutes.pdf`} target="_blank" rel="noreferrer">Compte rendu (PDF)</a>
                  {cur.status === "planned" && <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: `interviews/${s(cur.id)}`, method: "PATCH", json: { author: who, status: "held", actual_date: new Date().toISOString().slice(0, 10) } })}>Marquer comme tenu</Button>}
                  {cur.status === "held" && <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: `interviews/${s(cur.id)}`, method: "PATCH", json: { author: who, status: "reviewed" } })}>Marquer comme revu</Button>}
                </>
              }
              flush
            >
              <div className="grid md:grid-cols-[17rem_minmax(0,1fr)]">
                <ol aria-label="Questions de l'entretien" className="max-h-[26rem] overflow-y-auto border-b border-slate-200 md:border-b-0 md:border-r">
                  {questions.map((qq, i) => {
                    const k = `${s(cur.id)}:${s(qq.id)}`;
                    const dd = drafts[k];
                    const unsaved = dd?.a !== undefined && dd.a !== stored(cur, qq);
                    const on = curQ?.id === qq.id;
                    return (
                      <li key={k}>
                        <button type="button" aria-current={on ? "true" : undefined} onClick={() => setQid(s(qq.id))}
                          className={cn("flex w-full items-start gap-2 border-l-2 px-3 py-2 text-left text-sm", on ? "border-navy-800 bg-navy-50" : "border-transparent hover:bg-slate-50")}>
                          <span aria-hidden className={cn("mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px]", qq.answer ? "bg-emerald-600 text-white" : "bg-slate-200 text-slate-600")}>{qq.answer ? "✓" : i + 1}</span>
                          <span className="min-w-0"><span className="line-clamp-2">{s(qq.text)}</span>{unsaved && <span className="text-xs font-medium text-amber-800">Non enregistré</span>}</span>
                        </button>
                      </li>
                    );
                  })}
                </ol>
                <div className="p-3">
                  {curQ && <QuestionEditor key={`${s(cur.id)}:${s(curQ.id)}`} base={base} iv={cur} qq={curQ} canWrite={canWrite} who={who} call={call}
                    defaultBy={[...questions].reverse().find((x) => x.answered_by)?.answered_by as string | undefined} draft={drafts[`${s(cur.id)}:${s(curQ.id)}`] ?? {}} onDraft={(p) => setDrafts((all) => ({ ...all, [`${s(cur.id)}:${s(curQ.id)}`]: { ...all[`${s(cur.id)}:${s(curQ.id)}`], ...p } }))}
                    onSaved={() => setDrafts((all) => { const n = { ...all }; delete n[`${s(cur.id)}:${s(curQ.id)}`]; return n; })} />}
                </div>
              </div>
            </Panel>
          )}
        </>
      )}
      {call.error != null && <ErrorBox error={call.error} />}
      <Drawer open={creating} title="Préparer un entretien" onClose={() => setCreating(false)}>
        <NewInterview base={base} who={who} call={call} onDone={(id) => { setCreating(false); if (id) { setSel(id); setQid(null); } }} />
      </Drawer>
    </div>
  );
}

type Call = ReturnType<typeof useKCall>;

function QuestionEditor({ base, iv, qq, canWrite, who, call, draft, defaultBy, onDraft, onSaved }: {
  base: string; iv: Record<string, unknown>; qq: Record<string, unknown>; canWrite: boolean; who: string; call: Call; draft: Draft; defaultBy?: string; onDraft: (p: Draft) => void; onSaved: () => void;
}) {
  const ev = useK(base, "evidence");
  const val = draft.a ?? (qq.answer ? String(qq.answer) : "");
  const by = draft.by ?? s(qq.answered_by, defaultBy ?? "");
  const src = { kind: "interview", id: s(iv.id), ref: s(qq.id) };
  const convert = (target: string, title: string) => call.mutate({ path: "convert", json: { author: who, source: src, target, title } });
  const riskTitle = (draft.rt ?? "").trim() || s(qq.text).slice(0, 200);
  const ready = canWrite && !!val.trim() && !call.isPending;
  const themes = Array.isArray(qq.theme_keys) ? (qq.theme_keys as string[]) : [];
  return (
    <div className="space-y-3" data-testid="question-editor">
      <div>
        <h3 className="text-sm font-semibold text-navy-900">{s(qq.text)}</h3>
        {themes.length > 0 && <p className="text-xs text-slate-500">Thème(s) : {themes.join(", ")}</p>}
      </div>
      <FormRow label="Réponse de l'interlocuteur" hint="Notez ce qui a été dit, avec les mots de la personne. Une réponse est une déclaration : elle ne prouve pas qu'un contrôle fonctionne.">
        <textarea className={areaCls} rows={5} disabled={!canWrite} value={val} onChange={(e) => onDraft({ a: e.target.value })} />
      </FormRow>
      <FormRow label="Personne ayant répondu" hint={!qq.answered_by && defaultBy ? "Reprise de la question précédente : modifiez si une autre personne répond." : undefined}>
        <input className={cn(fieldClass, "max-w-xs")} value={by} onChange={(e) => onDraft({ by: e.target.value })} />
      </FormRow>
      <details className="rounded-md border border-slate-200 px-3 py-2">
        <summary className="cursor-pointer select-none text-sm font-medium text-slate-700">Contrôles déclarés et preuve associée (facultatif)</summary>
        <div className="mt-2 grid gap-2 md:grid-cols-2">
          <FormRow label="Contrôles déclarés" hint="Séparez-les par un point-virgule."><input className={fieldClass} value={draft.ctl ?? ""} onChange={(e) => onDraft({ ctl: e.target.value })} /></FormRow>
          <FormRow label="Preuve associée">
            <select className={fieldClass} value={draft.ev ?? ""} onChange={(e) => onDraft({ ev: e.target.value })}>
              <option value="">Aucune</option>{rows(ev.data).map((x) => <option key={s(x.id)} value={s(x.id)}>{s(x.title)}</option>)}
            </select>
          </FormRow>
        </div>
      </details>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" disabled={!ready} onClick={() => call.mutate({ path: `interviews/${s(iv.id)}/questions/${s(qq.id)}`, method: "PUT", json: {
          author: who, answer: val, answered_by: by || "Interlocuteur",
          ...(draft.ctl?.trim() ? { structured: { controls_declared: draft.ctl.split(";").map((x) => x.trim()).filter(Boolean) } } : {}),
          ...(draft.ev ? { evidence_ids: [draft.ev] } : {}),
        } }, { onSuccess: onSaved })}>Enregistrer la réponse</Button>
        {draft.a !== undefined && draft.a !== (qq.answer ? String(qq.answer) : "") && <span className="text-xs text-amber-800">Modifications non enregistrées</span>}
        {call.isSuccess && draft.a === undefined && !!qq.answer && <span role="status" className="text-xs text-emerald-800">Réponse enregistrée</span>}
      </div>
      <details className="rounded-md border border-slate-200 px-3 py-2">
        <summary className="cursor-pointer select-none text-sm font-medium text-slate-700">Créer à partir de cette réponse</summary>
        <div className="mt-2 space-y-2">
          <FormRow label="Intitulé du risque ou du signal" hint="Facultatif : par défaut, la question."><input className={fieldClass} value={draft.rt ?? ""} onChange={(e) => onDraft({ rt: e.target.value })} /></FormRow>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" disabled={!ready} onClick={() => convert("to_deepen", s(qq.text).slice(0, 200))}>Point à approfondir</Button>
            <Button size="sm" variant="outline" disabled={!ready} onClick={() => convert("doc_request", `Document à obtenir : ${s(qq.text).slice(0, 150)}`)}>Demande documentaire</Button>
            <Button size="sm" variant="outline" disabled={!ready} onClick={() => convert("risk", riskTitle)}>Proposer un risque</Button>
            <Button size="sm" variant="outline" disabled={!ready} onClick={() => convert("signal", riskTitle)}>Signal de risque</Button>
          </div>
          <p className="text-xs text-slate-500">La réponse doit d&apos;abord contenir du texte. Rien n&apos;est créé sans votre clic ; chaque élément garde un lien vers cette question.</p>
        </div>
      </details>
    </div>
  );
}

function NewInterview({ base, who, call, onDone }: { base: string; who: string; call: Call; onDone: (id?: string) => void }) {
  const g = useK(base, "guides");
  const act = useK(base, "actors");
  const cal = useK(base, "calendar");
  const [f, setF] = useState({ title: "", guide: "", who: "", cycle: "", docs: "", date: "", lead: "" });
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const actors = rows(obj(act.data).actors);
  const create = () => call.mutate({ path: "interviews", json: {
    author: who, title: f.title.trim(), ...(f.guide ? { guide_key: f.guide } : {}), ...(f.who ? { interviewee_id: f.who } : {}),
    ...(f.cycle ? { cycle_keys: [f.cycle] } : {}), ...(f.docs.trim() ? { documents_requested: f.docs.split(";").map((x) => x.trim()).filter(Boolean) } : {}),
    ...(f.date ? { planned_date: f.date } : {}), ...(f.lead ? { lead_auditor_id: f.lead } : {}),
  } }, { onSuccess: (r) => onDone(s(obj(r).id, "") || undefined) });
  return (
    <div className="space-y-3">
      <Notice tone="info">Les guides proposent des questions ouvertes adaptées du référentiel QCI : elles servent à comprendre les pratiques, pas à noter le contrôle interne.</Notice>
      <FormRow label="Intitulé de l'entretien" required><input className={fieldClass} value={f.title} onChange={(e) => set("title", e.target.value)} /></FormRow>
      <FormRow label="Guide d'entretien" hint="Sans guide, vous partez d'une liste vide de questions.">
        <select className={fieldClass} value={f.guide} onChange={(e) => set("guide", e.target.value)}><option value="">Sans guide</option>{rows(g.data).map((x) => <option key={s(x.key)} value={s(x.key)}>{s(x.label)}</option>)}</select>
      </FormRow>
      <FormRow label="Personne interrogée">
        <select className={fieldClass} value={f.who} onChange={(e) => set("who", e.target.value)}><option value="">Inconnue pour l&apos;instant</option>{actors.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}</select>
      </FormRow>
      <FormRow label="Cycle concerné">
        <select className={fieldClass} value={f.cycle} onChange={(e) => set("cycle", e.target.value)}><option value="">Non précisé</option>{Object.entries(CYCLE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </FormRow>
      <details className="rounded-md border border-slate-200 px-3 py-2">
        <summary className="cursor-pointer select-none text-sm font-medium text-slate-700">Planification et documents à demander (facultatif)</summary>
        <div className="mt-2 space-y-2">
          <FormRow label="Reprendre la date d'une tâche du calendrier">
            <select className={fieldClass} value="" onChange={(e) => { const t = rows(cal.data).find((x) => x.id === e.target.value); if (t) setF({ ...f, date: s(t.start_date, ""), lead: s(t.owner_id, "") }); }}>
              <option value="">Aucune</option>{rows(cal.data).map((t) => <option key={s(t.id)} value={s(t.id)}>{s(t.start_date, "sans date")} — {s(t.title)}</option>)}
            </select>
          </FormRow>
          <FormRow label="Date prévue"><input type="date" className={fieldClass} value={f.date} onChange={(e) => set("date", e.target.value)} /></FormRow>
          <FormRow label="Documents à demander" hint="Séparez-les par un point-virgule."><input className={fieldClass} value={f.docs} onChange={(e) => set("docs", e.target.value)} /></FormRow>
        </div>
      </details>
      <div className="flex items-center gap-2">
        <Button disabled={!f.title.trim() || call.isPending} onClick={create}>Créer l&apos;entretien</Button>
        <Button variant="ghost" onClick={() => onDone()}>Annuler</Button>
      </div>
      {call.error != null && <ErrorBox error={call.error} />}
    </div>
  );
}
