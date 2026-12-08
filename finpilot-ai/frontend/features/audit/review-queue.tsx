"use client";

import { useQueries } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { z } from "zod";
import { EmptyState, Panel, Pill, TableShell, type Tone } from "@/components/ds";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { type Row, s } from "./common";

/**
 * Travaux à revoir : vue transversale de LECTURE. Elle ne crée aucune tâche et n'a pas d'état propre : chaque ligne vient d'un état ou d'une
 * alerte déjà tenu par l'objet (test, constat, rapport, cycle, preuve, questionnaire, dossier) et renvoie directement au travail concerné.
 * Le programme de travail reste le seul système de tâches.
 */
const any = z.unknown();
const rowsOf = (v: unknown): Row[] => (Array.isArray(v) ? (v as Row[]) : []);
const objOf = (v: unknown): Row => (v && typeof v === "object" && !Array.isArray(v) ? (v as Row) : {});
const num = (v: unknown) => Number(v ?? 0);

export type Cat = "blocking" | "evidence" | "submitted" | "fix" | "stale" | "contradiction" | "decision" | "cycle";
export const CATS: Record<Cat, { label: string; tone: Tone; order: number }> = {
  blocking: { label: "Blocages", tone: "error", order: 0 },
  evidence: { label: "Preuves modifiées", tone: "attention", order: 1 },
  fix: { label: "Corrections demandées", tone: "attention", order: 2 },
  submitted: { label: "Soumis à revue", tone: "info", order: 3 },
  stale: { label: "Sources obsolètes", tone: "attention", order: 4 },
  contradiction: { label: "Contradictions ouvertes", tone: "error", order: 5 },
  decision: { label: "Décisions attendues", tone: "info", order: 6 },
  cycle: { label: "Cycles à revoir", tone: "attention", order: 7 },
};
export type Item = { key: string; cat: Cat; label: string; detail?: string; route: string; tab?: { scope: "control-tab" | "knowledge-tab"; value: string } };

const CYCLE_FR: Record<string, string> = { purchases: "Achats", sales: "Ventes", treasury: "Trésorerie", payroll: "Paie", taxes: "Fiscalité", inventory: "Stocks", fixed_assets: "Immobilisations", debt: "Emprunts", equity: "Capitaux propres", other_third: "Autres tiers", closing: "Clôture", financial: "Charges et produits financiers", other_pl: "Autres charges et produits", provisions: "Provisions" };
const EVAL = "/audit/evaluation-controle";

