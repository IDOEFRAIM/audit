"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { s } from "./common";
import { Caveats, type CP, cyc, obj, rows, strs, useC, useCCall } from "./control-common";
import { CandidateCard, Candidates, Registry, usePlanRisks } from "./control-registry";
import { MatrixTab } from "./control-matrix";
import { LotCTab } from "./control-lotc";
import { AuthTab, LotDRisk, SodTab } from "./control-lotd";
import { LotETab } from "./control-lote";
import { LotFTab } from "./control-lotf";
import { LotGTab } from "./control-lotg";
import { QciTab } from "./control-qci";

/**
 * Étape III, LOT A — évaluation du contrôle interne : objectifs de contrôle, contrôles candidats issus de l'étape II, registre
 * consolidé, matrice des risques et des contrôles (projection documentaire) et reprise assistée des anciennes saisies.
 * Aucune efficacité n'est évaluée ni déduite ; une lacune documentaire n'est pas une faiblesse.
 */
/** Parcours guidé en quatre étapes : chaque outil reste à un clic, regroupé par ce que l'auditeur cherche à faire. */
type Tab = "dashboard" | "objectives" | "candidates" | "registry" | "legacy" | "qci" | "lotc" | "sod" | "auth" | "lote" | "matrix" | "lotf" | "lotdrisk" | "lotg";
type Tool = readonly [Tab, string, string];
const GROUPS: ReadonlyArray<{ n: number; title: string; goal: string; tools: ReadonlyArray<Tool> }> = [
  { n: 1, title: "Préparer", goal: "Identifier ce qui doit être contrôlé", tools: [
    ["objectives", "Objectifs de contrôle", "Ce qui doit être vrai pour couvrir chaque risque."],
    ["candidates", "Contrôles candidats", "Contrôles repérés à l'étape précédente : à confirmer, rattacher ou écarter."],
    ["registry", "Registre des contrôles", "La liste unique des contrôles de la mission."],
    ["legacy", "Reprise de l'historique", "Anciennes saisies à reprendre ou à écarter."],
  ] },
  { n: 2, title: "Évaluer", goal: "Comprendre et tester les contrôles", tools: [
    ["qci", "Questionnaire (QCI)", "Questions posées pour comprendre chaque contrôle."],
    ["lotc", "Tests de conformité", "Tester les contrôles sur des échantillons et noter les exceptions."],
    ["sod", "Séparation des tâches", "Repérer les cumuls de fonctions incompatibles."],
    ["auth", "Autorisations et validations", "Qui peut approuver quoi, jusqu'à quel montant."],
    ["lote", "Contrôles informatiques", "Accès, changements, sauvegardes et interfaces des systèmes."],
  ] },
  { n: 3, title: "Conclure", goal: "Rassembler les résultats", tools: [
    ["matrix", "Matrice risques / contrôles", "Vue d'ensemble : chaque risque, ses contrôles et leurs résultats."],
    ["lotf", "Constats et rapport", "Transformer les résultats en constats, puis en rapport des faiblesses."],
    ["lotdrisk", "Risque lié au contrôle et exports", "Décider comment les résultats influencent le niveau de risque."],
  ] },
  { n: 4, title: "Valider", goal: "Valider chaque cycle et clôturer", tools: [
    ["lotg", "Validation et clôture", "Faire relire chaque cycle, réexaminer les preuves modifiées, clôturer l'étape."],
  ] },
];
const TABS: ReadonlyArray<Tool> = [["dashboard", "Vue d'ensemble", "Où en est l'évaluation et que faire ensuite."], ...GROUPS.flatMap((g) => g.tools)];

const count = (o: unknown, k: string) => Number(obj(o)[k] ?? 0);

