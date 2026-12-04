"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { type Row, areaCls, asRows, loose, money, s } from "./common";
import { ChecklistPanel, ComparisonPanel, CriticalPath, MappingPanel, BulkRisks, CurrencyPanel, MergeRisks, PlanSettings, ReplanResult, RiskGridPanel, SplitRisk } from "./plan-extras";
import { type Tone, useCall, useGet } from "./plan-hooks";

const TABS = [
  ["summary", "Synthèse"], ["scope", "Périmètre"], ["objectives", "Objectifs"],
  ["risks", "Risques majeurs"], ["schedule", "Calendrier des travaux"], ["team", "Équipe intervenante"],
] as const;
type Tab = (typeof TABS)[number][0];
const LEVELS: Record<string, string> = { not_assessed: "Non évalué", low: "Faible", moderate: "Modéré", high: "Élevé" };
const LEVEL_TONE: Record<string, Tone> = { not_assessed: "neutral", low: "ok", moderate: "warn", high: "bad" };
const SEV_TONE: Record<string, Tone> = { error: "bad", warning: "warn", info: "neutral" };
const SEV_LABEL: Record<string, string> = { error: "Erreur bloquante", warning: "Avertissement", info: "Information" };
const CYCLE_STATUS: Record<string, string> = { included: "Inclus", excluded: "Exclu", to_review: "À examiner", not_applicable: "Non applicable" };
const ASSERTIONS: Record<string, string> = {
  existence: "Existence", occurrence: "Réalité", completeness: "Exhaustivité", accuracy: "Exactitude", valuation: "Évaluation",
  rights_obligations: "Droits et obligations", cutoff: "Séparation des exercices", classification: "Classification", presentation: "Présentation",
};

/**
 * Dossier de planification d'une mission (étape 1) : périmètre, objectifs, risques majeurs, calendrier, équipe.
 * Les propositions de l'assistant restent distinctes des données validées ; toute validation est déclarative.
 */
export function PlanView({ base, open, author }: { base: string; open: boolean; author: string }) {
  const [tab, setTab] = useState<Tab>("summary");
  const sum = useGet(base, "");
  if (sum.isLoading) return <Loading />;
  if (sum.error) return <ErrorBox error={sum.error} />;
  const d = sum.data!;
  const m = d.mission as Row;
  const who = author.trim();
  const canWrite = open && !!who && m.status !== "validated";
  return (
    <div className="space-y-4" data-testid="plan-view">
      <Header base={base} m={m} open={open} who={who} blocking={Number(((d.validation as Row).counts as Row)?.error ?? 0)} prelim={(d.validation as Row).preliminary_possible === true} />
      {!who && <p className="text-xs text-amber-700">Renseignez le champ Intervenant (barre du haut) pour modifier la planification.</p>}
      {m.status === "validated" && <p className="text-xs text-slate-600">Planification validée : ouvrez une révision (avec justification) pour la modifier.</p>}
      <nav className="flex flex-wrap gap-1" aria-label="Modules de la planification">
        {TABS.map(([k, label]) => (
          <Button key={k} size="sm" variant={tab === k ? "primary" : "outline"} onClick={() => setTab(k)}>{label}</Button>
        ))}
      </nav>
      {tab === "summary" && <Summary base={base} d={d} canWrite={canWrite} who={who} go={setTab} />}
      {tab === "scope" && <Scope base={base} canWrite={canWrite} who={who} />}
      {tab === "objectives" && <Objectives base={base} canWrite={canWrite} who={who} />}
      {tab === "risks" && <Risks base={base} canWrite={canWrite} who={who} />}
      {tab === "schedule" && <Schedule base={base} canWrite={canWrite} who={who} />}
      {tab === "team" && <Team base={base} canWrite={canWrite} who={who} />}
      <p className="text-xs text-slate-500">{s(d.declarative_note)}</p>
    </div>
  );
}

function Header({ base, m, open, who, blocking, prelim }: { base: string; m: Row; open: boolean; who: string; blocking: number; prelim: boolean }) {
  const call = useCall(base);
  const [note, setNote] = useState("");
  const [revNote, setRevNote] = useState("");
  const [openWhy, setOpenWhy] = useState("");
  const st = s(m.status);
  const label = s(m.status_label);
  const tone: Tone = st === "validated" ? "ok" : st === "in_review" ? "warn" : "neutral";
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2">
        <div className="mr-auto">
          <div className="text-base font-semibold">{s(m.title)}</div>
          <div className="text-xs text-slate-600">
            Réf. {s(m.reference)} · exercice {Array.isArray(m.period) ? (m.period as string[]).join(" → ") : "—"} · {s(m.currency)} · responsable {s(m.responsible)} · modifié {s(m.updated_at).slice(0, 16).replace("T", " ")}
          </div>
        </div>
        <Badge tone={tone}>{label}</Badge>
        <Badge tone="neutral">version validée : {Number(m.version) > 0 ? `v${s(m.version)}` : "aucune"}</Badge>
        <a className="text-sm underline" href={`${API_BASE}${base}/plan/report.pdf`} target="_blank" rel="noreferrer">Dossier PDF</a>
        <a className="text-sm underline" href={`${API_BASE}${base}/plan/export.xlsx`}>Export Excel</a>
      </div>
      {open && !!who && (
        <div className="mt-3 flex flex-wrap items-end gap-2">
          {["draft", "in_preparation", "to_complete", "to_correct", "to_revise"].includes(st) && (
            <Button variant="outline" disabled={call.isPending} onClick={() => call.mutate({ path: "submit-review", json: { author: who } })}>Soumettre à la revue</Button>
          )}
          {st === "in_review" && (
            <>
              <label className="text-xs text-slate-600">Note de validation (facultative)
                <input className={fieldClass} value={note} onChange={(e) => setNote(e.target.value)} aria-label="Note de validation" />
              </label>
              <Button disabled={call.isPending || blocking > 0} title={blocking > 0 ? `${blocking} erreur(s) bloquante(s)` : undefined}
                onClick={() => call.mutate({ path: "validate", json: { author: who, note: note || null } })}>Valider la planification</Button>
              {blocking > 0 && prelim && (
                <div className="w-full rounded border border-amber-300 p-2 text-xs" data-testid="preliminary-box">
                  <div className="font-medium">Validation PRÉLIMINAIRE : les seules erreurs restantes sont des propositions de risque non examinées.</div>
                  <p>Elles resteront visibles dans le dossier (section « Risques non définitivement retenus ») et dans la version figée. Cette validation n&apos;équivaut pas à une validation définitive.</p>
                  <label className="text-slate-600">Justification (30 caractères min.)<input className={fieldClass} value={openWhy} onChange={(e) => setOpenWhy(e.target.value)} aria-label="Justification de la validation préliminaire" /></label>
                  <Button disabled={call.isPending || openWhy.trim().length < 30}
                    onClick={() => call.mutate({ path: "validate", json: { author: who, note: note || null, accept_open: true, open_justification: openWhy } })}>Valider à titre préliminaire</Button>
                </div>
              )}
              <Button variant="outline" disabled={call.isPending || note.trim().length < 5}
                onClick={() => call.mutate({ path: "request-corrections", json: { author: who, note } })}>Demander des corrections (motif)</Button>
            </>
          )}
          {st === "validated" && (
            <>
              <label className="text-xs text-slate-600">Justification de la révision
                <input className={fieldClass} value={revNote} onChange={(e) => setRevNote(e.target.value)} aria-label="Justification de la révision" />
              </label>
              <Button variant="outline" disabled={call.isPending || revNote.trim().length < 10}
                onClick={() => { call.mutate({ path: "revise", json: { author: who, note: revNote } }); setRevNote(""); }}>Ouvrir une révision</Button>
            </>
          )}
        </div>
      )}
      {call.error != null && <div className="mt-2"><ErrorBox error={call.error} /></div>}
    </Card>
  );
}

// ---------------------------------------------------------------- synthèse

function Summary({ base, d, canWrite, who, go }: { base: string; d: Row; canWrite: boolean; who: string; go: (t: Tab) => void }) {
  const f = d.figures as Row;
  const modules = d.modules as Record<string, Row>;
  const val = d.validation as Row;
  const issues = asRows(val.issues);
  const NAMES: Record<string, string> = { scope: "Périmètre", objectives: "Objectifs", risks: "Risques majeurs", schedule: "Calendrier", team: "Équipe" };
  const tile = (label: string, v: unknown) => (
    <div className="rounded-lg border border-slate-200 bg-white p-3"><div className="text-xs text-slate-500">{label}</div><div className="text-lg font-semibold tabular">{s(v, "0")}</div></div>
  );
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-5" data-testid="plan-figures">
        {tile("Cycles inclus", f.cycles_included)}{tile("Objectifs définis", f.objectives_defined)}{tile("Objectifs validés", f.objectives_validated)}
        {tile("Risques à examiner", f.risks_to_examine)}{tile("Risques significatifs validés", f.significant_risks_validated)}
        {tile("Travaux planifiés", f.tasks_planned)}{tile("Travaux non attribués", f.tasks_unassigned)}{tile("Budget horaire (h)", f.budget_hours)}
        {tile("Conflits de calendrier", f.calendar_conflicts)}{tile("Décisions en attente", f.pending_decisions)}
      </div>
      <Card>
        <CardTitle hint="critères satisfaits / critères du module">Complétude par module</CardTitle>
        <div className="grid gap-3 sm:grid-cols-5">
          {Object.entries(modules).map(([k, v]) => (
            <details key={k} className="rounded border border-slate-200 p-2 text-xs">
              <summary className="cursor-pointer font-medium">{NAMES[k] ?? k} : {s(v.percent)} %</summary>
              <ul className="mt-1 space-y-0.5">
                {asRows(v.criteria).map((c) => <li key={s(c.label)}>{c.ok === true ? "✓" : "○"} {s(c.label)}</li>)}
              </ul>
            </details>
          ))}
        </div>
        <p className="mt-2 text-xs text-slate-500">{s(d.completeness_note)}</p>
      </Card>
      <Card>
        <CardTitle hint="contrôles déterministes">Cohérence de la planification</CardTitle>
        <div className="mb-2 flex gap-2" data-testid="validation-counts">
          {(["error", "warning", "info"] as const).map((k) => <Badge key={k} tone={SEV_TONE[k]}>{s(((val.counts as Row) ?? {})[k], "0")} {SEV_LABEL[k].toLowerCase()}</Badge>)}
        </div>
        {issues.length === 0 ? <p className="text-sm text-slate-600">Aucun constat.</p> : (
          <ul className="space-y-1 text-sm">
            {issues.map((i, n) => <IssueRow key={n} i={i} go={go} />)}
          </ul>
        )}
      </Card>
      <PlanSettings base={base} mission={d.mission as Row} canWrite={canWrite} who={who} />
      <Assistant base={base} canWrite={canWrite} who={who} />
    </div>
  );
}