/** Construit la liste à partir des états existants. Fonction pure : même dossier, même liste. */
export function buildQueue(d: { dash: Row; alerts: Row; reserves: Row; tests: Row[]; findings: Row[]; reports: Row[]; g3: Row; kn: Row; review: Row; qci: Row; ic: Row }): Item[] {
  const out: Item[] = [];
  const blockers = Array.isArray(d.dash.blockers) ? (d.dash.blockers as string[]) : [];
  blockers.forEach((b, i) => out.push({ key: `bl${i}`, cat: "blocking", label: b, detail: "Point bloquant avant la clôture de la mission", route: "/audit/synthese" }));
  rowsOf(d.reserves.integrity_blockers).forEach((x, i) => out.push({ key: `ib${i}`, cat: "blocking", label: s(x.message ?? x.label), detail: "Blocage d'intégrité : à corriger, aucune justification ne le contourne", route: EVAL, tab: { scope: "control-tab", value: "lotg" } }));
  rowsOf(d.alerts.problems).forEach((p) => out.push({ key: `ev${s(p.holder_id)}${s(p.evidence_id)}`, cat: "evidence", label: `${s(p.evidence)} — ${s(p.state_label)}`, detail: `Utilisée par : ${s(p.holder_label)}. Réexamen explicite requis.`, route: EVAL, tab: { scope: "control-tab", value: "lotg" } }));
  d.tests.forEach((t) => {
    const st = s(t.work_state);
    if (st === "submitted") out.push({ key: `ts${s(t.id)}`, cat: "submitted", label: `Test : ${s(t.title)}`, detail: "Feuille soumise, en attente de revue par une autre personne", route: EVAL, tab: { scope: "control-tab", value: "lotc" } });
    if (st === "to_fix") out.push({ key: `tf${s(t.id)}`, cat: "fix", label: `Test : ${s(t.title)}`, detail: "Correction demandée par le réviseur", route: EVAL, tab: { scope: "control-tab", value: "lotc" } });
    if (objOf(t.stale).stale === true) out.push({ key: `tx${s(t.id)}`, cat: "stale", label: `Test : ${s(t.title)}`, detail: strs(objOf(t.stale).reasons).join(" "), route: EVAL, tab: { scope: "control-tab", value: "lotc" } });
  });
  d.findings.forEach((f) => {
    const rs = s(f.review_state);
    if (rs === "in_review") out.push({ key: `fs${s(f.id)}`, cat: "submitted", label: `Constat ${s(f.ref)} : ${s(f.title)}`, detail: "Soumis à revue", route: EVAL, tab: { scope: "control-tab", value: "lotf" } });
    if (rs === "to_fix") out.push({ key: `ff${s(f.id)}`, cat: "fix", label: `Constat ${s(f.ref)} : ${s(f.title)}`, detail: s(f.review_note, "Correction demandée"), route: EVAL, tab: { scope: "control-tab", value: "lotf" } });
    if (objOf(f.freshness).state !== "ok" && objOf(f.freshness).state !== undefined) out.push({ key: `fx${s(f.id)}`, cat: "stale", label: `Constat ${s(f.ref)} : ${s(f.title)}`, detail: s(objOf(f.freshness).label), route: EVAL, tab: { scope: "control-tab", value: "lotf" } });
  });
  d.reports.forEach((r) => {
    if (s(r.state) === "in_review") out.push({ key: `rs${s(r.id)}`, cat: "submitted", label: `Rapport v${s(r.version)}`, detail: "En revue", route: EVAL, tab: { scope: "control-tab", value: "lotf" } });
  });
  const states = objOf(objOf(d.g3.cycles).states);
  Object.entries(states).forEach(([k, v]) => {
    const st = s(v);
    if (st === "in_review") out.push({ key: `cs${k}`, cat: "submitted", label: `Cycle ${CYCLE_FR[k] ?? k}`, detail: "Dossier de cycle soumis à revue", route: EVAL, tab: { scope: "control-tab", value: "lotg" } });
    if (st === "to_fix") out.push({ key: `cf${k}`, cat: "fix", label: `Cycle ${CYCLE_FR[k] ?? k}`, detail: "Correction demandée", route: EVAL, tab: { scope: "control-tab", value: "lotg" } });
    if (st === "reopened") out.push({ key: `cr${k}`, cat: "cycle", label: `Cycle ${CYCLE_FR[k] ?? k}`, detail: "Rouvert : à revalider", route: EVAL, tab: { scope: "control-tab", value: "lotg" } });
  });
  strs(objOf(d.g3.cycles).to_review_in_plan).forEach((k) => out.push({ key: `cp${k}`, cat: "cycle", label: `Cycle ${CYCLE_FR[k] ?? k}`, detail: "Ni inclus ni exclu : à décider en planification (jamais compté comme évalué)", route: "/audit/planification" }));
  if (d.review.needs_review === true) out.push({ key: "kr", cat: "stale", label: "Dossier de prise de connaissance", detail: "Modifié depuis sa dernière validation : nouvelle revue requise", route: "/audit/prise-de-connaissance", tab: { scope: "knowledge-tab", value: "review" } });
  const contra = num(objOf(d.kn.counts).contradictions_open) + num(objOf(d.qci.counts).open_contradictions);
  if (contra > 0) out.push({ key: "co", cat: "contradiction", label: `${contra} contradiction(s) ouverte(s)`, detail: "Déclaration et observation qui divergent : à trancher avant de conclure", route: "/audit/prise-de-connaissance", tab: { scope: "knowledge-tab", value: "items" } });
  const qs = num(objOf(d.qci.counts).source_changed) + num(objOf(d.qci.counts).needs_review);
  if (qs > 0) out.push({ key: "qs", cat: "stale", label: `${qs} réponse(s) du questionnaire à revoir`, detail: "Une source a changé depuis la réponse", route: EVAL, tab: { scope: "control-tab", value: "qci" } });
  const cands = num(objOf(objOf(d.ic.candidates).by_state).candidate);
  if (cands > 0) out.push({ key: "cd", cat: "decision", label: `${cands} contrôle(s) candidat(s) à traiter`, detail: "Confirmer, rattacher ou écarter", route: EVAL, tab: { scope: "control-tab", value: "candidates" } });
  const pend = rowsOf(d.reserves.pending_work).filter((x) => x.decided !== true);
  if (pend.length > 0) out.push({ key: "pw", cat: "decision", label: `${pend.length} résultat(s) à consolider en constat ou limitation`, detail: "Centre de consolidation : chaque élément attend une décision de l'auditeur", route: EVAL, tab: { scope: "control-tab", value: "lotf" } });
  return out.sort((a, b) => CATS[a.cat].order - CATS[b.cat].order);
}
const strs = (v: unknown): string[] => (Array.isArray(v) ? (v as unknown[]).map(String) : []);

