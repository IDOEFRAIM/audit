"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { loose, s } from "./common";
import { type CP, obj, rows, strs } from "./control-common";

/**
 * Étape III, LOT F — consolidation, constats, recommandations, matrice et rapports. Aucune faiblesse confirmée générée automatiquement,
 * aucune sévérité calculée, aucune fusion, aucune communication automatique ; qualification, revue et communication sont indépendantes.
 */
const looseAny = z.unknown();

export function useF(base: string, path: string, params?: Record<string, string>) {
  const qs = params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString() : "";
  return useQuery({ queryKey: ["ic", base, "lotf", path, qs], queryFn: () => api(`${base}/control/lotf/${path}${qs}`, looseAny) });
}

export function useFCall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; method?: string; json?: unknown }) => api(`${base}/control/lotf/${a.path}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ic", base] }),
  });
}

const TABS = [["consolidation", "Centre de consolidation"], ["registry", "Registre des constats"], ["matrix", "Matrice et synthèses"], ["reports", "Rapports"]] as const;

function Note({ children }: { children: React.ReactNode }) {
  return <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">{children}</p>;
}

function Consolidation({ base, canWrite, who }: CP) {
  const q = useF(base, "consolidation/items");
  const pr = useF(base, "consolidation/proposals");
  const call = useFCall(base);
  const [reason, setReason] = useState("");
  const [cat, setCat] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const list = rows(q.data).filter((i) => !cat || i.category === cat);
  return (
    <div className="space-y-2" data-testid="lotf-consolidation">
      <Note>Le centre de consolidation présente des résultats avec leur catégorie réelle : il ne génère aucune faiblesse confirmée. Une limitation reste une limitation ; une lacune documentaire reste une lacune.</Note>
      <select className={fieldClass} aria-label="Catégorie" value={cat} onChange={(e) => setCat(e.target.value)}>
        <option value="">Toutes les catégories</option>
        {[["signal", "Signal"], ["gap", "Lacune documentaire"], ["limitation", "Limitation des travaux"], ["contradiction", "Contradiction"], ["exception", "Exception"], ["potential", "Faiblesse potentielle (appréciation requise)"]].map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </select>
      {canWrite && <input className={fieldClass} aria-label="Motif" placeholder="Motif de l'association ou de la décision (15 caractères au moins)" value={reason} onChange={(e) => setReason(e.target.value)} />}
      {!list.length ? <EmptyBox>Aucun élément à consolider.</EmptyBox> : list.map((i) => (
        <Card key={`${s(i.source_kind)}-${s(i.source_id)}-${s(i.category)}`} data-testid="consol-item">
          <CardTitle>{s(i.label)} <Badge>{s(i.category_label)}</Badge></CardTitle>
          {i.detail ? <p className="text-xs text-slate-600">{s(i.detail)}</p> : null}
          <p className="text-xs">État : {s(i.state)}{obj(i.decision).label ? ` — ${s(obj(i.decision).label)}` : ""}{rows(i.findings).length ? ` — constats : ${rows(i.findings).map((f) => s(f.ref)).join(", ")}` : ""}</p>
          {canWrite && (
            <div className="mt-1 flex flex-wrap gap-2">
              <Button size="sm" onClick={() => call.mutate({ path: "findings", json: { author: who, title: s(i.label).slice(0, 120), from_sources: [{ source_kind: i.source_kind, source_id: i.source_id, reason }] } })}>Créer un constat potentiel</Button>
              {[["dismissed", "Écarter"], ["postponed", "Reporter"], ["limitation", "Classer en limitation"], ["gap", "Classer en lacune"], ["investigation", "Demander une investigation"]].map(([d, l]) => (
                <Button key={d} size="sm" onClick={() => call.mutate({ path: "consolidation/decide", json: { author: who, source_kind: i.source_kind, source_id: i.source_id, decision: d, note: reason } })}>{l}</Button>
              ))}
            </div>
          )}
        </Card>
      ))}
      <Card>
        <CardTitle>Rapprochements proposés (jamais appliqués automatiquement)</CardTitle>
        {!rows(pr.data).length ? <EmptyBox>Aucune proposition.</EmptyBox> : rows(pr.data).map((p) => <p key={s(p.proposal_id)} className="text-xs">{rows(p.items).map((x) => s(x.label)).join(" · ")} — {rows(p.basis).map((b) => `${s(b.basis)} commun`).join(", ")}</p>)}
      </Card>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function FindingPanel({ base, canWrite, who, id }: CP & { id: string }) {
  const q = useF(base, `findings/${id}`);
  const call = useFCall(base);
  const [f, setF] = useState({ crit: "", critSrc: "", cond: "", scope: "", from: "", to: "", limits: "", cause: "unknown", causeText: "", sev: "moderate", sevWhy: "", note: "", rec: "", amount: "", cur: "", nature: "observed", src: "", method: "" });
  const d = obj(q.data);
  if (q.isLoading) return <Loading />;
  if (!d.id) return null;
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  const save = () => call.mutate({ path: `findings/${id}`, method: "PATCH", json: { author: who, reason: "Mise à jour de la formulation par l'auditeur", criterion: { text: f.crit || obj(d.criterion).text, source: f.critSrc || obj(d.criterion).source }, condition: { text: f.cond || obj(d.condition).text }, scope_text: f.scope || d.scope_text,
    period_from: f.from || d.period_from, period_to: f.to || d.period_to, limits: f.limits || d.limits, cause: { state: f.cause, text: f.causeText || null },
    effect: f.amount ? { kinds: ["financial"], text: s(obj(d.effect).text, ""), amounts: [{ amount: f.amount, currency: f.cur, nature: f.nature, source: f.src, method: f.method || null }] } : d.effect } });
  const act = (path: string, json: Record<string, unknown>) => call.mutate({ path, json: { author: who, ...json } });
  return (
    <Card data-testid="finding-panel">
      <CardTitle>{s(d.ref)} — {s(d.title)} <Badge>{s(d.qualification_label)}</Badge> <Badge>{s(d.review_label)}</Badge> <Badge>{s(d.communication_label)}</Badge> <Badge>{s(obj(d.freshness).label)}</Badge></CardTitle>
      <p className="text-xs">Critère : {s(obj(d.criterion).text, "non renseigné")} · Condition : {s(obj(d.condition).text, "non renseignée")} · Cause : {s(d.cause_label)} · Sévérité : {s(d.severity_label)}</p>
      {strs(obj(d.freshness).reasons).map((r) => <p key={r} className="text-xs text-amber-800">{r}</p>)}
      <p className="text-xs">Résultats associés : {rows(d.links).map((l) => `${s(l.source_kind_label)} — ${s(l.label)} (${s(l.freshness)})`).join(" ; ") || "aucun"}</p>
      <p className="text-xs">Recommandations : {rows(d.recommendations).map((r) => `${s(r.ref)} : ${s(r.text)} — ${s(obj(r.response).state_label)}`).join(" ; ") || "aucune"}</p>
      {canWrite && (
        <div className="space-y-1">
          <div className="grid gap-2 sm:grid-cols-3">
            <input className={fieldClass} aria-label="Critère" placeholder="Critère attendu" value={f.crit} onChange={(e) => set("crit", e.target.value)} />
            <input className={fieldClass} aria-label="Source du critère" placeholder="Source du critère" value={f.critSrc} onChange={(e) => set("critSrc", e.target.value)} />
            <input className={fieldClass} aria-label="Condition constatée" placeholder="Condition constatée" value={f.cond} onChange={(e) => set("cond", e.target.value)} />
            <input className={fieldClass} aria-label="Périmètre du constat" placeholder="Périmètre" value={f.scope} onChange={(e) => set("scope", e.target.value)} />
            <input className={fieldClass} aria-label="Début de période" placeholder="Période du (AAAA-MM-JJ)" value={f.from} onChange={(e) => set("from", e.target.value)} />
            <input className={fieldClass} aria-label="Fin de période" placeholder="Période au (AAAA-MM-JJ)" value={f.to} onChange={(e) => set("to", e.target.value)} />
            <input className={fieldClass} aria-label="Limites du constat" placeholder="Limites (15 caractères)" value={f.limits} onChange={(e) => set("limits", e.target.value)} />
            <select className={fieldClass} aria-label="État de la cause" value={f.cause} onChange={(e) => set("cause", e.target.value)}>{[["unknown", "Cause inconnue"], ["to_deepen", "Cause à approfondir"], ["supposed", "Cause supposée (hypothèse)"], ["declared", "Cause déclarée"], ["confirmed", "Cause confirmée"]].map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <input className={fieldClass} aria-label="Texte de la cause" placeholder="Cause (facultatif)" value={f.causeText} onChange={(e) => set("causeText", e.target.value)} />
            <input className={fieldClass} aria-label="Montant" placeholder="Montant (Decimal, facultatif)" value={f.amount} onChange={(e) => set("amount", e.target.value)} />
            <input className={fieldClass} aria-label="Devise du montant" placeholder="Devise" value={f.cur} onChange={(e) => set("cur", e.target.value.toUpperCase())} />
            <select className={fieldClass} aria-label="Nature du montant" value={f.nature} onChange={(e) => set("nature", e.target.value)}><option value="observed">Montant observé</option><option value="estimate">Estimation</option></select>
            <input className={fieldClass} aria-label="Source du montant" placeholder="Source du montant" value={f.src} onChange={(e) => set("src", e.target.value)} />
            <input className={fieldClass} aria-label="Méthode du montant" placeholder="Méthode (estimation)" value={f.method} onChange={(e) => set("method", e.target.value)} />
          </div>
          <Button size="sm" onClick={save}>Enregistrer la formulation</Button>
          <div className="grid gap-2 sm:grid-cols-3">
            <select className={fieldClass} aria-label="Sévérité" value={f.sev} onChange={(e) => set("sev", e.target.value)}><option value="low">Faible</option><option value="moderate">Modérée</option><option value="high">Élevée</option></select>
            <input className={fieldClass} aria-label="Justification de la sévérité" placeholder="Justification de la sévérité (20 caractères)" value={f.sevWhy} onChange={(e) => set("sevWhy", e.target.value)} />
            <Button size="sm" onClick={() => act(`findings/${id}/severity`, { level: f.sev, justification: f.sevWhy })}>Apprécier la sévérité</Button>
          </div>
          <input className={fieldClass} aria-label="Justification professionnelle" placeholder="Justification de la qualification (30 caractères pour confirmer)" value={f.note} onChange={(e) => set("note", e.target.value)} />
          <div className="flex flex-wrap gap-2">
            {[["confirmed", "Confirmer la faiblesse"], ["potential", "Maintenir potentiel"], ["limitation", "Requalifier en limitation"], ["gap", "Requalifier en lacune"], ["dismissed", "Écarter"]].map(([k, l]) => <Button key={k} size="sm" onClick={() => act(`findings/${id}/qualify`, { qualification: k, note: f.note })}>{l}</Button>)}
          </div>
          <div className="flex flex-wrap gap-2">
            {[["submit", "Soumettre à revue"], ["approve", "Approuver (autre personne)"], ["to_fix", "Demander une correction"], ["reopen", "Rouvrir"]].map(([k, l]) => <Button key={k} size="sm" onClick={() => act(`findings/${id}/review`, { action: k, note: f.note })}>{l}</Button>)}
            <Button size="sm" onClick={() => act(`findings/${id}/communications`, {})}>Préparer pour communication</Button>
          </div>
          <div className="flex gap-2">
            <input className={fieldClass} aria-label="Recommandation" placeholder="Recommandation proposée par l'auditeur" value={f.rec} onChange={(e) => set("rec", e.target.value)} />
            <Button size="sm" onClick={() => act(`findings/${id}/recommendations`, { text: f.rec })}>Ajouter</Button>
          </div>
          {rows(d.communications).filter((c) => c.state === "prepared").map((c) => (
            <Button key={s(c.id)} size="sm" onClick={() => act(`communications/${s(c.id)}/communicate`, { note: f.note })}>Communiquer explicitement (v{s(c.finding_version)})</Button>
          ))}
          {rows(d.recommendations).map((r) => (
            <div key={s(r.id)} className="flex flex-wrap gap-2 text-xs">
              <span>{s(r.ref)}</span>
              {[["agree", "Accord"], ["partial", "Accord partiel"], ["disagree", "Désaccord"], ["clarification", "Clarification"]].map(([k, l]) => <Button key={k} size="sm" onClick={() => call.mutate({ path: `recommendations/${s(r.id)}/response`, json: { author: who, state: k, by: "Interlocuteur de la direction (déclaré)", comments: f.note } })}>{l}</Button>)}
            </div>
          ))}
        </div>
      )}
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}

function Registry(p: CP) {
  const q = useF(p.base, "findings");
  const [sel, setSel] = useState<string | null>(null);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2" data-testid="lotf-registry">
      <Note>Qualification, revue, communication et actualité sont indépendantes. Un constat revu n&apos;est pas automatiquement communiqué ; un constat communiqué n&apos;est pas nécessairement résolu.</Note>
      {!rows(q.data).length ? <EmptyBox>Aucun constat. Créez-en un depuis le centre de consolidation.</EmptyBox> : (
        <table className="min-w-full text-xs">
          <thead><tr><th className="text-left">Réf.</th><th className="text-left">Intitulé</th><th>Qualification</th><th>Sévérité</th><th>Revue</th><th>Communication</th><th>Actualité</th></tr></thead>
          <tbody>{rows(q.data).map((f) => <tr key={s(f.id)} className="cursor-pointer border-t" onClick={() => setSel(s(f.id))}><td>{s(f.ref)}</td><td>{s(f.title)}</td><td>{s(f.qualification_label)}</td><td>{s(f.severity_label)}</td><td>{s(f.review_label)}</td><td>{s(f.communication_label)}</td><td>{s(obj(f.freshness).label)}</td></tr>)}</tbody>
        </table>
      )}
      {sel && <FindingPanel {...p} id={sel} />}
    </div>
  );
}

function MatrixTab({ base }: { base: string }) {
  const m = useF(base, "matrix", { view: "control" });
  if (m.isLoading) return <Loading />;
  if (m.error) return <ErrorBox error={m.error} />;
  const d = obj(m.data);
  return (
    <div className="space-y-2" data-testid="lotf-matrix">
      <Note>La matrice est une projection des objets existants (aucune copie de conclusions) ; un contrôle partagé est compté une fois ; aucun score d&apos;efficacité.</Note>
      <table className="min-w-full text-xs">
        <thead><tr><th className="text-left">Contrôle</th><th>Conception</th><th>Mise en œuvre</th><th>Fonctionnement</th><th>Constats</th></tr></thead>
        <tbody>{rows(d.by_control).map((r) => <tr key={s(r.control_id ?? r.id)} className="border-t"><td>{s(r.title)}</td><td>{s(obj(obj(r.lotc).design).label)}</td><td>{s(obj(obj(r.lotc).implementation).label)}</td><td>{s(obj(obj(r.lotc).functioning).label)}</td><td>{rows(r.findings).map((f) => `${s(f.ref)} (${s(f.qualification_label)})`).join(", ") || "—"}</td></tr>)}</tbody>
      </table>
      {rows(d.cycle_synthesis).map((c) => <p key={s(c.cycle_key)} className="text-xs"><b>{s(c.cycle_key)}</b> : contrôles {s(c.controls)} (évalués {s(c.controls_evaluated)}) · tests {s(c.tests)} · exceptions {s(c.exceptions)} · potentiels {s(c.potential_findings)} · confirmées {s(c.confirmed_weaknesses)} · limitations {s(c.limitations)} · appréciation : {s(obj(c.conclusion).label)}</p>)}
    </div>
  );
}

function Reports({ base, canWrite, who }: CP) {
  const q = useF(base, "reports");
  const fs = useF(base, "findings");
  const call = useFCall(base);
  const [level, setLevel] = useState("management");
  const [picked, setPicked] = useState<string[]>([]);
  const [pv, setPv] = useState<Record<string, unknown> | null>(null);
  const preview = () => call.mutate({ path: "reports/preview", json: { author: who, level, finding_ids: picked } }, { onSuccess: (r) => setPv(obj(r)) });
  const docs: [string, string][] = [["matrix", "Matrice"], ["findings", "Registre des constats"], ["finding_sheets", "Fiches"], ["limitations", "Limitations"], ["exceptions", "Exceptions"], ["recommendations", "Recommandations"], ["responses", "Réponses"], ["cycles", "Synthèse par cycle"], ["global", "Synthèse globale"], ["report", "Rapport"], ["internal", "Dossier interne"]];
  return (
    <div className="space-y-2" data-testid="lotf-reports">
      <Note>Un rapport non revu est identifiable ; un document généré n&apos;est pas une certification professionnelle ni la preuve d&apos;une transmission ; aucune communication automatique.</Note>
      <select className={fieldClass} aria-label="Niveau du rapport" value={level} onChange={(e) => setLevel(e.target.value)}><option value="management">Rapport destiné à la direction</option><option value="internal">Dossier interne de l&apos;auditeur</option></select>
      <div className="flex flex-wrap gap-2 text-xs">{rows(fs.data).map((f) => <label key={s(f.id)}><input type="checkbox" checked={picked.includes(s(f.id))} onChange={() => setPicked(picked.includes(s(f.id)) ? picked.filter((x) => x !== s(f.id)) : [...picked, s(f.id)])} /> {s(f.ref)} {s(f.title)} ({s(f.qualification_label)})</label>)}</div>
      <div className="flex gap-2"><Button size="sm" onClick={preview}>Prévisualiser</Button>{canWrite && <Button size="sm" onClick={() => call.mutate({ path: "reports", json: { author: who, level, finding_ids: picked } })}>Générer une version</Button>}</div>
      {pv && <Card data-testid="report-preview"><CardTitle>{s(pv.state_label)}</CardTitle><p className="text-xs">Faiblesses confirmées retenues : {rows(pv.weaknesses).length} · limitations : {rows(pv.limitations).length} · {s(obj(pv.summary).note)}</p></Card>}
      {rows(q.data).map((r) => (
        <Card key={s(r.id)} data-testid="report-row">
          <CardTitle>{s(r.title)} v{s(r.version)} <Badge>{s(r.state_label)}</Badge></CardTitle>
          {r.mention ? <p className="text-xs font-semibold text-red-700">{s(r.mention)}</p> : null}
          {canWrite && <div className="flex flex-wrap gap-2">{[["submit", "Soumettre"], ["approve", "Approuver (autre personne)"], ["prepare", "Préparer pour communication"]].map(([k, l]) => <Button key={k} size="sm" onClick={() => call.mutate({ path: `reports/${s(r.id)}/transition`, json: { author: who, action: k } })}>{l}</Button>)}
            <Button size="sm" onClick={() => call.mutate({ path: `reports/${s(r.id)}/revise`, json: { author: who, note: "Nouvelle version après modification des constats" } })}>Réviser (nouvelle version)</Button></div>}
          <a className="text-xs underline" href={`${API_BASE}${base}/control/lotf/export.pdf?doc=report&ref_id=${s(r.id)}`}>PDF</a> · <a className="text-xs underline" href={`${API_BASE}${base}/control/lotf/export.xlsx?doc=report&ref_id=${s(r.id)}`}>Excel</a>
        </Card>
      ))}
      <div className="flex flex-wrap gap-2 text-xs" data-testid="lotf-exports">{docs.map(([d, l]) => <span key={d}>{l} : <a className="underline" href={`${API_BASE}${base}/control/lotf/export.pdf?doc=${d}`}>PDF</a> · <a className="underline" href={`${API_BASE}${base}/control/lotf/export.xlsx?doc=${d}`}>Excel</a></span>)}</div>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

export function LotFTab(p: CP) {
  const [t, setT] = useState<(typeof TABS)[number][0]>("consolidation");
  return (
    <div className="space-y-2" data-testid="lotf-tab">
      <div className="flex flex-wrap gap-1" role="tablist" aria-label="Consolidation et rapport">
        {TABS.map(([k, l]) => <Button key={k} size="sm" variant={t === k ? "primary" : "outline"} role="tab" aria-selected={t === k} onClick={() => setT(k)}>{l}</Button>)}
      </div>
      {t === "consolidation" && <Consolidation {...p} />}
      {t === "registry" && <Registry {...p} />}
      {t === "matrix" && <MatrixTab base={p.base} />}
      {t === "reports" && <Reports {...p} />}
    </div>
  );
}