/** Onglet où corriger un constat de validation (navigation directe vers l'élément concerné). */
const ENTITY_TAB: Record<string, [Tab, string]> = {
  scope: ["scope", "Périmètre"], cycle: ["scope", "Périmètre"], account: ["scope", "Périmètre (rattachement des comptes)"], document: ["scope", "Périmètre"],
  objective: ["objectives", "Objectifs"], risk: ["risks", "Risques majeurs"], materiality: ["risks", "Risques majeurs (seuil de signification)"],
  task: ["schedule", "Calendrier des travaux"], schedule: ["schedule", "Calendrier des travaux"], member: ["team", "Équipe"], team: ["team", "Équipe"],
};

function IssueRow({ i, go }: { i: Row; go: (t: Tab) => void }) {
  const items = asRows(i.items);
  const target = ENTITY_TAB[s(i.entity, "")];
  return (
    <li>
      <Badge tone={SEV_TONE[s(i.severity)] ?? "neutral"}>{SEV_LABEL[s(i.severity)]}</Badge> {s(i.message)}
      {target && <Button size="sm" variant="outline" className="ml-2" onClick={() => go(target[0])} aria-label={`Corriger : ${s(i.message)}`}>Corriger dans « {target[1]} »</Button>}
      {items.length > 0 && (
        <details className="ml-1 inline-block align-top text-xs text-slate-600">
          <summary className="cursor-pointer underline">voir le détail</summary>
          <ul className="mt-1 list-disc pl-5">
            {items.slice(0, 40).map((x, n) => <li key={n}>{s(x.message)}</li>)}
            {items.length > 40 && <li>… et {items.length - 40} autre(s)</li>}
          </ul>
        </details>
      )}
    </li>
  );
}

