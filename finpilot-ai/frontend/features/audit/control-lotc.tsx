"use client";

import { useState } from "react";
import { Stat, SubTabs } from "@/components/ds";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE } from "@/lib/api";
import { s } from "./common";
import { type CP, obj, rows, strs } from "./control-common";
import { usePlanRisks } from "./control-registry";
import { useL, useLCall } from "./control-lotc-common";
import { Assessments, Populations } from "./control-lotc-parts";
import { TestWorkspace } from "./control-lotc-test";

/**
 * Étape III, LOT C — appréciations et tests de conformité. Aucune conclusion automatique, aucun score global, aucune modification
 * de plan_risk : les propositions d'actualisation du risque sont des enregistrements que l'auditeur applique par la planification.
 */
const TABS = [["selection", "Contrôles proposés pour test"], ["program", "Programme de tests"], ["assessments", "Appréciations"], ["populations", "Populations et échantillons"], ["risk", "Risque lié au contrôle"]] as const;
type Tab = (typeof TABS)[number][0];

function Counters({ base }: { base: string }) {
  const q = useL(base, "dashboard");
  const d = obj(q.data);
  const t = obj(d.tests);
  const st = obj(t.by_state);
  const n = (k: string) => Number(st[k] ?? 0);
  if (q.isLoading) return null;
  const running = n("preparing") + n("running");
  return (
    <div className="space-y-1" data-testid="lotc-counters">
      <div className="flex flex-wrap items-center gap-2">
        <Stat label={`test(s) au total`} value={s(t.total, "0")} />
        <Stat label="à préparer ou en cours" value={n("planned") + running} tone={n("planned") + running ? "warn" : "neutral"} />
        <Stat label="exécutés ou soumis" value={n("executed") + n("submitted")} />
        <Stat label="à corriger" value={n("to_fix")} tone={n("to_fix") ? "warn" : "neutral"} />
        <Stat label="revus ou conclus" value={n("reviewed") + n("concluded")} tone="ok" />
        <Stat label="obsolètes" value={s(t.stale, "0")} tone={Number(t.stale ?? 0) ? "warn" : "neutral"} />
        <Stat label="exception(s)" value={s(obj(d.exceptions).total, "0")} />
        <Stat label="population(s) non vérifiée(s)" value={s(obj(d.populations).unverified, "0")} tone={Number(obj(d.populations).unverified ?? 0) ? "warn" : "neutral"} />
      </div>
      <p className="text-xs text-slate-500">{s(d.reading_note)}</p>
    </div>
  );
}

