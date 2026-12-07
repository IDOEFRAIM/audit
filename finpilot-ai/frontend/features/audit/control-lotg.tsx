"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { z } from "zod";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { EmptyBox, ErrorBox, Loading, fieldClass } from "@/components/ui/states";
import { api } from "@/lib/api";
import { loose, s } from "./common";
import { type CP, cyc, obj, rows, strs } from "./control-common";

/**
 * Étape III, LOT G — validation par cycle, réserves, appréciation globale, clôture technique de l'étape III et historique des preuves.
 * La validation d'un cycle ne signifie pas que les contrôles sont efficaces ; aucun score global ; aucune opinion d'audit.
 */
const looseAny = z.unknown();

export function useG(base: string, path: string) {
  return useQuery({ queryKey: ["ic", base, "lotg", path], queryFn: () => api(`${base}/control/lotg/${path}`, looseAny) });
}

export function useGCall(base: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { path: string; method?: string; json?: unknown }) => api(`${base}/control/lotg/${a.path}`, loose, { method: a.method ?? "POST", json: a.json ?? {} }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ic", base] }),
  });
}

const VSTATE: Record<string, string> = { draft: "En préparation", in_review: "Soumis à revue", to_fix: "À corriger", validated: "Validé", reopened: "Réouvert", to_review: "À revoir après modification" };
const TABS = [["dashboard", "Tableau de bord"], ["cycles", "Validation des cycles"], ["closure", "Clôture de l'étape III"], ["evidence", "Historique des preuves"]] as const;

function Note({ children }: { children: React.ReactNode }) {
  return <p className="rounded border border-slate-200 bg-slate-50 p-2 text-xs text-slate-700">{children}</p>;
}

function Dashboard({ base }: { base: string }) {
  const q = useG(base, "dashboard");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const d = obj(q.data);
  const cy = obj(d.cycles);
  const un = obj(d.unfinished_work);
  return (
    <div className="space-y-2" data-testid="lotg-dashboard">
      <Note>{s(d.reading_note)}</Note>
      <Card>
        <CardTitle>Cycles <Badge>{s(obj(d.step3).state_label)}</Badge></CardTitle>
        <p className="text-xs">Inclus : {strs(cy.included).map(cyc).join(", ") || "aucun"}</p>
        <p className="text-xs">Exclus (jamais comptés comme évalués) : {rows(cy.excluded).map((c) => `${cyc(c.cycle_key)} — ${s(c.justification)}`).join(" ; ") || "aucun"}</p>
        <p className="text-xs">États : {Object.entries(obj(cy.states)).map(([k, v]) => `${cyc(k)} : ${VSTATE[s(v)] ?? s(v)}`).join(" ; ") || "aucun"}</p>
      </Card>
      <Card>
        <CardTitle>Travaux non terminés</CardTitle>
        <p className="text-xs">En suspens : {s(un.pending)} · Sources modifiées : {s(un.stale_sources)} · Blocages d&apos;intégrité : {s(un.integrity_blockers)} · Limitations : {s(d.limitations)}</p>
      </Card>
    </div>
  );
}

