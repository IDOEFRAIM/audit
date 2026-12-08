"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Notice, PageTitle, Panel, Pill, type Tone } from "@/components/ds";
import { Loading } from "@/components/ui/states";
import { api } from "@/lib/api";
import { type Row, loose, money, s as str } from "./common";
import { useMissionSteps, useRealWorkData } from "./method-tabs";
import type { Step } from "./steps";

/**
 * Vue d'ensemble de la mission (cockpit). Elle répond à cinq questions : où suis-je, qu'ai-je réalisé, que dois-je faire maintenant,
 * quels problèmes demandent mon attention, où retrouver mes preuves. Chaque « à faire » est déterministe : il découle d'un compteur
 * réel du dossier, jamais d'un score ni d'une estimation d'efficacité.
 */
const obj = (v: unknown): Row => (v && typeof v === "object" && !Array.isArray(v) ? (v as Row) : {});
const n = (o: unknown, k: string) => Number(obj(o)[k] ?? 0);

export type Todo = { key: string; tone: Tone; label: string; detail: string; href: string; cta: string };

/** Quoi faire maintenant, dans l'ordre : blocages, contradictions, alertes de preuve, décisions en attente, puis reprise de l'étape en cours. */
export function buildTodos(a: { blockers: string[]; kn: Row; qci: Row | null; ic: Row | null; steps: Step[] | null; findingsHigh: number; review?: Row; unfinished?: Row }): Todo[] {
  const out: Todo[] = [];
  a.blockers.slice(0, 3).forEach((b, i) => out.push({ key: `b${i}`, tone: "error", label: "Point bloquant avant la clôture", detail: b, href: "/audit/synthese", cta: "Traiter" }));
  const stale = n(a.unfinished, "stale_sources");
  if (stale > 0) out.push({ key: "stale", tone: "attention", label: `${stale} source(s) ou preuve(s) modifiée(s) depuis un travail`, detail: "Un réexamen explicite est requis : une consultation ou un enregistrement ne lève jamais l'alerte.", href: "/audit/evaluation-controle", cta: "Réexaminer" });
  if (a.review?.needs_review === true) out.push({ key: "kreview", tone: "attention", label: "Dossier de prise de connaissance à revoir", detail: "Il a été modifié depuis sa dernière validation.", href: "/audit/prise-de-connaissance", cta: "Revoir" });
  const contra = n(a.kn.counts, "contradictions_open");
  if (contra > 0) out.push({ key: "contra", tone: "error", label: `${contra} contradiction(s) ouverte(s) dans la prise de connaissance`, detail: "Une déclaration et une observation divergent : tranchez avant d'évaluer le contrôle.", href: "/audit/prise-de-connaissance", cta: "Examiner" });
  const qc = obj(a.qci?.counts);
  const changed = Number(qc.source_changed ?? 0) + Number(qc.needs_review ?? 0);
  if (changed > 0) out.push({ key: "qalert", tone: "attention", label: `${changed} réponse(s) du questionnaire à revoir`, detail: "Une source a changé depuis la réponse : relisez-la et réexaminez explicitement.", href: "/audit/evaluation-controle", cta: "Revoir" });
  const cands = n(obj(a.ic?.candidates).by_state, "candidate");
  if (cands > 0) out.push({ key: "cand", tone: "attention", label: `${cands} contrôle(s) candidat(s) attendent votre décision`, detail: "Repérés à la prise de connaissance : confirmer, rattacher ou écarter.", href: "/audit/evaluation-controle", cta: "Décider" });
  const openItems = n(a.kn.counts, "open_items");
  if (openItems > 0) out.push({ key: "items", tone: "info", label: `${openItems} point(s) à approfondir ouvert(s)`, detail: "Demandes documentaires, questions complémentaires et points à clore.", href: "/audit/prise-de-connaissance", cta: "Ouvrir" });
  if (a.findingsHigh > 0) out.push({ key: "high", tone: "attention", label: `${a.findingsHigh} point(s) d'audit à risque élevé`, detail: "À communiquer à la direction et à suivre.", href: "/audit/points", cta: "Voir" });
  const next = a.steps?.find((x) => x.state !== "done");
  if (next) out.push({ key: "next", tone: "neutral", label: `Reprendre : ${next.n}. ${next.label}`, detail: next.detail, href: next.href, cta: "Ouvrir" });
  return out;
}

const STATE: Record<Step["state"], { label: string; tone: Tone }> = {
  done: { label: "Terminée", tone: "ok" },
  in_progress: { label: "En cours", tone: "info" },
  not_started: { label: "Pas commencée", tone: "neutral" },
};