export function ReviewQueue({ base }: { base: string }) {
  const router = useRouter();
  const [cat, setCat] = useState<Cat | "">("");
  const get = (k: string, path: string) => ({ queryKey: ["review-queue", base, k], queryFn: () => api(`${base}/${path}`, any), retry: false });
  const res = useQueries({ queries: [
    get("dash", "dashboard"), get("alerts", "control/lotg/evidence-alerts"), get("reserves", "control/lotg/reserves"), get("tests", "control/lotc/tests"), get("findings", "control/lotf/findings"),
    get("reports", "control/lotf/reports"), get("g3", "control/lotg/dashboard"), get("kn", "knowledge/dossier"), get("review", "knowledge/review"), get("qci", "control/qci/dashboard"), get("ic", "control/dashboard"),
  ] });
  const [dash, alerts, reserves, tests, findings, reports, g3, kn, review, qci, ic] = res;
  const waiting = res.filter((r) => r.isLoading).length; // les lignes s'affichent au fil des réponses : les tableaux de bord lents n'empêchent pas de lire le reste
  const items = useMemo(() => buildQueue({ dash: objOf(dash.data), alerts: objOf(alerts.data), reserves: objOf(reserves.data), tests: rowsOf(tests.data), findings: rowsOf(findings.data), reports: rowsOf(reports.data), g3: objOf(g3.data), kn: objOf(kn.data), review: objOf(review.data), qci: objOf(qci.data), ic: objOf(ic.data) }),
    [dash.data, alerts.data, reserves.data, tests.data, findings.data, reports.data, g3.data, kn.data, review.data, qci.data, ic.data]);
  const counts = (Object.keys(CATS) as Cat[]).map((c) => [c, items.filter((i) => i.cat === c).length] as const);
  const shown = items.filter((i) => !cat || i.cat === cat);
  const go = (i: Item) => {
    if (i.tab) { try { sessionStorage.setItem(`finpilot.ui.${base}.${i.tab.scope}`, JSON.stringify(i.tab.value)); } catch { /* ignoré */ } }
    router.push(i.route);
  };
  return (
    <div className="space-y-3" data-testid="review-queue">
      <p className="text-xs text-slate-600">Vue de lecture : chaque ligne vient d&apos;un état déjà tenu par l&apos;objet concerné et renvoie directement au travail. Ce n&apos;est pas un système de tâches : le programme de travail reste la référence.</p>
      {waiting > 0 && <p role="status" className="text-xs text-slate-500" data-testid="queue-loading">Chargement de {waiting} source(s) : la liste se complète au fil des réponses.</p>}
      <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrer par nature">
        <button type="button" aria-pressed={cat === ""} onClick={() => setCat("")} className={cn("rounded border px-2 py-1 text-xs", cat === "" ? "border-navy-800 bg-navy-800 text-white" : "border-slate-300 bg-white")}>Tout ({items.length})</button>
        {counts.filter(([, n]) => n > 0).map(([c, n]) => <button key={c} type="button" aria-pressed={cat === c} onClick={() => setCat(c)} className={cn("rounded border px-2 py-1 text-xs", cat === c ? "border-navy-800 bg-navy-800 text-white" : "border-slate-300 bg-white")}>{CATS[c].label} ({n})</button>)}
      </div>
      {shown.length === 0 && waiting > 0 ? null : shown.length === 0 ? (
        <EmptyState title="Aucun travail à revoir" hint="Aucune alerte, aucune revue en attente, aucune contradiction ouverte et aucun blocage dans cette mission." />
      ) : (
        <Panel flush>
          <TableShell label="Travaux à revoir" maxHeight="calc(100vh - 16rem)">
            <table className="w-full text-sm">
              <thead><tr><th className="w-44 py-1.5">Nature</th><th>Travail</th><th>Pourquoi</th><th className="w-24" /></tr></thead>
              <tbody>
                {shown.map((i) => (
                  <tr key={i.key} className="align-top" data-testid="queue-row">
                    <td className="py-2"><Pill tone={CATS[i.cat].tone}>{CATS[i.cat].label}</Pill></td>
                    <td className="py-2 font-medium text-slate-900">{i.label}</td>
                    <td className="py-2 text-xs text-slate-600">{i.detail}</td>
                    <td className="py-2 text-right"><Button size="sm" variant="outline" onClick={() => go(i)}>Ouvrir</Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableShell>
        </Panel>
      )}
    </div>
  );
}