function Cycles({ base, canWrite, who }: CP) {
  const sc = useG(base, "scope");
  const [key, setKey] = useState("");
  const [note, setNote] = useState("");
  const [why, setWhy] = useState("");
  const call = useGCall(base);
  const cur = key || s(rows(sc.data).find((c) => c.included)?.cycle_key, "");
  const det = useG(base, cur ? `cycles/${cur}` : "scope");
  if (sc.isLoading) return <Loading />;
  const busy = det.isLoading || det.isFetching;
  const d = obj(det.data);
  const v = obj(d.validation);
  const res = obj(d.reserves);
  const keep = [...rows(res.pending_work).map((p) => s(p.label)), ...strs(res.pending_stale_sources)];
  const act = (path: string, json: Record<string, unknown>) => call.mutate({ path: `cycles/${cur}/${path}`, json: { author: who, ...json } });
  return (
    <div className="space-y-2" data-testid="lotg-cycles">
      <Note>La validation signifie « dossier revu dans son état documenté » ; elle ne signifie pas que les contrôles sont efficaces.</Note>
      <select className={fieldClass} aria-label="Cycle" value={cur} onChange={(e) => setKey(e.target.value)}>
        {rows(sc.data).map((c) => <option key={s(c.cycle_key)} value={s(c.cycle_key)}>{cyc(c.cycle_key)}{c.included ? "" : " (non inclus)"}</option>)}
      </select>
      {busy ? <Loading /> : det.error ? <ErrorBox error={det.error} /> : v.cycle_key ? (
        <Card>
          <CardTitle>{cyc(v.cycle_key)} <Badge>{s(v.state_label)}</Badge></CardTitle>
          {v.modified_since_validation ? <p className="text-xs text-amber-800">Dossier modifié depuis la validation : à revoir.</p> : null}
          {v.excluded ? <p className="text-xs">Cycle exclu : {s(v.exclusion_justification)}</p> : null}
          <p className="text-xs">Préparé par : {s(v.prepared_by, "—")} · Validé par : {s(v.reviewer, "—")}</p>
          <p className="text-xs">Blocages d&apos;intégrité : {rows(res.integrity_blockers).map((b) => s(b.label)).join(" ; ") || "aucun"}</p>
          <p className="text-xs">Travaux en suspens : {keep.join(" ; ") || "aucun"}</p>
          <p className="text-xs">Limitations légitimes : {rows(res.legitimate_limitations).length}</p>
          {canWrite && (
            <div className="space-y-1">
              <input className={fieldClass} aria-label="Note de validation ou motif" placeholder="Note de validation / motif (15 caractères au moins)" value={note} onChange={(e) => setNote(e.target.value)} />
              <input className={fieldClass} aria-label="Justification des réserves" placeholder="Justification des réserves conservées (travaux en suspens)" value={why} onChange={(e) => setWhy(e.target.value)} />
              <div className="flex flex-wrap gap-2">
                <Button size="sm" onClick={() => act("submit", {})}>Soumettre à revue</Button>
                <Button size="sm" onClick={() => act("to-fix", { note })}>Renvoyer à corriger</Button>
                <Button size="sm" onClick={() => act("validate", { note, reserves: keep.map((l) => ({ label: l, note: why })) })}>Valider le dossier (autre personne)</Button>
                <Button size="sm" onClick={() => act("reopen", { reason: note })}>Rouvrir</Button>
              </div>
            </div>
          )}
        </Card>
      ) : <EmptyBox>Aucun cycle.</EmptyBox>}
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function Closure({ base, canWrite, who }: CP) {
  const q = useG(base, "closure");
  const ap = useG(base, "appraisal");
  const call = useGCall(base);
  const [note, setNote] = useState("");
  const [cycles, setCycles] = useState<string[]>([]);
  const sc = useG(base, "scope");
  const [lim, setLim] = useState("");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const rd = obj(obj(q.data).readiness);
  const state = obj(rd.state);
  return (
    <div className="space-y-2" data-testid="lotg-closure">
      <Note>{s(rd.note)}</Note>
      <Card>
        <CardTitle>Conditions de clôture <Badge>{s(state.state_label)}</Badge></CardTitle>
        {rows(rd.conditions).map((c) => <p key={s(c.key)} className="text-xs">{c.ok ? "✔" : "✘"} {s(c.label)} — {s(c.detail)}</p>)}
        {state.snapshot_hash ? <p className="text-xs">Empreinte de l&apos;instantané : {s(state.snapshot_hash)}</p> : null}
      </Card>
      <Card>
        <CardTitle>Appréciation globale (documentée par l&apos;auditeur ; aucune opinion générée)</CardTitle>
        <p className="text-xs">Version {s(obj(ap.data).version)} · Limitations : {s(obj(obj(ap.data).content).limitations, "non renseignées")}</p>
        {canWrite && (
          <div className="flex gap-2">
            <input className={fieldClass} aria-label="Limitations globales" value={lim} onChange={(e) => setLim(e.target.value)} />
            <Button size="sm" onClick={() => call.mutate({ path: "appraisal", method: "PUT", json: { author: who, limitations: lim } })}>Enregistrer l&apos;appréciation</Button>
          </div>
        )}
      </Card>
      {canWrite && (
        <Card>
          <input className={fieldClass} aria-label="Note de clôture ou motif de réouverture" placeholder="Note de clôture / motif de réouverture (15 caractères au moins)" value={note} onChange={(e) => setNote(e.target.value)} />
          <fieldset className="my-1 flex flex-wrap gap-3 text-xs"><legend className="font-semibold">Cycles à rouvrir (réouverture ciblée)</legend>
            {rows(sc.data).filter((c) => c.included).map((c) => (
              <label key={s(c.cycle_key)} className="flex items-center gap-1"><input type="checkbox" checked={cycles.includes(s(c.cycle_key))} onChange={(e) => setCycles(e.target.checked ? [...cycles, s(c.cycle_key)] : cycles.filter((k) => k !== s(c.cycle_key)))} />{cyc(c.cycle_key)}</label>
            ))}
          </fieldset>
          <div className="mt-1 flex gap-2">
            <Button size="sm" disabled={!rd.ready} onClick={() => call.mutate({ path: "closure/close", json: { author: who, note } })}>Clôturer techniquement l&apos;étape III</Button>
            <Button size="sm" onClick={() => call.mutate({ path: "closure/reopen", json: { author: who, reason: note, cycles } })}>Rouvrir (ciblé)</Button>
          </div>
        </Card>
      )}
      <Card>
        <CardTitle>Historique des clôtures et réouvertures</CardTitle>
        {!rows(obj(q.data).history).length ? <EmptyBox>Aucune clôture.</EmptyBox> : rows(obj(q.data).history).map((h) => <p key={s(h.id)} className="text-xs">#{s(h.seq)} {s(h.kind) === "closed" ? "Clôture" : "Réouverture"} — {s(h.author)} — {s(h.reason)} {h.snapshot_hash ? `— ${s(h.snapshot_hash)} (${s(h.immutable_check)})` : ""}</p>)}
      </Card>
      {call.error && <ErrorBox error={call.error} />}
    </div>
  );
}

function EvidenceHistory({ base }: { base: string }) {
  const q = useG(base, "evidence-history");
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-2" data-testid="lotg-evidence">
      <Note>Chaque modification est classée : contenu modifié, document remplacé, métadonnées seules (sans effet sur le contenu probant), suppression logique, inaccessibilité ou rétablissement.</Note>
      {!rows(q.data).length ? <EmptyBox>Aucune preuve suivie.</EmptyBox> : rows(q.data).map((e) => (
        <Card key={s(e.evidence_id)}>
          <CardTitle>{s(e.title)}</CardTitle>
          {rows(e.versions).map((v) => <p key={s(v.seq)} className="text-xs">v{s(v.seq)} — {s(v.label)} ({s(v.detected_at)})</p>)}
        </Card>
      ))}
    </div>
  );
}

export function LotGTab(p: CP) {
  const [t, setT] = useState<(typeof TABS)[number][0]>("dashboard");
  return (
    <div className="space-y-2" data-testid="lotg-tab">
      <div className="flex flex-wrap gap-1" role="tablist" aria-label="Validation et clôture">
        {TABS.map(([k, l]) => <Button key={k} size="sm" variant={t === k ? "primary" : "outline"} role="tab" aria-selected={t === k} onClick={() => setT(k)}>{l}</Button>)}
      </div>
      {t === "dashboard" && <Dashboard base={p.base} />}
      {t === "cycles" && <Cycles {...p} />}
      {t === "closure" && <Closure {...p} />}
      {t === "evidence" && <EvidenceHistory base={p.base} />}
    </div>
  );
}