function nextAction(d: Record<string, unknown>): { text: string; button: string; go: Tab } {
  const risks = obj(d.risks);
  const ctl = obj(d.controls);
  const cands = count(obj(obj(d.candidates).by_state), "candidate");
  if (cands > 0) return { text: `${cands} contrôle(s) repéré(s) à l'étape précédente attendent votre décision : confirmer, rattacher à un contrôle existant ou écarter.`, button: "Traiter les contrôles candidats", go: "candidates" };
  if (count(risks, "total") > count(risks, "with_objective")) return { text: `Retenez un objectif de contrôle pour chaque risque (${count(risks, "with_objective")} sur ${count(risks, "total")} pour l'instant).`, button: "Aller aux objectifs de contrôle", go: "objectives" };
  if (count(ctl, "total") === 0) return { text: "Aucun contrôle n'est encore identifié : confirmez-en depuis les contrôles candidats.", button: "Voir les contrôles candidats", go: "candidates" };
  if (count(ctl, "design_not_assessed") > 0) return { text: `${count(ctl, "design_not_assessed")} contrôle(s) n'ont pas encore d'évaluation de conception : commencez par le questionnaire, puis les tests.`, button: "Ouvrir le questionnaire", go: "qci" };
  return { text: "Les contrôles sont évalués : rassemblez les résultats en constats, puis faites valider chaque cycle.", button: "Aller aux constats et au rapport", go: "lotf" };
}

