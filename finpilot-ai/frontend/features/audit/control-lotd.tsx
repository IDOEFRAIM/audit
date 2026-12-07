"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { API_BASE, api } from "@/lib/api";
import { loose, s } from "./common";
import { type CP, obj, rows, strs } from "./control-common";
import { useL } from "./control-lotc-common";
import { useD, useDCall } from "./control-lotd-common";
import { DelegationForm, RuleEditor } from "./control-lotd-forms";
import { usePlanRisks } from "./control-registry";

/**
 * Étape III, LOT D — séparation des tâches, autorisations et validations. Le logiciel détecte, calcule et explique ; l'auditeur
 * décide. Aucun score global, aucune conclusion automatique, aucune règle appliquée sans décision, aucune faiblesse créée.
 */
const SOD_TABS = [["dashboard", "Tableau de bord"], ["rules", "Règles d'incompatibilité"], ["matrix", "Matrice des responsabilités"], ["candidates", "Candidats détectés"], ["assessments", "Appréciations"]] as const;
const AUTH_TABS = [["dashboard", "Tableau de bord"], ["rules", "Règles structurées"], ["delegations", "Délégations"], ["resolve", "Résolution des autorités"], ["tests", "Tests d'opérations"], ["assessments", "Appréciations"]] as const;
const RISK_TABS = [["proposals", "Propositions d'actualisation du risque"], ["basis", "Caractère provisoire et risque partagé"]] as const;
const NATURES: Record<string, string> = { initiation: "Initiation", execution: "Exécution", authorisation: "Autorisation", validation: "Validation", recording: "Enregistrement", custody: "Conservation", control: "Contrôle", reconciliation: "Rapprochement", review: "Revue" };

function Note({ children }: { children: React.ReactNode }) {
  return <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">{children}</p>;
}

function Dash({ base, path, testid }: { base: string; path: string; testid: string }) {
  const q = useD(base, path);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  return (
    <Card data-testid={testid}>
      <CardTitle>Avancement documentaire</CardTitle>
      <div className="grid gap-1 text-xs sm:grid-cols-2">
        {Object.entries(d).filter(([k]) => k !== "reading_note").map(([k, v]) => (
          <p key={k}><b>{k}</b> : {typeof v === "object" ? JSON.stringify(v) : s(v)}</p>
        ))}
      </div>
      <Note>{s(d.reading_note)}</Note>
    </Card>
  );
}

