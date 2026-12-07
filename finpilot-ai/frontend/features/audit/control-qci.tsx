"use client";

import { useState } from "react";
import { Pill, TableShell } from "@/components/ds";
import { Badge } from "@/components/ui/badge";
import { ProgressBar } from "@/components/ui/status";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE } from "@/lib/api";
import { s } from "./common";
import { type CP, CYC, cyc, obj, rows, strs } from "./control-common";
import { QciDetail } from "./control-qci-detail";
import { useQ, useQCall } from "./control-qci-common";

/**
 * Étape III, LOT B — questionnaire de contrôle interne. L'avancement mesure la complétude documentaire ; aucune réponse n'est
 * proposée ni déduite, aucun score d'efficacité n'est calculé. Une réponse « Oui » ne valide aucun contrôle.
 */
const DOMAINS: Record<string, string> = { A: "Organisation et gouvernance", B: "Achats et fournisseurs", C: "Ventes et clients", D: "Trésorerie", E: "Paie", F: "Fiscalité", G: "Comptabilité", H: "Stocks", I: "Immobilisations" };
const BASIS: Record<string, string> = { declared: "Déclaratif", documented: "Documenté", observed: "Observé", corroborated: "Corroboré" };

function Dashboard({ base, canWrite, who, cycle, domain }: CP & { cycle: string; domain: string }) {
  const q = useQ(base, "dashboard", { cycle, domain });
  const rv = useQ(base, "review");
  const call = useQCall(base);
  const [note, setNote] = useState("");
  const [open, setOpen] = useState(false);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const c = obj(d.counts);
  const p = obj(d.progress);
  const r = obj(rv.data);
  const n = (k: string) => Number(c[k] ?? 0);
  return (
    <div className="space-y-2" data-testid="qci-dashboard">
      <details className="rounded-md border border-slate-200 bg-white"><summary className="flex cursor-pointer flex-wrap items-center gap-x-4 gap-y-1 px-3 py-2 text-sm" data-testid="qci-summary">
        <span className="font-semibold text-navy-900">{s(p.answered, "0")} / {s(p.applicable, "0")} questions renseignées</span>
        <span className="w-32"><ProgressBar done={Number(p.answered ?? 0)} total={Number(p.applicable ?? 0)} label="Avancement du questionnaire" /></span>
        <span className="text-xs text-slate-600">Oui {n("yes")} · Non {n("no")} · N-A {n("na")}</span>
        {n("open_contradictions") > 0 && <Pill tone="error">{n("open_contradictions")} contradiction(s) ouverte(s)</Pill>}
        {n("source_changed") + n("needs_review") > 0 && <Pill tone="attention">{n("source_changed") + n("needs_review")} à revoir</Pill>}
        <span className="text-xs text-slate-600">Revue : {s(r.status_label)}</span>
        <span className="ml-auto text-xs text-navy-700 underline">Détail et revue du questionnaire</span>
      </summary>
      <div className="m-2 grid divide-slate-200 rounded-md border border-slate-200 bg-white md:grid-cols-4 md:divide-x">
        <div className="p-3"><h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Avancement documentaire</h3><p className="text-2xl font-semibold text-navy-900">{s(p.answered, "0")} / {s(p.applicable, "0")}</p><div className="my-1"><ProgressBar done={Number(p.answered ?? 0)} total={Number(p.applicable ?? 0)} label="Questions renseignées" /></div><p className="text-xs text-slate-600">{s(p.percent, "0")} % des questions applicables renseignées (complétude, pas efficacité)</p></div>
        <div className="p-3"><h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Réponses</h3><p className="text-xs text-slate-700">Oui {n("yes")} · Non {n("no")} · N-A {n("na")} · non renseignées {n("not_filled")}</p><p className="text-xs text-slate-600">Déclaratives {n("declared")} · documentées {n("documented")} · observées {n("observed")} · corroborées {n("corroborated")}</p></div>
        <div className="p-3"><h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">À traiter</h3><p className="text-xs text-slate-700">Contradictions ouvertes {cycle || domain ? "(périmètre filtré) " : ""}{n("open_contradictions")} · informations manquantes {n("with_missing_info")} · sources modifiées {n("source_changed")}</p><p className="text-xs text-slate-600">À revoir {n("needs_review")} · investigations {n("investigating")} · insuffisantes {n("insufficient")} · non reliées {n("not_linked")}</p></div>
        <div className="p-3"><h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Revue du questionnaire</h3><p className="text-sm">{s(r.status_label)} (v{s(r.version, "0")})</p><p className="text-xs text-slate-600">Demandes ouvertes : {n("followups_open")}</p>
          {canWrite && <div className="mt-1 flex flex-wrap gap-1"><input className={`${fieldClass} !w-40`} placeholder="Note / réserve" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Note de revue du questionnaire" /><Button size="sm" variant="outline" onClick={() => call.mutate({ path: "review", json: { author: who, state: "in_review", note: note || undefined } })}>En revue</Button><Button size="sm" variant="outline" onClick={() => call.mutate({ path: "review", json: { author: who, state: "reviewed", note: note || undefined, reserves: note ? [note] : [] } })}>Revu</Button></div>}
          {call.error && <ErrorBox error={call.error} />}
        </div>
      </div>
      {obj(d.contradictions).step2_without_cycle ? <p className="text-xs text-slate-500" data-testid="contradictions-scope">{cycle ? "Filtre par cycle : seules les contradictions de ce cycle sont comptées ; " : ""}{s(obj(d.contradictions).step2_without_cycle)} contradiction(s) de l&apos;étape II sans cycle ne sont attribuées à aucun cycle.</p> : null}
      <p className="text-xs text-slate-600">{s(d.reading_note)} <button type="button" className="underline" onClick={() => setOpen(!open)}>{open ? "Masquer" : "Avancement par cycle et par domaine"}</button></p>
      {open && (
        <div className="grid gap-2 md:grid-cols-2" data-testid="qci-progress-detail">
          <ul className="text-xs">{Object.entries(obj(d.by_cycle)).map(([k, v]) => <li key={k}>{s(obj(v).label)} : {s(obj(v).answered)} / {s(obj(v).applicable)} ({s(obj(v).percent)} %){obj(v).plan_status ? ` · plan : ${s(obj(v).plan_status)}` : ""}</li>)}</ul>
          <ul className="text-xs">{Object.entries(obj(d.by_domain)).map(([k, v]) => <li key={k}>{s(obj(v).label)} : {s(obj(v).answered)} / {s(obj(v).applicable)} ({s(obj(v).percent)} %)</li>)}</ul>
        </div>
      )}
      </details>
    </div>
  );
}

function ReadinessPanel({ base, canWrite, who }: CP) {
  const q = useQ(base, "lot-c-readiness");
  const call = useQCall(base);
  const [note, setNote] = useState<Record<string, string>>({});
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const list = rows(d.proposals);
  return (
    <div className="space-y-2" data-testid="readiness-panel">
      <p className="text-sm text-slate-600">{s(d.note)}</p>
      {!list.length ? <EmptyBox>Aucun contrôle consolidé n&apos;est encore relié à une réponse du questionnaire.</EmptyBox> : list.map((p) => {
        const id = s(p.control_id);
        const dec = obj(p.decision);
        return (
          <Card key={id} data-testid="readiness-card">
            <CardTitle>{s(p.title)} <span className="text-xs font-normal text-slate-500">v{s(p.version)}</span></CardTitle>
            <p className="text-xs text-slate-700">Risques : {strs(p.risks).join(" ; ") || "—"} · Objectifs : {strs(p.objectives).join(" ; ") || "—"}</p>
            <p className="text-xs text-slate-700">Questions : {rows(p.questions).map((x) => `${s(x.code)} (${s(x.value_label)}${x.basis_label ? `, ${s(x.basis_label)}` : ""})`).join(" ; ")}</p>
            <p className="text-xs text-slate-700">Fréquence : {s(p.frequency)} · Responsable {p.owner_known === true ? "connu" : "inconnu"} · Période : {s(p.period)} · Justificatifs attendus : {strs(p.expected_documents).join(" ; ") || "—"}</p>
            {strs(p.contradictions).length > 0 && <p className="text-xs text-red-800">Contradictions : {strs(p.contradictions).join(" ; ")}</p>}
            {strs(p.missing).length > 0 && <p className="text-xs text-amber-800">Informations complémentaires nécessaires : {strs(p.missing).join(" ; ")}</p>}
            <p className="text-xs text-slate-600">Justification de la proposition : {s(p.justification)}</p>
            {dec.status ? <Badge tone={dec.status === "open" ? "ok" : "neutral"}>{dec.status === "open" ? "Retenu pour test (à préparer dans les tests de conformité)" : "Écarté"}</Badge> : null}
            {canWrite && <div className="mt-1 flex flex-wrap gap-1"><input className={`${fieldClass} !w-64`} placeholder="Note ou motif" value={note[id] ?? ""} onChange={(e) => setNote({ ...note, [id]: e.target.value })} aria-label="Note ou motif de la décision" /><Button size="sm" variant="outline" onClick={() => call.mutate({ path: `lot-c-readiness/${id}/decide`, json: { author: who, decision: "retain", note: note[id] || undefined } })}>Retenir</Button><Button size="sm" variant="ghost" disabled={(note[id] ?? "").trim().length < 5} onClick={() => call.mutate({ path: `lot-c-readiness/${id}/decide`, json: { author: who, decision: "drop", note: note[id] } })}>Écarter (motif requis)</Button></div>}
          </Card>
        );
      })}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

export function QciTab({ base, canWrite, who }: CP) {
  const [domain, setDomain] = useState("");
  const [cycle, setCycle] = useState("");
  const [scope, setScope] = useState("");
  const [value, setValue] = useState("");
  const [basis, setBasis] = useState("");
  const [flag, setFlag] = useState("");
  const [text, setText] = useState("");
  const [sel, setSel] = useState("");
  const [view, setView] = useState<"table" | "readiness">("table");
  const dash = useQ(base, "dashboard");
  const list = useQ(base, "items", { domain, cycle, scope, value, basis, flag, q: text });
  const call = useQCall(base);
  if (dash.isLoading) return <Loading />;
  if (dash.error) return <ErrorBox error={dash.error} />;
  const d = obj(dash.data);
  if (d.instantiated !== true) {
    return (
      <Card data-testid="qci-instantiate">
        <CardTitle>Instancier le questionnaire de la mission</CardTitle>
        <p className="mt-1 text-sm text-slate-700">{s(d.library_status)}</p>
        <p className="mt-1 text-xs text-slate-600">63 questions issues des thèmes de l&apos;étape II (neuf domaines). Les questions d&apos;un cycle exclu de la planification sont créées « exclues » (rétablissables) ; aucune réponse n&apos;est préremplie.</p>
        {canWrite ? <Button className="mt-2" onClick={() => call.mutate({ path: "instantiate", json: { author: who } })}>Instancier le questionnaire</Button> : <p className="mt-2 text-xs text-amber-700">Renseignez l&apos;intervenant pour instancier le questionnaire.</p>}
        {call.error && <ErrorBox error={call.error} />}
      </Card>
    );
  }
  const items = rows(list.data);
  const qs = new URLSearchParams(Object.entries({ cycle, domain }).filter(([, v]) => v)).toString();
  const exp = (kind: string) => `${API_BASE}${base}/control/qci/export.${kind}${qs ? `?${qs}` : ""}`;
  const mark = (a: Record<string, unknown>, v: string) => ((a.value ?? "not_filled") === v ? "●" : "");
  return (
    <div className="space-y-2" data-testid="qci-tab">
      <p role="note" className="text-xs text-amber-900"><strong>Une réponse « Oui » ne démontre ni la conception, ni la mise en œuvre, ni l&apos;efficacité d&apos;un contrôle.</strong> <details className="inline"><summary className="inline cursor-pointer underline">Provenance des questions</summary><span className="mt-1 block text-slate-700">{s(d.library_status)}</span></details></p>
      <Dashboard base={base} canWrite={canWrite} who={who} cycle={cycle} domain={domain} />
      <div className="flex flex-wrap items-center gap-1">
        <Button size="sm" variant={view === "table" ? "primary" : "outline"} onClick={() => setView("table")}>Questionnaire</Button>
        <Button size="sm" variant={view === "readiness" ? "primary" : "outline"} onClick={() => setView("readiness")}>Préparation des tests</Button>
        <a className="ml-2 text-xs underline" href={exp("pdf")} target="_blank" rel="noreferrer">Exporter en PDF{cycle || domain ? " (filtre actif)" : ""}</a>
        <a className="text-xs underline" href={exp("xlsx")}>Exporter en Excel{cycle || domain ? " (filtre actif)" : ""}</a>
      </div>
      {view === "readiness" ? <ReadinessPanel base={base} canWrite={canWrite} who={who} /> : (
        <>
          <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filtres du questionnaire">
            <input className={`${fieldClass} !h-8 !w-48 !text-xs`} placeholder="Rechercher une question…" value={text} onChange={(e) => setText(e.target.value)} aria-label="Recherche" />
            <select className={`${fieldClass} !h-8 !w-44 !text-xs`} value={domain} onChange={(e) => setDomain(e.target.value)} aria-label="Filtre par domaine"><option value="">Tous les domaines</option>{Object.entries(DOMAINS).map(([k, v]) => <option key={k} value={k}>{k} · {v}</option>)}</select>
            <select className={`${fieldClass} !h-8 !w-36 !text-xs`} value={cycle} onChange={(e) => setCycle(e.target.value)} aria-label="Filtre par cycle"><option value="">Tous les cycles</option>{Object.entries(CYC).map(([k, v]) => <option key={k} value={k}>{v}</option>)}<option value="transversal">Transversal</option></select>
            <select className={`${fieldClass} !h-8 !w-36 !text-xs`} value={value} onChange={(e) => setValue(e.target.value)} aria-label="Filtre par réponse"><option value="">Toute réponse</option><option value="yes">Oui</option><option value="no">Non</option><option value="na">Non applicable</option><option value="not_filled">Non renseigné</option></select>
            <details className="relative">
              <summary className="cursor-pointer select-none rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-700">Plus de filtres{[scope, basis, flag].filter(Boolean).length ? ` (${[scope, basis, flag].filter(Boolean).length})` : ""}</summary>
              <div className="absolute left-0 z-20 mt-1 flex w-56 flex-col gap-2 rounded-md border border-slate-200 bg-white p-2 shadow-md">
                <select className={`${fieldClass} !h-8 !text-xs`} value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Filtre par périmètre"><option value="">Tout périmètre</option><option value="proposed">Proposées</option><option value="retained">Retenues</option><option value="excluded">Exclues</option></select>
                <select className={`${fieldClass} !h-8 !text-xs`} value={basis} onChange={(e) => setBasis(e.target.value)} aria-label="Filtre par fondement"><option value="">Tout fondement</option>{Object.entries(BASIS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
                <select className={`${fieldClass} !h-8 !text-xs`} value={flag} onChange={(e) => setFlag(e.target.value)} aria-label="Filtre par alerte"><option value="">Toutes les alertes</option><option value="alerts">Sources modifiées</option><option value="investigating">Investigation en cours</option><option value="insufficient">Informations insuffisantes</option><option value="not_linked">Non reliées</option></select>
              </div>
            </details>
            {(text || domain || cycle || scope || value || basis || flag) && <button type="button" className="text-xs text-navy-700 underline" onClick={() => { setText(""); setDomain(""); setCycle(""); setScope(""); setValue(""); setBasis(""); setFlag(""); }}>Effacer les filtres ({items.length} résultat(s))</button>}
          </div>
          <div className={sel ? "grid gap-3 xl:grid-cols-[minmax(0,1fr)_30rem]" : ""}>
          <div className="min-w-0">
          {list.isLoading ? <Loading /> : !items.length ? <EmptyBox>Aucune question ne correspond aux filtres.</EmptyBox> : (
            <TableShell label="Questions" maxHeight="calc(100vh - 14rem)">
              <table className="w-full text-sm" aria-label="Questionnaire de contrôle interne">
                <thead><tr><th className="p-2">N°</th><th className="p-2">Question</th><th className="p-2 text-center">Oui</th><th className="p-2 text-center">Non</th><th className="p-2 text-center">N-A</th><th className="p-2 text-center">Non renseigné</th>{!sel && <><th className="p-2">Observations</th><th className="p-2">Risques</th><th className="p-2">Contrôles</th></>}<th className="p-2">Fondement</th><th className="p-2">Revue</th></tr></thead>
                <tbody>
                  {items.map((i) => {
                    const a = obj(i.answer);
                    return (
                      <tr key={s(i.id)} className={`cursor-pointer border-t hover:bg-slate-50 ${i.scope_state === "excluded" ? "text-slate-400" : ""} ${sel === i.id ? "bg-navy-50 outline outline-1 -outline-offset-1 outline-navy-300" : ""}`} onClick={() => setSel(s(i.id))} data-testid="qci-row">
                        <td className="p-2 font-medium"><button type="button" className="underline" onClick={() => setSel(s(i.id))} aria-label={`Ouvrir la question ${s(i.code)}`}>{s(i.code)}</button></td>
                        <td className="p-2">{s(i.question)} {i.origin !== "finpilot_proposal" && <Badge tone="info">{s(i.origin_label)}</Badge>} {i.scope_state === "excluded" && <Badge>Exclue</Badge>} {a.needs_review === true && <Badge tone="warn">À revoir</Badge>} {a.flag ? <Badge tone="warn">{s(a.flag_label)}</Badge> : null}</td>
                        <td className="p-2 text-center">{mark(a, "yes")}</td><td className="p-2 text-center">{mark(a, "no")}</td><td className="p-2 text-center">{mark(a, "na")}</td><td className="p-2 text-center">{mark(a, "not_filled")}</td>
                        {!sel && <><td className="max-w-48 truncate p-2 text-xs" title={s(a.observation, "")}>{s(a.observation, "")}</td>
                        <td className="p-2 text-xs">{strs(a.risk_ids).length || ""}</td><td className="p-2 text-xs">{strs(a.control_ids).length || (a.no_control_identified === true ? "aucun" : "")}</td></>}
                        <td className="p-2 text-xs">{s(a.basis_label, "")}</td><td className="p-2 text-xs">{s(a.effective_review_label, "")}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </TableShell>
          )}
          </div>
          {sel && <QciDetail key={sel} id={sel} base={base} canWrite={canWrite} who={who} go={setSel} onClose={() => setSel("")} />}
          </div>
        </>
      )}
      {call.error && <ErrorBox error={call.error} />}
      <p className="text-xs text-slate-500">Cycles : {Object.values(CYC).join(", ")} · {cyc("purchases")} · exports PDF et Excel par cycle ou par domaine selon le filtre actif.</p>
    </div>
  );
}