function Assistant({ base, canWrite, who }: { base: string; canWrite: boolean; who: string }) {
  const call = useCall(base);
  const [useLlm, setUseLlm] = useState(false);
  const [note, setNote] = useState("");
  const [ack, setAck] = useState(false);
  const props = useGet(base, "proposals", "?status=pending");
  const [last, setLast] = useState<Row | null>(null);
  const list = asRows(props.data?.proposals);
  const run = async () => { const r = await call.mutateAsync({ path: "agent/run", json: { author: who, use_llm: useLlm } }); setLast(r); };
  return (
    <Card data-testid="assistant">
      <CardTitle hint="propositions à valider : rien n'est appliqué sans décision">Assistant de planification</CardTitle>
      <p className="mb-2 text-xs text-slate-600">
        L&apos;assistant appelle les outils déterministes de FinPilot et prépare des propositions sourcées. Il ne calcule aucun montant, ne conclut rien et ne modifie pas la planification.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <Button disabled={!canWrite || call.isPending} onClick={run}>Analyser et proposer</Button>
        <label className="flex items-center gap-1 text-xs text-slate-600">
          <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} /> Reformuler les justifications avec l&apos;IA locale (facultatif ; plusieurs minutes)
        </label>
      </div>
      {call.error != null && <div className="mt-2"><ErrorBox error={call.error} /></div>}
      {last && asRows(last.skipped).length > 0 && (
        <ul className="mt-2 list-disc pl-5 text-xs text-slate-600" data-testid="agent-skipped">{(last.skipped as string[]).map((x) => <li key={x}>{x}</li>)}</ul>
      )}
      {list.length === 0 ? <p className="mt-3 text-sm text-slate-600">Aucune proposition en attente.</p> : (
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <input className={fieldClass + " max-w-sm"} placeholder="Motif ou question (rejet, justification)" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Motif de la décision" />
            <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> Reconnaître l&apos;obsolescence</label>
          </div>
          {list.map((p) => {
            const decide = (action: string) => call.mutate({ path: `proposals/${s(p.id)}/decision`, json: { author: who, action, note: note || null, acknowledge_obsolete: ack } });
            return (
              <div key={s(p.id)} className="rounded-lg border border-slate-200 p-3" data-testid="proposal">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{s(p.title)}</span>
                  <Badge tone="warn">Proposition — non validée</Badge>
                  {p.origin === "llm_assisted" && <Badge tone="neutral">justification reformulée par l&apos;IA</Badge>}
                  {p.obsolete === true && <Badge tone="bad">obsolète : données modifiées</Badge>}
                </div>
                <p className="mt-1 text-xs text-slate-700">{s(p.rationale)}</p>
                <p className="mt-1 text-xs text-slate-500">Sources : {asRows(p.sources).map((x) => s(x.ref)).slice(0, 4).join(" ; ")} · v. données {s(p.data_version_id).slice(0, 8)}</p>
                {Array.isArray(p.assumptions) && (p.assumptions as string[]).length > 0 && <p className="mt-1 text-xs text-slate-500">Hypothèses : {(p.assumptions as string[]).join(" ")}</p>}
                {canWrite && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    <Button size="sm" disabled={call.isPending} onClick={() => decide("accept")}>Accepter</Button>
                    <Button size="sm" variant="outline" disabled={call.isPending || note.trim().length < 5} onClick={() => decide("reject")}>Rejeter</Button>
                    <Button size="sm" variant="outline" disabled={call.isPending || note.trim().length < 5} onClick={() => decide("ask_justification")}>Demander une justification</Button>
                    <Button size="sm" variant="outline" disabled={call.isPending} onClick={() => decide("reanalyse")}>Nouvelle analyse</Button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- module 1

function Scope({ base, canWrite, who }: { base: string; canWrite: boolean; who: string }) {
  const q = useGet(base, "scope");
  const call = useCall(base);
  const [just, setJust] = useState<Record<string, string>>({});
  const [ent, setEnt] = useState<Record<string, string>>({});
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const entity = d.entity as Row;
  const map = d.mapping as Row;
  const cycles = asRows(d.cycles);
  const mapBy: Record<string, Row> = {};
  asRows(map.cycles).forEach((c) => { mapBy[s(c.key)] = c; });
  const setStatus = (key: string, status: string) => call.mutate({ path: `cycles/${key}`, method: "PATCH", json: { author: who, status, justification: just[key] || undefined } });
  return (
    <div className="space-y-4">
      {call.error != null && <ErrorBox error={call.error} />}
      <Card>
        <CardTitle hint="informations indispensables, recommandées ou facultatives">Entité auditée et nature de la mission</CardTitle>
        <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
          <Badge tone={d.methodology_supported === true ? "ok" : "warn"}>{s(d.engagement_type_label)}</Badge>
          {asRows(d.limits).length === 0 && Array.isArray(d.limits) && (d.limits as string[]).map((x) => <span key={x} className="text-xs text-amber-700">{x}</span>)}
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          {asRows(entity.fields).map((f) => (
            <label key={s(f.key)} className="text-xs text-slate-600">
              {s(f.label)} <span className="text-slate-400">({f.level === "required" ? "indispensable" : f.level === "recommended" ? "recommandé" : "facultatif"})</span>
              <input className={fieldClass} disabled={!canWrite} defaultValue={s(f.value, "")} onChange={(e) => setEnt({ ...ent, [s(f.key)]: e.target.value })} aria-label={s(f.label)} />
            </label>
          ))}
        </div>
        <div className="mt-3"><Button disabled={!canWrite || call.isPending || Object.keys(ent).length === 0} onClick={() => { call.mutate({ path: "entity", method: "PUT", json: { author: who, profile: ent } }); setEnt({}); }}>Enregistrer la fiche de l&apos;entité</Button></div>
      </Card>

      <Card className="overflow-x-auto">
        <CardTitle hint="rattachement des comptes par préfixes modifiables ; aucune valeur inventée">Cycles et périmètre</CardTitle>
        {canWrite && cycles.some((c) => c.status === "to_review" && Number(mapBy[s(c.key)]?.accounts_count ?? 0) > 0) && (
          <div className="mb-2">
            <Button size="sm" disabled={call.isPending} onClick={async () => {
              for (const c of cycles.filter((x) => x.status === "to_review" && Number(mapBy[s(x.key)]?.accounts_count ?? 0) > 0)) {
                await call.mutateAsync({ path: `cycles/${s(c.key)}`, method: "PATCH", json: { author: who, status: "included" } });
              }
            }}>Inclure les {cycles.filter((c) => c.status === "to_review" && Number(mapBy[s(c.key)]?.accounts_count ?? 0) > 0).length} cycle(s) comportant des comptes</Button>
            <span className="ml-2 text-xs text-slate-500">Action groupée : chaque cycle reste modifiable ensuite (les exclusions exigent une justification).</span>
          </div>
        )}
        {cycles.length === 0 ? (
          <EmptyBox>Aucun cycle défini. <Button size="sm" disabled={!canWrite} onClick={() => call.mutate({ path: "cycles/seed", json: { author: who } })}>Charger la bibliothèque de cycles</Button></EmptyBox>
        ) : (
          <table className="w-full text-left text-xs" aria-label="Cycles">
            <thead><tr className="text-slate-500"><th className="pr-3">Cycle</th><th className="pr-3" data-num>Comptes</th><th className="pr-3" data-num>Poids</th><th className="pr-3">Statut</th><th className="pr-3">Justification</th><th /></tr></thead>
            <tbody>
              {cycles.map((c) => {
                const k = s(c.key);
                const mp = mapBy[k];
                return (
                  <tr key={k} className="border-t border-slate-100 align-top">
                    <td className="pr-3 font-medium">{s(c.label)}{mp?.financially_important === true && <> <Badge tone="warn" title="Poids dans les soldes ou part de l'activité du journal au-dessus du seuil d'importance du dossier (réglage modifiable)">important</Badge></>}</td>
                    <td className="pr-3 tabular">{s(mp?.accounts_count, "—")}</td>
                    <td className="whitespace-nowrap pr-3 tabular">{mp?.weight_pct == null ? "—" : `${s(mp.weight_pct)} %`}</td>
                    <td className="pr-3"><Badge tone={c.status === "included" ? "ok" : c.status === "to_review" ? "neutral" : "warn"}>{CYCLE_STATUS[s(c.status)]}</Badge>
                      {c.status !== "included" && c.status !== "to_review" && !c.exclusion_validated_by && <div className="text-amber-700">exclusion non validée</div>}</td>
                    <td className="pr-3"><input className={fieldClass} placeholder="Justification (exclusion / non applicable)" disabled={!canWrite} value={just[k] ?? s(c.justification, "")} onChange={(e) => setJust({ ...just, [k]: e.target.value })} aria-label={`Justification ${s(c.label)}`} /></td>
                    <td className="whitespace-nowrap">
                      {canWrite && (["included", "excluded", "not_applicable", "to_review"] as const).filter((x) => x !== c.status).map((x) => (
                        <Button key={x} size="sm" variant="outline" disabled={call.isPending || ((x === "excluded" || x === "not_applicable") && (just[k] ?? s(c.justification, "")).trim().length < 10)}
                          title={(x === "excluded" || x === "not_applicable") ? "Justification de 10 caractères au moins requise (colonne de gauche)" : undefined}
                          onClick={() => setStatus(k, x)}>{CYCLE_STATUS[x]}</Button>
                      ))}
                      {canWrite && (c.status === "excluded" || c.status === "not_applicable") && !c.exclusion_validated_by && (
                        <Button size="sm" disabled={call.isPending} onClick={() => call.mutate({ path: `cycles/${k}/validate-exclusion`, json: { author: who } })}>Valider l&apos;exclusion</Button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        {map.status === "completed"
          ? <p className="mt-2 text-xs text-slate-500">Base : {s(map.basis)}. {s(map.note)}</p>
          : <p className="mt-2 text-xs text-amber-700">Rattachement impossible : {s(map.reason)}</p>}
        {asRows(map.inconsistencies).length > 0 && (
          <ul className="mt-2 space-y-1 text-xs" data-testid="scope-inconsistencies">
            {asRows(map.inconsistencies).map((i, n) => <li key={n}><Badge tone={SEV_TONE[s(i.severity)] ?? "neutral"}>{s(i.severity)}</Badge> {s(i.message)}</li>)}
          </ul>
        )}
      </Card>

      <CurrencyPanel base={base} canWrite={canWrite} who={who} />
      <MappingPanel base={base} canWrite={canWrite} who={who} />
      <ChecklistPanel base={base} canWrite={canWrite} who={who} />
      <Docs base={base} canWrite={canWrite} who={who} docs={asRows(d.documents)} />
      {Array.isArray(d.missing) && (d.missing as string[]).length > 0 && (
        <Card><CardTitle>Informations manquantes</CardTitle><ul className="list-disc pl-5 text-sm">{(d.missing as string[]).map((x) => <li key={x}>{x}</li>)}</ul></Card>
      )}
    </div>
  );
}

const DOC_KINDS: Record<string, string> = {
  engagement_letter: "Lettre de mission", trial_balance: "Balance générale", ledger: "Journal comptable", financial_statements: "États financiers",
  prior_report: "Rapport d'audit précédent", org_chart: "Organigramme", other: "Autre document",
};

function Docs({ base, canWrite, who, docs }: { base: string; canWrite: boolean; who: string; docs: Row[] }) {
  const call = useCall(base);
  const [f, setF] = useState({ kind: "engagement_letter", name: "", doc_date: "", source: "", version: "" });
  const missing = Object.keys(DOC_KINDS).filter((k) => ["engagement_letter", "prior_report", "org_chart"].includes(k) && !docs.some((d) => d.kind === k));
  return (
    <Card className="overflow-x-auto">
      <CardTitle hint="les imports comptables sont réutilisés, versionnés et signalés s'ils deviennent obsolètes">Documents de référence</CardTitle>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: "documents/auto", json: { author: who } })}>Référencer les imports comptables actifs</Button>
        {missing.length > 0 && <span className="text-xs text-amber-700">Non associés : {missing.map((k) => DOC_KINDS[k]).join(", ")}</span>}
      </div>
      {docs.length === 0 ? <p className="text-sm text-slate-600">Aucun document associé.</p> : (
        <table className="w-full text-left text-xs" aria-label="Documents">
          <thead><tr className="text-slate-500"><th className="pr-3">Type</th><th className="pr-3">Nom</th><th className="pr-3">Version</th><th className="pr-3">Traitement</th><th>Validation</th></tr></thead>
          <tbody>{docs.map((x) => (
            <tr key={s(x.id)} className="border-t border-slate-100">
              <td className="pr-3">{s(x.kind_label)}</td><td className="pr-3">{s(x.name)}</td><td className="pr-3">{s(x.version)}</td>
              <td className="pr-3">{s(x.processing_status)} {x.obsolete === true && <Badge tone="bad">obsolète : à réévaluer</Badge>}</td><td>{s(x.validation_result)}</td>
            </tr>))}
          </tbody>
        </table>
      )}
      {canWrite && (
        <div className="mt-3 grid gap-2 sm:grid-cols-5">
          <label className="text-xs text-slate-600">Type
            <select className={fieldClass} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{Object.entries(DOC_KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="text-xs text-slate-600 sm:col-span-2">Nom ou référence<input className={fieldClass} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <label className="text-xs text-slate-600">Date<input type="date" className={fieldClass} value={f.doc_date} onChange={(e) => setF({ ...f, doc_date: e.target.value })} /></label>
          <label className="text-xs text-slate-600">Source<input className={fieldClass} value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} /></label>
          <div><Button size="sm" variant="outline" disabled={call.isPending || !f.name.trim()} onClick={() => { call.mutate({ path: "documents", json: { author: who, kind: f.kind, name: f.name, doc_date: f.doc_date || null, source: f.source || null, version: f.version || null } }); setF({ ...f, name: "", doc_date: "", source: "" }); }}>Associer le document</Button></div>
        </div>
      )}
      {call.error != null && <div className="mt-2"><ErrorBox error={call.error} /></div>}
    </Card>
  );
}

// ---------------------------------------------------------------- module 2

function Objectives({ base, canWrite, who }: { base: string; canWrite: boolean; who: string }) {
  const q = useGet(base, "objectives");
  const call = useCall(base);
  const [f, setF] = useState<{ title: string; cycle_key: string; assertions: string[] }>({ title: "", cycle_key: "", assertions: [] });
  const [why, setWhy] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const cov = d.coverage as Row;
  const objs = asRows(d.objectives);
  const cl = (d.cycle_labels ?? {}) as Record<string, string>;
  const proposed = objs.filter((o) => o.status === "proposed" && ((o.assertions as string[]) ?? []).length > 0);
  const matrix = cov.matrix as Row;
  const decide = (id: string, status: string) => call.mutate({ path: `objectives/${id}/decision`, json: { author: who, status, comment: why || null } });
  return (
    <div className="space-y-4">
      {call.error != null && <ErrorBox error={call.error} />}
      <Card>
        <CardTitle hint="assurance raisonnable sur l'absence d'anomalies significatives">Objectif général</CardTitle>
        <p className="text-sm">{s(d.general_objective)}</p>
      </Card>
      <Card className="overflow-x-auto">
        <CardTitle hint="propositions de la bibliothèque, modifiables, à valider ou rejeter">Objectifs par cycle</CardTitle>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <Button size="sm" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: "objectives/generate", json: { author: who } })}>Proposer les objectifs des cycles inclus</Button>
          <Button size="sm" variant="outline" disabled={!canWrite || call.isPending || proposed.length === 0}
            onClick={() => call.mutate({ path: "objectives/bulk-decision", json: { author: who, ids: proposed.map((o) => s(o.id)), status: "validated" } })}>
            Valider les {proposed.length} objectif(s) proposé(s)</Button>
          <input className={fieldClass + " max-w-xs"} placeholder="Motif obligatoire pour rejeter" value={why} onChange={(e) => setWhy(e.target.value)} aria-label="Motif du rejet" />
        </div>
        {objs.length === 0 ? <p className="text-sm text-slate-600">Aucun objectif. Incluez des cycles puis proposez les objectifs.</p> : (
          <table className="w-full text-left text-xs" aria-label="Objectifs">
            <thead><tr className="text-slate-500"><th className="pr-3">Cycle</th><th className="pr-3">Objectif</th><th className="pr-3">Assertions</th><th className="pr-3">Statut</th><th /></tr></thead>
            <tbody>{objs.map((o) => (
              <tr key={s(o.id)} className="border-t border-slate-100 align-top">
                <td className="pr-3">{cl[s(o.cycle_key, "")] ?? "Général"}</td>
                <td className="pr-3"><div className="font-medium">{s(o.title)}</div><div className="text-slate-500">{s(o.justification, "")}</div></td>
                <td className="pr-3">{(o.assertion_labels as string[] | undefined)?.join(", ") || <Badge tone="warn">aucune</Badge>}</td>
                <td className="pr-3"><Badge tone={o.status === "validated" ? "ok" : o.status === "rejected" ? "bad" : "neutral"}>{s(o.status_label)}</Badge> <span className="text-slate-400">{s(o.origin)}</span></td>
                <td className="whitespace-nowrap">{canWrite && o.status !== "validated" && <Button size="sm" disabled={call.isPending} onClick={() => decide(s(o.id), "validated")}>Valider</Button>}{canWrite && o.status !== "rejected" && <Button size="sm" variant="outline" disabled={call.isPending || why.trim().length < 5} onClick={() => decide(s(o.id), "rejected")}>Rejeter</Button>}</td>
              </tr>))}
            </tbody>
          </table>
        )}
        {canWrite && (
          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            <label className="text-xs text-slate-600">Objectif personnalisé<input className={fieldClass} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Cycle (clé)<input className={fieldClass} placeholder="ex. sales" value={f.cycle_key} onChange={(e) => setF({ ...f, cycle_key: e.target.value })} /></label>
            <fieldset className="text-xs text-slate-600"><legend>Assertions</legend>
              <div className="flex flex-wrap gap-x-2">{Object.entries(ASSERTIONS).map(([k, v]) => (
                <label key={k}><input type="checkbox" checked={f.assertions.includes(k)} onChange={(e) => setF({ ...f, assertions: e.target.checked ? [...f.assertions, k] : f.assertions.filter((x) => x !== k) })} /> {v}</label>))}</div>
            </fieldset>
            <div><Button size="sm" variant="outline" disabled={call.isPending || !f.title.trim()} onClick={() => { call.mutate({ path: "objectives", json: { author: who, title: f.title, cycle_key: f.cycle_key || null, assertions: f.assertions } }); setF({ title: "", cycle_key: "", assertions: [] }); }}>Ajouter l&apos;objectif</Button></div>
          </div>
        )}
      </Card>
      <Card className="overflow-x-auto">
        <CardTitle hint="contrôles de couverture déterministes">Couverture et matrice cycles–assertions</CardTitle>
        {asRows(cov.issues).length === 0 ? <p className="text-sm text-slate-600">Aucun écart de couverture détecté.</p> : (
          <ul className="mb-3 space-y-1 text-xs" data-testid="coverage-issues">{asRows(cov.issues).map((i, n) => <li key={n}><Badge tone={SEV_TONE[s(i.severity)] ?? "neutral"}>{SEV_LABEL[s(i.severity)]}</Badge> {s(i.message)}</li>)}</ul>
        )}
        {asRows(matrix?.rows).length > 0 && (
          <table className="text-center text-[11px]" aria-label="Matrice cycles–assertions">
            <thead><tr><th className="pr-2 text-left">Cycle</th>{asRows(matrix.assertions).map((a) => <th key={s(a.key)} className="px-1 font-normal text-slate-500">{s(a.label).slice(0, 10)}</th>)}</tr></thead>
            <tbody>{asRows(matrix.rows).map((r) => (
              <tr key={s(r.cycle_key)} className="border-t border-slate-100"><td className="pr-2 text-left">{s(r.label)}</td>
                {asRows(matrix.assertions).map((a) => <td key={s(a.key)}>{((r.cells as Record<string, unknown[]>)[s(a.key)] ?? []).length > 0 ? "●" : ""}</td>)}</tr>))}
            </tbody>
          </table>
        )}
      </Card>
      <Traceability base={base} canWrite={canWrite} who={who} />
    </div>
  );
}

const COVER_TONE: Record<string, Tone> = { covered: "ok", shared: "ok", partial: "warn", not_applicable: "neutral", provisional: "warn", uncovered: "bad", no_program: "warn" };

/** Chaîne de traçabilité Cycle → Objectif → Assertion → Risque → Travaux (responsable, réviseur, échéance) et décisions de couverture. */
function Traceability({ base, canWrite, who }: { base: string; canWrite: boolean; who: string }) {
  const [state, setState] = useState("");
  const [note, setNote] = useState("");
  const q = useGet(base, "coverage", state ? `?state=${state}` : "");
  const call = useCall(base);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const states = (d.states ?? {}) as Record<string, string>;
  const totals = (d.totals ?? {}) as Record<string, number>;
  const sm = (d.summary ?? {}) as Row;
  return (
    <Card className="overflow-x-auto">
      <CardTitle hint="un objectif n'est jamais abandonné sans travail, justification ou décision provisoire documentée">Traçabilité et couverture</CardTitle>
      {call.error != null && <ErrorBox error={call.error} />}
      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs" data-testid="coverage-totals">
        {Object.entries(states).map(([k, label]) => (
          <button key={k} type="button" onClick={() => setState(state === k ? "" : k)} aria-pressed={state === k}>
            <Badge tone={COVER_TONE[k] ?? "neutral"}>{label} : {totals[k] ?? 0}</Badge>
          </button>))}
        <span className="text-slate-500">Risques sans travail : {s(sm.risks_without_task, "0")} · travaux sans responsable : {s(sm.tasks_without_owner, "0")} · revues sans réviseur : {s(sm.review_gaps, "0")}</span>
      </div>
      <ExcludedRisks base={base} canWrite={canWrite} who={who} risks={asRows(d.excluded_cycle_risks)} />
      {canWrite && <input className={fieldClass + " mb-2 max-w-md"} placeholder="Justification (10 caractères min.) pour une décision de couverture" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Justification de couverture" />}
      {asRows(d.cycles).map((c) => (
        <details key={s(c.cycle_key)} className="mb-1" open={asRows(c.objectives).some((o) => o.state === "uncovered")}>
          <summary className="cursor-pointer text-sm font-medium">{s(c.label)} <span className="text-xs font-normal text-slate-500">· {asRows(c.objectives).length} objectif(s) · {s(c.risks_count, "0")} risque(s) · {s(c.tasks_count, "0")} travail(aux) {(c.flags as string[]).map((f) => `· ${f}`).join(" ")}</span></summary>
          <table className="mt-1 w-full text-left text-xs" aria-label={`Traçabilité ${s(c.label)}`}>
            <thead><tr className="text-slate-500"><th className="pr-3">Objectif</th><th className="pr-3">Assertions</th><th className="pr-3">Risques</th><th className="pr-3">Travaux (responsable / réviseur / échéance)</th><th className="pr-3">Couverture</th><th /></tr></thead>
            <tbody>{asRows(c.objectives).map((o) => (
              <tr key={s(o.id)} className="border-t border-slate-100 align-top">
                <td className="pr-3">{s(o.title)}</td>
                <td className="pr-3">{((o.assertion_labels as string[]) ?? []).join(", ")}</td>
                <td className="pr-3">{asRows(o.risks).map((r) => s(r.title)).join(" ; ") || "—"}</td>
                <td className="pr-3">{asRows(o.tasks).map((t) => <div key={s(t.id)}>{s(t.title)} — {s(t.owner, "sans responsable")} / {s(t.reviewer, "sans réviseur")} / {s(t.end_date, "sans date")}</div>)}</td>
                <td className="pr-3"><Badge tone={COVER_TONE[s(o.state)] ?? "neutral"}>{states[s(o.state)] ?? s(o.state)}</Badge>{!!o.coverage_note && <div className="text-slate-500">{s(o.coverage_note)}</div>}</td>
                <td className="whitespace-nowrap">{canWrite && (
                  <>
                    <Button size="sm" variant="outline" disabled={call.isPending || note.trim().length < 10} onClick={() => call.mutate({ path: `objectives/${s(o.id)}/coverage`, json: { author: who, status: "not_applicable", note } })}>Non applicable</Button>
                    <Button size="sm" variant="outline" disabled={call.isPending || note.trim().length < 10} onClick={() => call.mutate({ path: `objectives/${s(o.id)}/coverage`, json: { author: who, status: "provisional", note } })}>Provisoire</Button>
                    {o.coverage_status !== "auto" && <Button size="sm" variant="outline" disabled={call.isPending} onClick={() => call.mutate({ path: `objectives/${s(o.id)}/coverage`, json: { author: who, status: "auto", note: "" } })}>Automatique</Button>}
                  </>)}</td>
              </tr>))}
            </tbody>
          </table>
        </details>))}
    </Card>
  );
}

const EXCL_KINDS: Record<string, string> = { reintegrate: "Réintégrer le cycle", transversal: "Travail transversal", justified: "Maintenir, justifié" };

/** Risques rattachés à un cycle exclu : le professionnel réintègre, répond par un travail transversal ou justifie. */
function ExcludedRisks({ base, canWrite, who, risks }: { base: string; canWrite: boolean; who: string; risks: Row[] }) {
  const call = useCall(base);
  const tasks = useGet(base, "tasks");
  const [f, setF] = useState<Record<string, { kind: string; note: string; task: string }>>({});
  if (risks.length === 0) return null;
  const transversal = asRows(tasks.data?.tasks).filter((t) => ((t.cycle_keys as string[]) ?? []).length === 0);
  return (
    <div className="mb-3 rounded border border-amber-300 p-2 text-xs" data-testid="excluded-risks">
      <div className="font-medium">Risques rattachés à un cycle exclu</div>
      {call.error != null && <ErrorBox error={call.error} />}
      {risks.map((r) => {
        const id = s(r.id);
        const v = f[id] ?? { kind: "justified", note: "", task: "" };
        const dec = r.decision as Row | null;
        return (
          <div key={id} className="mt-1 border-t border-slate-100 pt-1">
            <Badge tone={r.important === true ? "bad" : "warn"}>{r.important === true ? "important" : "à examiner"}</Badge> {s(r.title)} <span className="text-slate-500">({s(r.cycle_label)})</span>
            {dec ? <div className="text-slate-600">Décision : {EXCL_KINDS[s(dec.kind)]} — {s(dec.note)} ({s(dec.by)})</div> : canWrite && (
              <div className="mt-1 flex flex-wrap items-end gap-2">
                <select className={fieldClass + " max-w-48"} aria-label="Décision" value={v.kind} onChange={(e) => setF({ ...f, [id]: { ...v, kind: e.target.value } })}>{Object.entries(EXCL_KINDS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
                {v.kind === "transversal" && <select className={fieldClass + " max-w-56"} aria-label="Travail transversal" value={v.task} onChange={(e) => setF({ ...f, [id]: { ...v, task: e.target.value } })}><option value="">— travail transversal —</option>{transversal.map((t) => <option key={s(t.id)} value={s(t.id)}>{s(t.title)}</option>)}</select>}
                <input className={fieldClass + " max-w-72"} placeholder="Justification (10 caractères min.)" value={v.note} onChange={(e) => setF({ ...f, [id]: { ...v, note: e.target.value } })} aria-label="Justification de la décision" />
                <Button size="sm" disabled={call.isPending || v.note.trim().length < 10 || (v.kind === "transversal" && !v.task)} onClick={() => call.mutate({ path: `risks/${id}/excluded-cycle-decision`, json: { author: who, kind: v.kind, note: v.note, task_id: v.task || undefined } })}>Enregistrer la décision</Button>
              </div>)}
          </div>);
      })}
    </div>
  );
}

// ---------------------------------------------------------------- module 3

function Risks({ base, canWrite, who }: { base: string; canWrite: boolean; who: string }) {
  const q = useGet(base, "risks");
  const an = useGet(base, "analysis");
  const mat = useGet(base, "materiality");
  const tasksQ = useGet(base, "tasks");
  const call = useCall(base);
  const [sel, setSel] = useState<string | null>(null);
  const [form, setForm] = useState({ inherent: "not_assessed", control: "not_assessed", rationale: "", response: "", sigWhy: "" });
  const [mp, setMp] = useState({ benchmark: "manual", value: "", pct: "1", just: "" });
  const [vp, setVp] = useState("");
  if (q.isLoading || an.isLoading || mat.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const risks = asRows(d.risks);
  const cl = (d.cycle_labels ?? {}) as Record<string, string>;
  const analysis = an.data?.analysis as Row | null | undefined;
  const m = mat.data ?? {};
  const cur = (m.current ?? {}) as Row;
  const cursor = risks.find((r) => s(r.id) === sel);
  const open = (r: Row) => { setSel(s(r.id)); setForm({ inherent: s(r.inherent_level), control: s(r.control_level), rationale: s(r.rationale, ""), response: s(r.response, ""), sigWhy: s(r.significant_justification, "") }); };
  return (
    <div className="space-y-4">
      {call.error != null && <ErrorBox error={call.error} />}
      <Card>
        <CardTitle hint="seuils calculés par le moteur, choix et justification de l'auditeur">Seuil de signification</CardTitle>
        {m.defined === true ? (
          <p className="text-sm" data-testid="materiality">Global {money(cur.overall)} · travail {money(cur.performance)} · anomalies négligeables {money(cur.trivial)} — décidé par {s(((m.plan ?? {}) as Row).decided_by)}.</p>
        ) : <p className="text-sm text-amber-700">Seuil non défini : à choisir par l&apos;auditeur (base, pourcentage, justification).</p>}
        {canWrite && (
          <div className="mt-2 grid gap-2 sm:grid-cols-5">
            <label className="text-xs text-slate-600">Base
              <select className={fieldClass} value={mp.benchmark} onChange={(e) => setMp({ ...mp, benchmark: e.target.value })}>
                {Object.entries((m.benchmark_labels ?? {}) as Record<string, string>).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
            <label className="text-xs text-slate-600">Montant (base « saisi »)<input className={fieldClass} inputMode="decimal" value={mp.value} onChange={(e) => setMp({ ...mp, value: e.target.value })} /></label>
            <label className="text-xs text-slate-600">% de la base<input className={fieldClass} inputMode="decimal" value={mp.pct} onChange={(e) => setMp({ ...mp, pct: e.target.value })} /></label>
            <label className="text-xs text-slate-600 sm:col-span-2">Justification<input className={fieldClass} value={mp.just} onChange={(e) => setMp({ ...mp, just: e.target.value })} /></label>
            <div><Button size="sm" disabled={call.isPending || mp.just.trim().length < 10} onClick={() => call.mutate({ path: "materiality", method: "PUT", json: { author: who, plan: { benchmark: mp.benchmark, benchmark_value: mp.benchmark === "manual" ? mp.value : undefined, pct: mp.pct, justification: mp.just, decided_by: who } } })}>Calculer et enregistrer</Button></div>
          </div>
        )}
        <p className="mt-2 text-xs text-slate-500">{s(m.practice_note)}</p>
      </Card>

      <Card className="overflow-x-auto">
        <CardTitle hint="réutilise le moteur déterministe ; un signal n'est ni une preuve ni une fraude">Analyse financière préliminaire</CardTitle>
        <div className="flex flex-wrap items-end gap-2">
          <Button size="sm" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: "analysis/run", json: { author: who, variation_pct: vp.trim() || undefined } })}>Lancer l&apos;analyse</Button>
          <label className="text-xs text-slate-600">Seuil de variation retenu (%) — réglage de travail, non normatif
            <input className={fieldClass + " max-w-40"} inputMode="decimal" placeholder="20 (défaut)" value={vp} onChange={(e) => setVp(e.target.value)} aria-label="Seuil de variation en pourcentage" /></label>
        </div>
        {analysis ? (
          <div className="mt-2 space-y-2 text-xs">
            {analysis.stale === true && <Badge tone="bad">calculée sur une version antérieure des données</Badge>}
            {asRows(analysis.signals).length === 0 ? <p>Aucun signal détecté.</p> : (
              <ul className="space-y-1" data-testid="signals">{asRows(analysis.signals).slice(0, 40).map((x) => {
                const f = (x.facts ?? {}) as Row;
                return (
                  <li key={s(x.id)}><Badge tone={x.level === "potential_anomaly" ? "bad" : x.level === "descriptive" ? "neutral" : "warn"}>{s(x.level_label, "signal")}</Badge> {s(x.title)} <span className="text-slate-400">({s(x.cycle_label, "global")})</span>
                    {!!f.criteria && (
                      <details className="ml-1 inline-block align-top text-slate-600"><summary className="cursor-pointer underline">critères et limites</summary>
                        <div>Critère : {s(f.criteria)}</div><div>Limites : {s(f.limits)}</div>
                        {asRows(f.evidence).map((ev, n) => <div key={n}>• {s(ev.entry_id)} · {s(ev.entry_date)} · compte {s(ev.account_code)} · {money(ev.amount)} {s(ev.description, "")}</div>)}
                      </details>)}
                  </li>);
              })}</ul>
            )}
            {asRows(analysis.unavailable).length > 0 && <ul className="list-disc pl-5 text-slate-600">{asRows(analysis.unavailable).map((u) => <li key={s(u.analysis)}>Non réalisée ({s(u.analysis)}) : {s(u.reason)}</li>)}</ul>}
            <p className="text-slate-500">{s(analysis.note)}</p>
          </div>
        ) : <p className="mt-2 text-sm text-slate-600">Analyse non réalisée.</p>}
        <ComparisonPanel base={base} />
      </Card>

      {canWrite && <BulkRisks base={base} who={who} risks={risks} />}
      {canWrite && <MergeRisks base={base} who={who} risks={risks} />}
      {canWrite && <SplitRisk base={base} who={who} risks={risks} tasks={asRows(tasksQ.data?.tasks)} />}
      <RiskGridPanel who={who} canWrite={canWrite} />
      <Card className="overflow-x-auto">
        <CardTitle hint="niveaux qualitatifs ; aucun pourcentage de probabilité ni score global">Registre et matrice des risques</CardTitle>
        {risks.length === 0 ? <p className="text-sm text-slate-600">Aucun risque. Lancez l&apos;analyse puis l&apos;assistant (onglet Synthèse), ou saisissez un risque.</p> : (
          <table className="w-full text-left text-xs" aria-label="Risques">
            <thead><tr className="text-slate-500"><th className="pr-3">Cycle</th><th className="pr-3">Risque</th><th className="pr-3">RI</th><th className="pr-3">RC</th><th className="pr-3">Cible RND</th><th className="pr-3">Statut</th><th /></tr></thead>
            <tbody>{risks.map((r) => (
              <tr key={s(r.id)} className="border-t border-slate-100 align-top">
                <td className="pr-3">{cl[s(r.cycle_key, "")] ?? "États financiers"}</td>
                <td className="pr-3"><div className="font-medium">{s(r.title)}{r.significant === true && <> <Badge tone="bad">significatif</Badge></>}</div><div className="text-slate-500">{s(r.fact, "")}</div></td>
                <td className="pr-3"><Badge tone={LEVEL_TONE[s(r.inherent_level)]}>{LEVELS[s(r.inherent_level)]}</Badge></td>
                <td className="pr-3"><Badge tone={LEVEL_TONE[s(r.control_level)]}>{LEVELS[s(r.control_level)]}</Badge>{r.control_provisional === true && <div className="text-amber-700">évaluation provisoire</div>}</td>
                <td className="pr-3">{LEVELS[s(r.detection_level)]}<div className="text-slate-400">suggestion : {s(((r.detection_suggestion ?? {}) as Row).suggested) === "—" ? "—" : LEVELS[s(((r.detection_suggestion ?? {}) as Row).suggested)]}</div></td>
                <td className="pr-3"><Badge tone={r.status === "validated" ? "ok" : r.status === "rejected" ? "bad" : "neutral"}>{r.status === "validated" ? "Validé" : r.status === "rejected" ? "Rejeté" : "Proposé"}</Badge> <span className="text-slate-400">{s(r.origin)}</span>{r.stale === true && <div className="text-amber-700">à réévaluer</div>}</td>
                <td><Button size="sm" variant="outline" onClick={() => open(r)}>Évaluer</Button></td>
              </tr>))}
            </tbody>
          </table>
        )}
        <p className="mt-2 text-xs text-slate-500">{s(d.note)}</p>
      </Card>

      {cursor && (
        <Card data-testid="risk-detail">
          <CardTitle>{s(cursor.title)}</CardTitle>
          <dl className="mb-3 grid gap-1 text-xs sm:grid-cols-2">
            <div><dt className="font-medium">Fait observé (moteur)</dt><dd>{s(cursor.fact)}</dd></div>
            <div><dt className="font-medium">Signal détecté</dt><dd>{s(cursor.signal)}</dd></div>
            <div><dt className="font-medium">Hypothèse à investiguer</dt><dd>{s(cursor.hypothesis)}</dd></div>
            <div><dt className="font-medium">Informations manquantes</dt><dd>{((cursor.missing_info as string[]) ?? []).join(" ; ") || "—"}</dd></div>
          </dl>
          <div className="grid gap-2 sm:grid-cols-4">
            <label className="text-xs text-slate-600">Risque inhérent<select className={fieldClass} disabled={!canWrite} value={form.inherent} onChange={(e) => setForm({ ...form, inherent: e.target.value })}>{Object.entries(LEVELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label className="text-xs text-slate-600">Risque lié au contrôle<select className={fieldClass} disabled={!canWrite} value={form.control} onChange={(e) => setForm({ ...form, control: e.target.value })}>{Object.entries(LEVELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label className="text-xs text-slate-600 sm:col-span-2">Justification de l&apos;évaluation professionnelle<textarea className={areaCls} disabled={!canWrite} value={form.rationale} onChange={(e) => setForm({ ...form, rationale: e.target.value })} /></label>
            <label className="text-xs text-slate-600 sm:col-span-4">Réponse d&apos;audit envisagée<textarea className={areaCls} disabled={!canWrite} value={form.response} onChange={(e) => setForm({ ...form, response: e.target.value })} /></label>
          </div>
          {canWrite && (
            <div className="mt-2 flex flex-wrap items-end gap-2">
              <Button size="sm" disabled={call.isPending} onClick={() => call.mutate({ path: `risks/${s(cursor.id)}`, method: "PATCH", json: { author: who, inherent_level: form.inherent, control_level: form.control, rationale: form.rationale || undefined, response: form.response || undefined } })}>Enregistrer l&apos;évaluation</Button>
              <Button size="sm" variant="outline" disabled={call.isPending} onClick={() => call.mutate({ path: `risks/${s(cursor.id)}/decision`, json: { author: who, status: "validated" } })}>Valider</Button>
              <Button size="sm" variant="outline" disabled={call.isPending || form.sigWhy.trim().length < 5} onClick={() => call.mutate({ path: `risks/${s(cursor.id)}/decision`, json: { author: who, status: "rejected", comment: form.sigWhy } })}>Rejeter (motif ci-contre)</Button>
              <input className={fieldClass + " max-w-sm"} placeholder="Motif de rejet / jugement « significatif »" value={form.sigWhy} onChange={(e) => setForm({ ...form, sigWhy: e.target.value })} aria-label="Motif ou jugement" />
              <Button size="sm" variant="outline" disabled={call.isPending || form.sigWhy.trim().length < 10} onClick={() => call.mutate({ path: `risks/${s(cursor.id)}/significant`, json: { author: who, significant: true, justification: form.sigWhy } })}>Qualifier de significatif</Button>
            </div>
          )}
          <p className="mt-2 text-xs text-slate-500">{s(cursor.relation_note)}</p>
        </Card>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- module 4

const PALETTE = ["#334155", "#0f766e", "#b45309", "#6d28d9", "#be123c", "#0369a1"];

function Gantt({ tasks, names }: { tasks: Row[]; names: Record<string, string> }) {
  const dated = tasks.filter((t) => t.start_date && t.end_date && t.status !== "cancelled");
  if (dated.length === 0) return <p className="text-sm text-slate-600">Aucune tâche datée : proposez ou saisissez des dates.</p>;
  const ms = (v: unknown) => new Date(s(v)).getTime();
  const DAY = 86400000;
  const min = Math.min(...dated.map((t) => ms(t.start_date)));
  const max = Math.max(...dated.map((t) => ms(t.end_date)));
  const span = Math.max(max - min + DAY, DAY);
  const owners = Array.from(new Set(dated.map((t) => s(t.owner_id, ""))));
  const color = (o: string) => (o ? PALETTE[owners.indexOf(o) % PALETTE.length] : "#94a3b8");
  const weeks: number[] = [];
  for (let t = min; t <= max; t += 7 * DAY) weeks.push(t);
  return (
    <div className="space-y-1" data-testid="gantt" role="img" aria-label="Diagramme de Gantt des travaux">
      <div className="mb-1 flex flex-wrap gap-3 text-[11px]">
        {owners.map((o) => <span key={o || "none"} className="inline-flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color(o) }} />{o ? (names[o] ?? "?") : "non attribué"}</span>)}
      </div>
      <div className="flex items-center gap-2 text-[10px] text-slate-500">
        <div className="w-48 shrink-0" />
        <div className="relative h-4 flex-1">{weeks.map((w) => <span key={w} className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${((w - min) / span) * 100}%` }}>{new Date(w).toISOString().slice(5, 10)}</span>)}</div>
      </div>
      {dated.map((t) => (
        <div key={s(t.id)} className="flex items-center gap-2 text-[11px]">
          <div className="w-48 shrink-0 truncate" title={s(t.title)}>{s(t.title)}</div>
          <div className="relative h-4 flex-1 rounded bg-slate-100">
            {weeks.map((w) => <span key={w} className="absolute top-0 h-4 border-l border-slate-200" style={{ left: `${((w - min) / span) * 100}%` }} />)}
            <div className="absolute h-4 rounded" style={{ background: color(s(t.owner_id, "")), left: `${((ms(t.start_date) - min) / span) * 100}%`, width: `${Math.max(((ms(t.end_date) - ms(t.start_date) + DAY) / span) * 100, 1.2)}%` }} title={`${s(t.title)} : ${s(t.start_date)} → ${s(t.end_date)} (${names[s(t.owner_id, "")] ?? "non attribué"})`} />
          </div>
        </div>
      ))}
    </div>
  );
}

function Schedule({ base, canWrite, who }: { base: string; canWrite: boolean; who: string }) {
  const q = useGet(base, "tasks");
  const team = useGet(base, "team");
  const call = useCall(base);
  const [prop, setProp] = useState<Row | null>(null);
  const [alloc, setAlloc] = useState<Row | null>(null);
  const [revs, setRevs] = useState<Row | null>(null);
  const [fix, setFix] = useState<Row | null>(null);
  const [redate, setRedate] = useState(false);
  const [nt, setNt] = useState({ title: "", hours: "", start: "", end: "" });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = q.data!;
  const tasks = asRows(d.tasks);
  const chk = d.check as Row;
  const members = asRows(team.data?.members);
  const name = (id: unknown) => (id ? s(members.find((m) => m.auditor_id === id)?.name, "?") : "—");
  const assign = (tid: string, owner: string) => call.mutate({ path: `tasks/${tid}/assign`, json: owner ? { author: who, owner_id: owner } : { author: who, clear_owner: true } });
  const issues = asRows(chk.issues);
  const cl = (d.cycle_labels ?? {}) as Record<string, string>;
  const depsOf = (t: Row) => (t.depends_on as string[] | undefined) ?? [];
  const ttl = (id: unknown) => s(tasks.find((x) => x.id === id)?.title, "?");
  const review = (tid: string, rev: string) => call.mutate({ path: `tasks/${tid}/assign`, json: rev ? { author: who, reviewer_id: rev } : { author: who, clear_reviewer: true } });
  return (
    <div className="space-y-4">
      {call.error != null && <ErrorBox error={call.error} />}
      <Card className="overflow-x-auto">
        <CardTitle hint="travaux prévisionnels : rien n'est exécuté ; heures = hypothèses à confirmer">Programme prévisionnel de travail</CardTitle>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <Button size="sm" disabled={!canWrite || call.isPending} onClick={() => call.mutate({ path: "tasks/generate", json: { author: who } })}>Proposer les travaux (objectifs et risques)</Button>
          <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={async () => setAlloc(await api(`${base}/plan/allocation`, loose))}>Proposer les responsables</Button>
          <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={async () => setProp(await call.mutateAsync({ path: `schedule/propose${redate ? "?include_dated=true" : ""}` }))}>Proposer un calendrier</Button>
          <label className="text-xs text-slate-600"><input type="checkbox" checked={redate} onChange={(e) => setRedate(e.target.checked)} aria-label="Recalculer aussi les tâches datées" /> recalculer aussi les tâches déjà datées (les travaux confirmés ne bougent jamais)</label>
          <Button size="sm" variant="outline" disabled={!canWrite || call.isPending} onClick={async () => setRevs(await api(`${base}/plan/reviewers`, loose))}>Proposer les réviseurs</Button>
          <Badge tone="neutral">budget total {s(chk.budget_hours)} h</Badge>
          <Badge tone={chk.feasible === true ? "ok" : "bad"}>{chk.feasible === true ? "calendrier faisable" : "conflits bloquants"}</Badge>
        </div>
        {alloc && (
          <div className="mb-3 rounded border border-slate-200 p-2 text-xs" data-testid="allocation-proposal">
            {asRows(alloc.proposals).length === 0 ? <p>Aucune affectation à proposer (toutes les tâches ont un responsable, ou aucune n&apos;est possible).</p> : (
              <>
                <p>{asRows(alloc.proposals).length} affectation(s) proposée(s) — <b>allocation prévisionnelle</b> (faisabilité calendaire non confirmée tant que les travaux ne sont pas datés) : contraintes obligatoires (disponibilité, conflit d&apos;intérêts, capacité de la période, compétences obligatoires établies, niveau minimal) respectées ; compétences inconnues jamais présumées.{asRows(alloc.proposals).filter((x) => x.supervised === true).length > 0 && ` ${asRows(alloc.proposals).filter((x) => x.supervised === true).length} sous supervision.`}</p>
                {canWrite && <Button size="sm" onClick={async () => { await call.mutateAsync({ path: "allocation/apply", json: { author: who, items: asRows(alloc.proposals).map((x) => ({ task_id: s(x.task_id), owner_id: s(x.owner_id) })) } }); setAlloc(await api(`${base}/plan/allocation`, loose)); }}>Appliquer ces affectations</Button>}
              </>
            )}
            {asRows(((alloc.capacity as Row | undefined)?.people)).length > 0 && (
              <table className="mt-1 text-xs" aria-label="Capacité prévisionnelle"><thead><tr className="text-slate-500"><th className="pr-3 text-left">Intervenant</th><th className="pr-3" data-num>Charge (h)</th><th className="pr-3" data-num>Capacité (h)</th><th data-num>Marge (h)</th></tr></thead>
                <tbody>{asRows((alloc.capacity as Row).people).map((p) => <tr key={s(p.auditor_id)} className={p.over_capacity === true ? "text-red-700" : ""}><td className="pr-3">{s(p.name)}</td><td className="pr-3 tabular">{s(p.total_hours)}</td><td className="pr-3 tabular">{s(p.capacity_hours, "non évaluable")}</td><td className="tabular">{s(p.margin_hours)}</td></tr>)}</tbody></table>
            )}
            {asRows(alloc.unresolved).length > 0 && (
              <ul className="mt-1 list-disc pl-5 text-amber-700">{asRows(alloc.unresolved).map((u) => <li key={s(u.task_id)}>Aucune solution pour « {s(u.title)} » : {((u.reasons as string[]) ?? []).slice(0, 2).join(" ; ")}</li>)}</ul>
            )}
          </div>
        )}
        {revs && (
          <div className="mb-3 rounded border border-slate-200 p-2 text-xs" data-testid="reviewer-proposal">
            {asRows(revs.proposals).length === 0 ? <p>Aucun réviseur à proposer.</p> : (
              <>
                <p>{asRows(revs.proposals).length} réviseur(s) proposé(s) : jamais l&apos;exécutant, disponible après la fin du travail, heures de revue imputées sur la charge (part réglable, hypothèse).</p>
                {canWrite && <Button size="sm" onClick={async () => { await call.mutateAsync({ path: "reviewers/apply", json: { author: who, items: asRows(revs.proposals).map((x) => ({ task_id: s(x.task_id), reviewer_id: s(x.reviewer_id) })) } }); setRevs(null); }}>Appliquer ces réviseurs</Button>}
              </>
            )}
            {asRows(revs.unresolved).length > 0 && (
              <ul className="mt-1 list-disc pl-5 text-amber-700">{asRows(revs.unresolved).map((u) => <li key={s(u.task_id)}>Aucun réviseur pour « {s(u.title)} » : {((u.reasons as string[]) ?? []).slice(0, 2).join(" ; ")}</li>)}</ul>
            )}
          </div>
        )}
        {prop && (
          <div className="mb-3 rounded border border-slate-200 p-2 text-xs" data-testid="schedule-proposal">
            {prop.feasible === true
              ? <><p>{asRows(prop.proposals).length} date(s) proposée(s) par le moteur.</p>{canWrite && <Button size="sm" onClick={() => call.mutate({ path: "schedule/apply", json: { author: who, proposals: prop.proposals } })}>Appliquer (tâches non confirmées)</Button>}</>
              : <ul className="list-disc pl-5 text-amber-700">{(prop.reasons as string[]).map((x) => <li key={x}>{x}</li>)}</ul>}
          </div>
        )}
        {tasks.length === 0 ? <p className="text-sm text-slate-600">Aucun travail. Incluez des cycles, générez les objectifs, puis proposez les travaux.</p> : (
          <table className="w-full text-left text-xs" aria-label="Travaux">
            <thead><tr className="text-slate-500"><th className="pr-3">Tâche</th><th className="pr-3">Cycle</th><th className="pr-3" data-num>Heures</th><th className="pr-3">Dates</th><th className="pr-3">Après</th><th className="pr-3">Responsable</th><th>Réviseur</th></tr></thead>
            <tbody>{tasks.map((t) => (
              <tr key={s(t.id)} className="border-t border-slate-100 align-top">
                <td className="pr-3"><div className="font-medium">{s(t.title)}</div><div className="text-slate-500">{s(t.work_type_label)} · {s(t.origin)}{t.min_experience ? ` · niveau minimal : ${s(t.min_experience)}` : ""}</div></td>
                <td className="pr-3">{(t.cycle_keys as string[]).map((k) => cl[k] ?? k).join(", ") || "transversal"}</td>
                <td className="pr-3 tabular">{s(t.hours)}{t.hours_basis === "hypothesis" && <div className="text-amber-700">hypothèse</div>}</td>
                <td className="pr-3 whitespace-nowrap">{s(t.start_date)} → {s(t.end_date)}</td>
                <td className="pr-3 text-slate-500">{depsOf(t).length === 0 ? "—" : depsOf(t).slice(0, 2).map(ttl).join(" ; ").slice(0, 60)}{depsOf(t).length > 2 ? ` (+${depsOf(t).length - 2})` : ""}</td>
                <td className="pr-3">
                  {canWrite
                    ? <select className={fieldClass} aria-label={`Responsable ${s(t.title)}`} value={s(t.owner_id, "")} onChange={(e) => assign(s(t.id), e.target.value)}><option value="">— non attribué —</option>{members.map((m) => <option key={s(m.auditor_id)} value={s(m.auditor_id)}>{s(m.name)}</option>)}</select>
                    : name(t.owner_id)}
                </td>
                <td>
                  {canWrite
                    ? <select className={fieldClass} aria-label={`Réviseur ${s(t.title)}`} value={s(t.reviewer_id, "")} onChange={(e) => review(s(t.id), e.target.value)}><option value="">{t.review_required === true ? "— à désigner —" : "— sans revue —"}</option>{members.map((m) => <option key={s(m.auditor_id)} value={s(m.auditor_id)}>{s(m.name)}</option>)}</select>
                    : name(t.reviewer_id)}
                </td>
              </tr>))}
            </tbody>
          </table>
        )}
        {canWrite && (
          <div className="mt-3 grid gap-2 sm:grid-cols-5">
            <label className="text-xs text-slate-600 sm:col-span-2">Nouvelle tâche<input className={fieldClass} value={nt.title} onChange={(e) => setNt({ ...nt, title: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Heures<input className={fieldClass} inputMode="decimal" value={nt.hours} onChange={(e) => setNt({ ...nt, hours: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Début<input type="date" className={fieldClass} value={nt.start} onChange={(e) => setNt({ ...nt, start: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Fin<input type="date" className={fieldClass} value={nt.end} onChange={(e) => setNt({ ...nt, end: e.target.value })} /></label>
            <div><Button size="sm" variant="outline" disabled={call.isPending || !nt.title.trim()} onClick={() => { call.mutate({ path: "tasks", json: { author: who, title: nt.title, hours: nt.hours || null, start_date: nt.start || null, end_date: nt.end || null } }); setNt({ title: "", hours: "", start: "", end: "" }); }}>Ajouter</Button></div>
          </div>
        )}
      </Card>
      <CriticalPath base={base} />
      <Card><CardTitle hint="diagramme de Gantt (dates des tâches)">Calendrier</CardTitle><Gantt tasks={tasks} names={Object.fromEntries(members.map((m) => [s(m.auditor_id), s(m.name)]))} /></Card>
      <Card>
        <CardTitle hint="contrôles déterministes de dépendances, dates, disponibilités et charge">Conflits et contrôles</CardTitle>
        {issues.length === 0 ? <p className="text-sm text-slate-600">Aucun conflit détecté.</p> : (
          <ul className="space-y-1 text-xs" data-testid="schedule-issues">{issues.map((i, n) => <li key={n}><Badge tone={SEV_TONE[s(i.severity)] ?? "neutral"}>{SEV_LABEL[s(i.severity)]}</Badge> {s(i.message)}
            {canWrite && i.code === "overload" && !!i.from && <Button size="sm" variant="outline" className="ml-2" onClick={async () => setFix(await api(`${base}/plan/impact/unavailability/replan?auditor_id=${s(i.ref)}&start=${s(i.from)}&end=${s(i.to)}`, loose))}>Proposer une résolution</Button>}</li>)}</ul>
        )}
        {fix && <ReplanResult base={base} impact={fix} canWrite={canWrite} who={who} onClose={() => setFix(null)} />}
        <p className="mt-2 text-xs text-slate-500">{s(chk.note)}</p>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------- module 5

function Team({ base, canWrite, who }: { base: string; canWrite: boolean; who: string }) {
  const team = useGet(base, "team");
  const wl = useGet(base, "workload");
  const aud = useQuery({ queryKey: ["plan", base, "auditors"], queryFn: () => api("/planning/auditors", loose) });
  const call = useCall(base);
  const qc = useQueryClient();
  const createAud = useMutation({
    mutationFn: (json: unknown) => api("/planning/auditors", loose, { json }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["plan", base] }),
  });
  const [f, setF] = useState({ name: "", experience: "unknown", skills: "", verified: "" });
  const [decl, setDecl] = useState<string[]>([]);
  const rulesQ = useGet(base, "tasks");
  const [role, setRole] = useState("senior");
  const [un, setUn] = useState({ auditor: "", from: "", to: "", reason: "" });
  const [impact, setImpact] = useState<Row | null>(null);
  if (team.isLoading || wl.isLoading) return <Loading />;
  if (team.error) return <ErrorBox error={team.error} />;
  const members = asRows(team.data?.members);
  const roles = (team.data?.roles ?? {}) as Record<string, string>;
  const inTeam = new Set(members.map((m) => s(m.auditor_id)));
  const available = asRows(aud.data?.auditors).filter((a) => a.active !== false && !inTeam.has(s(a.id)));
  const people = asRows(wl.data?.people);
  const cl = (team.data?.cycle_labels ?? {}) as Record<string, string>;
  const prof: Record<string, Row> = Object.fromEntries(asRows(aud.data?.auditors).map((a) => [s(a.id), a]));
  const addUnavailability = async () => {
    const cur = asRows(prof[un.auditor]?.unavailability) as { from: string; to: string; reason: string }[];
    if (!cur.some((x) => x.from === un.from && x.to === un.to)) { // une période déjà déclarée n'est pas dupliquée : on remesure seulement
      await call.mutateAsync({ path: `/planning/auditors/${un.auditor}`, method: "PATCH", json: { unavailability: [...cur, { from: un.from, to: un.to, reason: un.reason || "indisponibilité" }] } });
    }
    setImpact(await api(`${base}/plan/impact/unavailability/replan?auditor_id=${un.auditor}&start=${un.from}&end=${un.to}`, loose));
    qc.invalidateQueries({ queryKey: ["plan", base] });
  };
  return (
    <div className="space-y-4">
      {(call.error ?? createAud.error) != null && <ErrorBox error={call.error ?? createAud.error} />}
      <Card className="overflow-x-auto">
        <CardTitle hint="profil professionnel ; ce n'est pas un compte d'accès">Équipe de la mission</CardTitle>
        {members.length === 0 ? <p className="text-sm text-slate-600">Aucun intervenant.</p> : (
          <table className="w-full text-left text-xs" aria-label="Équipe">
            <thead><tr className="text-slate-500"><th className="pr-3">Nom</th><th className="pr-3">Rôle</th><th className="pr-3">Expérience</th><th className="pr-3">Compétences</th><th className="pr-3">Cycles attribués</th><th className="pr-3">Indisponibilités</th><th>Indépendance (déclarative)</th></tr></thead>
            <tbody>{members.map((m) => (
              <tr key={s(m.id)} className="border-t border-slate-100">
                <td className="pr-3 font-medium">{s(m.name)}{m.profile_incomplete === true && <> <Badge tone="warn">profil incomplet</Badge></>}</td>
                <td className="pr-3">{s(m.role_label)}</td><td className="pr-3">{s(m.experience)}</td><td className="pr-3">
                  {canWrite ? (
                    <div className="space-y-1">
                      <input className={fieldClass} defaultValue={((m.skills as string[]) ?? []).join(", ")} placeholder="non renseignées" aria-label={`Compétences déclarées de ${s(m.name)}`}
                        onBlur={(e) => { const v = e.target.value.split(",").map((x) => x.trim()).filter(Boolean); if (v.join(",") !== ((m.skills as string[]) ?? []).join(",")) call.mutate({ path: `/planning/auditors/${s(m.auditor_id)}`, method: "PATCH", json: { skills: v } }); }} />
                      <input className={fieldClass} defaultValue={((m.verified_skills as string[]) ?? []).join(", ")} placeholder="vérifiées : aucune" aria-label={`Compétences vérifiées de ${s(m.name)}`}
                        onBlur={(e) => { const v = e.target.value.split(",").map((x) => x.trim()).filter(Boolean); if (v.join(",") !== ((m.verified_skills as string[]) ?? []).join(",")) call.mutate({ path: `/planning/auditors/${s(m.auditor_id)}`, method: "PATCH", json: { verified_skills: v } }); }} />
                    </div>
                  ) : (((m.skills as string[]) ?? []).join(", ") || "non renseignées")}</td>
                <td className="pr-3">{((m.cycle_keys as string[]) ?? []).map((k) => cl[k] ?? k).join(", ") || "—"}</td>
                <td className="pr-3">{asRows(prof[s(m.auditor_id)]?.unavailability).map((u) => `${s(u.from)} → ${s(u.to)}`).join(" ; ") || "—"}</td>
                <td>{m.independence_declared === true ? <Badge tone="neutral">déclarée par {s(m.independence_declared_by)}</Badge>
                  : canWrite ? <label className="whitespace-nowrap"><input type="checkbox" checked={decl.includes(s(m.id))} onChange={() => setDecl((p) => (p.includes(s(m.id)) ? p.filter((x) => x !== s(m.id)) : [...p, s(m.id)]))} aria-label={`Déclaration d'indépendance de ${s(m.name)}`} /> à enregistrer</label> : <Badge tone="warn">non déclarée</Badge>}</td>
              </tr>))}
            </tbody>
          </table>
        )}
        {canWrite && members.some((m) => m.independence_declared !== true) && (
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
            <Button size="sm" variant="outline" disabled={call.isPending || decl.length === 0} onClick={async () => { for (const id of decl) await call.mutateAsync({ path: `team/${id}/independence`, json: { by: who } }); setDecl([]); }}>Enregistrer les {decl.length} déclaration(s) cochée(s)</Button>
            <span className="text-slate-500">Chaque déclaration reste individuelle : cochez uniquement les personnes concernées.</span>
          </div>
        )}
        {canWrite && (
          <label className="mt-2 block text-xs text-slate-600">Règle d&apos;affectation sous le niveau d&apos;expérience minimal d&apos;un travail (hypothèse configurable, à valider)
            <select className={fieldClass + " max-w-96"} aria-label="Règle d'expérience minimale" value={s(((rulesQ.data?.settings as Row | undefined)?.assignment_rules as Row | undefined)?.below_min_experience, "forbid")}
              onChange={(e) => call.mutate({ path: "header", method: "PUT", json: { author: who, settings: { assignment_rules: { below_min_experience: e.target.value } } } })}>
              <option value="forbid">Interdit (aucune proposition automatique)</option><option value="with_supervision">Autorisé sous supervision (revue requise)</option></select></label>
        )}
        {canWrite && available.length > 0 && (
          <div className="mt-3 flex flex-wrap items-end gap-2">
            <label className="text-xs text-slate-600">Ajouter un intervenant
              <select className={fieldClass} aria-label="Intervenant à ajouter" id="add-aud" defaultValue="">
                <option value="" disabled>— choisir —</option>{available.map((a) => <option key={s(a.id)} value={s(a.id)}>{s(a.name)}</option>)}
              </select></label>
            <label className="text-xs text-slate-600">Rôle<select className={fieldClass} value={role} onChange={(e) => setRole(e.target.value)}>{Object.entries(roles).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <Button size="sm" disabled={call.isPending} onClick={() => { const v = (document.getElementById("add-aud") as HTMLSelectElement).value; if (v) call.mutate({ path: "team", json: { author: who, auditor_id: v, role } }); }}>Ajouter à la mission</Button>
          </div>
        )}
        {canWrite && (
          <div className="mt-3 grid gap-2 sm:grid-cols-4">
            <label className="text-xs text-slate-600">Nouveau profil — nom<input className={fieldClass} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Expérience<select className={fieldClass} value={f.experience} onChange={(e) => setF({ ...f, experience: e.target.value })}>{["unknown", "junior", "confirmed", "senior", "expert"].map((x) => <option key={x}>{x}</option>)}</select></label>
            <label className="text-xs text-slate-600">Compétences déclarées (virgules)<input className={fieldClass} value={f.skills} onChange={(e) => setF({ ...f, skills: e.target.value })} /></label>
            <label className="text-xs text-slate-600">dont vérifiées (virgules)<input className={fieldClass} value={f.verified} onChange={(e) => setF({ ...f, verified: e.target.value })} aria-label="Compétences vérifiées" /></label>
            <div className="self-end"><Button size="sm" variant="outline" disabled={createAud.isPending || !f.name.trim()} onClick={() => { createAud.mutate({ name: f.name, experience: f.experience, skills: f.skills.split(",").map((x) => x.trim()).filter(Boolean), verified_skills: f.verified.split(",").map((x) => x.trim()).filter(Boolean) }); setF({ name: "", experience: "unknown", skills: "", verified: "" }); }}>Créer le profil</Button></div>
          </div>
        )}
        {canWrite && members.length > 0 && (
          <div className="mt-3 grid gap-2 sm:grid-cols-5">
            <label className="text-xs text-slate-600">Déclarer une indisponibilité
              <select className={fieldClass} aria-label="Intervenant indisponible" value={un.auditor} onChange={(e) => setUn({ ...un, auditor: e.target.value })}>
                <option value="">— intervenant —</option>{members.map((m) => <option key={s(m.auditor_id)} value={s(m.auditor_id)}>{s(m.name)}</option>)}</select></label>
            <label className="text-xs text-slate-600">Du<input type="date" className={fieldClass} value={un.from} onChange={(e) => setUn({ ...un, from: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Au<input type="date" className={fieldClass} value={un.to} onChange={(e) => setUn({ ...un, to: e.target.value })} /></label>
            <label className="text-xs text-slate-600">Motif<input className={fieldClass} value={un.reason} onChange={(e) => setUn({ ...un, reason: e.target.value })} /></label>
            <div className="self-end"><Button size="sm" variant="outline" disabled={call.isPending || !un.auditor || !un.from || !un.to || un.to < un.from} onClick={addUnavailability}>Enregistrer et mesurer l&apos;impact</Button></div>
          </div>
        )}
        {impact && <ReplanResult base={base} impact={impact} canWrite={canWrite} who={who} onClose={() => setImpact(null)} />}
        <p className="mt-2 text-xs text-slate-500">{s(team.data?.note)}</p>
      </Card>
      <Card className="overflow-x-auto">
        <CardTitle hint="charge répartie sur les jours travaillés ; autres missions non prises en compte">Tableau de charge</CardTitle>
        {people.length === 0 ? <p className="text-sm text-slate-600">Aucun intervenant à charger.</p> : (
          <table className="w-full text-left text-xs" aria-label="Charge">
            <thead><tr className="text-slate-500"><th className="pr-3">Intervenant</th><th className="pr-3" data-num>Planifié (h)</th><th className="pr-3" data-num>Disponible (h)</th><th className="pr-3" data-num>Restant (h)</th><th className="pr-3">Tâches</th><th>Alertes</th></tr></thead>
            <tbody>{people.map((p) => (
              <tr key={s(p.auditor_id)} className="border-t border-slate-100">
                <td className="pr-3 font-medium">{s(p.name)}</td><td className="pr-3 tabular">{s(p.planned_hours)}</td><td className="pr-3 tabular">{s(p.available_hours)}</td><td className="pr-3 tabular">{s(p.remaining_hours)}</td>
                <td className="pr-3">{s(p.tasks_count)}{Array.isArray(p.supervision_needed) && (p.supervision_needed as unknown[]).length > 0 ? ` · ${(p.supervision_needed as unknown[]).length} sans réviseur` : ""}</td>
                <td>{p.overloaded === true ? <Badge tone="bad">surcharge ({s(p.overloaded_days)} j)</Badge> : <Badge tone="ok">ok</Badge>}</td>
              </tr>))}
            </tbody>
          </table>
        )}
        <p className="mt-2 text-xs text-slate-500">{s(wl.data?.note)}</p>
      </Card>
    </div>
  );
}