function Dashboard({ base, canWrite, who, go }: CP & { go: (t: Tab) => void }) {
  const q = useC(base, "dashboard");
  const call = useCCall(base);
  const [msg, setMsg] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const st2 = obj(d.step2_dossier);
  const ctl = obj(d.controls);
  const cand = obj(d.candidates);
  const lg = obj(d.legacy);
  const alerts = rows(d.alerts);
  const gaps = obj(d.gap_counts);
  const labels = obj(d.gap_labels) as Record<string, string>;
  const sync = () => call.mutate({ path: "sync", json: { author: who } }, { onSuccess: (r) => { const x = obj(r); setMsg(`Synchronisation : ${s(x.created, "0")} nouveau(x), ${s(x.modified, "0")} modifié(s), ${s(x.deleted, "0")} supprimé(s), ${s(x.replaced, "0")} remplacé(s), ${s(x.inaccessible, "0")} inaccessible(s).`); } });
  const next = nextAction(d);
  return (
    <div className="space-y-3" data-testid="control-dashboard">
      <Card data-testid="next-action">
        <CardTitle>Prochaine action suggérée</CardTitle>
        <p className="text-sm">{next.text}</p>
        <Button size="sm" className="mt-2" onClick={() => go(next.go)}>{next.button}</Button>
        <p className="mt-1 text-xs text-slate-500">Suggestion indicative fondée sur l&apos;avancement ; vous restez libre de l&apos;ordre.</p>
      </Card>
      <p role="note" className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">{s(obj(d.referential).status)}</p>
      {count(d.pending_sync, "total") > 0 && (
        <p role="status" data-testid="pending-sync" className="rounded border border-amber-400 bg-amber-50 p-2 text-sm text-amber-900">
          L&apos;étape II a changé depuis la dernière synchronisation ({count(d.pending_sync, "new")} nouveau(x), {count(d.pending_sync, "changed")} modifié(s), {count(d.pending_sync, "missing")} disparu(s)) : synchronisez pour faire apparaître les alertes de source.
        </p>
      )}
      {st2.needs_review === true && <p role="status" className="rounded border border-amber-400 bg-amber-50 p-2 text-sm text-amber-900">Le dossier de l&apos;étape II a été modifié depuis sa dernière validation : relisez-le avant de vous appuyer sur ses éléments.</p>}
      <div className="grid gap-3 md:grid-cols-4">
        <Card><CardTitle>Risques</CardTitle><p className="text-2xl font-semibold">{count(d.risks, "total")}</p><p className="text-xs text-slate-600">{count(d.risks, "with_objective")} avec objectif retenu · {count(d.risks, "with_control")} avec contrôle rattaché</p></Card>
        <Card><CardTitle>Contrôles identifiés</CardTitle><p className="text-2xl font-semibold">{count(ctl, "total")}</p><p className="text-xs text-slate-600">Conception non évaluée : {count(ctl, "design_not_assessed")} · mise en œuvre non vérifiée : {count(ctl, "implementation_not_verified")} · fonctionnement non testé : {count(ctl, "operating_not_tested")}</p></Card>
        <Card><CardTitle>Candidats de l&apos;étape II</CardTitle><p className="text-2xl font-semibold">{count(cand.by_state, "candidate")}</p><p className="text-xs text-slate-600">à traiter · {count(cand.by_state, "linked")} rattaché(s) · {count(cand.by_state, "rejected")} écarté(s)</p></Card>
        <Card><CardTitle>Anciennes saisies</CardTitle><p className="text-2xl font-semibold">{count(lg, "pending")}</p><p className="text-xs text-slate-600">à reprendre · {count(lg, "resumed")} reprise(s) · {count(lg, "positive_historical")} appréciation(s) positive(s) à reconfirmer</p></Card>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {canWrite && <Button size="sm" onClick={sync}>Synchroniser avec l&apos;étape II</Button>}
        <Button size="sm" variant="outline" onClick={() => go("candidates")}>Voir les candidats</Button>
        <Button size="sm" variant="outline" onClick={() => go("matrix")}>Voir la matrice</Button>
        {msg && <span role="status" className="text-xs text-slate-700">{msg}</span>}
      </div>
      {call.error && <ErrorBox error={call.error} />}
      <Card data-testid="source-alerts">
        <CardTitle>Alertes de changement de source</CardTitle>
        {!alerts.length ? <p className="text-sm text-slate-600">Aucune source modifiée, supprimée, remplacée ou inaccessible non prise en compte.</p> : (
          <ul className="mt-1 space-y-1 text-sm">
            {alerts.map((a, i) => <li key={i}><Badge tone="warn">{s(a.state_label)}</Badge> <span className="font-medium">{s(a.control)}</span> — {s(a.label)} <button type="button" className="underline text-xs" onClick={() => go("registry")}>Ouvrir le registre</button></li>)}
          </ul>
        )}
        {count(cand, "unlinked_source_changes") > 0 && <p className="mt-1 text-xs text-slate-600">{count(cand, "unlinked_source_changes")} candidat(s) non rattaché(s) dont la source a changé.</p>}
      </Card>
      <Card>
        <CardTitle>Lacunes documentaires de la matrice</CardTitle>
        <p className="text-xs text-slate-600">{s(d.gap_note)}</p>
        {!Object.keys(gaps).length ? <p className="text-sm text-slate-600">Aucune lacune documentaire relevée (ou aucun risque encore enregistré).</p> : (
          <ul className="mt-1 grid gap-1 text-sm md:grid-cols-2">{Object.entries(gaps).map(([k, v]) => <li key={k}>{labels[k] ?? k} : <strong>{s(v)}</strong></li>)}</ul>
        )}
      </Card>
      <Caveats items={d.caveats} />
    </div>
  );
}