// ------------------------------------------------------------------ séparation des tâches
function SodRules({ base, canWrite, who }: CP) {
  const lib = useD(base, "sod/library");
  const call = useDCall(base);
  const [note, setNote] = useState("");
  if (lib.isLoading) return <Loading />;
  if (lib.error) return <ErrorBox error={lib.error} />;
  const d = obj(lib.data);
  return (
    <div className="space-y-2" data-testid="sod-rules">
      <Note>{s(d.note)} (bibliothèque {s(d.version)})</Note>
      {canWrite && <input className={fieldClass} aria-label="Motif de la décision" placeholder="Motif de la décision d'activation (obligatoire)" value={note} onChange={(e) => setNote(e.target.value)} />}
      {rows(d.rules).map((r) => (
        <Card key={s(r.key)} data-testid="sod-rule">
          <CardTitle>{s(r.key)} — {s(r.title)} {r.adopted === true ? <Badge>{s(r.adopted_state)}</Badge> : <Badge>proposée, non appliquée</Badge>}</CardTitle>
          <p className="text-xs">{s(r.nature_a_label)} / {s(r.nature_b_label)} — {s(r.description)}</p>
          {canWrite && (
            <div className="mt-1 flex gap-2">
              {r.adopted !== true ? <Button size="sm" onClick={() => call.mutate({ path: "sod/rules/adopt", json: { author: who, key: r.key } })}>Adopter</Button>
                : <Button size="sm" onClick={() => call.mutate({ path: `sod/rules/${s(r.adopted_id)}/state`, json: { author: who, state: s(r.adopted_state) === "active" ? "inactive" : "active", note } })}>{s(r.adopted_state) === "active" ? "Désactiver" : "Activer"}</Button>}
            </div>
          )}
        </Card>
      ))}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Matrix({ base }: { base: string }) {
  const [view, setView] = useState("person");
  const q = useD(base, "sod/matrix", { view });
  const m = obj(q.data);
  return (
    <div className="space-y-2" data-testid="sod-matrix">
      <select className={fieldClass} aria-label="Vue" value={view} onChange={(e) => setView(e.target.value)}>
        {["person", "function", "process", "cycle"].map((v) => <option key={v} value={v}>{({ person: "Par personne", function: "Par fonction", process: "Par processus", cycle: "Par cycle" } as Record<string, string>)[v]}</option>)}
      </select>
      {q.isLoading ? <Loading /> : q.error ? <ErrorBox error={q.error} /> : (
        <div className="overflow-x-auto">
          <table className="min-w-full text-xs">
            <thead><tr><th className="text-left">Ligne</th>{Object.values(NATURES).map((n) => <th key={n}>{n}</th>)}<th>Candidats</th></tr></thead>
            <tbody>
              {rows(m.rows).map((r) => (
                <tr key={s(r.key)} className="border-t">
                  <td>{s(r.label)}</td>
                  {Object.keys(NATURES).map((k) => {
                    const cell = rows(obj(r.cells)[k]);
                    return <td key={k} title={cell.map((c) => `${strs(c.activities).join(", ")} [${strs(c.bases).join("+")}]`).join(" ; ")}>{cell.length ? `${cell.length}` : <span className="text-slate-400">non renseigné</span>}</td>;
                  })}
                  <td>{rows(r.candidates).map((c) => s(c.rule)).join(", ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Note>{s(m.note)}</Note>
        </div>
      )}
    </div>
  );
}

function Candidates({ base, canWrite, who }: CP) {
  const q = useD(base, "sod/candidates");
  const call = useDCall(base);
  const [sel, setSel] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const detail = useD(base, sel ? `sod/candidates/${sel}` : "sod/candidates");
  const d = obj(detail.data);
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const list = rows(q.data);
  return (
    <div className="space-y-2" data-testid="sod-candidates">
      {canWrite && <Button size="sm" onClick={() => call.mutate({ path: "sod/analyse", json: { author: who } })}>Exécuter l&apos;analyse (règles activées uniquement)</Button>}
      {call.data ? <Note>Analyse : {JSON.stringify(obj(call.data).summary)} — paires écartées visibles : {rows(obj(call.data).excluded).length}</Note> : null}
      {!list.length ? <EmptyBox>Aucun candidat. Une absence de candidat n&apos;établit pas l&apos;absence de cumul si les responsabilités sont insuffisamment documentées.</EmptyBox> : (
        <table className="min-w-full text-xs">
          <thead><tr><th className="text-left">Personne</th><th>Règle</th><th>Périmètre</th><th>Période</th><th>État</th></tr></thead>
          <tbody>
            {list.map((c) => (
              <tr key={s(c.id)} className="cursor-pointer border-t" onClick={() => setSel(s(c.id))}>
                <td>{s(c.subject)}</td><td>{s(c.rule_key)} v{s(c.rule_version)}</td><td>{s(c.scope_label)}</td><td>{s(obj(c.overlap).state)}</td><td>{s(c.state_label)}{obj(c.stale).needs_reconfirmation === true ? " — à reconfirmer" : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {sel && d.id ? (
        <Card data-testid="sod-file">
          <CardTitle>Fiche d&apos;analyse — {s(d.subject)} — {s(d.rule_key)}</CardTitle>
          <p className="text-xs">{s(d.explanation)}</p>
          <p className="text-xs text-amber-800">Informations manquantes : {strs(d.missing).join(" ; ") || "—"}</p>
          <p className="text-xs text-slate-600">{s(d.limits)}</p>
          <p className="text-xs">Contrôles compensatoires : {rows(d.compensating).map((x) => `${s(obj(x.view).title)} (${s(obj(x.view).verification)})`).join(" ; ") || "aucun"}</p>
          {canWrite && (
            <div className="mt-1 space-y-1">
              <textarea className={fieldClass} aria-label="Décision motivée" placeholder="Décision motivée (20 caractères au moins)" value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="flex flex-wrap gap-2">
                {[["in_review", "Soumettre à revue"], ["reviewed", "Marquer revu (autre personne)"]].map(([st, label]) => (
                  <Button key={st} size="sm" onClick={() => call.mutate({ path: `sod/candidates/${s(d.id)}/review`, json: { author: who, state: st, note: note || undefined } })}>{label}</Button>
                ))}
                {[["potential", "Incompatibilité potentielle"], ["observed", "Cumul constaté"], ["dismissed", "Cumul écarté"], ["comp_to_verify", "Compensation à vérifier"]].map(([st, label]) => (
                  <Button key={st} size="sm" onClick={() => call.mutate({ path: `sod/candidates/${s(d.id)}/decide`, json: { author: who, state: st, note } })}>{label}</Button>
                ))}
              </div>
            </div>
          )}
          {call.error && <ErrorBox error={call.error} />}
        </Card>
      ) : null}
    </div>
  );
}

// ------------------------------------------------------------------ autorisations
function AuthRules({ base, canWrite, who }: CP) {
  const q = useD(base, "auth/rules");
  const src = useD(base, "auth/source-rules");
  const chk = useD(base, "auth/rule-checks");
  const call = useDCall(base);
  const [edit, setEdit] = useState<string | null>(null);
  if (q.isLoading || src.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const c = obj(chk.data);
  return (
    <div className="space-y-2" data-testid="auth-rules">
      <Note>Aucun seuil générique n&apos;est proposé : les règles reprennent celles de l&apos;entité (étape II). Un texte ambigu n&apos;est jamais converti automatiquement.</Note>
      <Card>
        <CardTitle>Règles de l&apos;étape II à structurer</CardTitle>
        {rows(src.data).filter((r) => r.to_structure === true).map((r) => (
          <div key={`${s(r.procedure_id)}-${s(r.rule_index)}`} className="flex items-center justify-between gap-2 border-t py-1 text-xs">
            <span>{s(r.procedure)} : « {s(r.text)} »</span>
            {canWrite && <Button size="sm" onClick={() => call.mutate({ path: "auth/rules", json: { author: who, procedure_id: r.procedure_id, rule_index: r.rule_index } })}>Structurer (brouillon)</Button>}
          </div>
        ))}
      </Card>
      {rows(q.data).map((r) => (
        <Card key={s(r.id)} data-testid="auth-rule">
          <CardTitle>{s(r.key)} — {s(r.operation)} <Badge>{s(r.status_label)}</Badge></CardTitle>
          <p className="text-xs">{strs(rows(r.authorities).map((a) => a.name)).join(" + ")} — {s(r.mode_label)} — {s(r.interval)}</p>
          {strs(r.errors).concat(strs(r.ambiguities), strs(r.stale)).map((m) => <p key={m} className="text-xs text-amber-800">{m}</p>)}
          {canWrite && <Button size="sm" onClick={() => setEdit(edit === s(r.id) ? null : s(r.id))}>{edit === s(r.id) ? "Fermer" : "Modifier / structurer"}</Button>}
          {edit === s(r.id) && <RuleEditor base={base} who={who} rule={r} onDone={() => undefined} />}
        </Card>
      ))}
      <Note>Contradictions non résolues : {rows(c.contradictions).length} · lacunes de couverture : {rows(c.gaps).length} (n&apos;impliquent pas l&apos;absence d&apos;autorisation requise).</Note>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Delegations({ base, canWrite, who }: CP) {
  const q = useD(base, "auth/delegations");
  const chk = useD(base, "auth/delegation-checks");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const c = obj(chk.data);
  return (
    <div className="space-y-2" data-testid="auth-delegations">
      {canWrite && <DelegationForm base={base} who={who} />}
      {!rows(q.data).length ? <EmptyBox>Aucune délégation structurée.</EmptyBox> : rows(q.data).map((d) => (
        <Card key={s(d.id)}>
          <CardTitle>{s(d.from)} → {s(d.to)} <Badge>{s(d.state)}</Badge></CardTitle>
          <p className="text-xs">{s(d.power)} {s(d.scope)} · plafond {s(d.max_amount, "non précisé")} {s(d.currency, "")} · {s(d.valid_from, "?")} → {s(d.valid_to, "?")} · source : {s(d.source, "aucune")}</p>
          {strs(d.errors).concat(strs(d.warnings), strs(d.stale)).map((m) => <p key={m} className="text-xs text-amber-800">{m}</p>)}
        </Card>
      ))}
      <Note>Concurrentes : {rows(c.concurrent).length} · circulaires : {rows(c.circular).length} · pouvoirs potentiellement supérieurs : {rows(c.higher_than_delegator).length} · sous-délégations non établies : {rows(c.subdelegation_unverified).length}</Note>
    </div>
  );
}

function Resolve({ base }: { base: string }) {
  const call = useDCall(base);
  const [f, setF] = useState({ operation: "", amount: "", currency: "", date: "" });
  const r = obj(call.data);
  return (
    <div className="space-y-2" data-testid="auth-resolve">
      <div className="grid gap-2 sm:grid-cols-4">
        {(["operation", "amount", "currency", "date"] as const).map((k) => (
          <input key={k} className={fieldClass} aria-label={k} placeholder={{ operation: "Nature de l'opération", amount: "Montant (Decimal)", currency: "Devise (ex. XOF)", date: "Date AAAA-MM-JJ" }[k]} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
        ))}
      </div>
      <Button size="sm" onClick={() => call.mutate({ path: "auth/resolve", json: { author: "lecture", ...Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v || null])) } })}>Résoudre</Button>
      {call.error && <ErrorBox error={call.error} />}
      {r.state ? (
        <Card data-testid="resolution">
          <CardTitle>{s(r.state_label)}</CardTitle>
          <p className="text-xs">Règle : {s(obj(r.rule).key, "—")} v{s(obj(r.rule).version, "—")} · mode : {s(r.mode_label, "—")}</p>
          <p className="text-xs">Autorités : {rows(r.expected).map((x) => `${s(x.authority)} (${[...rows(x.persons), ...rows(x.delegates)].map((p) => s(p.name)).join(", ")})`).join(" / ") || "—"}</p>
          {strs(r.missing).concat(strs(r.ambiguities), strs(r.flags)).map((m) => <p key={m} className="text-xs text-amber-800">{m}</p>)}
          <ol className="list-decimal pl-5 text-xs">{strs(r.steps).map((x) => <li key={x}>{x}</li>)}</ol>
        </Card>
      ) : null}
    </div>
  );
}

function AuthTests({ base }: { base: string }) {
  const q = useD(base, "auth/tests");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2" data-testid="auth-tests">
      <Note>Les tests d&apos;autorisation utilisent le moteur du LOT C (onglet « Tests de conformité ») : attributs auth_*, résultats ic_result, exceptions ic_exception. Aucun second moteur.</Note>
      {!rows(q.data).length ? <EmptyBox>Aucun test d&apos;autorisation.</EmptyBox> : rows(q.data).map((t) => <p key={s(t.id)} className="text-xs">{s(t.title)} — {s(t.work_state_label)} — {s(t.conclusion_label)} — exceptions {s(obj(t.stats).exception_results, "0")}</p>)}
    </div>
  );
}

function Assessments({ base, kind }: { base: string; kind: string }) {
  const q = useD(base, "assessments", { kind });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2" data-testid="lotd-assessments">
      <Note>Une conclusion positive ne repose jamais sur la seule absence de candidats ou d&apos;exceptions.</Note>
      {!rows(q.data).length ? <EmptyBox>Aucune appréciation.</EmptyBox> : rows(q.data).map((a) => (
        <Card key={s(a.id)}>
          <CardTitle>{s(a.title)} — {s(a.result_label)}</CardTitle>
          <p className="text-xs">{s(a.conclusion)} · revue : {s(a.effective_review_label)}{obj(a.stale).stale === true ? " · OBSOLÈTE : " + strs(obj(a.stale).reasons).join(" ; ") : ""}</p>
        </Card>
      ))}
    </div>
  );
}

function Proposals({ base, canWrite, who }: CP) {
  const q = useL(base, "risk-proposals");
  const call = useDCall(base);
  const [note, setNote] = useState("");
  const [level, setLevel] = useState("moderate");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2" data-testid="risk-proposals">
      <Note>Aucune proposition ne modifie silencieusement le niveau du risque : l&apos;application passe par la planification (révision si elle est validée).</Note>
      {canWrite && <input className={fieldClass} aria-label="Motivation" placeholder="Motivation de la décision" value={note} onChange={(e) => setNote(e.target.value)} />}
      {rows(q.data).map((p) => (
        <Card key={s(p.id)}>
          <CardTitle>{s(p.risk_title)} — {s(p.prior_level)} → {s(p.proposed_level)} <Badge>{s(p.status)}</Badge>{p.retained_level ? ` (retenu : ${s(p.retained_level)})` : ""}</CardTitle>
          {canWrite && (
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={() => call.mutate({ path: `risk-proposals/${s(p.id)}/examine`, json: { author: who, note } })}>Examiner</Button>
              <select className={fieldClass} aria-label="Niveau retenu" value={level} onChange={(e) => setLevel(e.target.value)}><option value="low">low</option><option value="moderate">moderate</option><option value="high">high</option></select>
              <Button size="sm" onClick={() => call.mutate({ path: `risk-proposals/${s(p.id)}/decide`, json: { author: who, decision: "accept", note, retained_level: level } })}>Accepter</Button>
              <Button size="sm" onClick={() => call.mutate({ path: `risk-proposals/${s(p.id)}/decide`, json: { author: who, decision: "refuse", note } })}>Refuser</Button>
              <Button size="sm" onClick={() => call.mutate({ path: `risk-proposals/${s(p.id)}/decide`, json: { author: who, decision: "more_info", note } })}>Demander un complément</Button>
              <Button size="sm" onClick={() => call.mutate({ path: `risk-proposals/${s(p.id)}/apply`, json: { author: who, note } })}>Appliquer via la planification</Button>
            </div>
          )}
        </Card>
      ))}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function SharedRisk({ base, canWrite, who }: CP) {
  const [rid, setRid] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const procs = rows(useProcesses(base).data);
  const q = useD(base, rid ? `risks/${rid}/processes` : "risks/none/processes");
  const call = useDCall(base);
  const v = obj(q.data);
  const link = useMutation({ mutationFn: () => api(`${base}/knowledge/risks/${rid}/link`, loose, { method: "PUT", json: { author: who, process_ids: picked } }), onSuccess: () => call.reset() });
  return (
    <Card data-testid="shared-risk">
      <CardTitle>Risque partagé entre plusieurs processus (sans copie)</CardTitle>
      <RiskSelect base={base} value={rid} onChange={setRid} />
      <div className="flex flex-wrap gap-2 text-xs">
        {procs.map((p) => (
          <label key={s(p.id)}><input type="checkbox" checked={picked.includes(s(p.id))} onChange={() => setPicked(picked.includes(s(p.id)) ? picked.filter((x) => x !== s(p.id)) : [...picked, s(p.id)])} /> {s(p.title)}</label>
        ))}
      </div>
      {canWrite && <Button size="sm" onClick={() => link.mutate()}>Relier le risque à ces processus</Button>}
      {rid && v.processes ? <p className="text-xs">Processus : {rows(v.processes).map((p) => s(p.title)).join(", ") || "aucun"} · contrôles {rows(obj(v.impact).controls).length} · candidats {rows(obj(v.impact).sod_candidates).length} · règles {rows(obj(v.impact).auth_rules).length}</p> : null}
    </Card>
  );
}

function RiskSelect({ base, value, onChange }: { base: string; value: string; onChange: (v: string) => void }) {
  const risks = rows(obj(usePlanRisks(base).data).risks);
  return (
    <select className={fieldClass} aria-label="Risque" value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">— choisir un risque du registre —</option>
      {risks.map((r) => <option key={s(r.id)} value={s(r.id)}>{s(r.title)}</option>)}
    </select>
  );
}

const looseAny = z.unknown();

function useProcesses(base: string) {
  return useQuery({ queryKey: ["ic-procs", base], queryFn: () => api(`${base}/knowledge/processes`, looseAny) });
}

function BasisForm({ base, canWrite, who }: CP) {
  const call = useDCall(base);
  const [f, setF] = useState({ risk: "", decision: "provisional", justification: "", limits: "", assessments: "" });
  return (
    <Card data-testid="basis-form">
      <CardTitle>Décision explicite sur le caractère provisoire du risque lié au contrôle</CardTitle>
      <Note>Jamais déduit de l&apos;existence d&apos;un contrôle, d&apos;une réponse QCI, d&apos;une conception, d&apos;un test isolé ni de l&apos;absence de candidat ou d&apos;exception. « Non provisoire » exige une appréciation revue ou une proposition acceptée.</Note>
      <RiskSelect base={base} value={f.risk} onChange={(v) => setF({ ...f, risk: v })} />
      <select className={fieldClass} aria-label="Décision" value={f.decision} onChange={(e) => setF({ ...f, decision: e.target.value })}><option value="provisional">Provisoire</option><option value="non_provisional">Non provisoire</option></select>
      <textarea className={fieldClass} aria-label="Justification" placeholder="Justification (30 caractères au moins)" value={f.justification} onChange={(e) => setF({ ...f, justification: e.target.value })} />
      <input className={fieldClass} aria-label="Limites" placeholder="Limites" value={f.limits} onChange={(e) => setF({ ...f, limits: e.target.value })} />
      <input className={fieldClass} aria-label="Appréciations" placeholder="Identifiants d'appréciations revues, séparés par des virgules" value={f.assessments} onChange={(e) => setF({ ...f, assessments: e.target.value })} />
      {canWrite && <Button size="sm" onClick={() => call.mutate({ path: `risks/${f.risk}/basis-decisions`, json: { author: who, decision: f.decision, justification: f.justification, limits: f.limits, assessment_ids: f.assessments.split(",").map((x) => x.trim()).filter(Boolean) } })}>Enregistrer la décision</Button>}
      {call.error && <ErrorBox error={call.error} />}
    </Card>
  );
}

function Exports({ base }: { base: string }) {
  const docs: [string, string][] = [["sod_matrix", "Matrice des responsabilités"], ["sod_rules", "Règles d'incompatibilité"], ["sod_candidates", "Candidats"], ["sod_files", "Fiches d'analyse"], ["sod_comp", "Contrôles compensatoires"], ["auth_rules", "Règles d'autorisation"], ["auth_delegations", "Délégations"], ["auth_resolutions", "Résolutions"], ["auth_exceptions", "Exceptions"], ["assessments", "Appréciations"], ["summary", "Synthèse"]];
  return (
    <div className="flex flex-wrap gap-2 text-xs" data-testid="lotd-exports">
      {docs.map(([d, l]) => (
        <span key={d}>{l} : <a className="underline" href={`${API_BASE}${base}/control/lotd/export.pdf?doc=${d}`}>PDF</a> · <a className="underline" href={`${API_BASE}${base}/control/lotd/export.xlsx?doc=${d}`}>Excel</a></span>
      ))}
    </div>
  );
}

function Tabs<T extends string>({ tabs, value, onChange, id }: { tabs: readonly (readonly [T, string])[]; value: T; onChange: (t: T) => void; id: string }) {
  return (
    <div className="flex flex-wrap gap-1" role="tablist" aria-label={id}>
      {tabs.map(([k, l]) => <Button key={k} size="sm" variant={value === k ? "primary" : "outline"} role="tab" aria-selected={value === k} onClick={() => onChange(k)}>{l}</Button>)}
    </div>
  );
}

export function SodTab(p: CP) {
  const [t, setT] = useState<(typeof SOD_TABS)[number][0]>("dashboard");
  return (
    <div className="space-y-2" data-testid="sod-tab">
      <Tabs tabs={SOD_TABS} value={t} onChange={setT} id="Séparation des tâches" />
      {t === "dashboard" && <Dash base={p.base} path="sod/dashboard" testid="sod-dashboard" />}
      {t === "rules" && <SodRules {...p} />}
      {t === "matrix" && <Matrix base={p.base} />}
      {t === "candidates" && <Candidates {...p} />}
      {t === "assessments" && <Assessments base={p.base} kind="sod" />}
    </div>
  );
}

export function AuthTab(p: CP) {
  const [t, setT] = useState<(typeof AUTH_TABS)[number][0]>("dashboard");
  return (
    <div className="space-y-2" data-testid="auth-tab">
      <Tabs tabs={AUTH_TABS} value={t} onChange={setT} id="Autorisations et validations" />
      {t === "dashboard" && <Dash base={p.base} path="auth/dashboard" testid="auth-dashboard" />}
      {t === "rules" && <AuthRules {...p} />}
      {t === "delegations" && <Delegations {...p} />}
      {t === "resolve" && <Resolve base={p.base} />}
      {t === "tests" && <AuthTests base={p.base} />}
      {t === "assessments" && <Assessments base={p.base} kind="authorization" />}
    </div>
  );
}

export function LotDRisk(p: CP) {
  const [t, setT] = useState<(typeof RISK_TABS)[number][0]>("proposals");
  return (
    <div className="space-y-2" data-testid="lotd-risk">
      <Tabs tabs={RISK_TABS} value={t} onChange={setT} id="Risque" />
      {t === "proposals" && <Proposals {...p} />}
      {t === "basis" && <><BasisForm {...p} /><SharedRisk {...p} /></>}
      <Exports base={p.base} />
    </div>
  );
}