export function MissionCockpit({ base, title, period, currency }: { base: string; title: string; period: string; currency: string }) {
  const dash = useQuery({ queryKey: ["audit-dashboard", base], queryFn: () => api(`${base}/dashboard`, loose) });
  const { kn, review, qci, ic, g3, scope } = useRealWorkData(base, true);
  const { steps } = useMissionSteps(base, true);
  const d = dash.data;
  if (dash.isLoading || !steps) return <Loading />;
  const th = obj(d?.thresholds);
  const pr = obj(d?.procedures);
  const fi = obj(d?.findings);
  const blockers = Array.isArray(d?.blockers) ? (d.blockers as string[]) : [];
  const todos = buildTodos({ blockers, kn: obj(kn.data), qci: qci.data ? obj(qci.data) : null, ic: ic.data ? obj(ic.data) : null, steps, findingsHigh: n(fi, "high"), review: obj(review.data), unfinished: obj(obj(g3.data).unfinished_work) });
  const sc = Array.isArray(scope.data) ? (scope.data as Row[]) : [];
  const done = steps.filter((x) => x.state === "done").length;
  const evid = n(obj(kn.data).counts, "evidence");

  return (
    <div data-testid="mission-cockpit">
      <PageTitle
        crumbs={[{ label: "Espace mission" }, { label: "Vue d'ensemble" }]}
        title={title}
        subtitle={<>Période {period} · devise {currency} · seuil de signification {money(th.overall)} (travail {money(th.performance ?? th.working)}). {done} étape(s) sur {steps.length} terminée(s).</>}
      />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-4">
          <Panel title="À faire maintenant" aside={todos.length > 0 ? `${todos.length} élément(s), du plus urgent au moins urgent` : undefined} flush>
            {todos.length === 0 ? (
              <p className="p-3 text-sm text-slate-600">Aucune action en attente : toutes les étapes sont terminées et aucun blocage n&apos;est ouvert.</p>
            ) : (
              <ul className="divide-y divide-slate-100" data-testid="todo-list">
                {todos.map((t) => (
                  <li key={t.key} className="flex items-start justify-between gap-3 px-3 py-2.5">
                    <div className="min-w-0">
                      <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-slate-900">
                        {t.tone === "error" && <Pill tone="error">Blocage</Pill>}
                        {t.tone === "attention" && <Pill tone="attention">Attention</Pill>}
                        {t.label}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-600">{t.detail}</p>
                    </div>
                    <Link href={t.href} className="shrink-0 rounded-md border border-navy-700 px-2.5 py-1 text-xs font-medium text-navy-800 hover:bg-navy-50">{t.cta}</Link>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="Avancement de la démarche" aside="état fourni par le serveur, sans score" flush>
            <table className="w-full text-sm" data-testid="stage-table">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600">
                  <th className="w-8 px-3 py-1.5 text-left">N°</th><th className="px-2 py-1.5 text-left">Étape</th><th className="px-2 py-1.5 text-left">État</th><th className="px-2 py-1.5 text-left">Détail</th><th />
                </tr>
              </thead>
              <tbody>
                {steps.map((st) => {
                  const first = st.state !== "done" && steps.find((x) => x.state !== "done")?.n === st.n;
                  return (
                    <tr key={st.n} className={first ? "border-t border-slate-100 bg-navy-50/60" : "border-t border-slate-100"}>
                      <td className="px-3 py-2 text-slate-500 tabular">{st.n}</td>
                      <td className="px-2 py-2 font-medium text-navy-900">{st.label}{st.partial && <span className="ml-2 text-xs font-normal text-slate-500">(partiel : étape IV non développée)</span>}</td>
                      <td className="px-2 py-2"><Pill tone={STATE[st.state].tone}>{STATE[st.state].label}</Pill></td>
                      <td className="px-2 py-2 text-xs text-slate-600" title={st.basis}>{st.detail}{st.basis && <span role="img" className="ml-1 text-slate-500" aria-label={st.basis}>ⓘ</span>}</td>
                      <td className="px-3 py-2 text-right"><Link href={st.href} className="text-xs font-medium text-navy-700 underline">{st.state === "not_started" ? "Commencer" : "Ouvrir"}</Link></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel title="Repères de la mission">
            <dl className="grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
              <Fact k="Seuil de signification" v={money(th.overall)} />
              <Fact k="Seuil d'anomalies négligeables" v={money(th.trivial)} />
              <Fact k="Procédures terminées" v={`${n(pr, "done") + n(pr, "not_applicable")} / ${str(pr.total, "0")}`} />
              <Fact k="Feuilles conclues" v={`${n(d?.workpapers, "concluded")} / ${n(d?.workpapers, "total")}`} />
              <Fact k="Écarts non corrigés" v={money(obj(d?.misstatements).net_effect_result)} />
              <Fact k="Points d'audit" v={str(fi.total, "0")} />
            </dl>
          </Panel>
          <Panel title="Périmètre">
            <p className="text-sm">{sc.filter((x) => x.included === true).length} cycle(s) inclus · {sc.filter((x) => x.excluded === true).length} exclu(s) (justifiés) · {sc.filter((x) => x.included !== true && x.excluded !== true).length} à revoir en planification</p>
            <p className="mt-1 text-xs text-slate-500">Un cycle non inclus n&apos;est jamais compté comme évalué. Exercice {period}.</p>
          </Panel>
          <Panel title="Retrouver mes preuves">
            <ul className="space-y-1.5 text-sm">
              <li><Link className="text-navy-700 underline" href="/audit/prise-de-connaissance">Preuves de la prise de connaissance</Link> <span className="text-xs text-slate-500">({evid})</span></li>
              <li><Link className="text-navy-700 underline" href="/documents">Documents de la mission</Link></li>
              <li><Link className="text-navy-700 underline" href="/audit/evaluation-controle">Alertes de preuve et historique</Link> <span className="text-xs text-slate-500">(Valider › Preuves)</span></li>
            </ul>
          </Panel>
          <Notice tone="info" title="Ce que ces chiffres ne disent pas">
            Ils comptent ce qui est saisi. Ils ne mesurent ni l&apos;efficacité des contrôles ni la qualité des travaux : seules vos conclusions engagent la mission.
          </Notice>
        </div>
      </div>
    </div>
  );
}

function Fact({ k, v }: { k: string; v: string }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{k}</dt>
      <dd className="font-semibold tabular text-slate-900">{v}</dd>
    </div>
  );
}