function Objectives({ base, canWrite, who }: CP) {
  const q = useC(base, "objectives");
  const risks = rows(obj(usePlanRisks(base).data).risks);
  const call = useCCall(base);
  const [title, setTitle] = useState("");
  const [risk, setRisk] = useState("");
  const [note, setNote] = useState<Record<string, string>>({});
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const list = rows(q.data);
  const riskName = (id: string) => s(risks.find((r) => r.id === id)?.title, id);
  const decide = (id: string, status: string) => call.mutate({ path: `objectives/${id}/decide`, json: { author: who, status, note: note[id] || undefined } });
  return (
    <div className="space-y-3" data-testid="objectives-tab">
      <p className="text-sm text-slate-600">Un objectif de contrôle dit ce qui doit être vrai pour couvrir un risque. Il est distinct de l&apos;objectif d&apos;audit. Les propositions de la bibliothèque FinPilot sont des libellés de travail à valider : aucune n&apos;est retenue d&apos;office.</p>
      {canWrite && (
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => call.mutate({ path: "objectives/propose", json: { author: who } })}>Proposer des objectifs à partir des risques</Button>
          <input className={`${fieldClass} !w-80`} placeholder="Nouvel objectif de contrôle" value={title} onChange={(e) => setTitle(e.target.value)} aria-label="Intitulé de l'objectif de contrôle" />
          <select className={`${fieldClass} !w-64`} value={risk} onChange={(e) => setRisk(e.target.value)} aria-label="Risque couvert"><option value="">Risque couvert…</option>{risks.map((r) => <option key={s(r.id)} value={s(r.id)}>{s(r.title)}</option>)}</select>
          <Button size="sm" variant="outline" disabled={title.trim().length < 3} onClick={() => call.mutate({ path: "objectives", json: { author: who, title: title.trim(), risk_ids: risk ? [risk] : [] } }, { onSuccess: () => setTitle("") })}>Ajouter</Button>
        </div>
      )}
      {call.error && <ErrorBox error={call.error} />}
      {!list.length ? <EmptyBox>Aucun objectif de contrôle. Proposez-en à partir des risques ou saisissez-en un.</EmptyBox> : list.map((o) => {
        const id = s(o.id);
        return (
          <Card key={id} data-testid="objective-card">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={o.status === "retained" ? "ok" : o.status === "rejected" ? "neutral" : "warn"}>{s(o.status_label)}</Badge>
              {o.proposed === true && <Badge tone="info" title="Bibliothèque FinPilot, non validée professionnellement">Proposé (bibliothèque FinPilot {s(o.library_version)})</Badge>}
              {strs(o.assertion_labels).map((a) => <Badge key={a}>{a}</Badge>)}
              {strs(o.cycle_keys).map((c) => <span key={c} className="text-xs text-slate-500">{cyc(c)}</span>)}
            </div>
            <p className="mt-1 text-sm font-medium">{s(o.title)}</p>
            <p className="text-xs text-slate-600">Risques : {strs(o.risk_ids).map(riskName).join(" ; ") || "aucun"} · version {s(o.version)}</p>
            {o.rationale ? <p className="text-xs text-slate-500">{s(o.rationale)}</p> : null}
            {canWrite && (
              <div className="mt-2 flex flex-wrap items-center gap-2">
                {o.status !== "retained" && <Button size="sm" onClick={() => decide(id, "retained")}>Retenir</Button>}
                {o.status !== "rejected" && <Button size="sm" variant="ghost" disabled={(note[id] ?? "").trim().length < 5} onClick={() => decide(id, "rejected")}>Écarter (justification requise)</Button>}
                <input className={`${fieldClass} !w-72`} placeholder="Justification" value={note[id] ?? ""} onChange={(e) => setNote({ ...note, [id]: e.target.value })} aria-label="Justification de la décision" />
              </div>
            )}
          </Card>
        );
      })}
    </div>
  );
}

