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
import { FindingsWorkspace } from "./control-lotf-workspace";
import { DecisionBox, FormRow, Know, Section, Stat, SubTabs } from "@/components/ds";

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

const TABS = [["consolidation", "Centre de consolidation"], ["registry", "Constats"], ["matrix", "Matrice et synthèses"], ["reports", "Rapports et exports"]] as const;

function Note({ children }: { children: React.ReactNode }) {
  return <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">{children}</p>;
}

const CONSOL_STATE: Record<string, string> = { new: "À traiter", decided: "Décision prise", linked: "Constat créé" };

function Consolidation({ base, canWrite, who }: CP) {
  const q = useF(base, "consolidation/items");
  const pr = useF(base, "consolidation/proposals");
  const call = useFCall(base);
  const [cat, setCat] = useState("");
  const [onlyNew, setOnlyNew] = useState(true);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const all = rows(q.data);
  const list = all.filter((i) => (!cat || i.category === cat) && (!onlyNew || s(i.state) === "new"));
  const todo = all.filter((i) => s(i.state) === "new").length;
  return (
    <div className="space-y-3" data-testid="lotf-consolidation">
      <div className="flex flex-wrap items-center gap-2">
        <Stat label="à traiter" value={todo} tone={todo ? "warn" : "ok"} />
        <Stat label="traités" value={all.length - todo} />
        <select className={`${fieldClass} !w-60`} aria-label="Catégorie" value={cat} onChange={(e) => setCat(e.target.value)}>
          <option value="">Toutes les catégories</option>
          {[["signal", "Signal"], ["gap", "Lacune documentaire"], ["limitation", "Limitation des travaux"], ["contradiction", "Contradiction"], ["exception", "Exception"], ["potential", "Faiblesse potentielle (appréciation requise)"]].map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <label className="flex items-center gap-1 text-sm"><input type="checkbox" checked={onlyNew} onChange={(e) => setOnlyNew(e.target.checked)} />Seulement ceux à traiter</label>
      </div>
      <Know>
        <p>Le centre de consolidation présente les résultats des étapes précédentes avec leur catégorie réelle : il ne génère aucune faiblesse confirmée.</p>
        <p>Une limitation reste une limitation ; une lacune documentaire reste une lacune. Les rapprochements proposés ne sont jamais appliqués automatiquement.</p>
      </Know>
      {!list.length ? <EmptyBox>{todo === 0 ? "Tout est traité. Passez à l'onglet « Registre des constats » pour apprécier la sévérité et confirmer." : "Aucun élément ne correspond à ce filtre."}</EmptyBox> : list.map((i) => (
        <Card key={`${s(i.source_kind)}-${s(i.source_id)}-${s(i.category)}`} data-testid="consol-item">
          <div className="flex flex-wrap items-center gap-2">
            <Badge>{s(i.category_label)}</Badge>
            <span className="text-xs text-slate-500">{CONSOL_STATE[s(i.state)] ?? s(i.state)}{obj(i.decision).label ? ` — ${s(obj(i.decision).label)}` : ""}{rows(i.findings).length ? ` — constat ${rows(i.findings).map((f) => s(f.ref)).join(", ")}` : ""}</span>
          </div>
          <p className="mt-1 text-sm font-medium">{s(i.label)}</p>
          {i.detail ? <p className="line-clamp-2 text-xs text-slate-600">{s(i.detail)}</p> : null}
          {canWrite && s(i.state) === "new" && (
            <DecisionBox
              primary={{ key: "create", label: "Créer un constat potentiel", hint: "Un constat potentiel n'est pas une faiblesse confirmée : vous l'apprécierez ensuite." }}
              others={[
                { key: "dismissed", label: "Écarter", hint: "Cet élément n'est pas retenu" },
                { key: "postponed", label: "Reporter", hint: "À reprendre plus tard" },
                { key: "limitation", label: "Classer en limitation des travaux", hint: "Un travail n'a pas pu être fait" },
                { key: "gap", label: "Classer en lacune documentaire", hint: "Une information manque" },
                { key: "investigation", label: "Demander une investigation", hint: "À approfondir avant de décider" },
              ]}
              disabled={call.isPending}
              onDecide={(k, reason) => k === "create"
                ? call.mutate({ path: "findings", json: { author: who, title: s(i.label).slice(0, 120), from_sources: [{ source_kind: i.source_kind, source_id: i.source_id, reason }] } })
                : call.mutate({ path: "consolidation/decide", json: { author: who, source_kind: i.source_kind, source_id: i.source_id, decision: k, note: reason } })}
            />
          )}
        </Card>
      ))}
      {rows(pr.data).length > 0 && (
        <Card>
          <CardTitle>Rapprochements proposés (jamais appliqués automatiquement)</CardTitle>
          {rows(pr.data).map((p) => <p key={s(p.proposal_id)} className="text-xs">{rows(p.items).map((x) => s(x.label)).join(" · ")} — {rows(p.basis).map((b) => `${s(b.basis)} commun`).join(", ")}</p>)}
        </Card>
      )}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

export function FindingPanel({ base, canWrite, who, id }: CP & { id: string }) {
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
  const fresh = obj(d.freshness);
  const recs = rows(d.recommendations);
  const prepared = rows(d.communications).filter((c) => c.state === "prepared");
  return (
    <Card data-testid="finding-panel">
      <CardTitle>{s(d.ref)} — {s(d.title)}</CardTitle>
      <div className="flex flex-wrap gap-1.5">
        <Badge>{s(d.qualification_label)}</Badge><Badge>{s(d.review_label)}</Badge><Badge>{s(d.communication_label)}</Badge><Badge tone={fresh.state === "ok" ? "ok" : "warn"}>{s(fresh.label)}</Badge><Badge>{s(d.severity_label)}</Badge>
      </div>
      {strs(fresh.reasons).map((r) => <p key={r} className="rounded border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">{r}</p>)}
      <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-2">
        <div><dt className="text-xs text-slate-500">Critère attendu</dt><dd>{s(obj(d.criterion).text, "non renseigné")}</dd></div>
        <div><dt className="text-xs text-slate-500">Condition constatée</dt><dd>{s(obj(d.condition).text, "non renseignée")}</dd></div>
        <div><dt className="text-xs text-slate-500">Cause</dt><dd>{s(d.cause_label)}</dd></div>
        <div><dt className="text-xs text-slate-500">Résultats associés</dt><dd>{rows(d.links).map((l) => `${s(l.source_kind_label)} — ${s(l.label)}`).join(" ; ") || "aucun"}</dd></div>
      </dl>
      {recs.length > 0 && <p className="text-xs text-slate-700">Recommandations : {recs.map((r) => `${s(r.ref)} : ${s(r.text)} — ${s(obj(r.response).state_label)}`).join(" ; ")}</p>}
      {canWrite && (
        <div className="space-y-2">
          <Section n={1} title="Décrire le constat" summary={s(obj(d.condition).text) ? "renseigné" : "à compléter"}>
            <div className="grid gap-3 sm:grid-cols-2">
              <FormRow label="Critère attendu" hint="Ce que la procédure ou la norme interne exige"><input className={fieldClass} aria-label="Critère" value={f.crit} onChange={(e) => set("crit", e.target.value)} /></FormRow>
              <FormRow label="Source du critère" hint="Procédure, politique, texte"><input className={fieldClass} aria-label="Source du critère" value={f.critSrc} onChange={(e) => set("critSrc", e.target.value)} /></FormRow>
              <FormRow label="Condition constatée" hint="Ce qui a réellement été observé"><input className={fieldClass} aria-label="Condition constatée" value={f.cond} onChange={(e) => set("cond", e.target.value)} /></FormRow>
              <FormRow label="Périmètre"><input className={fieldClass} aria-label="Périmètre du constat" value={f.scope} onChange={(e) => set("scope", e.target.value)} /></FormRow>
              <FormRow label="Période : du" hint="AAAA-MM-JJ"><input className={fieldClass} aria-label="Début de période" value={f.from} onChange={(e) => set("from", e.target.value)} /></FormRow>
              <FormRow label="Période : au" hint="AAAA-MM-JJ"><input className={fieldClass} aria-label="Fin de période" value={f.to} onChange={(e) => set("to", e.target.value)} /></FormRow>
              <FormRow label="Limites du constat" hint="15 caractères au moins"><input className={fieldClass} aria-label="Limites du constat" value={f.limits} onChange={(e) => set("limits", e.target.value)} /></FormRow>
              <FormRow label="Cause">
                <select className={fieldClass} aria-label="État de la cause" value={f.cause} onChange={(e) => set("cause", e.target.value)}>{[["unknown", "Cause inconnue"], ["to_deepen", "Cause à approfondir"], ["supposed", "Cause supposée (hypothèse)"], ["declared", "Cause déclarée"], ["confirmed", "Cause confirmée"]].map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
              </FormRow>
              <FormRow label="Explication de la cause (facultatif)"><input className={fieldClass} aria-label="Texte de la cause" value={f.causeText} onChange={(e) => set("causeText", e.target.value)} /></FormRow>
            </div>
            <details className="rounded border border-slate-200 p-2 text-sm">
              <summary className="cursor-pointer text-xs font-medium text-slate-700">Ajouter un impact financier (facultatif)</summary>
              <div className="mt-2 grid gap-3 sm:grid-cols-3">
                <FormRow label="Montant"><input className={fieldClass} aria-label="Montant" value={f.amount} onChange={(e) => set("amount", e.target.value)} /></FormRow>
                <FormRow label="Devise"><input className={fieldClass} aria-label="Devise du montant" value={f.cur} onChange={(e) => set("cur", e.target.value.toUpperCase())} /></FormRow>
                <FormRow label="Nature"><select className={fieldClass} aria-label="Nature du montant" value={f.nature} onChange={(e) => set("nature", e.target.value)}><option value="observed">Montant observé</option><option value="estimate">Estimation</option></select></FormRow>
                <FormRow label="Source du montant"><input className={fieldClass} aria-label="Source du montant" value={f.src} onChange={(e) => set("src", e.target.value)} /></FormRow>
                <FormRow label="Méthode (si estimation)"><input className={fieldClass} aria-label="Méthode du montant" value={f.method} onChange={(e) => set("method", e.target.value)} /></FormRow>
              </div>
            </details>
            <Button size="sm" onClick={save}>Enregistrer la description</Button>
          </Section>
          <Section n={2} title="Apprécier la sévérité" summary={s(d.severity_label)} defaultOpen>
            <div className="grid gap-3 sm:grid-cols-3">
              <FormRow label="Sévérité"><select className={fieldClass} aria-label="Sévérité" value={f.sev} onChange={(e) => set("sev", e.target.value)}><option value="low">Faible</option><option value="moderate">Modérée</option><option value="high">Élevée</option></select></FormRow>
              <div className="sm:col-span-2"><FormRow label="Pourquoi ce niveau ?" hint="20 caractères au moins : fréquence, montants, conséquences"><input className={fieldClass} aria-label="Justification de la sévérité" value={f.sevWhy} onChange={(e) => set("sevWhy", e.target.value)} /></FormRow></div>
            </div>
            <Button size="sm" onClick={() => act(`findings/${id}/severity`, { level: f.sev, justification: f.sevWhy })}>Apprécier la sévérité</Button>
          </Section>
          <Section n={3} title="Qualifier le constat" summary={s(d.qualification_label)} defaultOpen>
            <p className="text-xs text-slate-600">Confirmer une faiblesse est une décision professionnelle qui exige une justification d&apos;au moins 30 caractères.</p>
            <DecisionBox
              primary={{ key: "confirmed", label: "Confirmer la faiblesse", min: 30, hint: "Critère, condition, preuves, sévérité et sources à jour sont requis." }}
              others={[{ key: "potential", label: "Maintenir potentiel", min: 15 }, { key: "limitation", label: "Requalifier en limitation des travaux", min: 15 }, { key: "gap", label: "Requalifier en lacune documentaire", min: 15 }, { key: "dismissed", label: "Écarter le constat", min: 15 }]}
              reasonLabel="Justification professionnelle"
              disabled={call.isPending}
              onDecide={(k, reason) => act(`findings/${id}/qualify`, { qualification: k, note: reason })}
            />
          </Section>
          <Section n={4} title="Recommandations et réponse de la direction" summary={recs.length ? `${recs.length} recommandation(s)` : "aucune"}>
            <div className="flex items-end gap-2">
              <div className="flex-1"><FormRow label="Nouvelle recommandation"><input className={fieldClass} aria-label="Recommandation" value={f.rec} onChange={(e) => set("rec", e.target.value)} /></FormRow></div>
              <Button size="sm" disabled={f.rec.trim().length < 5} onClick={() => act(`findings/${id}/recommendations`, { text: f.rec })}>Ajouter</Button>
            </div>
            {recs.map((r) => (
              <div key={s(r.id)} className="space-y-1 rounded border border-slate-200 p-2 text-xs">
                <p className="text-sm">{s(r.ref)} — {s(r.text)}</p>
                <div className="flex flex-wrap items-center gap-1">
                  <span className="text-slate-500">Réponse de la direction :</span>
                  {[["agree", "Accord"], ["partial", "Accord partiel"], ["disagree", "Désaccord"], ["clarification", "Clarification"]].map(([k, l]) => <Button key={k} size="sm" variant="outline" onClick={() => call.mutate({ path: `recommendations/${s(r.id)}/response`, json: { author: who, state: k, by: "Interlocuteur de la direction (déclaré)", comments: f.note } })}>{l}</Button>)}
                </div>
              </div>
            ))}
          </Section>
          <Section n={5} title="Revue et communication" summary={`${s(d.review_label)} · ${s(d.communication_label)}`}>
            <FormRow label="Note (obligatoire pour demander une correction ou rouvrir)"><input className={fieldClass} aria-label="Note de revue" value={f.note} onChange={(e) => set("note", e.target.value)} /></FormRow>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => act(`findings/${id}/review`, { action: "submit", note: f.note })}>Soumettre à revue</Button>
              <Button size="sm" variant="outline" onClick={() => act(`findings/${id}/review`, { action: "approve", note: f.note })}>Approuver (autre personne)</Button>
              <Button size="sm" variant="outline" onClick={() => act(`findings/${id}/review`, { action: "to_fix", note: f.note })}>Demander une correction</Button>
              <Button size="sm" variant="outline" onClick={() => act(`findings/${id}/review`, { action: "reopen", note: f.note })}>Rouvrir</Button>
            </div>
            <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-2">
              <Button size="sm" variant="outline" onClick={() => act(`findings/${id}/communications`, {})}>Préparer pour communication</Button>
              {prepared.map((c) => <Button key={s(c.id)} size="sm" onClick={() => act(`communications/${s(c.id)}/communicate`, { note: f.note })}>Communiquer explicitement (v{s(c.finding_version)})</Button>)}
            </div>
          </Section>
        </div>
      )}
      {call.error && <ErrorBox error={call.error} />}
    </Card>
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
      <SubTabs label="Consolidation et rapport" tabs={TABS} value={t} onChange={setT} />
      {t === "consolidation" && <Consolidation {...p} />}
      {t === "registry" && <FindingsWorkspace {...p} />}
      {t === "matrix" && <MatrixTab base={p.base} />}
      {t === "reports" && <Reports {...p} />}
    </div>
  );
}