function Selection({ base, canWrite, who, open }: CP & { open: (id: string) => void }) {
  const q = useL(base, "selection");
  const call = useLCall(base);
  const [all, setAll] = useState(false);
  const all_ = useL(base, "selection", all ? { all: "true" } : undefined);
  if (q.isLoading || all_.isLoading) return <Loading />;
  if (all_.error) return <ErrorBox error={all_.error} />;
  const d = obj(all_.data);
  const list = rows(d.controls);
  return (
    <div className="space-y-2" data-testid="selection-tab">
      <p className="text-sm text-slate-600">{s(d.note)}</p>
      <label className="text-xs"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Afficher tous les contrôles consolidés (pas seulement ceux reliés au QCI)</label>
      {!list.length ? <EmptyBox>Aucun contrôle relié à une réponse du questionnaire. Reliez des contrôles dans le QCI ou affichez tous les contrôles.</EmptyBox> : list.map((c) => (
        <Card key={s(c.control_id)} data-testid="selection-card">
          <CardTitle>{s(c.title)} <span className="text-xs font-normal text-slate-500">v{s(c.version)}</span></CardTitle>
          <p className="text-xs text-slate-700">Risques : {strs(c.risks).join(" ; ") || "—"} · Objectifs : {strs(c.objectives).join(" ; ") || "—"} · Fréquence : {s(c.frequency)} · Responsable {c.owner_known === true ? "connu" : "inconnu"}</p>
          <p className="text-xs text-slate-700">QCI : {rows(c.qci).map((x) => `${s(x.code)} (${s(x.value_label)}, ${s(x.basis_label, "—")})`).join(" ; ") || "—"} · Conception : {s(obj(c.design).label)} · Mise en œuvre : {s(obj(c.implementation).label)}</p>
          {strs(c.contradictions).length > 0 && <p className="text-xs text-red-800">Contradictions : {strs(c.contradictions).join(" ; ")}</p>}
          {strs(c.missing).length > 0 && <p className="text-xs text-amber-800">Informations manquantes : {strs(c.missing).join(" ; ")}</p>}
          {obj(c.it_dependency).present === true && <p className="text-xs text-navy-800" data-testid="it-dependency">Dépendance informatique non évaluée ({strs(obj(c.it_dependency).systems).join(", ") || s(obj(c.it_dependency).mode)}) : {s(obj(c.it_dependency).note)}</p>}
          <p className="text-xs">Tests existants : {rows(c.tests).map((t) => `${s(t.title)} (${s(t.state)}, ${s(t.conclusion)})`).join(" ; ") || "aucun"}</p>
          {canWrite && <div className="mt-1 flex gap-2">
            <Button size="sm" onClick={() => call.mutate({ path: "tests", json: { author: who, control_id: c.control_id } }, { onSuccess: (r) => open(s(obj(r).id)) })}>Retenir : créer un test</Button>
          </div>}
        </Card>
      ))}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Program({ base, open }: { base: string; open: (id: string) => void }) {
  const q = useL(base, "tests");
  const [filter, setFilter] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const list = rows(q.data).filter((t) => !filter || t.work_state === filter || (filter === "stale" && obj(t.stale).stale === true));
  return (
    <div className="space-y-2" data-testid="program-tab">
      <div className="flex flex-wrap items-center gap-2">
        <select className={`${fieldClass} !w-60`} value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filtre du programme"><option value="">Tous les tests</option><option value="planned">Planifiés</option><option value="running">En cours</option><option value="executed">Exécutés</option><option value="submitted">À revoir (soumis)</option><option value="to_fix">À corriger</option><option value="reviewed">Revus</option><option value="concluded">Conclus</option><option value="stale">Obsolètes</option></select>
        <a className="text-xs underline" href={`${API_BASE}${base}/control/lotc/export.pdf?doc=program`} target="_blank" rel="noreferrer">Programme (PDF)</a><a className="text-xs underline" href={`${API_BASE}${base}/control/lotc/export.xlsx?doc=program`}>Programme (Excel)</a>
      </div>
      {!list.length ? <EmptyBox>Aucun test dans le programme de travail.</EmptyBox> : (
        <div className="overflow-x-auto rounded-md border border-slate-200 bg-white">
          <table className="w-full text-sm" aria-label="Programme de tests de conformité">
            <thead className="bg-slate-50 text-left text-xs text-slate-600"><tr><th className="p-2">Test</th><th className="p-2">Contrôle (v testée)</th><th className="p-2">Période</th><th className="p-2">Échantillon</th><th className="p-2">Exceptions</th><th className="p-2">État</th><th className="p-2">Conclusion</th><th className="p-2" /></tr></thead>
            <tbody>
              {list.map((t) => (
                <tr key={s(t.id)} className="border-t" data-testid="program-row">
                  <td className="p-2 font-medium">{s(t.title)} <Badge tone="info">Test du contrôle interne</Badge></td><td className="p-2">{s(t.control_title)} (v{s(t.control_version)}){obj(t.stale).stale === true && <Badge tone="warn">Obsolète</Badge>}</td>
                  <td className="p-2">{s(t.period_from)} → {s(t.period_to)}</td><td className="p-2">{s(obj(t.stats).selected, "0")} · {s(t.method_label, "—")}</td><td className="p-2">{s(obj(t.stats).exception_results, "0")}</td>
                  <td className="p-2">{s(t.work_state_label)}</td><td className="p-2">{s(t.conclusion_label)}{t.incomplete === true ? " · incomplet" : ""}</td>
                  <td className="p-2"><Button size="sm" variant="outline" onClick={() => open(s(t.id))}>Ouvrir</Button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function RiskPanel({ base, canWrite, who }: CP) {
  const q = useL(base, "risk-proposals");
  const risks = rows(obj(usePlanRisks(base).data).risks);
  const sel = useL(base, "selection", { all: "true" });
  const ctl = rows(obj(sel.data).controls);
  const call = useLCall(base);
  const [f, setF] = useState({ risk: "", level: "moderate", control: "", why: "", limits: "" });
  const list = rows(q.data);
  return (
    <div className="space-y-2" data-testid="risk-tab">
      <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">Proposition d&apos;actualisation du risque lié au contrôle : <strong>aucune modification automatique</strong> de plan_risk.control_level, aucun calcul de risque résiduel ni de risque de non-détection. L&apos;auditeur applique (ou non) la proposition par les mécanismes de décision et de révision de la planification.</p>
      {canWrite && (
        <Card>
          <CardTitle>Nouvelle proposition</CardTitle>
          <div className="mt-1 grid gap-2 md:grid-cols-3">
            <select className={fieldClass} value={f.risk} onChange={(e) => setF({ ...f, risk: e.target.value })} aria-label="Risque concerné"><option value="">Risque…</option>{risks.map((r) => <option key={s(r.id)} value={s(r.id)}>{s(r.title)} (niveau actuel : {s(r.control_level)})</option>)}</select>
            <select className={fieldClass} value={f.level} onChange={(e) => setF({ ...f, level: e.target.value })} aria-label="Niveau proposé"><option value="low">Faible (low)</option><option value="moderate">Modéré (moderate)</option><option value="high">Élevé (high)</option></select>
            <select className={fieldClass} value={f.control} onChange={(e) => setF({ ...f, control: e.target.value })} aria-label="Contrôle concerné"><option value="">Contrôle…</option>{ctl.map((c) => <option key={s(c.control_id)} value={s(c.control_id)}>{s(c.title)}</option>)}</select>
          </div>
          <textarea className="mt-1 min-h-12 w-full rounded-md border border-slate-300 p-2 text-sm" placeholder="Justification (20 caractères au moins)" value={f.why} onChange={(e) => setF({ ...f, why: e.target.value })} aria-label="Justification de la proposition" />
          <Button size="sm" disabled={!f.risk || !f.control || f.why.trim().length < 20} onClick={() => call.mutate({ path: "risk-proposals", json: { author: who, risk_id: f.risk, proposed_level: f.level, justification: f.why, control_ids: [f.control], limits: f.limits || undefined } }, { onSuccess: () => setF({ ...f, why: "" }) })}>Enregistrer la proposition</Button>
        </Card>
      )}
      {call.error && <ErrorBox error={call.error} />}
      {list.map((p) => (
        <Card key={s(p.id)} data-testid="risk-proposal">
          <p className="text-sm font-medium">{s(p.risk_title)} : {s(p.prior_level)} → {s(p.proposed_level)} <Badge tone={p.applied_in_planning === true ? "ok" : "neutral"}>{p.applied_in_planning === true ? "Appliquée dans la planification" : "Non appliquée"}</Badge> <Badge>{s(p.status)}</Badge></p>
          <p className="text-xs">{s(p.justification)}</p><p className="text-xs text-slate-500">Niveau actuel dans la planification : {s(p.current_level)} · {s(p.note)}</p>
          {canWrite && p.status === "proposed" && <Button size="sm" variant="ghost" onClick={() => call.mutate({ path: `risk-proposals/${s(p.id)}/withdraw`, json: { author: who } })}>Retirer</Button>}
        </Card>
      ))}
    </div>
  );
}

export function LotCTab({ base, canWrite, who }: CP) {
  const [tab, setTab] = useState<Tab>("selection");
  const [open, setOpen] = useState("");
  return (
    <div className="space-y-3" data-testid="lotc-tab">
      {!open && <Counters base={base} />}
      {!open && <SubTabs label="Appréciations et tests de conformité" tabs={TABS} value={tab} onChange={(k) => { setTab(k); setOpen(""); }} />}
      {open ? <TestWorkspace id={open} base={base} canWrite={canWrite} who={who} onClose={() => setOpen("")} /> : (
        <>
          {tab === "selection" && <Selection base={base} canWrite={canWrite} who={who} open={(id) => { setOpen(id); setTab("program"); }} />}
          {tab === "program" && <Program base={base} open={setOpen} />}
          {tab === "assessments" && <Assessments base={base} canWrite={canWrite} who={who} />}
          {tab === "populations" && <Populations base={base} canWrite={canWrite} who={who} />}
          {tab === "risk" && <RiskPanel base={base} canWrite={canWrite} who={who} />}
        </>
      )}
    </div>
  );
}