function Legacy({ base, canWrite, who }: CP) {
  const q = useC(base, "legacy");
  const ctl = useC(base, "controls");
  const call = useCCall(base);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const items = rows(d.items);
  const controls = rows(ctl.data);
  return (
    <div className="space-y-3" data-testid="legacy-tab">
      <Card>
        <CardTitle>Stratégie de reprise</CardTitle>
        <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-slate-700">{strs(d.strategy).map((t) => <li key={t}>{t}</li>)}</ul>
      </Card>
      {!items.length ? <EmptyBox>Aucune ancienne saisie à reprendre (ou synchronisation non lancée).</EmptyBox> : items.map((c) => {
        const lg = obj(c.legacy);
        return (
          <div key={s(c.id)} className="space-y-1" data-testid="legacy-item">
            <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs">
              Ancienne saisie — risque (texte libre) : « {s(lg.risk_text)} » · niveau {s(lg.risk_level)} · conception {s(lg.design)} · fonctionnement {s(lg.operating)}
              {c.historical_positive === true && <> · <strong>{s(c.reconfirmation)}</strong></>}
            </p>
            {rows(c.similar_risks).length > 0 && <p className="text-xs text-blue-800">Risques du registre à examiner (proposition indicative) : {rows(c.similar_risks).map((r) => s(r.title)).join(" ; ")}</p>}
            <CandidateCard c={c} controls={controls} call={call} canWrite={canWrite} who={who} />
          </div>
        );
      })}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

export function ControlView({ base, open, author }: { base: string; open: boolean; author: string }) {
  const [tab, setTab] = useState<Tab>("dashboard");
  const who = author.trim();
  const canWrite = open && !!who;
  const group = GROUPS.find((g) => g.tools.some((t) => t[0] === tab));
  const cur = TABS.find((t) => t[0] === tab);
  return (
    <div className="space-y-4" data-testid="control-view">
      {!who && <p className="text-xs text-amber-700">Renseignez le champ Intervenant (barre du haut) pour saisir.</p>}
      <nav className="sticky top-0 z-20 -mx-1 space-y-2 border-b border-slate-200 bg-slate-50/95 px-1 pb-2 pt-1 backdrop-blur" aria-label="Parcours de l'évaluation du contrôle interne">
        <div className="flex flex-wrap items-center gap-1" role="tablist" aria-label="Étapes">
          <button type="button" role="tab" aria-selected={tab === "dashboard"} onClick={() => setTab("dashboard")} className={`rounded-full px-3 py-1.5 text-sm font-medium ${tab === "dashboard" ? "bg-slate-900 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100"}`}>Accueil</button>
          {GROUPS.map((g) => {
            const on = group?.n === g.n;
            return (
              <button key={g.n} type="button" role="tab" aria-selected={on} onClick={() => setTab(on ? tab : g.tools[0][0])} title={g.goal} className={`flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium ${on ? "bg-slate-900 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100"}`}>
                <span className={`inline-flex h-5 w-5 items-center justify-center rounded-full text-xs ${on ? "bg-white text-slate-900" : "bg-slate-200"}`}>{g.n}</span>{g.title}
              </button>
            );
          })}
        </div>
        {group && (
          <div className="flex flex-wrap items-center gap-1" aria-label={`Outils de l'étape ${group.n}`}>
            {group.tools.map(([k, label]) => <Button key={k} size="sm" variant={tab === k ? "primary" : "outline"} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>{label}</Button>)}
          </div>
        )}
        <p className="sr-only" data-testid="control-breadcrumb">{group ? `Étape ${group.n} · ${group.title} › ` : ""}<strong>{cur?.[1]}</strong> — {cur?.[2]}</p>
      </nav>
      {tab === "dashboard" && <Dashboard base={base} canWrite={canWrite} who={who} go={setTab} />}
      {tab === "objectives" && <Objectives base={base} canWrite={canWrite} who={who} />}
      {tab === "candidates" && <Candidates base={base} canWrite={canWrite} who={who} />}
      {tab === "registry" && <Registry base={base} canWrite={canWrite} who={who} />}
      {tab === "matrix" && <MatrixTab base={base} canWrite={canWrite} who={who} />}
      {tab === "qci" && <QciTab base={base} canWrite={canWrite} who={who} />}
      {tab === "lotc" && <LotCTab base={base} canWrite={canWrite} who={who} />}
      {tab === "sod" && <SodTab base={base} canWrite={canWrite} who={who} />}
      {tab === "auth" && <AuthTab base={base} canWrite={canWrite} who={who} />}
      {tab === "lotdrisk" && <LotDRisk base={base} canWrite={canWrite} who={who} />}
      {tab === "lote" && <LotETab base={base} canWrite={canWrite} who={who} />}
      {tab === "lotf" && <LotFTab base={base} canWrite={canWrite} who={who} />}
      {tab === "lotg" && <LotGTab base={base} canWrite={canWrite} who={who} />}
      {tab === "legacy" && <Legacy base={base} canWrite={canWrite} who={who} />}
    </div>
  );
}
