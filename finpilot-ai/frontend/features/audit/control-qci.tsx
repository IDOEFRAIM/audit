"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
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
      <div className="grid gap-2 md:grid-cols-4">
        <Card><CardTitle>Avancement documentaire</CardTitle><p className="text-2xl font-semibold">{s(p.answered, "0")} / {s(p.applicable, "0")}</p><p className="text-xs text-slate-600">{s(p.percent, "0")} % des questions applicables renseignées (complétude, pas efficacité)</p></Card>
        <Card><CardTitle>Réponses</CardTitle><p className="text-xs text-slate-700">Oui {n("yes")} · Non {n("no")} · N-A {n("na")} · non renseignées {n("not_filled")}</p><p className="text-xs text-slate-600">Déclaratives {n("declared")} · documentées {n("documented")} · observées {n("observed")} · corroborées {n("corroborated")}</p></Card>
        <Card><CardTitle>À traiter</CardTitle><p className="text-xs text-slate-700">Contradictions ouvertes {cycle || domain ? "(périmètre filtré) " : ""}{n("open_contradictions")} · informations manquantes {n("with_missing_info")} · sources modifiées {n("source_changed")}</p><p className="text-xs text-slate-600">À revoir {n("needs_review")} · investigations {n("investigating")} · insuffisantes {n("insufficient")} · non reliées {n("not_linked")}</p></Card>
        <Card><CardTitle>Revue du questionnaire</CardTitle><p className="text-sm">{s(r.status_label)} (v{s(r.version, "0")})</p><p className="text-xs text-slate-600">Demandes ouvertes : {n("followups_open")}</p>
          {canWrite && <div className="mt-1 flex flex-wrap gap-1"><input className={`${fieldClass} !w-40`} placeholder="Note / réserve" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Note de revue du questionnaire" /><Button size="sm" variant="outline" onClick={() => call.mutate({ path: "review", json: { author: who, state: "in_review", note: note || undefined } })}>En revue</Button><Button size="sm" variant="outline" onClick={() => call.mutate({ path: "review", json: { author: who, state: "reviewed", note: note || undefined, reserves: note ? [note] : [] } })}>Revu</Button></div>}
          {call.error && <ErrorBox error={call.error} />}
        </Card>
      </div>
      {obj(d.contradictions).step2_without_cycle ? <p className="text-xs text-slate-500" data-testid="contradictions-scope">{cycle ? "Filtre par cycle : seules les contradictions de ce cycle sont comptées ; " : ""}{s(obj(d.contradictions).step2_without_cycle)} contradiction(s) de l&apos;étape II sans cycle ne sont attribuées à aucun cycle.</p> : null}
      <p className="text-xs text-slate-600">{s(d.reading_note)} <button type="button" className="underline" onClick={() => setOpen(!open)}>{open ? "Masquer" : "Avancement par cycle et par domaine"}</button></p>
      {open && (
        <div className="grid gap-2 md:grid-cols-2" data-testid="qci-progress-detail">
          <ul className="text-xs">{Object.entries(obj(d.by_cycle)).map(([k, v]) => <li key={k}>{s(obj(v).label)} : {s(obj(v).answered)} / {s(obj(v).applicable)} ({s(obj(v).percent)} %){obj(v).plan_status ? ` · plan : ${s(obj(v).plan_status)}` : ""}</li>)}</ul>
          <ul className="text-xs">{Object.entries(obj(d.by_domain)).map(([k, v]) => <li key={k}>{s(obj(v).label)} : {s(obj(v).answered)} / {s(obj(v).applicable)} ({s(obj(v).percent)} %)</li>)}</ul>
        </div>
      )}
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
            {dec.status ? <Badge tone={dec.status === "open" ? "ok" : "neutral"}>{dec.status === "open" ? "Retenu pour test (à préparer au lot C)" : "Écarté"}</Badge> : null}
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
    <div className="space-y-3" data-testid="qci-tab">
      <p role="note" className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">{s(d.library_status)} Une réponse « Oui » ne démontre ni la conception, ni la mise en œuvre, ni l&apos;efficacité d&apos;un contrôle.</p>
      <Dashboard base={base} canWrite={canWrite} who={who} cycle={cycle} domain={domain} />
      <div className="flex flex-wrap items-center gap-1">
        <Button size="sm" variant={view === "table" ? "primary" : "outline"} onClick={() => setView("table")}>Questionnaire</Button>
        <Button size="sm" variant={view === "readiness" ? "primary" : "outline"} onClick={() => setView("readiness")}>Préparation des tests (LOT C)</Button>
        <a className="ml-2 text-xs underline" href={exp("pdf")} target="_blank" rel="noreferrer">Exporter en PDF{cycle || domain ? " (filtre actif)" : ""}</a>
        <a className="text-xs underline" href={exp("xlsx")}>Exporter en Excel{cycle || domain ? " (filtre actif)" : ""}</a>
      </div>
      {view === "readiness" ? <ReadinessPanel base={base} canWrite={canWrite} who={who} /> : (
        <>
          <div className="flex flex-wrap items-center gap-2" role="search" aria-label="Filtres du questionnaire">
            <input className={`${fieldClass} !w-52`} placeholder="Rechercher…" value={text} onChange={(e) => setText(e.target.value)} aria-label="Recherche" />
            <select className={`${fieldClass} !w-48`} value={domain} onChange={(e) => setDomain(e.target.value)} aria-label="Filtre par domaine"><option value="">Tous les domaines</option>{Object.entries(DOMAINS).map(([k, v]) => <option key={k} value={k}>{k} · {v}</option>)}</select>
            <select className={`${fieldClass} !w-40`} value={cycle} onChange={(e) => setCycle(e.target.value)} aria-label="Filtre par cycle"><option value="">Tous les cycles</option>{Object.entries(CYC).map(([k, v]) => <option key={k} value={k}>{v}</option>)}<option value="transversal">Transversal</option></select>
            <select className={`${fieldClass} !w-40`} value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Filtre par périmètre"><option value="">Tout périmètre</option><option value="proposed">Proposées</option><option value="retained">Retenues</option><option value="excluded">Exclues</option></select>
            <select className={`${fieldClass} !w-40`} value={value} onChange={(e) => setValue(e.target.value)} aria-label="Filtre par réponse"><option value="">Toute réponse</option><option value="yes">Oui</option><option value="no">Non</option><option value="na">Non applicable</option><option value="not_filled">Non renseigné</option></select>
            <select className={`${fieldClass} !w-40`} value={basis} onChange={(e) => setBasis(e.target.value)} aria-label="Filtre par fondement"><option value="">Tout fondement</option>{Object.entries(BASIS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <select className={`${fieldClass} !w-48`} value={flag} onChange={(e) => setFlag(e.target.value)} aria-label="Filtre par alerte"><option value="">Toutes</option><option value="alerts">Sources modifiées</option><option value="investigating">Investigation en cours</option><option value="insufficient">Informations insuffisantes</option><option value="not_linked">Non reliées</option></select>
          </div>
          {list.isLoading ? <Loading /> : !items.length ? <EmptyBox>Aucune question ne correspond aux filtres.</EmptyBox> : (
            <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
              <table className="w-full text-sm" aria-label="Questionnaire de contrôle interne">
                <thead className="bg-slate-50 text-left text-xs text-slate-600"><tr><th className="p-2">N°</th><th className="p-2">Question</th><th className="p-2 text-center">Oui</th><th className="p-2 text-center">Non</th><th className="p-2 text-center">N-A</th><th className="p-2 text-center">Non renseigné</th><th className="p-2">Observations</th><th className="p-2">Risques</th><th className="p-2">Contrôles</th><th className="p-2">Fondement</th><th className="p-2">Revue</th></tr></thead>
                <tbody>
                  {items.map((i) => {
                    const a = obj(i.answer);
                    return (
                      <tr key={s(i.id)} className={`cursor-pointer border-t hover:bg-slate-50 ${i.scope_state === "excluded" ? "text-slate-400" : ""} ${sel === i.id ? "bg-blue-50" : ""}`} onClick={() => setSel(s(i.id))} data-testid="qci-row">
                        <td className="p-2 font-medium"><button type="button" className="underline" onClick={() => setSel(s(i.id))} aria-label={`Ouvrir la question ${s(i.code)}`}>{s(i.code)}</button></td>
                        <td className="p-2">{s(i.question)} {i.origin !== "finpilot_proposal" && <Badge tone="info">{s(i.origin_label)}</Badge>} {i.scope_state === "excluded" && <Badge>Exclue</Badge>} {a.needs_review === true && <Badge tone="warn">À revoir</Badge>} {a.flag ? <Badge tone="warn">{s(a.flag_label)}</Badge> : null}</td>
                        <td className="p-2 text-center">{mark(a, "yes")}</td><td className="p-2 text-center">{mark(a, "no")}</td><td className="p-2 text-center">{mark(a, "na")}</td><td className="p-2 text-center">{mark(a, "not_filled")}</td>
                        <td className="max-w-48 truncate p-2 text-xs" title={s(a.observation, "")}>{s(a.observation, "")}</td>
                        <td className="p-2 text-xs">{strs(a.risk_ids).length || ""}</td><td className="p-2 text-xs">{strs(a.control_ids).length || (a.no_control_identified === true ? "aucun" : "")}</td>
                        <td className="p-2 text-xs">{s(a.basis_label, "")}</td><td className="p-2 text-xs">{s(a.effective_review_label, "")}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          {sel && <QciDetail key={sel} id={sel} base={base} canWrite={canWrite} who={who} go={setSel} onClose={() => setSel("")} />}
        </>
      )}
      {call.error && <ErrorBox error={call.error} />}
      <p className="text-xs text-slate-500">Cycles : {Object.values(CYC).join(", ")} · {cyc("purchases")} · exports PDF et Excel par cycle ou par domaine selon le filtre actif.</p>
    </div>
  );
}
